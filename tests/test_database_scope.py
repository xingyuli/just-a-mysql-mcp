"""Tests for Allowlist Database visit checks (sqlglot)."""

import pytest

from mysql_mcp_server import (
    SqlGuardError,
    assert_databases_allowed,
    databases_visited,
    require_allowlisted_database,
)


ALLOWLIST = ("app", "billing")
DEFAULT = "app"


def test_unqualified_table_visits_default():
    assert databases_visited(
        "SELECT id FROM users", default_database=DEFAULT
    ) == {"app"}


def test_qualified_table_visits_named_database():
    assert databases_visited(
        "SELECT id FROM billing.orders", default_database=DEFAULT
    ) == {"billing"}


def test_rejects_database_outside_allowlist():
    with pytest.raises(SqlGuardError, match="not on the allowlist"):
        assert_databases_allowed(
            "SELECT 1 FROM other.users",
            allowlist=ALLOWLIST,
            default_database=DEFAULT,
        )


def test_allows_cross_allowlist_join():
    assert_databases_allowed(
        "SELECT 1 FROM app.a JOIN billing.b ON 1",
        allowlist=ALLOWLIST,
        default_database=DEFAULT,
    )


def test_rejects_use():
    with pytest.raises(SqlGuardError, match="USE is not allowed"):
        assert_databases_allowed(
            "USE billing",
            allowlist=ALLOWLIST,
            default_database=DEFAULT,
        )


def test_show_databases_visits_nothing():
    assert databases_visited("SHOW DATABASES", default_database=DEFAULT) == set()


def test_show_tables_from_outside_allowlist_rejected():
    with pytest.raises(SqlGuardError, match="not on the allowlist"):
        assert_databases_allowed(
            "SHOW TABLES FROM other",
            allowlist=ALLOWLIST,
            default_database=DEFAULT,
        )


def test_information_schema_requires_allowlist_membership():
    with pytest.raises(SqlGuardError, match="information_schema"):
        assert_databases_allowed(
            "SELECT * FROM information_schema.tables",
            allowlist=ALLOWLIST,
            default_database=DEFAULT,
        )
    assert_databases_allowed(
        "SELECT * FROM information_schema.tables",
        allowlist=("app", "information_schema"),
        default_database="app",
    )


def test_cte_name_does_not_escape_allowlist():
    assert_databases_allowed(
        "WITH cte AS (SELECT 1 AS n) SELECT n FROM cte",
        allowlist=ALLOWLIST,
        default_database=DEFAULT,
    )


def test_require_allowlisted_database():
    assert require_allowlisted_database("app", allowlist=ALLOWLIST) == "app"
    with pytest.raises(ValueError, match="not on the allowlist"):
        require_allowlisted_database("other", allowlist=ALLOWLIST)
