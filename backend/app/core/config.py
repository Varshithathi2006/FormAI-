import ipaddress
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    environment: Literal["development", "production"] = "development"
    database_url: str = "sqlite:///./formai.db"
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5174,http://127.0.0.1:5174"
    )
    consent_version: str = "2026-01"
    session_cookie_secure: bool = False
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    gateway_secret: SecretStr = SecretStr("")
    max_request_body_bytes: int = Field(default=65536, ge=1024, le=1048576)
    trusted_proxy_ips: str = ""
    trusted_proxy_header: Literal["cf-connecting-ip", "x-real-ip"] = (
        "cf-connecting-ip"
    )
    session_creation_rate_limit: int = Field(default=10, ge=1)
    session_creation_rate_window_seconds: int = Field(default=3600, ge=1)
    conversation_ip_rate_limit: int = Field(default=30, ge=1)
    conversation_session_rate_limit: int = Field(default=20, ge=1)
    conversation_rate_window_seconds: int = Field(default=600, ge=1)
    session_max_conversation_turns: int = Field(default=50, ge=1)
    global_llm_call_limit: int = Field(default=200, ge=1)
    global_llm_period_seconds: int = Field(default=86400, ge=1)
    llm_enabled: bool = True
    public_api_limits_configured: bool = False
    llm_provider: str = "groq"
    llm_model: str = "openai/gpt-oss-20b"
    llm_api_key: SecretStr = SecretStr("")
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_timeout_seconds: float = Field(default=30.0, gt=0, le=120)

    model_config = SettingsConfigDict(
        env_prefix="FORM_AI_",
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("trusted_proxy_ips")
    @classmethod
    def validate_trusted_proxy_ips(cls, value: str) -> str:
        for item in value.split(","):
            candidate = item.strip()
            if candidate:
                try:
                    ipaddress.ip_network(candidate, strict=False)
                except ValueError as error:
                    raise ValueError("Trusted proxy entries must be IPs or CIDRs.") from error
        return value

    @model_validator(mode="after")
    def validate_cookie_policy(self) -> "Settings":
        if self.environment == "production" and not self.session_cookie_secure:
            raise ValueError("Production requires secure session cookies.")
        gateway_secret = self.gateway_secret.get_secret_value()
        if self.environment == "production" and len(gateway_secret) < 32:
            raise ValueError(
                "Production requires a gateway secret of at least 32 characters."
            )
        if self.environment == "production":
            database_scheme = urlsplit(self.database_url).scheme
            if database_scheme not in {
                "postgres",
                "postgresql",
                "postgresql+psycopg",
            }:
                raise ValueError("Production requires a PostgreSQL database URL.")

            for origin in self.allowed_origins:
                parsed_origin = urlsplit(origin)
                try:
                    parsed_origin.port
                except ValueError as error:
                    raise ValueError(
                        "Production CORS origins must be exact HTTPS origins."
                    ) from error
                if (
                    parsed_origin.scheme != "https"
                    or not parsed_origin.hostname
                    or parsed_origin.path
                    or parsed_origin.query
                    or parsed_origin.fragment
                    or parsed_origin.username
                    or parsed_origin.password
                ):
                    raise ValueError(
                        "Production CORS origins must be exact HTTPS origins."
                    )
        if (
            self.environment == "production"
            and self.llm_provider.lower() == "groq"
            and self.has_llm_api_key
            and self.llm_enabled
            and not self.public_api_limits_configured
        ):
            raise ValueError(
                "Production Groq access requires verified public API abuse controls."
            )
        if self.session_cookie_samesite == "none" and not self.session_cookie_secure:
            raise ValueError("SameSite=None requires secure session cookies.")
        return self

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def has_llm_api_key(self) -> bool:
        return bool(self.llm_api_key.get_secret_value().strip())


settings = Settings()
