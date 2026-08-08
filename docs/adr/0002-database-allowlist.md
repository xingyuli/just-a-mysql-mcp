# Database Allowlist (multi-Database scope)

Navigating related data across several MySQL Databases from one MCP entry was painful when each process could bind only one Database. We replace “one process, one database” with a single **Allowlist** model: `MYSQL_DATABASE` is one name or a comma-separated list; size one is strict single-Database, size many permits exactly those names. Optional `MYSQL_DEFAULT_DATABASE` picks the connection default without reordering the Allowlist. Agents discover scope via `get_database_scope`; browsing always takes an explicit `database` argument. `mysql_query` is the single SQL policy checkpoint: existing statement-type rules plus sqlglot AST checks that every visited Database is on the Allowlist (unqualified → Default Database; parse failure fails closed). `USE` is rejected so the Default Database stays stable. `SHOW` remains allowed (helps debug misconfigured names); `information_schema` and other catalogs are reachable only if Allowlisted. Short env aliases (`MYSQL_PASS`, `MYSQL_DB`) are removed — they existed only for drop-in parity with another MCP and added noise. The AST guard is best-effort; operators still use a read-only MySQL account.

## Status

accepted — supersedes ADR-0001 “One process, one database”, the three-tool-only list, and short env aliases.
