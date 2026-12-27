"""Yemeni legal document templates with branded RTL Word (.docx) export."""

from __future__ import annotations

from datetime import date
import io
from typing import Any

from docx import Document as DocxDocument
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from backend.services.firm_settings_service import get_firm_logo_path, load_firm_settings

YEMENI_TEMPLATES: list[dict[str, str]] = [
    {
        "key": "claim_petition",
        "title_ar": "عريضة دعوى",
        "category": "صحيفة افتتاح دعوى",
        "description": "نموذج عريضة دعوى أمام المحاكم الابتدائية اليمنية مع سحب تلقائي لبيانات الموكل والخصم والمحكمة.",
    },
    {
        "key": "defense_memo",
        "title_ar": "مذكرة دفاع ورد على دعوى",
        "category": "مذكرة مرافعة",
        "description": "مذكرة دفاع منظمة تتضمن الدفوع الشكلية والموضوعية والطلبات الختامية وفق الإجراءات اليمنية.",
    },
    {
        "key": "appeal_brief",
        "title_ar": "لائحة استئناف",
        "category": "طعن بالاستئناف",
        "description": "لائحة طعن بالاستئناف أمام محكمة الاستئناف تشمل أسباب الاستئناف القانونية والواقعية والطلبات.",
    },
    {
        "key": "legal_notice",
        "title_ar": "إنذار عدلي رسمي",
        "category": "إنذار قبل التقاضي",
        "description": "صيغة إنذار عدلي موجه للخصم لإثبات الإعذار والمهلة القانونية قبل رفع الدعوى.",
    },
    {
        "key": "special_poa",
        "title_ar": "وكالة خاصة بالتقاضي",
        "category": "توكيل رسمي",
        "description": "صيغة وكالة خاصة في قضية محددة تبيّن صفة الموكل وحدود التفويض للمحامي.",
    },
]

_TEMPLATE_MAP = {t["key"]: t for t in YEMENI_TEMPLATES}


def list_yemeni_templates() -> list[dict[str, str]]:
    return list(YEMENI_TEMPLATES)


def _set_rtl_paragraph(paragraph) -> None:
    pPr = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    bidi.set(qn("w:val"), "1")
    pPr.append(bidi)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT


def _add_rtl_run(paragraph, text: str, *, bold: bool = False, size_pt: float = 12, color: RGBColor | None = None):
    run = paragraph.add_run(text)
    run.bold = bold
    run.font.name = "Arial"
    run.font.size = Pt(size_pt)
    if color is not None:
        run.font.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    rtl = OxmlElement("w:rtl")
    rtl.set(qn("w:val"), "1")
    rPr.append(rtl)
    return run


def _add_bottom_border(paragraph, hex_color: str = "D97706") -> None:
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "12")
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), hex_color)
    pBdr.append(bottom)
    pPr.append(pBdr)


def _set_table_rtl(table) -> None:
    tblPr = table._tbl.tblPr
    bidiVisual = OxmlElement("w:bidiVisual")
    tblPr.append(bidiVisual)


def generate_yemeni_template_docx(
    *,
    template_key: str,
    case_data: dict[str, Any] | None = None,
    client_data: dict[str, Any] | None = None,
    custom_title: str | None = None,
    facts_text: str | None = None,
    requests_text: str | None = None,
    notes_text: str | None = None,
) -> tuple[bytes, str]:
    """Generate a branded RTL Arabic Word (.docx) document for a Yemeni legal template."""
    if template_key not in _TEMPLATE_MAP:
        raise ValueError(f"القالب المطلوب غير معروف: {template_key}")

    meta = _TEMPLATE_MAP[template_key]
    firm = load_firm_settings()
    logo_path = get_firm_logo_path(firm)

    doc = DocxDocument()
    for sec in doc.sections:
        sec.top_margin = Inches(0.65)
        sec.bottom_margin = Inches(0.65)
        sec.left_margin = Inches(0.75)
        sec.right_margin = Inches(0.75)

    navy = RGBColor(0x1A, 0x36, 0x5D)
    slate = RGBColor(0x33, 0x41, 0x55)
    gold = RGBColor(0xB4, 0x53, 0x09)

    # Letterhead Header
    hdr_table = doc.add_table(rows=1, cols=2)
    hdr_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_rtl(hdr_table)
    cell_info = hdr_table.rows[0].cells[0]
    cell_logo = hdr_table.rows[0].cells[1]

    p_firm = cell_info.paragraphs[0]
    _set_rtl_paragraph(p_firm)
    _add_rtl_run(p_firm, firm.get("firm_name") or "مكتب المحاماة والاستشارات القانونية", bold=True, size_pt=15, color=navy)

    if firm.get("managing_lawyer"):
        p_mgr = cell_info.add_paragraph()
        _set_rtl_paragraph(p_mgr)
        _add_rtl_run(p_mgr, f"إدارة: {firm['managing_lawyer']}", bold=False, size_pt=10.5, color=slate)

    contact_parts = [p for p in [firm.get("address"), firm.get("phone"), f"ترخيص: {firm['license_number']}" if firm.get("license_number") else ""] if p]
    if contact_parts:
        p_c = cell_info.add_paragraph()
        _set_rtl_paragraph(p_c)
        _add_rtl_run(p_c, "  |  ".join(contact_parts), size_pt=9.5, color=slate)

    if logo_path is not None:
        try:
            p_logo = cell_logo.paragraphs[0]
            p_logo.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p_logo.add_run().add_picture(str(logo_path), width=Inches(1.1))
        except Exception:
            pass

    p_div = doc.add_paragraph()
    _add_bottom_border(p_div, "D97706")

    # Bismillah & Title
    p_bis = doc.add_paragraph()
    _set_rtl_paragraph(p_bis)
    p_bis.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _add_rtl_run(p_bis, "بسم الله الرحمن الرحيم", bold=True, size_pt=13, color=navy)

    doc_title = (custom_title or "").strip() or meta["title_ar"]
    p_title = doc.add_paragraph()
    _set_rtl_paragraph(p_title)
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _add_rtl_run(p_title, doc_title, bold=True, size_pt=16, color=gold)

    # Extract case/client fields
    c = case_data or {}
    cl = client_data or {}
    court_name = c.get("court_name") or "المحكمة المختصة"
    circuit_name = c.get("circuit_name") or ""
    case_no = c.get("court_case_number") or c.get("case_number") or "............."
    client_name = cl.get("full_name") or "............."
    client_id_no = cl.get("national_id_or_passport") or "............."
    client_addr = cl.get("address") or "............."
    opponent_name = c.get("opponent_name") or "............."
    today_str = date.today().isoformat()

    def add_line(label: str, val: str):
        p = doc.add_paragraph()
        _set_rtl_paragraph(p)
        _add_rtl_run(p, f"{label}: ", bold=True, size_pt=11.5, color=navy)
        _add_rtl_run(p, val, size_pt=11.5)

    def add_heading(text: str):
        p = doc.add_paragraph()
        _set_rtl_paragraph(p)
        _add_rtl_run(p, text, bold=True, size_pt=12.5, color=navy)

    def add_body(text: str):
        p = doc.add_paragraph()
        _set_rtl_paragraph(p)
        _add_rtl_run(p, text, size_pt=11.5)

    # Structured header block based on template
    if template_key in ("claim_petition", "defense_memo", "appeal_brief"):
        add_heading(f"فضيلة القاضي رئيس {court_name} {f'({circuit_name})' if circuit_name else ''}  المحترم")
        add_body("السلام عليكم ورحمة الله وبركاته،، وبعد:")
        add_line("مقدّم من / الموكل", f"{client_name} (هوية/جواز: {client_id_no})")
        add_line("ضد / الخصم", opponent_name)
        add_line("رقم القضية", str(case_no))
        if c.get("title"):
            add_line("موضوع القضية", c["title"])
        add_line("التاريخ", today_str)
    elif template_key == "legal_notice":
        add_line("المُنظِر (الموكل)", f"{client_name} — العنوان: {client_addr}")
        add_line("المُنظَر إليه", opponent_name)
        add_line("التاريخ", today_str)
        add_heading("الموضوع: إنذار عدلي رسمي بالإعذار والوفاء بالالتزامات القانونية")
    elif template_key == "special_poa":
        add_line("التاريخ", today_str)
        add_body(
            f"أقرّ أنا الموقع أدناه / {client_name}، حامل البطاقة/الجواز رقم ({client_id_no})، "
            f"والمقيم في ({client_addr})، وأنا بكامل أهليتي الشرعية والقانونية، بأنني قد وكّلت وأقمت مقامي "
            f"المحامي / {firm.get('managing_lawyer') or '.........................'} من {firm.get('firm_name') or 'المكتب'}، "
            f"وكالة خاصة في القضية رقم ({case_no}) المنظورة أمام {court_name} ضد ({opponent_name})."
        )

    # Facts section
    add_heading("أولاً: الوقائع والأسباب")
    default_facts = {
        "claim_petition": "تتلخص وقائع الدعوى في أن المدعى عليه قد أخلّ بالتزاماته تجاه موكلنا على النحو المبين في المستندات المرفقة بحافظة المستندات...",
        "defense_memo": "رداً على ما ورد في عريضة الدعوى، نتمسك بالدفوع الشكلية والموضوعية الثابتة بالأوراق والمستندات المرفقة...",
        "appeal_brief": "بتاريخ (..../..../....) أصدرت المحكمة الابتدائية حكمها في القضية المشار إليها، وإذ جاء الحكم مخالفاً للثابت بالأوراق وللقانون، فإننا نطعن عليه للأسباب التالية...",
        "legal_notice": "نُنذركم رسمياً بضرورة تنفيذ التزاماتكم المترتبة لصالح موكلنا خلال مهلة أقصاها (7) أيام من تاريخ تسلّم هذا الإنذار، وإلا اضطررنا لاتخاذ كافة الإجراءات القضائية...",
        "special_poa": "تشمل هذه الوكالة الخاصة حق الحضور والمرافعة وتقديم المذكرات والبينات والطعن بالاستئناف والنقض وتسلّم صور الأحكام وفقاً للقانون اليمني.",
    }
    add_body((facts_text or "").strip() or default_facts[template_key])

    # Requests section
    if template_key != "special_poa":
        add_heading("ثانياً: الطلبات الختامية")
        default_reqs = {
            "claim_petition": "1. قبول الدعوى شكلاً وموضوعاً.\n2. إلزام المدعى عليه بما ثبت في ذمته وفق المستندات والبينات.\n3. إلزامه بالمخاسير والرسوم القضائية.",
            "defense_memo": "1. قبول الدفوع الشكلية والموضوعية.\n2. رفض الدعوى لعدم قيامها على سند شرعي أو قانوني صحيح.",
            "appeal_brief": "1. قبول الاستئناف شكلاً لتقديمه ضمن الميعاد القانوني.\n2. إلغاء الحكم المستأنف والقضاء مجدداً بطلبات المستأنف.",
            "legal_notice": "الوفاء الفوري بالالتزام محل الإنذار خلال المهلة المحددة، مع احتفاظ موكلنا بكافة حقوقه القانونية.",
        }
        add_body((requests_text or "").strip() or default_reqs[template_key])

    if (notes_text or "").strip():
        add_heading("ملاحظات ومرفقات")
        add_body(notes_text.strip())

    # Signature Block
    p_sig = doc.add_paragraph()
    _set_rtl_paragraph(p_sig)
    p_sig.space_before = Pt(18)
    _add_rtl_run(p_sig, "وتفضلوا بقبول فائق الاحترام والتقدير،،", bold=True, size_pt=11.5, color=navy)

    p_sig2 = doc.add_paragraph()
    _set_rtl_paragraph(p_sig2)
    sig_label = "توقيع الموكّل" if template_key == "special_poa" else f"وكيل الموكل / {firm.get('managing_lawyer') or firm.get('firm_name') or 'المحامي'}"
    _add_rtl_run(p_sig2, f"{sig_label}\nالتوقيع: ...........................", bold=True, size_pt=11, color=slate)

    buf = io.BytesIO()
    doc.save(buf)
    safe_case = (c.get("case_number") or "draft").replace("/", "-").replace(" ", "_")
    filename = f"SMART-LAWYER-{template_key}-{safe_case}.docx"
    return buf.getvalue(), filename
