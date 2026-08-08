"""
MySQL MCP Server — schema browsing and read-only SQL for an Allowlist of Databases.

Read-only by design. See docs/adr/0001-v1-design.md and docs/adr/0002-database-allowlist.md.

Usage:
  uv run mysql_mcp_server.py
  uv run mcp dev mysql_mcp_server.py

Environment:
  MYSQL_HOST              (default: 127.0.0.1)
  MYSQL_PORT              (default: 3306)
  MYSQL_USER              (required)
  MYSQL_PASSWORD          (required)
  MYSQL_DATABASE          (required; one name or comma-separated Allowlist)
  MYSQL_DEFAULT_DATABASE  (optional; must be on the Allowlist; else first name)
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Any

import aiomysql
import sqlglot
from mcp.server.fastmcp import FastMCP
from sqlglot import exp

# ── logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("mysql-mcp")

# ── constants ────────────────────────────────────────────────────────────────
DEFAULT_ROW_CAP = 100
MAX_ROW_CAP = 1000
ALLOWED_PREFIXES = ("SELECT", "WITH", "SHOW", "DESCRIBE", "DESC", "EXPLAIN")
_LIMIT_RE = re.compile(r"\bLIMIT\s+\d+", re.IGNORECASE)
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# ── SQL guard ────────────────────────────────────────────────────────────────


class SqlGuardError(ValueError):
    """Raised when a query violates read-only, scope, or single-statement rules."""


def _normalize_limit(limit: int | None) -> int:
    if limit is None:
        return DEFAULT_ROW_CAP
    if limit < 1:
        raise SqlGuardError("limit must be >= 1")
    return min(limit, MAX_ROW_CAP)


def prepare_query(sql: str, limit: int | None = None) -> tuple[str, int]:
    """
    Validate read-only / one-statement rules and apply hybrid LIMIT handling.

    Returns (sql_to_execute, effective_row_cap).

    When the statement has no LIMIT, appends ``LIMIT {cap + 1}`` so the caller
    can detect truncation, then keep at most ``cap`` rows via ``truncate_rows``.
    """
    if not sql or not sql.strip():
        raise SqlGuardError("SQL must not be empty")

    stripped = sql.strip()
    # Allow one trailing semicolon; reject additional statements.
    if stripped.endswith(";"):
        stripped = stripped[:-1].rstrip()
    if ";" in stripped:
        raise SqlGuardError("only one statement is allowed per call")

    first = stripped.split(None, 1)[0].upper()
    if first not in ALLOWED_PREFIXES:
        raise SqlGuardError(
            f"statement type {first!r} is not allowed; "
            f"permitted: {', '.join(ALLOWED_PREFIXES)}"
        )

    cap = _normalize_limit(limit)
    if first in ("SELECT", "WITH") and not _LIMIT_RE.search(stripped):
        stripped = f"{stripped} LIMIT {cap + 1}"
    return stripped, cap


def _ident_name(node: exp.Expression | str | None) -> str | None:
    if node is None:
        return None
    if isinstance(node, str):
        return node
    name = getattr(node, "name", None)
    if isinstance(name, str) and name:
        return name
    return None


def databases_visited(
    sql: str, *, default_database: str
) -> set[str]:
    """
    Return Database names referenced by a MySQL statement (sqlglot AST).

    Unqualified tables resolve to ``default_database``. ``SHOW … FROM/IN db``
    contributes ``Show.db``. Raises ``SqlGuardError`` on parse failure or ``USE``.
    """
    try:
        expressions = sqlglot.parse(sql, read="mysql")
    except sqlglot.errors.SqlglotError as exc:
        raise SqlGuardError(f"SQL could not be parsed: {exc}") from exc
    except Exception as exc:  # pragma: no cover - defensive
        raise SqlGuardError(f"SQL could not be parsed: {exc}") from exc

    if not expressions or all(e is None for e in expressions):
        raise SqlGuardError("SQL could not be parsed")

    visited: set[str] = set()
    for ast in expressions:
        if ast is None:
            continue
        if isinstance(ast, exp.Use) or any(True for _ in ast.find_all(exp.Use)):
            raise SqlGuardError(
                "USE is not allowed; qualify tables as database.table"
            )

        for table in ast.find_all(exp.Table):
            db = _ident_name(table.args.get("db")) or default_database
            if db:
                visited.add(db)

        for show in ast.find_all(exp.Show):
            db = _ident_name(show.args.get("db"))
            if db:
                visited.add(db)

    return visited


def assert_databases_allowed(
    sql: str,
    *,
    allowlist: tuple[str, ...] | list[str] | set[str] | frozenset[str],
    default_database: str,
) -> None:
    """Reject when any visited Database is outside the Allowlist."""
    allowed = set(allowlist)
    for db in databases_visited(sql, default_database=default_database):
        if db not in allowed:
            permitted = ", ".join(allowlist)
            raise SqlGuardError(
                f"database {db!r} is not on the allowlist; permitted: {permitted}"
            )


def truncate_rows(
    rows: list[dict[str, Any]], cap: int
) -> tuple[list[dict[str, Any]], bool]:
    """Return (rows_at_most_cap, truncated_flag)."""
    if len(rows) > cap:
        return rows[:cap], True
    return rows, False


# ── connection config ────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ConnectionConfig:
    host: str
    port: int
    user: str
    password: str
    allowlist: tuple[str, ...]
    default_database: str


def _parse_allowlist(raw: str) -> tuple[str, ...]:
    parts: list[str] = []
    seen: set[str] = set()
    for piece in raw.split(","):
        name = piece.strip()
        if not name:
            continue
        if not _IDENT_RE.match(name):
            raise ValueError(
                f"invalid database name in MYSQL_DATABASE: {name!r}; "
                "use unquoted identifiers separated by commas"
            )
        if name in seen:
            continue
        seen.add(name)
        parts.append(name)
    if not parts:
        raise ValueError(
            "MYSQL_DATABASE is required (one name or comma-separated Allowlist)"
        )
    return tuple(parts)


def load_connection_config(
    env: dict[str, str] | None = None,
) -> ConnectionConfig:
    source = env if env is not None else os.environ
    user = (source.get("MYSQL_USER") or "").strip()
    password = source.get("MYSQL_PASSWORD")
    database_raw = source.get("MYSQL_DATABASE")
    database_str = (database_raw or "").strip() if database_raw is not None else ""

    if not user:
        raise ValueError("MYSQL_USER is required")
    if password is None:
        raise ValueError("MYSQL_PASSWORD is required")
    if not database_str:
        raise ValueError(
            "MYSQL_DATABASE is required (one name or comma-separated Allowlist)"
        )

    allowlist = _parse_allowlist(database_str)

    default_raw = source.get("MYSQL_DEFAULT_DATABASE")
    if default_raw is None or not str(default_raw).strip():
        default_database = allowlist[0]
    else:
        default_database = str(default_raw).strip()
        if default_database not in allowlist:
            raise ValueError(
                f"MYSQL_DEFAULT_DATABASE {default_database!r} must be a member "
                f"of the Allowlist: {', '.join(allowlist)}"
            )

    port_raw = (source.get("MYSQL_PORT") or "3306").strip() or "3306"
    try:
        port = int(port_raw)
    except ValueError as exc:
        raise ValueError(f"MYSQL_PORT must be an integer, got {port_raw!r}") from exc

    return ConnectionConfig(
        host=(source.get("MYSQL_HOST") or "127.0.0.1").strip() or "127.0.0.1",
        port=port,
        user=user,
        password=password,
        allowlist=allowlist,
        default_database=default_database,
    )


def _pretty(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


def validate_identifier(name: str, *, kind: str) -> str:
    cleaned = name.strip()
    if not _IDENT_RE.match(cleaned):
        raise ValueError(
            f"invalid {kind} name {name!r}; use an unquoted identifier "
            "(letters, digits, underscore)"
        )
    return cleaned


def validate_table_name(table: str) -> str:
    return validate_identifier(table, kind="table")


def validate_database_name(database: str) -> str:
    return validate_identifier(database, kind="database")


def require_allowlisted_database(
    database: str, *, allowlist: tuple[str, ...]
) -> str:
    name = validate_database_name(database)
    if name not in allowlist:
        raise ValueError(
            f"database {name!r} is not on the allowlist; "
            f"permitted: {', '.join(allowlist)}"
        )
    return name


# ── FastMCP server ───────────────────────────────────────────────────────────

_cfg: ConnectionConfig | None = None


def _config() -> ConnectionConfig:
    global _cfg
    if _cfg is None:
        _cfg = load_connection_config()
    return _cfg


mcp = FastMCP(
    "mysql-mcp",
    instructions=(
        "Tools for browsing schema and running read-only SQL against an "
        "Allowlist of MySQL Databases. Call get_database_scope first. "
        "list_tables and describe_table always require a database argument. "
        "Writes and USE are never allowed."
    ),
)


async def _fetch_all(sql: str, args: tuple[Any, ...] | None = None) -> list[dict[str, Any]]:
    cfg = _config()
    conn = await aiomysql.connect(
        host=cfg.host,
        port=cfg.port,
        user=cfg.user,
        password=cfg.password,
        db=cfg.default_database,
        autocommit=True,
    )
    try:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(sql, args or ())
            rows = await cur.fetchall()
            return list(rows)
    finally:
        conn.close()


@mcp.tool()
async def get_database_scope() -> str:
    """
    Return the Allowlist of Databases and the Default Database for this process.
    Call this before browsing or writing unqualified SQL.
    """
    cfg = _config()
    return _pretty(
        {
            "allowlist": list(cfg.allowlist),
            "default_database": cfg.default_database,
        }
    )


@mcp.tool()
async def list_tables(database: str) -> str:
    """
    List tables in one Allowlisted Database.
    Returns table names only (schema browsing — no row data).

    Args:
        database: Database name (must be on the Allowlist from get_database_scope)
    """
    cfg = _config()
    try:
        db = require_allowlisted_database(database, allowlist=cfg.allowlist)
    except ValueError as exc:
        return _pretty({"error": str(exc)})

    rows = await _fetch_all(
        "SELECT TABLE_NAME AS table_name "
        "FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = %s "
        "ORDER BY TABLE_NAME",
        (db,),
    )
    return _pretty({"database": db, "tables": [r["table_name"] for r in rows]})


@mcp.tool()
async def describe_table(database: str, table: str) -> str:
    """
    Describe columns for one table in an Allowlisted Database.

    Args:
        database: Database name (must be on the Allowlist from get_database_scope)
        table: Unquoted table name (letters, digits, underscore)
    """
    cfg = _config()
    try:
        db = require_allowlisted_database(database, allowlist=cfg.allowlist)
        name = validate_table_name(table)
    except ValueError as exc:
        return _pretty({"error": str(exc)})

    rows = await _fetch_all(f"SHOW FULL COLUMNS FROM `{db}`.`{name}`")
    return _pretty({"database": db, "table": name, "columns": rows})


@mcp.tool()
async def mysql_query(sql: str, limit: int = DEFAULT_ROW_CAP) -> str:
    """
    Run one read-only SQL statement. Visited Databases must be on the Allowlist
    (unqualified names use the Default Database). USE is rejected.

    Allowed: SELECT (including WITH…SELECT), SHOW, DESCRIBE/DESC, EXPLAIN.
    Results are capped (default 100 rows, max 1000); truncation is explicit.

    Args:
        sql: A single read-only SQL statement
        limit: Max rows to return (default 100, max 1000)
    """
    cfg = _config()
    try:
        prepared, cap = prepare_query(sql, limit=limit)
        assert_databases_allowed(
            prepared,
            allowlist=cfg.allowlist,
            default_database=cfg.default_database,
        )
    except SqlGuardError as exc:
        return _pretty({"error": str(exc)})

    rows = await _fetch_all(prepared)
    rows, truncated = truncate_rows(rows, cap)
    return _pretty(
        {
            "sql": prepared,
            "row_count": len(rows),
            "limit": cap,
            "truncated": truncated,
            "rows": rows,
        }
    )


def main_sync() -> None:
    cfg = _config()
    log.info(
        "Starting MySQL MCP server (host=%s port=%s allowlist=%s "
        "default_database=%s user=%s)",
        cfg.host,
        cfg.port,
        ",".join(cfg.allowlist),
        cfg.default_database,
        cfg.user,
    )
    mcp.run()


if __name__ == "__main__":
    main_sync()
