from functools import lru_cache
import secrets
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SMART_LAWYER_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SMART LAWYER – المحامي الذكي"
    app_version: str = "0.2.0-phase-b"
    env: str = "development"
    offline_only: bool = True

    # Local-only database URL (SQLite WAL default for zero-config single PC, or local PostgreSQL 16)
    db_url: str = "sqlite:///./data/smart_lawyer.db"

    # Security settings (never hardcode production secrets)
    jwt_secret: str = secrets.token_hex(32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    idle_lock_minutes: int = 15
    max_failed_logins: int = 5
    lockout_minutes: int = 15

    vault_dir: str = "./vault"
    backup_dir: str = "./backups"

    def validate_local_only(self) -> None:
        """Enforce Phase 1 rule: no cloud database hosts allowed."""
        lowered = self.db_url.lower()
        forbidden_hosts = ("supabase", "neon.tech", "amazonaws.com", "azure.com", "firebase", "gcp")
        if self.offline_only and any(h in lowered for h in forbidden_hosts):
            raise ValueError("Cloud databases are strictly prohibited in SMART LAWYER v1.0 (Local-First).")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.validate_local_only()
    return s
