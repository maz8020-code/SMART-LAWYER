from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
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


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.6.0-phase-f", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:1420",
            "http://127.0.0.1:1420",
            "http://localhost:5173",
            "tauri://localhost",
        ],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.get("/api/v1/health")
    def health():
        return {"status": "ok", "app": settings.app_name, "version": "0.6.0-phase-f", "offline_only": settings.offline_only}

    for r in (
        auth.router, users.router, clients.router, cases.router,
        sessions_tasks.router, contracts_team.router, documents.router,
        devices.router, legal_library.router, evidence_witnesses.router,
        analysis_ai.router, search_reports.router, backups.router,
        audit.router, dashboard.router,
    ):
        app.include_router(r, prefix="/api/v1")
    return app


app = create_app()
