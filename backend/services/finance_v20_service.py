from __future__ import annotations

import sqlite3
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from backend.services.firm_settings_service import resolve_active_data_dir

SUPPORTED_CURRENCIES = ("YER", "SAR", "USD", "AED")
VALID_ENTRY_TYPES = ("FEE_AGREEMENT", "RECEIPT", "EXPENSE", "TRUST_DEPOSIT", "TRUST_DISBURSEMENT")


def _db_path() -> Path:
    d = resolve_active_data_dir() / "finance_v20"
    d.mkdir(parents=True, exist_ok=True)
    return d / "v20_finance.db"


def _conn() -> sqlite3.Connection:
    con = sqlite3.connect(str(_db_path()))
    con.row_factory = sqlite3.Row
    con.execute("""
        CREATE TABLE IF NOT EXISTS ledger_entries (
            id TEXT PRIMARY KEY,
            entry_type TEXT NOT NULL,
            case_id TEXT,
            client_id TEXT,
            description TEXT NOT NULL,
            amount_decimal TEXT NOT NULL,
            currency TEXT NOT NULL,
            is_trust_fund INTEGER NOT NULL DEFAULT 0,
            entry_date TEXT NOT NULL,
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS exchange_rates (
            id TEXT PRIMARY KEY,
            from_currency TEXT NOT NULL,
            to_currency TEXT NOT NULL,
            rate_decimal TEXT NOT NULL,
            effective_date TEXT NOT NULL,
            note TEXT,
            created_by TEXT NOT NULL
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS partner_shares (
            id TEXT PRIMARY KEY,
            partner_name TEXT NOT NULL,
            share_percent_decimal TEXT NOT NULL,
            effective_date TEXT NOT NULL,
            notes TEXT,
            created_by TEXT NOT NULL
        )
    """)
    con.commit()
    return con


def _parse_decimal(val: str | int | float) -> Decimal:
    try:
        d = Decimal(str(val).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("القيمة المالية غير صالحة.") from exc
    if d < Decimal("0"):
        raise ValueError("المبلغ لا يمكن أن يكون سالباً.")
    return d.quantize(Decimal("0.01"))


def add_ledger_entry(
    *,
    entry_type: str,
    description: str,
    amount: str | int | float,
    currency: str,
    entry_date: date,
    created_by: str,
    case_id: str | None = None,
    client_id: str | None = None,
    is_trust_fund: bool = False,
) -> dict:
    et = entry_type.upper().strip()
    cur = currency.upper().strip()
    if et not in VALID_ENTRY_TYPES:
        raise ValueError("نوع القيد المالي غير مدعوم.")
    if cur not in SUPPORTED_CURRENCIES:
        raise ValueError(f"العملة غير مدعومة. العملات المتاحة: {', '.join(SUPPORTED_CURRENCIES)}")
    amt = _parse_decimal(amount)
    eid = uuid.uuid4().hex
    now_iso = datetime.now(timezone.utc).isoformat()
    trust_flag = 1 if (is_trust_fund or et in ("TRUST_DEPOSIT", "TRUST_DISBURSEMENT")) else 0
    with _conn() as con:
        con.execute(
            """
            INSERT INTO ledger_entries
            (id, entry_type, case_id, client_id, description, amount_decimal, currency, is_trust_fund, entry_date, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (eid, et, case_id, client_id, description.strip(), str(amt), cur, trust_flag, entry_date.isoformat(), created_by, now_iso),
        )
    return {
        "id": eid,
        "entry_type": et,
        "case_id": case_id,
        "client_id": client_id,
        "description": description.strip(),
        "amount": str(amt),
        "currency": cur,
        "is_trust_fund": bool(trust_flag),
        "entry_date": entry_date.isoformat(),
        "created_by": created_by,
        "created_at": now_iso,
    }


def list_ledger_and_summary(case_id: str | None = None) -> dict:
    with _conn() as con:
        if case_id:
            rows = con.execute("SELECT * FROM ledger_entries WHERE case_id = ? ORDER BY entry_date DESC, created_at DESC", (case_id,)).fetchall()
        else:
            rows = con.execute("SELECT * FROM ledger_entries ORDER BY entry_date DESC, created_at DESC LIMIT 300").fetchall()

    # Strictly NEVER sum different currencies without documented conversion!
    totals_by_currency: dict[str, dict[str, Decimal]] = {}
    entries: list[dict] = []
    for r in rows:
        cur = r["currency"]
        amt = Decimal(r["amount_decimal"])
        bucket = totals_by_currency.setdefault(cur, {
            "fee_agreements": Decimal("0.00"),
            "firm_receipts": Decimal("0.00"),
            "firm_expenses": Decimal("0.00"),
            "trust_deposits": Decimal("0.00"),
            "trust_disbursements": Decimal("0.00"),
        })
        et = r["entry_type"]
        if et == "FEE_AGREEMENT":
            bucket["fee_agreements"] += amt
        elif et == "RECEIPT":
            bucket["firm_receipts"] += amt
        elif et == "EXPENSE":
            bucket["firm_expenses"] += amt
        elif et == "TRUST_DEPOSIT":
            bucket["trust_deposits"] += amt
        elif et == "TRUST_DISBURSEMENT":
            bucket["trust_disbursements"] += amt

        entries.append({
            "id": r["id"],
            "entry_type": et,
            "case_id": r["case_id"],
            "client_id": r["client_id"],
            "description": r["description"],
            "amount": r["amount_decimal"],
            "currency": cur,
            "is_trust_fund": bool(r["is_trust_fund"]),
            "entry_date": r["entry_date"],
            "created_by": r["created_by"],
        })

    formatted_summary = {}
    for cur, b in totals_by_currency.items():
        net_firm = b["firm_receipts"] - b["firm_expenses"]
        trust_balance = b["trust_deposits"] - b["trust_disbursements"]
        formatted_summary[cur] = {
            "fee_agreements": str(b["fee_agreements"].quantize(Decimal("0.01"))),
            "firm_receipts": str(b["firm_receipts"].quantize(Decimal("0.01"))),
            "firm_expenses": str(b["firm_expenses"].quantize(Decimal("0.01"))),
            "net_firm_balance": str(net_firm.quantize(Decimal("0.01"))),
            "trust_balance": str(trust_balance.quantize(Decimal("0.01"))),
        }

    return {
        "supported_currencies": list(SUPPORTED_CURRENCIES),
        "summary_by_currency": formatted_summary,
        "entries": entries,
    }


def add_partner_share(partner_name: str, share_percent: str | float, effective_date: date, notes: str, created_by: str) -> dict:
    pct = _parse_decimal(share_percent)
    if pct > Decimal("100.00"):
        raise ValueError("نسبة الشريك لا يمكن أن تتجاوز 100%.")
    pid = uuid.uuid4().hex
    with _conn() as con:
        con.execute(
            "INSERT INTO partner_shares (id, partner_name, share_percent_decimal, effective_date, notes, created_by) VALUES (?, ?, ?, ?, ?, ?)",
            (pid, partner_name.strip(), str(pct), effective_date.isoformat(), notes.strip(), created_by),
        )
    return {"id": pid, "partner_name": partner_name.strip(), "share_percent": str(pct), "effective_date": effective_date.isoformat(), "notes": notes.strip()}


def list_partner_shares() -> list[dict]:
    with _conn() as con:
        rows = con.execute("SELECT * FROM partner_shares ORDER BY effective_date DESC").fetchall()
    return [
        {
            "id": r["id"],
            "partner_name": r["partner_name"],
            "share_percent": r["share_percent_decimal"],
            "effective_date": r["effective_date"],
            "notes": r["notes"],
        }
        for r in rows
    ]
