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

from backend.core.storage_paths import ensure_local_tls_cert, load_or_create_jwt_secret, resolve_and_prepare_data_root


def _configure_local_paths() -> dict:
    info = resolve_and_prepare_data_root()
    data_root: Path = info["data_root"]
    data_dir: Path = info["data_dir"]
    vault_dir: Path = info["vault_dir"]
    backup_dir: Path = info["backup_dir"]

    db_file = (data_dir / "smart_lawyer.db").as_posix()
    os.environ["SMART_LAWYER_DATA_ROOT"] = str(data_root)
    os.environ.setdefault("SMART_LAWYER_DB_URL", f"sqlite:///{db_file}")
    os.environ.setdefault("SMART_LAWYER_VAULT_DIR", str(vault_dir))
    os.environ.setdefault("SMART_LAWYER_BACKUP_DIR", str(backup_dir))
    os.environ.setdefault("SMART_LAWYER_OFFLINE_ONLY", "true")
    os.environ.setdefault("SMART_LAWYER_JWT_SECRET", load_or_create_jwt_secret(data_dir))
    os.environ.setdefault("SMART_LAWYER_ENFORCE_AUDIT_TRIGGERS", "true")
    return info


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
    parser.add_argument("--https", action="store_true", help="Enable local self-signed HTTPS on Office LAN")
    args = parser.parse_args()

    storage_info = _configure_local_paths()
    log_file = storage_info["log_dir"] / "launcher.log"
    logging.basicConfig(
        filename=str(log_file),
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        encoding="utf-8",
    )
    logging.info(
        "Active data root: %s (on_system_drive=%s, migrated_from=%s, recovered_existing=%s)",
        storage_info["data_root"],
        storage_info["on_system_drive"],
        storage_info["migrated_from"],
        storage_info["recovered_existing"],
    )

    os.environ["SMART_LAWYER_BIND_HOST"] = args.host
    os.environ["SMART_LAWYER_PORT"] = str(args.port)
    local_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    from backend.services.firm_settings_service import load_firm_settings  # noqa: PLC0415
    use_https = args.https or os.environ.get("SMART_LAWYER_LAN_HTTPS", "").lower() == "true" or bool(load_firm_settings().get("lan_https_enabled", False))
    scheme = "https" if use_https else "http"
    url = f"{scheme}://{local_host}:{args.port}"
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

        if use_https:
            from backend.main import _detect_local_lan_ips  # noqa: PLC0415
            cert_file, key_file = ensure_local_tls_cert(storage_info["data_dir"], _detect_local_lan_ips())
            uvicorn.run(
                app,
                host=args.host,
                port=args.port,
                log_level="info",
                ssl_certfile=str(cert_file),
                ssl_keyfile=str(key_file),
            )
        else:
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
