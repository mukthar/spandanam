"""Unit tests for settings handling. They never touch a real .env."""
import pytest

from app.core import config


def load(monkeypatch, **env):
    for key in ("DATABASE_URL", "SESSION_SECRET", "ALLOWED_ORIGINS"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return config._load(config.Settings)


def test_secrets_are_hidden_in_repr(monkeypatch):
    s = load(monkeypatch, DATABASE_URL="postgresql+psycopg://u:dbpass@h/d", SESSION_SECRET="x" * 40)
    assert "dbpass" not in repr(s) and "x" * 40 not in repr(s)
    assert s.session_secret.get_secret_value() == "x" * 40


def test_missing_setting_names_it_without_values(monkeypatch):
    with pytest.raises(config.SettingsError) as err:
        load(monkeypatch, SESSION_SECRET="y" * 40)
    assert "DATABASE_URL" in str(err.value)
    assert "y" * 40 not in str(err.value)


def test_short_session_secret_rejected(monkeypatch):
    with pytest.raises(config.SettingsError, match="SESSION_SECRET"):
        load(monkeypatch, DATABASE_URL="postgresql+psycopg://h/d", SESSION_SECRET="short")


def test_allowed_origins_split(monkeypatch):
    s = load(monkeypatch, DATABASE_URL="postgresql+psycopg://h/d", SESSION_SECRET="z" * 40,
             ALLOWED_ORIGINS="http://a.test, http://b.test")
    assert s.allowed_origin_list == ["http://a.test", "http://b.test"]


def test_placeholder_session_secret_rejected(monkeypatch):
    with pytest.raises(config.SettingsError, match="SESSION_SECRET"):
        load(monkeypatch, DATABASE_URL="postgresql+psycopg://h/d",
             SESSION_SECRET="change-me-to-a-long-random-string")
