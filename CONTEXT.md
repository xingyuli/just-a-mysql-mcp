# just-a-mysql-mcp

A local MCP server that lets an AI agent browse schema and run read-only SQL against an Allowlist of MySQL Databases on one instance.

## Language

**Database**:
A MySQL database (catalog) whose tables the agent may browse and query. Same thing MySQL calls a schema; we use Database to avoid clashing with “table structure.”
_Avoid_: schema (ambiguous with table structure), catalog

**Allowlist**:
The fixed set of Databases this MCP process may expose for its lifetime. Configured via `MYSQL_DATABASE` as one name or a comma-separated list. Size one and size many use the same rules; there is no separate “mode” flag. Order is stable identity of the set, not priority.
_Avoid_: mode, schema list, multi-schema mode

**Default Database**:
The Allowlist member used as the connection’s current database for unqualified table names. Chosen by optional `MYSQL_DEFAULT_DATABASE` (must be on the Allowlist); otherwise the first name in `MYSQL_DATABASE`. Surfaced to the agent via a scope tool with the Allowlist — not left implicit.
_Avoid_: primary database, active schema, current schema

**Read-only**:
A hard product rule: the agent may observe data and structure, never change them. Writes (INSERT, UPDATE, DELETE, DDL, etc.) are permanently out of scope.
_Avoid_: readonly mode, write-disabled flag (implies a toggle)

**Table**:
A named relation in an allowlisted Database whose structure and rows the agent may inspect.
_Avoid_: entity, model, collection

**Schema browsing**:
Inspecting which tables exist and what columns/types they have, without reading row data.
_Avoid_: introspection, reflection, metadata dump

**Query**:
A read-only SQL statement the agent asks the server to run against Allowlisted Databases.
_Avoid_: command, statement (too broad — includes writes), script

**Row cap**:
The maximum number of result rows a single query call will return to the agent. Truncation is explicit, not silent.
_Avoid_: page size (implies pagination protocol), timeout

**Connection**:
The MySQL endpoint, credentials, Allowlist, and Default Database that bind this process (`MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE`, optional `MYSQL_DEFAULT_DATABASE`). No short aliases.
_Avoid_: datasource, DSN (implementation detail), pool, MYSQL_PASS, MYSQL_DB
