"""Tests for identifier validation used by schema browsing."""

import pytest

from mysql_mcp_server import validate_database_name, validate_table_name


def test_accepts_simple_identifier():
    assert validate_table_name("user_account") == "user_account"
    assert validate_database_name("app_catalog_dev") == "app_catalog_dev"


def test_rejects_injection_shaped_names():
    with pytest.raises(ValueError, match="invalid table name"):
        validate_table_name("users; DROP TABLE users")
    with pytest.raises(ValueError, match="invalid table name"):
        validate_table_name("users`")
    with pytest.raises(ValueError, match="invalid database name"):
        validate_database_name("app;drop")
