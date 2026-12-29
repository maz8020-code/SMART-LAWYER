"""SMART LAWYER v2.1.0 operational services:
1. Notification acknowledgements, escalation tracking, privacy-safe alerts & settings.
2. Soft-delete Recycle Bin with RBAC restore & explicit purge.
3. Form Auto-Drafts so unexpected shutdowns never lose user input.

Uses an isolated SQLite DB (<data_root>/v21_ops/v21_ops.db) so legacy schemas stay untouched.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from backend.services.firm_settings_service import resolve_active_data_dir

VALID_ALERT_STATES = ("SENT", "DELIVERED", "READ", "ACKNOWLEDGED", "FAILED", "ESCALATED")
VALID_ENTITY_TYPES = ("CASE", "CLIENT", "SESSION", "TASK", "DOCUMENT", "FINANCE_ENTRY", "NOTE")

DEFAULT_NOTIFICATION_SETTINGS: dict[str, Any] = {
    "windows_before_minutes": [10080, 4320, 2880, 1440, 120, 30],
    "escalation_timeout_minutes": 60,
    "sound_enabled": True,
    "lockscreen_privacy": True,
    "notify_office_manager": True,
    "notify_substitute_lawyer": True,
}


def _db_path() -> Path:
    d = resolve_active_data_dir() / "v21_ops"
    d.mkdir(parents=True, exist_ok=True)
    return d / "v21_ops.db"


def _conn() -> sqlite3.Connection:
    con = sqlite3.connect(str(_db_path()))
    con.row_factory = sqlite3.Row
    con.execute("""
        CREATE TABLE IF NOT EXISTS notification_settings (
            setting_key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL,
            updated_by TEXT,
            updated_at TEXT NOT NULL
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS notification_states (
            alert_key TEXT PRIMARY KEY,
            case_number TEXT,
            session_date TEXT,
            window_label TEXT,
            title_public TEXT NOT NULL,
            details_private TEXT,
            state TEXT NOT NULL DEFAULT 'SENT',
            assigned_username TEXT,
            substitute_username TEXT,
            ack_by TEXT,
            ack_note TEXT,
            escalated_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS recycle_bin_items (
            id TEXT PRIMARY KEY,
            entity_type TEXT NOT NULL,
            original_id TEXT,
            title_ar TEXT NOT NULL,
            snapshot_json TEXT NOT NULL,
            reason TEXT,
            deleted_by TEXT NOT NULL,
            deleted_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'BINNED',
            restored_by TEXT,
            restored_at TEXT
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS form_drafts (
            user_id TEXT NOT NULL,
            form_key TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (user_id, form_key)
        )
    """)
    con.commit()
    return con


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------- Notification Settings, State & Escalation ----------

def get_notification_settings() -> dict[str, Any]:
    with _conn() as con:
        row = con.execute(
            "SELECT value_json FROM notification_settings WHERE setting_key = 'default'"
        ).fetchone()
    if not row:
        return dict(DEFAULT_NOTIFICATION_SETTINGS)
    try:
        saved = json.loads(row["value_json"])
        merged = dict(DEFAULT_NOTIFICATION_SETTINGS)
        merged.update(saved)
        return merged
    except Exception:
        return dict(DEFAULT_NOTIFICATION_SETTINGS)


def update_notification_settings(updates: dict[str, Any], updated_by: str) -> dict[str, Any]:
    current = get_notification_settings()
    for k in DEFAULT_NOTIFICATION_SETTINGS:
        if k in updates and updates[k] is not None:
            current[k] = updates[k]
    now = _now_iso()
    with _conn() as con:
        con.execute(
            """
            INSERT INTO notification_settings (setting_key, value_json, updated_by, updated_at)
            VALUES ('default', ?, ?, ?)
            ON CONFLICT(setting_key) DO UPDATE SET
                value_json = excluded.value_json,
                updated_by = excluded.updated_by,
                updated_at = excluded.updated_at
            """,
            (json.dumps(current, ensure_ascii=False), updated_by, now),
        )
    return current


def sync_notification_item(
    *,
    alert_key: str,
    case_number: str | None,
    session_date: str | None,
    window_label: str,
    title_public: str,
    details_private: str | None = None,
    assigned_username: str | None = None,
    substitute_username: str | None = None,
) -> dict[str, Any]:
    now = _now_iso()
    with _conn() as con:
        existing = con.execute(
            "SELECT * FROM notification_states WHERE alert_key = ?", (alert_key,)
        ).fetchone()
        if existing:
            return dict(existing)
        con.execute(
            """
            INSERT INTO notification_states (
                alert_key, case_number, session_date, window_label,
                title_public, details_private, state,
                assigned_username, substitute_username, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'SENT', ?, ?, ?, ?)
            """,
            (
                alert_key, case_number, session_date, window_label,
                title_public, details_private, assigned_username, substitute_username, now, now,
            ),
        )
        row = con.execute("SELECT * FROM notification_states WHERE alert_key = ?", (alert_key,)).fetchone()
    return dict(row)


def acknowledge_notification(
    alert_key: str,
    ack_by: str,
    ack_note: str | None = None,
    new_state: str = "ACKNOWLEDGED",
) -> dict[str, Any]:
    st = new_state.upper().strip()
    if st not in VALID_ALERT_STATES:
        raise ValueError("حالة التنبيه غير صالحة.")
    now = _now_iso()
    with _conn() as con:
        row = con.execute(
            "SELECT * FROM notification_states WHERE alert_key = ?", (alert_key,)
        ).fetchone()
        if not row:
            con.execute(
                """
                INSERT INTO notification_states (
                    alert_key, window_label, title_public, state, ack_by, ack_note, created_at, updated_at
                ) VALUES (?, 'يدوي', ?, ?, ?, ?, ?, ?)
                """,
                (alert_key, alert_key, st, ack_by, (ack_note or "").strip(), now, now),
            )
        else:
            con.execute(
                """
                UPDATE notification_states
                SET state = ?, ack_by = ?, ack_note = ?, updated_at = ?
                WHERE alert_key = ?
                """,
                (st, ack_by, (ack_note or "").strip(), now, alert_key),
            )
        updated = con.execute(
            "SELECT * FROM notification_states WHERE alert_key = ?", (alert_key,)
        ).fetchone()
    return dict(updated)


def evaluate_escalations(threshold_minutes: int | None = None) -> dict[str, Any]:
    settings = get_notification_settings()
    mins = threshold_minutes if threshold_minutes is not None else int(settings["escalation_timeout_minutes"])
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=max(1, mins))
    now = _now_iso()
    escalated: list[dict[str, Any]] = []
    with _conn() as con:
        rows = con.execute(
            "SELECT * FROM notification_states WHERE state IN ('SENT', 'DELIVERED', 'READ')"
        ).fetchall()
        for r in rows:
            try:
                created_dt = datetime.fromisoformat(r["created_at"])
                if created_dt.tzinfo is None:
                    created_dt = created_dt.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if created_dt <= cutoff:
                con.execute(
                    "UPDATE notification_states SET state = 'ESCALATED', escalated_at = ?, updated_at = ? WHERE alert_key = ?",
                    (now, now, r["alert_key"]),
                )
                item = dict(r)
                item["state"] = "ESCALATED"
                item["escalated_at"] = now
                escalated.append(item)
    return {
        "threshold_minutes": mins,
        "escalated_count": len(escalated),
        "escalated": escalated,
    }


def list_notification_states(limit: int = 100) -> list[dict[str, Any]]:
    with _conn() as con:
        rows = con.execute(
            "SELECT * FROM notification_states ORDER BY updated_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


# ---------- Soft-Delete Recycle Bin ----------

def send_to_recycle_bin(
    *,
    entity_type: str,
    title_ar: str,
    snapshot: dict[str, Any],
    deleted_by: str,
    original_id: str | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    et = entity_type.upper().strip()
    if et not in VALID_ENTITY_TYPES:
        raise ValueError("نوع السجل غير مدعوم في سلة المحذوفات.")
    item_id = uuid.uuid4().hex
    now = _now_iso()
    with _conn() as con:
        con.execute(
            """
            INSERT INTO recycle_bin_items (
                id, entity_type, original_id, title_ar, snapshot_json, reason, deleted_by, deleted_at, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'BINNED')
            """,
            (
                item_id, et, original_id, title_ar.strip(),
                json.dumps(snapshot, ensure_ascii=False), (reason or "").strip(), deleted_by, now,
            ),
        )
    return {
        "id": item_id,
        "entity_type": et,
        "original_id": original_id,
        "title_ar": title_ar.strip(),
        "reason": (reason or "").strip(),
        "deleted_by": deleted_by,
        "deleted_at": now,
        "status": "BINNED",
    }


def list_recycle_bin(status_filter: str | None = None) -> list[dict[str, Any]]:
    with _conn() as con:
        if status_filter:
            rows = con.execute(
                "SELECT * FROM recycle_bin_items WHERE status = ? ORDER BY deleted_at DESC LIMIT 200",
                (status_filter.upper().strip(),),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT * FROM recycle_bin_items WHERE status != 'PURGED' ORDER BY deleted_at DESC LIMIT 200"
            ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        try:
            snap = json.loads(r["snapshot_json"])
        except Exception:
            snap = {}
        out.append({
            "id": r["id"],
            "entity_type": r["entity_type"],
            "original_id": r["original_id"],
            "title_ar": r["title_ar"],
            "snapshot": snap,
            "reason": r["reason"],
            "deleted_by": r["deleted_by"],
            "deleted_at": r["deleted_at"],
            "status": r["status"],
            "restored_by": r["restored_by"],
            "restored_at": r["restored_at"],
        })
    return out


def restore_from_recycle_bin(item_id: str, restored_by: str) -> dict[str, Any]:
    now = _now_iso()
    with _conn() as con:
        row = con.execute("SELECT * FROM recycle_bin_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise LookupError("العنصر غير موجود في سلة المحذوفات.")
        if row["status"] == "PURGED":
            raise ValueError("لا يمكن استعادة عنصر تم حذفه نهائياً.")
        con.execute(
            "UPDATE recycle_bin_items SET status = 'RESTORED', restored_by = ?, restored_at = ? WHERE id = ?",
            (restored_by, now, item_id),
        )
        snap = json.loads(row["snapshot_json"])
    return {
        "id": item_id,
        "entity_type": row["entity_type"],
        "original_id": row["original_id"],
        "title_ar": row["title_ar"],
        "snapshot": snap,
        "status": "RESTORED",
        "restored_by": restored_by,
        "restored_at": now,
    }


def purge_recycle_bin_item(item_id: str) -> dict[str, Any]:
    with _conn() as con:
        row = con.execute("SELECT id, title_ar FROM recycle_bin_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise LookupError("العنصر غير موجود في سلة المحذوفات.")
        con.execute(
            "UPDATE recycle_bin_items SET status = 'PURGED', snapshot_json = '{}' WHERE id = ?",
            (item_id,),
        )
    return {"id": item_id, "title_ar": row["title_ar"], "status": "PURGED"}


# ---------- Form Auto-Drafts ----------

def save_form_draft(user_id: str, form_key: str, payload: dict[str, Any]) -> dict[str, Any]:
    fk = form_key.strip()[:80]
    if not fk:
        raise ValueError("مفتاح المسودة مطلوب.")
    now = _now_iso()
    with _conn() as con:
        con.execute(
            """
            INSERT INTO form_drafts (user_id, form_key, payload_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, form_key) DO UPDATE SET
                payload_json = excluded.payload_json,
                updated_at = excluded.updated_at
            """,
            (user_id, fk, json.dumps(payload, ensure_ascii=False), now),
        )
    return {"form_key": fk, "payload": payload, "updated_at": now}


def get_form_draft(user_id: str, form_key: str) -> dict[str, Any] | None:
    with _conn() as con:
        row = con.execute(
            "SELECT * FROM form_drafts WHERE user_id = ? AND form_key = ?",
            (user_id, form_key.strip()[:80]),
        ).fetchone()
    if not row:
        return None
    try:
        data = json.loads(row["payload_json"])
    except Exception:
        data = {}
    return {"form_key": row["form_key"], "payload": data, "updated_at": row["updated_at"]}


def list_user_drafts(user_id: str) -> list[dict[str, Any]]:
    with _conn() as con:
        rows = con.execute(
            "SELECT form_key, payload_json, updated_at FROM form_drafts WHERE user_id = ? ORDER BY updated_at DESC",
            (user_id,),
        ).fetchall()
    out = []
    for r in rows:
        try:
            data = json.loads(r["payload_json"])
        except Exception:
            data = {}
        out.append({"form_key": r["form_key"], "payload": data, "updated_at": r["updated_at"]})
    return out


def delete_form_draft(user_id: str, form_key: str) -> bool:
    with _conn() as con:
        cur = con.execute(
            "DELETE FROM form_drafts WHERE user_id = ? AND form_key = ?",
            (user_id, form_key.strip()[:80]),
        )
    return cur.rowcount > 0
