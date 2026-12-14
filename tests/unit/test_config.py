from __future__ import annotations

import pytest
from pydantic import SecretStr, ValidationError

from app.config import Settings


def test_allowed_users_are_parsed(settings: Settings) -> None:
    assert settings.allowed_users == frozenset({"u_1", "u_2"})


def test_default_user_must_be_allowed(settings: Settings) -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            secret_key=SecretStr("test-secret"),
            allowed_user_ids="u_1,u_2",
            default_user_id="u_3",
        )


def test_database_url_is_sqlite(settings: Settings) -> None:
    assert settings.database_url.startswith("sqlite+pysqlite:///")
    assert "tolk-test.db" in settings.database_url


def test_secret_is_masked_in_repr(settings: Settings) -> None:
    assert "test-secret-key-not-for-production" not in repr(settings)


def test_require_proxyapi_key_raises_when_empty(settings: Settings) -> None:
    with pytest.raises(RuntimeError):
        settings.require_proxyapi_key()
