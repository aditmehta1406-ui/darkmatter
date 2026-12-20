from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent
SEED_DIR = BASE_DIR / "seed"

DEV_DEFAULT_JWT_SECRET = "darkmatter-dev-only-jwt-secret-key-not-for-production"
_INSECURE_MARKERS = ("dev-only", "change-in-prod", "change-me", "placeholder", "lab-academic")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DARKMATTER_",
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = "Project DARKMATTER - Corporate Data Leakage & Governance Intelligence Engine"
    lab_banner: str = "LAB / FICTIONAL DATA ONLY — Prototype; No Real Corporate or Personal Data"
    environment: Literal["development", "production"] = Field(
        default="development",
        validation_alias=AliasChoices("DARKMATTER_ENVIRONMENT", "ENVIRONMENT"),
    )
    debug: bool = False
    database_url: str = f"sqlite:///{(BASE_DIR / 'backend' / 'darkmatter.db').as_posix()}"
    jwt_secret: str = Field(
        default=DEV_DEFAULT_JWT_SECRET,
        validation_alias=AliasChoices("DARKMATTER_JWT_SECRET", "JWT_SECRET_KEY"),
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    default_retention_days: int = 90
    endpoint_offline_seconds: int = 180
    ssl_certfile: str = ""
    ssl_keyfile: str = ""
    seed_dir: str = str(SEED_DIR)

    # One-time initial administrator bootstrap (no hardcoded credentials)
    initial_admin_username: str = Field(
        default="",
        validation_alias=AliasChoices("INITIAL_ADMIN_USERNAME", "DARKMATTER_INITIAL_ADMIN_USERNAME"),
    )
    initial_admin_password: str = Field(
        default="",
        validation_alias=AliasChoices("INITIAL_ADMIN_PASSWORD", "DARKMATTER_INITIAL_ADMIN_PASSWORD"),
    )
    initial_admin_display_name: str = Field(
        default="Workspace Administrator",
        validation_alias=AliasChoices("INITIAL_ADMIN_DISPLAY_NAME", "DARKMATTER_INITIAL_ADMIN_DISPLAY_NAME"),
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def validate_runtime_security(self) -> "Settings":
        if self.environment == "production":
            if self.debug:
                raise ValueError("DARKMATTER_DEBUG cannot be enabled when ENVIRONMENT=production.")
            secret = self.jwt_secret.strip()
            lowered = secret.lower()
            if (
                not secret
                or len(secret) < 32
                or secret == DEV_DEFAULT_JWT_SECRET
                or any(marker in lowered for marker in _INSECURE_MARKERS)
            ):
                raise ValueError(
                    "DARKMATTER_JWT_SECRET must be set to a strong 32+ character secret in production; "
                    "the development default is rejected."
                )
            if "*" in self.cors_origin_list:
                raise ValueError("Wildcard '*' CORS origins are not allowed in production.")
        return self


settings = Settings()
