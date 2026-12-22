# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Application settings, read from environment variables (the server's .env).

No default contains a real credential: in production every value comes from
the environment (or a .env file kept out of the repository).
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Service identity (trace fields `service`, `version`, `env`)
    service_name: str = "elecgestio-api"
    app_version: str = Field(default="0.0.0-dev", alias="APP_VERSION")
    app_env: Literal["dev", "test", "prod"] = Field(default="dev", alias="APP_ENV")
    log_level: Literal["debug", "info", "warn", "error"] = Field(default="info", alias="LOG_LEVEL")
    # Local time of the election (hora de comunicació d'una mesa). The container itself runs in UTC.
    app_timezone: str = Field(default="Europe/Madrid", alias="APP_TIMEZONE")

    # Database (runtime user: elecgestio_api)
    db_host: str = Field(default="localhost", alias="DB_HOST")
    db_port: int = Field(default=3306, alias="DB_PORT")
    db_name: str = Field(default="elecgestio", alias="DB_NAME")
    db_user: str = Field(default="elecgestio_api", alias="DB_USER")
    db_password: SecretStr = Field(default=SecretStr(""), alias="DB_PASSWORD")
    # Path to the CA bundle. When set, TLS is required and the server certificate chain is verified.
    db_ssl_ca: str | None = Field(default=None, alias="DB_SSL_CA")
    # Also check that the certificate name matches DB_HOST (MySQL VERIFY_IDENTITY). false = VERIFY_CA,
    # for servers that use MySQL's auto-generated certificate, without the server name.
    db_ssl_verify_hostname: bool = Field(default=True, alias="DB_SSL_VERIFY_HOSTNAME")
    db_connect_timeout: int = Field(default=5, alias="DB_CONNECT_TIMEOUT")

    # Login: the directory (LDAP / Active Directory) only authenticates, through an HTTP login API.
    # Use an https:// URL. Empty = login disabled until it is configured.
    login_api_url: str = Field(default="", alias="LOGIN_API_URL")
    login_api_entorn: str = Field(default="P", alias="LOGIN_API_ENTORN")
    login_api_timeout: float = Field(default=8.0, alias="LOGIN_API_TIMEOUT")
    # Roles in a separate roles database (same MySQL server). The access log is local.
    admin_apps_db: str = Field(default="roles", alias="ADMIN_APPS_DB")
    admin_apps_codigo_app: str = Field(default="elecgestio", alias="ADMIN_APPS_CODIGO_APP")
    rol_admin: str = Field(default="admin", alias="ROL_ADMIN")
    rol_gestio: str = Field(default="editor", alias="ROL_GESTIO")
    # Query log: the same user reading the same thing within this window is one row.
    consultes_finestra_min: int = Field(default=5, alias="CONSULTES_FINESTRA_MIN")

    # Session (JWT in an HttpOnly cookie). Sliding renewal, capped at SESSION_MAX_HOURS after login
    # (the role is read again from the roles database at every renewal).
    jwt_secret: SecretStr = Field(default=SecretStr(""), alias="JWT_SECRET")
    session_minutes: int = Field(default=30, alias="SESSION_MINUTES")
    session_max_hours: int = Field(default=8, alias="SESSION_MAX_HOURS")

    # Brute force: failed logins per IP and per user in a sliding window.
    login_max_failures: int = Field(default=5, alias="LOGIN_MAX_FAILURES")
    login_window_seconds: int = Field(default=300, alias="LOGIN_WINDOW_SECONDS")
    # Reverse proxies in front of the API that append to X-Forwarded-For (e.g. edge proxy + nginx).
    trusted_proxy_hops: int = Field(default=2, alias="TRUSTED_PROXY_HOPS")

    # Public area: read cache and requests per IP per minute.
    public_cache_seconds: int = Field(default=10, alias="PUBLIC_CACHE_SECONDS")
    public_max_requests_minute: int = Field(default=240, alias="PUBLIC_MAX_REQUESTS_MINUTE")

    def database_url(self) -> URL:
        return URL.create(
            "mysql+pymysql",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
            query={"charset": "utf8mb4"},
        )

    def connect_args(self) -> dict:
        args: dict = {"connect_timeout": self.db_connect_timeout}
        if self.db_ssl_ca:
            args["ssl"] = {
                "ca": self.db_ssl_ca,
                "verify_mode": True,
                "check_hostname": self.db_ssl_verify_hostname,
            }
        return args


@lru_cache
def get_settings() -> Settings:
    return Settings()
