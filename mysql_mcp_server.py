"""
MySQL MCP Server — schema browsing and read-only SQL for a single database.

Read-only by design. See docs/adr/0001-v1-design.md.

Usage:
  uv run mysql_mcp_server.py
  uv run mcp dev mysql_mcp_server.py

Environment:
  MYSQL_HOST       (default: 127.0.0.1)
  MYSQL_PORT       (default: 3306)
  MYSQL_USER       (required)
  MYSQL_PASSWORD   (required; alias MYSQL_PASS)
  MYSQL_DATABASE   (required; alias MYSQL_DB)
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Any

import aiomysql
from mcp.server.fastmcp import FastMCP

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
    """Raised when a query violates read-only or single-statement rules."""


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
    database: str


def _env_first(source: dict[str, str], *keys: str) -> str | None:
    for key in keys:
        if key in source:
            return source[key]
    return None


def load_connection_config(
    env: dict[str, str] | None = None,
) -> ConnectionConfig:
    source = env if env is not None else os.environ
    user = (source.get("MYSQL_USER") or "").strip()
    password = _env_first(source, "MYSQL_PASSWORD", "MYSQL_PASS")
    database_raw = _env_first(source, "MYSQL_DATABASE", "MYSQL_DB")
    database = (database_raw or "").strip() if database_raw is not None else ""

    if not user:
        raise ValueError("MYSQL_USER is required")
    if password is None:
        raise ValueError("MYSQL_PASSWORD is required (alias: MYSQL_PASS)")
    if not database:
        raise ValueError("MYSQL_DATABASE is required (alias: MYSQL_DB)")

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
        database=database,
    )


def _pretty(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


def validate_table_name(table: str) -> str:
    name = table.strip()
    if not _IDENT_RE.match(name):
        raise ValueError(
            f"invalid table name {table!r}; use an unquoted identifier "
            "(letters, digits, underscore)"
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
        "Tools for browsing schema and running read-only SQL against a single "
        "MySQL database. Writes are never allowed."
    ),
)


async def _fetch_all(sql: str, args: tuple[Any, ...] | None = None) -> list[dict[str, Any]]:
    cfg = _config()
    conn = await aiomysql.connect(
        host=cfg.host,
        port=cfg.port,
        user=cfg.user,
        password=cfg.password,
        db=cfg.database,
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
async def list_tables() -> str:
    """
    List tables in the bound database.
    Returns table names only (schema browsing — no row data).
    """
    rows = await _fetch_all(
        "SELECT TABLE_NAME AS table_name "
        "FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() "
        "ORDER BY TABLE_NAME"
    )
    return _pretty({"database": _config().database, "tables": [r["table_name"] for r in rows]})


@mcp.tool()
async def describe_table(table: str) -> str:
    """
    Describe columns for one table in the bound database.

    Args:
        table: Unquoted table name (letters, digits, underscore)
    """
    name = validate_table_name(table)
    rows = await _fetch_all(f"SHOW FULL COLUMNS FROM `{name}`")
    return _pretty({"table": name, "columns": rows})


@mcp.tool()
async def mysql_query(sql: str, limit: int = DEFAULT_ROW_CAP) -> str:
    """
    Run one read-only SQL statement against the bound database.

    Allowed: SELECT (including WITH…SELECT), SHOW, DESCRIBE/DESC, EXPLAIN.
    Results are capped (default 100 rows, max 1000); truncation is explicit.

    Args:
        sql: A single read-only SQL statement
        limit: Max rows to return (default 100, max 1000)
    """
    try:
        prepared, cap = prepare_query(sql, limit=limit)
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
        "Starting MySQL MCP server (host=%s port=%s database=%s user=%s)",
        cfg.host,
        cfg.port,
        cfg.database,
        cfg.user,
    )
    mcp.run()


if __name__ == "__main__":
    main_sync()
