import os
from pathlib import Path
import tempfile
import pytest
from fastapi.testclient import TestClient

# Configure isolated temporary SQLite DB before importing app
_tmp_dir = tempfile.mkdtemp(prefix="smart_lawyer_test_")
_db_path = Path(_tmp_dir) / "test_smart_lawyer.db"
os.environ["SMART_LAWYER_DB_URL"] = f"sqlite:///{_db_path}"
os.environ["SMART_LAWYER_JWT_SECRET"] = "test-only-ephemeral-secret-key-for-pytest-32bytes"
os.environ["SMART_LAWYER_MAX_FAILED_LOGINS"] = "3"
os.environ["SMART_LAWYER_IDLE_LOCK_MINUTES"] = "15"

from backend.core.database import Base, SessionLocal, engine
from backend.main import create_app
from backend.security.rbac import seed_roles_and_permissions


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_roles_and_permissions(db)
    finally:
        db.close()

    app = create_app()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
