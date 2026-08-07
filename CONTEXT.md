# just-a-mysql-mcp

A local MCP server that lets an AI agent browse schema and run read-only SQL against a single MySQL database.

## Language

**Database**:
The single MySQL database this MCP process is bound to for its entire lifetime. The agent cannot switch databases.
_Avoid_: schema (ambiguous with table structure), instance, catalog

**Read-only**:
A hard product rule: the agent may observe data and structure, never change them. Writes (INSERT, UPDATE, DELETE, DDL, etc.) are permanently out of scope.
_Avoid_: readonly mode, write-disabled flag (implies a toggle)

**Table**:
A named relation in the bound database whose structure and rows the agent may inspect.
_Avoid_: entity, model, collection

**Schema browsing**:
Inspecting which tables exist and what columns/types they have, without reading row data.
_Avoid_: introspection, reflection, metadata dump

**Query**:
A read-only SQL statement the agent asks the server to run against the bound database.
_Avoid_: command, statement (too broad — includes writes), script

**Row cap**:
The maximum number of result rows a single query call will return to the agent. Truncation is explicit, not silent.
_Avoid_: page size (implies pagination protocol), timeout

**Connection**:
The MySQL endpoint and credentials that bind this process to its database (`MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE`).
_Avoid_: datasource, DSN (implementation detail), pool
