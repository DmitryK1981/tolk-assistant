from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.db.database import Database
from app.main import create_app


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        secret_key=SecretStr("test-secret-key-not-for-production"),
        database_path=tmp_path / "tolk-test.db",
        allowed_user_ids="u_1,u_2",
        default_user_id="u_1",
        allowed_hosts="testserver,localhost,127.0.0.1",
        proxyapi_api_key=SecretStr(""),
        rate_limit_per_minute=1000,
    )


@pytest.fixture()
def db(settings: Settings) -> Iterator[Database]:
    database = Database(settings.database_path)
    database.init_schema()
    yield database
    database.dispose()


@pytest.fixture()
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture()
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
