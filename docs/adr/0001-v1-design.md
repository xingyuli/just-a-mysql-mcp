# v1 design decisions

Local MCP for one MySQL database: schema browsing and read-only SQL for AI agents. Same product stance as just-a-nacos-mcp — small surface, hard safety limits, boring layout.

## Read-only forever

Write operations (DML/DDL and friends) are permanently out of scope. An agent inventing a bad `DELETE` or `UPDATE` against a shared database is not worth the convenience. Safety is defense in depth: the MCP rejects non-read SQL before execution, and operators are expected to use a read-only MySQL account. Either layer alone is insufficient.

## One process, one database

Each MCP process is bound to a single database for its lifetime (`MYSQL_DATABASE`). Needing another database means another MCP config entry, not a runtime switch. That keeps credentials, blast radius, and agent context explicit.

## Tools

Three tools only:

- `list_tables` — schema browsing
- `describe_table` — schema browsing for one table
- `mysql_query` — run one read-only query

No extra aggregate helpers until a real need appears.

## `mysql_query` rules

- **One statement per call.** A single trailing semicolon is fine; additional statements in the same string are rejected (closes `SELECT …; DELETE …`).
- **Allowlist** (first keyword after whitespace): `SELECT` (including `WITH … SELECT`), `SHOW`, `DESCRIBE` / `DESC`, `EXPLAIN`. Everything else is rejected before hitting MySQL.
- **Row cap:** default 100 rows, absolute max 1000. Truncation is reported explicitly (`truncated`, `row_count`, `limit`).
- **Hybrid cap enforcement:** for `SELECT` / `WITH` with no `LIMIT`, the server appends `LIMIT {cap + 1}` so it can detect overflow, then returns at most `cap` rows and sets `truncated` when the extra row appeared. Statements that already include a `LIMIT` are not rewritten; client-side truncation still applies. `SHOW` / `DESCRIBE` / `EXPLAIN` are not given an injected `LIMIT` (MySQL semantics differ); they rely on client-side truncation only.

## Connection configuration

Canonical env names: `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE`. Short aliases `MYSQL_PASS` and `MYSQL_DB` are accepted for drop-in compatibility with older MCP configs; docs and examples use only the long form.

No TLS configuration in v1 — plain TCP only. Optional TLS can be added later via env without changing the tool API.

## Implementation choices

- **Driver:** `aiomysql` (async FastMCP tools, mature enough for agent query volume).
- **Layout:** mirror just-a-nacos-mcp — single `mysql_mcp_server.py`, `pyproject.toml` / `uv`, no `src/` package split until the file becomes painful.
