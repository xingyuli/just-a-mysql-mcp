"""Tests for table-name validation used by schema browsing."""

import pytest

from mysql_mcp_server import validate_table_name


def test_accepts_simple_identifier():
    assert validate_table_name("user_account") == "user_account"


def test_rejects_injection_shaped_names():
    with pytest.raises(ValueError, match="invalid table name"):
        validate_table_name("users; DROP TABLE users")
    with pytest.raises(ValueError, match="invalid table name"):
        validate_table_name("users`")
