import socket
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
    calendar_alerts,
    cases,
    clients,
    contracts_team,
    dashboard,
    devices,
    documents,
    evidence_witnesses,
    firm_settings,
    v19_features,
    v20_core,
    v21_enhancements,
    legal_library,
    legal_templates,
    search_reports,
    sessions_tasks,
    storage,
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
    if os.environ.get("SMART_LAWYER_ENFORCE_AUDIT_TRIGGERS", "").lower() == "true" and str(engine.url).startswith("sqlite"):
        from sqlalchemy import text  # noqa: PLC0415
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE TRIGGER IF NOT EXISTS trg_audit_logs_no_update "
                "BEFORE UPDATE ON audit_logs BEGIN "
                "SELECT RAISE(ABORT, 'Audit logs are strictly immutable and append-only'); END;"
            ))
            conn.execute(text(
                "CREATE TRIGGER IF NOT EXISTS trg_audit_logs_no_delete "
                "BEFORE DELETE ON audit_logs BEGIN "
                "SELECT RAISE(ABORT, 'Audit logs are strictly immutable and append-only'); END;"
            ))
    db = SessionLocal()
    try:
        seed_roles_and_permissions(db)
    finally:
        db.close()
    from backend.services.auto_backup_scheduler import auto_backup_worker  # noqa: PLC0415
    auto_backup_worker.start()
    try:
        yield
    finally:
        auto_backup_worker.stop()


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




def _detect_local_lan_ips() -> list[str]:
    """Detect local private IPv4 addresses on the office LAN without sending internet traffic."""
    found: list[str] = []
    # Method 1: UDP socket routing table lookup (no packets sent)
    for probe in ("192.168.1.1", "10.0.0.1"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect((probe, 80))
            ip = s.getsockname()[0]
            s.close()
            if ip and not ip.startswith("127.") and not ip.startswith("169.254.") and ip not in found:
                found.append(ip)
        except OSError:
            pass
    # Method 2: hostname IPv4 resolution
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127.") and not ip.startswith("169.254.") and ip not in found:
                found.append(ip)
    except OSError:
        pass
    return found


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
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+|192\.168\.\d+\.\d+)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.get("/api/v1/network/info")
    def network_info():
        bind_host = os.environ.get("SMART_LAWYER_BIND_HOST", "0.0.0.0")
        port = int(os.environ.get("SMART_LAWYER_PORT", "8765"))
        ips = _detect_local_lan_ips()
        lan_enabled = bind_host in ("0.0.0.0", "::")
        return {
            "lan_enabled": lan_enabled,
            "bind_host": bind_host,
            "port": port,
            "local_url": f"http://127.0.0.1:{port}",
            "lan_urls": [f"http://{ip}:{port}" for ip in ips],
            "note_ar": "افتح هذا الرابط من أي كمبيوتر أو جوال متصل بنفس شبكة الواي فاي/المكتب؛ جميع التعديلات تُحفظ مباشرةً على هذا الجهاز الرئيسي.",
        }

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
        storage.router, calendar_alerts.router, legal_templates.router, firm_settings.router, v19_features.router, v20_core.router, v21_enhancements.router,
        audit.router, dashboard.router,
    ):
        app.include_router(r, prefix="/api/v1")

    frontend_dist = _resolve_frontend_dist()
    if frontend_dist is not None:
        app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")

    return app


app = create_app()
