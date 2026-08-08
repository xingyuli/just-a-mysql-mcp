# Development

## Project structure

```
just-a-mysql-mcp/
├── mysql_mcp_server.py   # MCP server — tools + SQL guard
├── tests/                # Unit tests at pure-logic seams
├── pyproject.toml
├── uv.lock
├── CONTEXT.md            # Domain glossary
└── docs/adr/             # Design decisions
```

## Running locally

```bash
uv sync --group dev

# Unit tests
uv run pytest

# MCP inspector UI
uv run mcp dev mysql_mcp_server.py

# Stdio server
MYSQL_USER=… MYSQL_PASSWORD=… MYSQL_DATABASE=… uv run mysql_mcp_server.py
```

## Seams under test

| Seam | Module API | Covers |
|---|---|---|
| SQL guard | `prepare_query` | statement types, one statement, hybrid LIMIT |
| Database scope | `assert_databases_allowed` / `databases_visited` | Allowlist visits, `USE`, `SHOW … FROM`, `information_schema` |
| Row cap | `truncate_rows` | truncation flag |
| Connection | `load_connection_config` | Allowlist, default override, no aliases |
| Identifiers | `validate_table_name` / `require_allowlisted_database` | browse-tool args |

Live MySQL I/O is not covered by the default unit suite.

## Adding a tool

This project is **read-only by design**. New tools must be observation-only. Prefer extending schema browsing over widening the SQL statement-type allowlist.
