"""Tests for SQL allowlist and single-statement enforcement."""

import pytest

from mysql_mcp_server import SqlGuardError, prepare_query, truncate_rows


def test_accepts_select_and_appends_limit_plus_one_when_missing():
    sql, cap = prepare_query("SELECT id FROM users", limit=100)
    assert sql == "SELECT id FROM users LIMIT 101"
    assert cap == 100


def test_preserves_existing_limit():
    sql, cap = prepare_query("SELECT id FROM users LIMIT 5", limit=100)
    assert sql == "SELECT id FROM users LIMIT 5"
    assert cap == 100


def test_allows_trailing_semicolon():
    sql, cap = prepare_query("SELECT 1;", limit=10)
    assert sql == "SELECT 1 LIMIT 11"
    assert cap == 10


def test_accepts_with_select():
    sql, _ = prepare_query("WITH cte AS (SELECT 1 AS n) SELECT n FROM cte", limit=50)
    assert sql.endswith("LIMIT 51")


def test_accepts_show_without_injecting_limit():
    sql, cap = prepare_query("SHOW TABLES", limit=100)
    assert sql == "SHOW TABLES"
    assert cap == 100


def test_rejects_delete():
    with pytest.raises(SqlGuardError, match="not allowed"):
        prepare_query("DELETE FROM users")


def test_rejects_insert():
    with pytest.raises(SqlGuardError, match="not allowed"):
        prepare_query("INSERT INTO users VALUES (1)")


def test_rejects_multiple_statements():
    with pytest.raises(SqlGuardError, match="one statement"):
        prepare_query("SELECT 1; DELETE FROM users")


def test_clamps_limit_to_max():
    _, cap = prepare_query("SELECT 1", limit=5000)
    assert cap == 1000
    assert prepare_query("SELECT 1", limit=5000)[0].endswith("LIMIT 1001")


def test_truncate_rows_marks_overflow():
    rows = [{"id": i} for i in range(5)]
    kept, truncated = truncate_rows(rows, 3)
    assert truncated is True
    assert kept == [{"id": 0}, {"id": 1}, {"id": 2}]


def test_truncate_rows_no_overflow():
    rows = [{"id": 1}]
    kept, truncated = truncate_rows(rows, 3)
    assert truncated is False
    assert kept == rows
