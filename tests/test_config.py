"""Tests for connection env resolution."""

import pytest

from mysql_mcp_server import load_connection_config


def test_loads_single_database_allowlist():
    cfg = load_connection_config(
        {
            "MYSQL_HOST": "db.example",
            "MYSQL_PORT": "3307",
            "MYSQL_USER": "reader",
            "MYSQL_PASSWORD": "secret",
            "MYSQL_DATABASE": "app",
        }
    )
    assert cfg.host == "db.example"
    assert cfg.port == 3307
    assert cfg.user == "reader"
    assert cfg.password == "secret"
    assert cfg.allowlist == ("app",)
    assert cfg.default_database == "app"


def test_parses_comma_separated_allowlist_and_default_override():
    cfg = load_connection_config(
        {
            "MYSQL_USER": "reader",
            "MYSQL_PASSWORD": "secret",
            "MYSQL_DATABASE": "app, billing, inventory",
            "MYSQL_DEFAULT_DATABASE": "billing",
        }
    )
    assert cfg.allowlist == ("app", "billing", "inventory")
    assert cfg.default_database == "billing"


def test_default_is_first_allowlist_member_when_unset():
    cfg = load_connection_config(
        {
            "MYSQL_USER": "reader",
            "MYSQL_PASSWORD": "secret",
            "MYSQL_DATABASE": "app,billing",
        }
    )
    assert cfg.default_database == "app"


def test_rejects_default_outside_allowlist():
    with pytest.raises(ValueError, match="MYSQL_DEFAULT_DATABASE"):
        load_connection_config(
            {
                "MYSQL_USER": "reader",
                "MYSQL_PASSWORD": "secret",
                "MYSQL_DATABASE": "app,billing",
                "MYSQL_DEFAULT_DATABASE": "other",
            }
        )


def test_rejects_aliases():
    with pytest.raises(ValueError, match="MYSQL_PASSWORD"):
        load_connection_config(
            {
                "MYSQL_USER": "reader",
                "MYSQL_PASS": "secret",
                "MYSQL_DATABASE": "app",
            }
        )
    with pytest.raises(ValueError, match="MYSQL_DATABASE"):
        load_connection_config(
            {
                "MYSQL_USER": "reader",
                "MYSQL_PASSWORD": "secret",
                "MYSQL_DB": "app",
            }
        )


def test_requires_user_password_and_database():
    with pytest.raises(ValueError, match="MYSQL_USER"):
        load_connection_config({"MYSQL_PASSWORD": "x", "MYSQL_DATABASE": "app"})
    with pytest.raises(ValueError, match="MYSQL_DATABASE"):
        load_connection_config({"MYSQL_USER": "u", "MYSQL_PASSWORD": "x"})
    with pytest.raises(ValueError, match="MYSQL_PASSWORD"):
        load_connection_config({"MYSQL_USER": "u", "MYSQL_DATABASE": "app"})


def test_dedupes_allowlist_preserving_order():
    cfg = load_connection_config(
        {
            "MYSQL_USER": "reader",
            "MYSQL_PASSWORD": "secret",
            "MYSQL_DATABASE": "app,billing,app",
        }
    )
    assert cfg.allowlist == ("app", "billing")
