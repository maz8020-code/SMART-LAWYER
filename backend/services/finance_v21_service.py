"""SMART LAWYER v2.1.0 financial expansions on top of isolated v20_finance.db:
- Fee installment schedules & overdue detection (Asia/Aden).
- Partner period profit-share report (strictly separating trust funds from firm funds).
- Printable Arabic RTL Receipt / Payment / Trust Voucher PDF.
"""

from __future__ import annotations

import io
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas

from backend.services.finance_v20_service import (
    SUPPORTED_CURRENCIES,
    _conn,
    _parse_decimal,
    add_ledger_entry,
)
from backend.services.firm_settings_service import load_firm_settings
from backend.services.pdf_dossier_service import _resolve_arabic_font, ar

try:
    ADEN_TZ = ZoneInfo("Asia/Aden")
except Exception:
    ADEN_TZ = timezone(timedelta(hours=3))

ENTRY_LABELS_AR = {
    "FEE_AGREEMENT": "اتفاق أتعاب",
    "RECEIPT": "سند قبض أتعاب",
    "EXPENSE": "سند صرف / مصروف",
    "TRUST_DEPOSIT": "سند إيداع أمانة موكل",
    "TRUST_DISBURSEMENT": "سند صرف من أمانة موكل",
}


def _aden_today() -> date:
    return datetime.now(ADEN_TZ).date()


def _ensure_v21_tables(con) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS fee_installments (
            id TEXT PRIMARY KEY,
            case_id TEXT,
            client_name TEXT NOT NULL,
            title TEXT NOT NULL,
            amount_decimal TEXT NOT NULL,
            currency TEXT NOT NULL,
            due_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING',
            paid_date TEXT,
            receipt_entry_id TEXT,
            notes TEXT,
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    con.commit()


def create_fee_installment(
    *,
    client_name: str,
    title: str,
    amount: str | int | float,
    currency: str,
    due_date: date,
    created_by: str,
    case_id: str | None = None,
    notes: str = "",
) -> dict[str, Any]:
    cur = currency.upper().strip()
    if cur not in SUPPORTED_CURRENCIES:
        raise ValueError(f"العملة غير مدعومة. العملات المتاحة: {', '.join(SUPPORTED_CURRENCIES)}")
    amt = _parse_decimal(amount)
    iid = uuid.uuid4().hex
    now_iso = datetime.now(timezone.utc).isoformat()
    with _conn() as con:
        _ensure_v21_tables(con)
        con.execute(
            """
            INSERT INTO fee_installments (
                id, case_id, client_name, title, amount_decimal, currency,
                due_date, status, notes, created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDING', ?, ?, ?)
            """,
            (iid, case_id, client_name.strip(), title.strip(), str(amt), cur, due_date.isoformat(), notes.strip(), created_by, now_iso),
        )
    return {
        "id": iid,
        "case_id": case_id,
        "client_name": client_name.strip(),
        "title": title.strip(),
        "amount": str(amt),
        "currency": cur,
        "due_date": due_date.isoformat(),
        "status": "OVERDUE" if due_date < _aden_today() else "PENDING",
        "paid_date": None,
        "receipt_entry_id": None,
        "notes": notes.strip(),
    }


def list_fee_installments(case_id: str | None = None) -> dict[str, Any]:
    today = _aden_today()
    with _conn() as con:
        _ensure_v21_tables(con)
        if case_id:
            rows = con.execute(
                "SELECT * FROM fee_installments WHERE case_id = ? ORDER BY due_date ASC", (case_id,)
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT * FROM fee_installments ORDER BY due_date ASC LIMIT 300"
            ).fetchall()
    items = []
    overdue_count = 0
    for r in rows:
        st = r["status"]
        if st == "PENDING" and r["due_date"] < today.isoformat():
            st = "OVERDUE"
            overdue_count += 1
        items.append({
            "id": r["id"],
            "case_id": r["case_id"],
            "client_name": r["client_name"],
            "title": r["title"],
            "amount": r["amount_decimal"],
            "currency": r["currency"],
            "due_date": r["due_date"],
            "status": st,
            "paid_date": r["paid_date"],
            "receipt_entry_id": r["receipt_entry_id"],
            "notes": r["notes"],
        })
    return {"today_aden": today.isoformat(), "overdue_count": overdue_count, "installments": items}


def mark_installment_paid(inst_id: str, paid_date: date, paid_by: str) -> dict[str, Any]:
    with _conn() as con:
        _ensure_v21_tables(con)
        row = con.execute("SELECT * FROM fee_installments WHERE id = ?", (inst_id,)).fetchone()
        if not row:
            raise LookupError("الدفعة غير موجودة.")
        if row["status"] == "PAID":
            raise ValueError("تم تسجيل سداد هذه الدفعة مسبقاً.")

    entry = add_ledger_entry(
        entry_type="RECEIPT",
        description=f"سداد دفعة: {row['title']} — الموكل: {row['client_name']}",
        amount=row["amount_decimal"],
        currency=row["currency"],
        entry_date=paid_date,
        created_by=paid_by,
        case_id=row["case_id"],
        is_trust_fund=False,
    )
    with _conn() as con:
        _ensure_v21_tables(con)
        con.execute(
            "UPDATE fee_installments SET status = 'PAID', paid_date = ?, receipt_entry_id = ? WHERE id = ?",
            (paid_date.isoformat(), entry["id"], inst_id),
        )
    return {
        "installment_id": inst_id,
        "status": "PAID",
        "paid_date": paid_date.isoformat(),
        "receipt_entry_id": entry["id"],
        "receipt_entry": entry,
    }


def build_partner_period_report(
    *,
    currency: str = "YER",
    from_date: date | None = None,
    to_date: date | None = None,
) -> dict[str, Any]:
    cur = currency.upper().strip()
    if cur not in SUPPORTED_CURRENCIES:
        raise ValueError(f"العملة غير مدعومة. العملات المتاحة: {', '.join(SUPPORTED_CURRENCIES)}")

    with _conn() as con:
        _ensure_v21_tables(con)
        query = "SELECT * FROM ledger_entries WHERE currency = ?"
        params: list[Any] = [cur]
        if from_date:
            query += " AND entry_date >= ?"
            params.append(from_date.isoformat())
        if to_date:
            query += " AND entry_date <= ?"
            params.append(to_date.isoformat())
        rows = con.execute(query, tuple(params)).fetchall()
        partners = con.execute("SELECT * FROM partner_shares ORDER BY effective_date DESC").fetchall()

    firm_receipts = Decimal("0.00")
    firm_expenses = Decimal("0.00")
    trust_deposits = Decimal("0.00")
    trust_disbursements = Decimal("0.00")

    for r in rows:
        amt = Decimal(r["amount_decimal"])
        et = r["entry_type"]
        if et == "RECEIPT" and not r["is_trust_fund"]:
            firm_receipts += amt
        elif et == "EXPENSE" and not r["is_trust_fund"]:
            firm_expenses += amt
        elif et == "TRUST_DEPOSIT":
            trust_deposits += amt
        elif et == "TRUST_DISBURSEMENT":
            trust_disbursements += amt

    net_profit = (firm_receipts - firm_expenses).quantize(Decimal("0.01"))
    distributable = net_profit if net_profit > Decimal("0.00") else Decimal("0.00")

    total_pct = Decimal("0.00")
    distribution = []
    for p in partners:
        pct = Decimal(p["share_percent_decimal"])
        total_pct += pct
        share_amt = (distributable * pct / Decimal("100")).quantize(Decimal("0.01"))
        distribution.append({
            "partner_id": p["id"],
            "partner_name": p["partner_name"],
            "share_percent": str(pct.quantize(Decimal("0.01"))),
            "allocated_profit": str(share_amt),
            "currency": cur,
        })

    return {
        "currency": cur,
        "from_date": from_date.isoformat() if from_date else None,
        "to_date": to_date.isoformat() if to_date else None,
        "firm_receipts": str(firm_receipts.quantize(Decimal("0.01"))),
        "firm_expenses": str(firm_expenses.quantize(Decimal("0.01"))),
        "net_firm_profit": str(net_profit),
        "distributable_profit": str(distributable),
        "trust_deposits_excluded": str(trust_deposits.quantize(Decimal("0.01"))),
        "trust_disbursements_excluded": str(trust_disbursements.quantize(Decimal("0.01"))),
        "total_partner_percent": str(total_pct.quantize(Decimal("0.01"))),
        "partner_distribution": distribution,
        "note_ar": "تُستبعد أموال الأمانات (Trust Funds) بالكامل من صافي أرباح المكتب وحصص الشركاء.",
    }


def build_voucher_pdf_bytes(entry_id: str) -> tuple[bytes, str]:
    with _conn() as con:
        row = con.execute("SELECT * FROM ledger_entries WHERE id = ?", (entry_id,)).fetchone()
    if not row:
        raise LookupError("القيد المالي غير موجود.")

    firm = load_firm_settings()
    firm_name = firm.get("firm_name") or "SMART LAWYER – المحامي الذكي"
    font_name = _resolve_arabic_font()
    voucher_label = ENTRY_LABELS_AR.get(row["entry_type"], row["entry_type"])

    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=A4)
    w, h = A4

    # Header band
    c.setFillColor(colors.HexColor("#1a365d"))
    c.rect(0, h - 34 * mm, w, 34 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont(font_name, 16)
    c.drawRightString(w - 18 * mm, h - 15 * mm, ar(firm_name))
    c.setFont(font_name, 12)
    c.drawRightString(w - 18 * mm, h - 24 * mm, ar(voucher_label))
    c.setFont(font_name, 9)
    c.drawString(18 * mm, h - 20 * mm, f"Ref: SL-{row['id'][:8].upper()}")

    # Body card border
    y = h - 50 * mm
    c.setStrokeColor(colors.HexColor("#cbd5e1"))
    c.setFillColor(colors.HexColor("#f8fafc"))
    c.roundRect(18 * mm, y - 92 * mm, w - 36 * mm, 96 * mm, 4, fill=1, stroke=1)

    c.setFillColor(colors.HexColor("#0f172a"))
    fields = [
        ("رقم السند", f"SL-{row['id'][:8].upper()}"),
        ("التاريخ", row["entry_date"]),
        ("نوع السند", voucher_label),
        ("المبلغ", f"{row['amount_decimal']} {row['currency']}"),
        ("التصنيف", "أمانة موكل (معزولة عن المكتب)" if row["is_trust_fund"] else "حسابات المكتب"),
        ("البيان / الوصف", row["description"]),
        ("سُجّل بواسطة", row["created_by"]),
    ]

    cy = y - 8 * mm
    for label, val in fields:
        c.setFont(font_name, 11)
        c.setFillColor(colors.HexColor("#475569"))
        c.drawRightString(w - 24 * mm, cy, ar(f"{label}:"))
        c.setFillColor(colors.HexColor("#0f172a"))
        c.drawRightString(w - 72 * mm, cy, ar(str(val)))
        cy -= 12 * mm

    # Signature lines
    sig_y = y - 115 * mm
    c.setStrokeColor(colors.HexColor("#64748b"))
    c.line(25 * mm, sig_y, 80 * mm, sig_y)
    c.line(w - 80 * mm, sig_y, w - 25 * mm, sig_y)
    c.setFont(font_name, 10)
    c.setFillColor(colors.HexColor("#334155"))
    c.drawCentredString(52.5 * mm, sig_y - 6 * mm, ar("توقيع المستلم"))
    c.drawCentredString(w - 52.5 * mm, sig_y - 6 * mm, ar("اعتماد المحاسب / مدير المكتب"))

    # Footer
    c.setFont(font_name, 8)
    c.setFillColor(colors.HexColor("#64748b"))
    c.drawCentredString(w / 2, 14 * mm, ar("سند رسمي مُولّد محلياً عبر SMART LAWYER – المحامي الذكي v2.1.0"))

    c.showPage()
    c.save()
    return buf.getvalue(), f"voucher_{row['id'][:8]}.pdf"
