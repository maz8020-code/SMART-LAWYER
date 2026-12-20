"""Standalone Windows desktop launcher for SMART LAWYER v1.0.0."""

import argparse
import os
from pathlib import Path
import threading
import time
import webbrowser
import uvicorn


def _configure_local_paths() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        base_dir = Path(local_app_data) / "SMART-LAWYER"
    else:
        base_dir = Path.home() / ".smart_lawyer"

    data_dir = base_dir / "data"
    vault_dir = base_dir / "vault"
    backup_dir = base_dir / "backups"
    for d in (data_dir, vault_dir, backup_dir):
        d.mkdir(parents=True, exist_ok=True)

    db_file = (data_dir / "smart_lawyer.db").as_posix()
    os.environ.setdefault("SMART_LAWYER_DB_URL", f"sqlite:///{db_file}")
    os.environ.setdefault("SMART_LAWYER_VAULT_DIR", str(vault_dir))
    os.environ.setdefault("SMART_LAWYER_BACKUP_DIR", str(backup_dir))
    os.environ.setdefault("SMART_LAWYER_OFFLINE_ONLY", "true")
    return base_dir


def _open_browser_later(url: str) -> None:
    time.sleep(1.5)
    try:
        webbrowser.open(url)
    except Exception:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="SMART LAWYER – المحامي الذكي (Local Desktop Server)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    _configure_local_paths()
    from backend.main import app  # noqa: PLC0415

    url = f"http://{args.host}:{args.port}"
    if not args.no_browser:
        threading.Thread(target=_open_browser_later, args=(url,), daemon=True).start()

    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
