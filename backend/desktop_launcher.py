"""Standalone Windows desktop launcher for SMART LAWYER."""

import argparse
import ctypes
import logging
import os
from pathlib import Path
import sys
import threading
import time
import traceback
import urllib.request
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
    log_dir = base_dir / "logs"
    for d in (data_dir, vault_dir, backup_dir, log_dir):
        d.mkdir(parents=True, exist_ok=True)

    db_file = (data_dir / "smart_lawyer.db").as_posix()
    os.environ.setdefault("SMART_LAWYER_DB_URL", f"sqlite:///{db_file}")
    os.environ.setdefault("SMART_LAWYER_VAULT_DIR", str(vault_dir))
    os.environ.setdefault("SMART_LAWYER_BACKUP_DIR", str(backup_dir))
    os.environ.setdefault("SMART_LAWYER_OFFLINE_ONLY", "true")
    return base_dir


def _is_server_ready(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/api/v1/health", timeout=1.0) as resp:
            return resp.status == 200
    except Exception:
        return False


def _open_browser_when_ready(url: str) -> None:
    for _ in range(50):
        if _is_server_ready(url):
            try:
                webbrowser.open(url)
            except Exception:
                pass
            return
        time.sleep(0.3)


def _show_error_dialog(title: str, message: str) -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.MessageBoxW(0, message, title, 0x10)
        except Exception:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="SMART LAWYER – المحامي الذكي (Local Desktop Server)")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    base_dir = _configure_local_paths()
    log_file = base_dir / "logs" / "launcher.log"
    logging.basicConfig(
        filename=str(log_file),
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        encoding="utf-8",
    )

    os.environ["SMART_LAWYER_BIND_HOST"] = args.host
    os.environ["SMART_LAWYER_PORT"] = str(args.port)
    local_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    url = f"http://{local_host}:{args.port}"
    # If SMART LAWYER is already running, just open the browser window instead of crashing on port bind
    if _is_server_ready(url):
        logging.info("SMART LAWYER is already running at %s; opening browser.", url)
        if not args.no_browser:
            webbrowser.open(url)
        return

    try:
        logging.info("Starting SMART LAWYER backend at %s ...", url)
        from backend.main import app  # noqa: PLC0415

        if not args.no_browser:
            threading.Thread(target=_open_browser_when_ready, args=(url,), daemon=True).start()

        uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    except Exception:
        err_text = traceback.format_exc()
        logging.error("Fatal startup error:\n%s", err_text)
        _show_error_dialog(
            "SMART LAWYER – خطأ في التشغيل",
            f"تعذر تشغيل الخادم المحلي. تم حفظ تفاصيل الخطأ في:\n{log_file}\n\n{err_text[-400:]}",
        )
        raise


if __name__ == "__main__":
    main()
