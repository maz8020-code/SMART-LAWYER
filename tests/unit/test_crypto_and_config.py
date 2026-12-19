import pytest
from backend.core.config import Settings
from backend.security.crypto import hash_password, verify_password


def test_argon2id_hashing_and_verification():
    hashed = hash_password("StrongPass#2026")
    assert hashed.startswith("$argon2id$")
    assert verify_password("StrongPass#2026", hashed) is True
    assert verify_password("WrongPass#2026", hashed) is False


def test_short_password_rejected():
    with pytest.raises(ValueError):
        hash_password("short")


@pytest.mark.parametrize(
    "cloud_url",
    [
        "postgresql://user:pass@db.supabase.co:5432/postgres",
        "postgresql://user:pass@ep-cool.neon.tech/neondb",
        "postgresql://user:pass@rds.amazonaws.com:5432/law",
    ],
)
def test_cloud_database_urls_blocked_in_offline_mode(cloud_url: str):
    s = Settings(db_url=cloud_url, offline_only=True)
    with pytest.raises(ValueError, match="Cloud databases are strictly prohibited"):
        s.validate_local_only()
