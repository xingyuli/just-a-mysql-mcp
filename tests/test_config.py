"""Tests for connection env resolution."""

import pytest

from mysql_mcp_server import load_connection_config


def test_loads_canonical_env_names():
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
    assert cfg.database == "app"


def test_accepts_short_aliases():
    cfg = load_connection_config(
        {
            "MYSQL_USER": "reader",
            "MYSQL_PASS": "secret",
            "MYSQL_DB": "app",
        }
    )
    assert cfg.password == "secret"
    assert cfg.database == "app"
    assert cfg.host == "127.0.0.1"
    assert cfg.port == 3306


def test_prefers_long_form_over_aliases():
    cfg = load_connection_config(
        {
            "MYSQL_USER": "reader",
            "MYSQL_PASSWORD": "long",
            "MYSQL_PASS": "short",
            "MYSQL_DATABASE": "canonical",
            "MYSQL_DB": "alias",
        }
    )
    assert cfg.password == "long"
    assert cfg.database == "canonical"


def test_requires_user_and_database():
    with pytest.raises(ValueError, match="MYSQL_USER"):
        load_connection_config({"MYSQL_PASSWORD": "x", "MYSQL_DATABASE": "app"})
    with pytest.raises(ValueError, match="MYSQL_DATABASE"):
        load_connection_config({"MYSQL_USER": "u", "MYSQL_PASSWORD": "x"})
    with pytest.raises(ValueError, match="MYSQL_PASSWORD"):
        load_connection_config({"MYSQL_USER": "u", "MYSQL_DATABASE": "app"})
