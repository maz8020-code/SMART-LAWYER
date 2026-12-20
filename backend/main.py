from contextlib import asynccontextmanager
import os
from pathlib import Path
import sys
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from backend.api.v1 import (
    analysis_ai,
    audit,
    auth,
    backups,
    cases,
    clients,
    contracts_team,
    dashboard,
    devices,
    documents,
    evidence_witnesses,
    legal_library,
    search_reports,
    sessions_tasks,
    users,
)
from backend.core.config import get_settings
from backend.core.database import Base, SessionLocal, engine
import backend.models.core  # noqa: F401
import backend.models.office  # noqa: F401
import backend.models.documents  # noqa: F401
import backend.models.legal_ai  # noqa: F401
import backend.models.backups  # noqa: F401
from backend.security.rbac import seed_roles_and_permissions


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_roles_and_permissions(db)
    finally:
        db.close()
    yield


def _resolve_frontend_dist() -> Path | None:
    """Locate built React RTL UI when packaged for Windows standalone distribution."""
    candidates = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS) / "frontend_dist")
        candidates.append(Path(sys.executable).resolve().parent / "frontend_dist")
    env_dist = os.environ.get("SMART_LAWYER_FRONTEND_DIST")
    if env_dist:
        candidates.append(Path(env_dist))
    candidates.append(Path(__file__).resolve().parent.parent / "frontend" / "dist")
    for path in candidates:
        if path.is_dir() and (path / "index.html").is_file():
            return path
    return None


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:1420",
            "http://127.0.0.1:1420",
            "http://localhost:5173",
            "http://127.0.0.1:8765",
            "http://localhost:8765",
            "tauri://localhost",
        ],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.get("/api/v1/health")
    def health():
        return {
            "status": "ok",
            "app": settings.app_name,
            "version": settings.app_version,
            "offline_only": settings.offline_only,
        }

    for r in (
        auth.router, users.router, clients.router, cases.router,
        sessions_tasks.router, contracts_team.router, documents.router,
        devices.router, legal_library.router, evidence_witnesses.router,
        analysis_ai.router, search_reports.router, backups.router,
        audit.router, dashboard.router,
    ):
        app.include_router(r, prefix="/api/v1")

    frontend_dist = _resolve_frontend_dist()
    if frontend_dist is not None:
        app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")

    return app


app = create_app()
