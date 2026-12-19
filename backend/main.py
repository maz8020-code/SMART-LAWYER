from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.api.v1 import (
    audit,
    auth,
    cases,
    clients,
    contracts_team,
    dashboard,
    devices,
    documents,
    sessions_tasks,
    users,
)
from backend.core.config import get_settings
from backend.core.database import Base, SessionLocal, engine
import backend.models.core  # noqa: F401
import backend.models.office  # noqa: F401
import backend.models.documents  # noqa: F401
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
    app = FastAPI(
        title=settings.app_name,
        version="0.4.0-phase-d",
        lifespan=lifespan,
    )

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
        return {
            "status": "ok",
            "app": settings.app_name,
            "version": "0.4.0-phase-d",
            "offline_only": settings.offline_only,
        }

    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(users.router, prefix="/api/v1")
    app.include_router(clients.router, prefix="/api/v1")
    app.include_router(cases.router, prefix="/api/v1")
    app.include_router(sessions_tasks.router, prefix="/api/v1")
    app.include_router(contracts_team.router, prefix="/api/v1")
    app.include_router(documents.router, prefix="/api/v1")
    app.include_router(devices.router, prefix="/api/v1")
    app.include_router(audit.router, prefix="/api/v1")
    app.include_router(dashboard.router, prefix="/api/v1")
    return app


app = create_app()
