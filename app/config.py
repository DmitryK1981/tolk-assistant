"""Конфигурация приложения.

Единственная точка чтения переменных окружения. Секреты хранятся в
``SecretStr`` и не попадают в repr/логи. Все значения по умолчанию
безопасны для локального запуска.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ReasoningEffort = Literal["none", "low", "medium", "high", "xhigh", "max"]
StructuredMode = Literal["json_schema", "json_object"]


class Settings(BaseSettings):
    """Настройки приложения, загруженные из окружения и ``.env``."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Приложение ---
    app_env: Literal["development", "test", "production"] = "development"
    app_host: str = "127.0.0.1"
    app_port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = "INFO"
    secret_key: SecretStr
    database_path: Path = Path("./data/tolk.db")
    allowed_hosts: str = "localhost,127.0.0.1,testserver"

    # --- Демо-пользователи (полноценной аутентификации нет) ---
    allowed_user_ids: str = "u_1,u_2"
    default_user_id: str = "u_1"

    # --- ProxyAPI / LLM ---
    proxyapi_api_key: SecretStr = SecretStr("")
    proxyapi_base_url: str = "https://api.proxyapi.ru/v1"
    llm_model: str = "deepseek/deepseek-v4.1-flash"
    llm_fallback_model: str = "openai/gpt-6-luna"
    llm_reasoning_effort: ReasoningEffort = "none"
    llm_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    llm_max_output_tokens: int = Field(default=400, ge=50, le=4000)
    llm_timeout_seconds: float = Field(default=30.0, gt=0.0, le=120.0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    llm_structured_mode: StructuredMode = "json_schema"

    # --- Ограничения ---
    max_text_length: int = Field(default=4000, ge=100, le=20_000)
    rate_limit_per_minute: int = Field(default=30, ge=0, le=10_000)

    @property
    def allowed_users(self) -> frozenset[str]:
        return frozenset(
            user.strip() for user in self.allowed_user_ids.split(",") if user.strip()
        )

    @property
    def allowed_hosts_list(self) -> list[str]:
        return [host.strip() for host in self.allowed_hosts.split(",") if host.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def database_url(self) -> str:
        path = self.database_path.expanduser()
        if not path.is_absolute():
            path = path.resolve()
        return f"sqlite+pysqlite:///{path.as_posix()}"

    @model_validator(mode="after")
    def _validate_demo_users(self) -> Settings:
        if not self.allowed_users:
            raise ValueError("ALLOWED_USER_IDS must contain at least one user")
        if self.default_user_id not in self.allowed_users:
            raise ValueError("DEFAULT_USER_ID must be present in ALLOWED_USER_IDS")
        return self

    def require_proxyapi_key(self) -> str:
        """Вернуть ключ ProxyAPI или упасть, если он не настроен."""
        key = self.proxyapi_api_key.get_secret_value()
        if not key:
            raise RuntimeError("PROXYAPI_API_KEY is not configured")
        return key


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Кэшированная фабрика настроек для приложения."""
    return Settings()
