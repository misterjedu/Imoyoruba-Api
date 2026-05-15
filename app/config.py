from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    api_prefix: str = "/v1"
    cors_origins: str = "http://localhost:3000"

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:54322/imoyoruba"
    """Runtime DB URL (Supabase transaction pooler :6543 recommended)."""

    database_migration_url: str = ""
    """Optional. Direct Supabase URL (:5432) for Alembic; defaults to database_url."""

    database_ssl: bool = False
    """Set true for Supabase Cloud (required)."""

    database_ssl_verify: bool = True
    """Set false only for local dev behind a TLS-inspecting proxy (never in production)."""

    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    supabase_storage_bucket: str = "entry-assets"

    auth_skip_verify: bool = False

    default_locale: str = "yo"
    public_translation_statuses: tuple[str, ...] = (
        "COMMUNITY_REVIEWED",
        "CANONICAL",
        "DISPUTED",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def migration_database_url(self) -> str:
        return self.database_migration_url or self.database_url

    @property
    def use_database_ssl(self) -> bool:
        if self.database_ssl:
            return True
        return "supabase.co" in self.database_url or "supabase.com" in self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
