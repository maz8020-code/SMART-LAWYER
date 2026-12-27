"""Case Dossier PDF generator and server-side PDF watermarking for read-only accounts."""

from __future__ import annotations

from datetime import datetime, timezone
import io
from pathlib import Path
from typing import Any

import arabic_reshaper
from bidi.algorithm import get_display
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.services.firm_settings_service import get_firm_logo_path, load_firm_settings

_REGISTERED_FONT: str | None = None


def _resolve_arabic_font() -> str:
    """Register an Arabic-capable TTF font on Windows or Linux without internet access."""
    global _REGISTERED_FONT
    if _REGISTERED_FONT:
        return _REGISTERED_FONT

    candidates = [
        # Windows 10/11 system fonts (full Arabic support)
        Path("C:/Windows/Fonts/tahoma.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
        # Linux / CI system fonts
        Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/freefont/FreeSans.ttf"),
    ]
    for p in candidates:
        if p.is_file():
            try:
                pdfmetrics.registerFont(TTFont("SmartArabic", str(p)))
                _REGISTERED_FONT = "SmartArabic"
                return _REGISTERED_FONT
            except Exception:
                continue
    _REGISTERED_FONT = "Helvetica"
    return _REGISTERED_FONT


def ar(text: Any) -> str:
    """Reshape and apply BiDi visual ordering for Arabic text in ReportLab."""
    s = "" if text is None else str(text)
    if not s.strip():
        return ""
    try:
        reshaped = arabic_reshaper.reshape(s)
        return get_display(reshaped)
    except Exception:
        return s


def watermark_pdf_bytes(pdf_bytes: bytes, username: str) -> bytes:
    """Stamp a dynamic server-side diagonal watermark onto every page of a PDF in memory.

    Does NOT alter the immutable original file in the vault.
    """
    font_name = _resolve_arabic_font()
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    wm_line1 = ar(f"للقراءة فقط — نسخة محمية | {username}")
    wm_line2 = f"SMART LAWYER READ-ONLY | {username} | {ts}"

    reader = PdfReader(io.BytesIO(pdf_bytes))
    writer = PdfWriter()

    for page in reader.pages:
        w = float(page.mediabox.width)
        h = float(page.mediabox.height)
        overlay_buf = io.BytesIO()
        c = rl_canvas.Canvas(overlay_buf, pagesize=(w, h))
        c.saveState()
        c.setFillColor(colors.Color(0.75, 0.12, 0.12, alpha=0.22))
        c.translate(w / 2.0, h / 2.0)
        c.rotate(35)
        c.setFont(font_name, 16)
        for y_off in (-180, 0, 180):
            c.drawCentredString(0, y_off + 10, wm_line1)
            c.setFont(font_name, 10)
            c.drawCentredString(0, y_off - 8, wm_line2)
            c.setFont(font_name, 16)
        c.restoreState()
        # Footer strip
        c.saveState()
        c.setFillColor(colors.Color(0.55, 0.1, 0.1, alpha=0.55))
        c.setFont(font_name, 8)
        c.drawCentredString(w / 2.0, 12, wm_line2)
        c.restoreState()
        c.save()

        overlay_buf.seek(0)
        overlay_page = PdfReader(overlay_buf).pages[0]
        added_page = writer.add_page(page)
        added_page.merge_page(overlay_page)

    out_buf = io.BytesIO()
    writer.write(out_buf)
    return out_buf.getvalue()


def build_case_dossier_pdf(
    *,
    case_data: dict[str, Any],
    client_data: dict[str, Any],
    sessions: list[dict[str, Any]],
    tasks: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    witnesses: list[dict[str, Any]],
    documents: list[dict[str, Any]],
    generated_by: str,
) -> bytes:
    """Generate a comprehensive branded Arabic Case Dossier PDF in memory."""
    font_name = _resolve_arabic_font()
    firm = load_firm_settings()
    logo_path = get_firm_logo_path(firm)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"Case Dossier - {case_data.get('case_number', '')}",
    )

    navy = colors.HexColor("#1A365D")
    gold = colors.HexColor("#D97706")
    slate = colors.HexColor("#334155")
    light_bg = colors.HexColor("#F8FAFC")
    border_c = colors.HexColor("#CBD5E1")

    title_style = ParagraphStyle(
        "TitleAr", fontName=font_name, fontSize=16, leading=22, textColor=navy, alignment=2
    )
    sub_style = ParagraphStyle(
        "SubAr", fontName=font_name, fontSize=9.5, leading=14, textColor=slate, alignment=2
    )
    h2_style = ParagraphStyle(
        "H2Ar", fontName=font_name, fontSize=12, leading=17, textColor=navy, alignment=2, spaceBefore=10, spaceAfter=5
    )
    cell_style = ParagraphStyle(
        "CellAr", fontName=font_name, fontSize=9, leading=13, textColor=colors.HexColor("#0F172A"), alignment=2
    )
    hdr_style = ParagraphStyle(
        "HdrAr", fontName=font_name, fontSize=9, leading=13, textColor=colors.white, alignment=2
    )

    story: list[Any] = []

    # Firm Header
    firm_lines = [firm.get("firm_name") or "مكتب المحاماة والاستشارات القانونية"]
    if firm.get("managing_lawyer"):
        firm_lines.append(f"إدارة: {firm['managing_lawyer']}")
    contact_bits = [b for b in [firm.get("phone"), firm.get("address"), firm.get("license_number")] if b]
    if contact_bits:
        firm_lines.append(" | ".join(contact_bits))

    header_text = Paragraph("<br/>".join(ar(line) for line in firm_lines), sub_style)
    if logo_path is not None:
        try:
            img = RLImage(str(logo_path), width=24 * mm, height=24 * mm, kind="proportional")
            hdr_tbl = Table([[img, header_text]], colWidths=[30 * mm, 148 * mm])
            hdr_tbl.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LINEBELOW", (0, 0), (-1, 0), 1.5, gold),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]))
            story.append(hdr_tbl)
        except Exception:
            story.append(header_text)
    else:
        hdr_tbl = Table([[header_text]], colWidths=[178 * mm])
        hdr_tbl.setStyle(TableStyle([
            ("LINEBELOW", (0, 0), (-1, 0), 1.5, gold),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(hdr_tbl)

    story.append(Spacer(1, 8))
    story.append(Paragraph(ar(f"ملف قضية شامل — {case_data.get('title', '')}"), title_style))
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    story.append(Paragraph(ar(f"رقم القضية: {case_data.get('case_number', '-')}  |  تاريخ الإصدار: {now_str}  |  أُعدّ بواسطة: {generated_by}"), sub_style))
    story.append(Spacer(1, 8))

    # 1. Case & Client Summary Table
    story.append(Paragraph(ar("1. بيانات القضية والأطراف"), h2_style))
    summary_rows = [
        [Paragraph(ar(case_data.get("court_case_number") or "-"), cell_style), Paragraph(ar("رقم القضية في المحكمة"), hdr_style),
         Paragraph(ar(case_data.get("case_number") or "-"), cell_style), Paragraph(ar("رقم الملف بالمكتب"), hdr_style)],
        [Paragraph(ar(case_data.get("opponent_name") or "-"), cell_style), Paragraph(ar("الخصم"), hdr_style),
         Paragraph(ar(client_data.get("full_name") or "-"), cell_style), Paragraph(ar("الموكل"), hdr_style)],
        [Paragraph(ar(case_data.get("circuit_name") or "-"), cell_style), Paragraph(ar("الدائرة"), hdr_style),
         Paragraph(ar(case_data.get("court_name") or "-"), cell_style), Paragraph(ar("المحكمة"), hdr_style)],
        [Paragraph(ar(case_data.get("status") or "-"), cell_style), Paragraph(ar("حالة القضية"), hdr_style),
         Paragraph(ar(case_data.get("judge_name") or "-"), cell_style), Paragraph(ar("القاضي"), hdr_style)],
        [Paragraph(ar(str(case_data.get("next_session_date") or "-")), cell_style), Paragraph(ar("الجلسة القادمة"), hdr_style),
         Paragraph(ar(case_data.get("confidentiality_level") or "NORMAL"), cell_style), Paragraph(ar("مستوى السرية"), hdr_style)],
    ]
    stbl = Table(summary_rows, colWidths=[52 * mm, 37 * mm, 52 * mm, 37 * mm])
    stbl.setStyle(TableStyle([
        ("BACKGROUND", (1, 0), (1, -1), navy),
        ("BACKGROUND", (3, 0), (3, -1), navy),
        ("BACKGROUND", (0, 0), (0, -1), light_bg),
        ("BACKGROUND", (2, 0), (2, -1), light_bg),
        ("GRID", (0, 0), (-1, -1), 0.5, border_c),
        ("PADDING", (0, 0), (-1, -1), 5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(stbl)

    def _add_section_table(heading: str, headers_rtl: list[str], rows: list[list[str]], col_widths: list[float], empty_msg: str):
        story.append(Paragraph(ar(heading), h2_style))
        if not rows:
            story.append(Paragraph(ar(empty_msg), sub_style))
            return
        # Reverse columns visually for RTL table reading right-to-left
        data = [[Paragraph(ar(h), hdr_style) for h in reversed(headers_rtl)]]
        for r in rows:
            data.append([Paragraph(ar(c), cell_style) for c in reversed(r)])
        tbl = Table(data, colWidths=list(reversed(col_widths)), repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, light_bg]),
            ("GRID", (0, 0), (-1, -1), 0.4, border_c),
            ("PADDING", (0, 0), (-1, -1), 4.5),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(tbl)

    # 2. Sessions
    _add_section_table(
        "2. الجدول الزمني لجلسات المحكمة",
        ["التاريخ", "الوقت", "الحالة", "ملخص القرار / الملاحظات"],
        [[str(s.get("session_date") or "-"), s.get("session_time") or "-", s.get("status") or "-", s.get("decision_summary") or s.get("follow_up_notes") or "-"] for s in sessions],
        [28 * mm, 22 * mm, 28 * mm, 100 * mm],
        "لا توجد جلسات مسجلة حتى الآن.",
    )

    # 3. Deadlines & Tasks
    _add_section_table(
        "3. المواعيد القانونية والمهام",
        ["الاستحقاق", "النوع", "الحالة", "العنوان والأساس القانوني"],
        [[str(t.get("due_date") or "-"), "موعد قانوني" if t.get("is_legal_deadline") else "مهمة", t.get("status") or "-", f"{t.get('title', '')} {('— ' + t['legal_basis_text']) if t.get('legal_basis_text') else ''}".strip()] for t in tasks],
        [28 * mm, 26 * mm, 26 * mm, 98 * mm],
        "لا توجد مهام أو مواعيد مسجلة.",
    )

    # 4. Evidence
    _add_section_table(
        "4. قائمة الأدلة وسلسلة الحيازة",
        ["النوع", "الأثر", "الحالة", "العنوان والوصف"],
        [[e.get("evidence_type") or "-", e.get("strength_assessment") or "-", e.get("status") or "-", e.get("title") or "-"] for e in evidence],
        [32 * mm, 28 * mm, 28 * mm, 90 * mm],
        "لا توجد أدلة مسجلة لهذه القضية.",
    )

    # 5. Witnesses
    _add_section_table(
        "5. قائمة الشهود",
        ["الاسم", "الصفة / العلاقة", "التواصل", "ملخص الشهادة"],
        [[w.get("full_name") or "-", w.get("role_or_relation") or "-", w.get("contact_info") or "-", w.get("statement_summary") or "-"] for w in witnesses],
        [40 * mm, 35 * mm, 33 * mm, 70 * mm],
        "لا يوجد شهود مسجلون لهذه القضية.",
    )

    # 6. Documents Index
    _add_section_table(
        "6. فهرس المستندات المؤرشفة (بصمة SHA-256)",
        ["التصنيف", "اسم الملف", "بصمة التحقق (SHA-256)"],
        [[d.get("doc_category") or "-", d.get("original_filename") or "-", (d.get("sha256_hash") or "-")[:20] + "..."] for d in documents],
        [38 * mm, 88 * mm, 52 * mm],
        "لا توجد مستندات مؤرشفة مرتبطة بهذه القضية.",
    )

    story.append(Spacer(1, 10))
    footer_note = firm.get("footer_note") or "صادر عن نظام المحامي الذكي (SMART LAWYER)"
    story.append(Paragraph(ar(footer_note), sub_style))

    doc.build(story)
    return buf.getvalue()
