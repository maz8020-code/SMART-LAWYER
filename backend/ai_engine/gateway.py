import difflib
import re
from typing import Any

DIFF_CATEGORIES = (
    "VERBAL_DIFF",
    "DETAIL_DIFF",
    "TEMPORAL_DIFF",
    "SPATIAL_DIFF",
    "POTENTIAL_CONTRADICTION",
    "POTENTIAL_MATERIAL_CONTRADICTION",
    "NEEDS_VERIFICATION",
)


class AIGatewayPolicyError(PermissionError):
    pass


class MultiAIGateway:
    """Local-first MULTI-AI Gateway with explicit external privacy gate & kill-switch (Section 24)."""

    def __init__(self) -> None:
        self.external_kill_switch: bool = True  # Blocked by default
        self.providers: dict[str, dict[str, Any]] = {
            "local_rule_engine": {
                "id": "local_rule_engine",
                "name": "المحرك القانوني المحلي الموثّق (Offline)",
                "is_external": False,
                "enabled": True,
            },
            "ollama_local": {
                "id": "ollama_local",
                "name": "Ollama المحلي (Offline LLM)",
                "is_external": False,
                "enabled": True,
            },
            "external_gemini": {
                "id": "external_gemini",
                "name": "Google Gemini API (خارجي اختياري)",
                "is_external": True,
                "enabled": False,
            },
        }

    def list_providers(self) -> dict[str, Any]:
        return {
            "external_kill_switch": self.external_kill_switch,
            "providers": list(self.providers.values()),
        }

    def set_kill_switch(self, blocked: bool) -> None:
        self.external_kill_switch = blocked

    def authorize_provider(self, provider_id: str, explicit_client_data_consent: bool) -> dict[str, Any]:
        provider = self.providers.get(provider_id)
        if not provider:
            raise ValueError(f"مزود الذكاء الاصطناعي غير معروف: {provider_id}")
        if provider["is_external"]:
            if self.external_kill_switch:
                raise AIGatewayPolicyError(
                    "الاتصال بمزودي الذكاء الاصطناعي الخارجيين معطل بالكامل (Kill-Switch مفعّل)."
                )
            if not explicit_client_data_consent:
                raise AIGatewayPolicyError(
                    "يُمنع إرسال بيانات الموكلين أو المستندات السرية إلى أي مزود خارجي دون موافقة صريحة."
                )
        return provider


gateway = MultiAIGateway()


def analyze_session_minutes_text(text: str, source_label: str) -> dict[str, Any]:
    """Structured source-anchored parser for court session minutes (Section 12)."""
    paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    dates = sorted(set(re.findall(r"\b(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b", text)))
    requests_list, decisions_list, witness_quotes, defendant_quotes, plaintiff_quotes, prosecution_reqs, followups = (
        [], [], [], [], [], [], []
    )

    for idx, para in enumerate(paragraphs, start=1):
        ref = {"source": source_label, "page_number": 1, "paragraph_ref": str(idx), "text": para}
        if any(k in para for k in ("قررت المحكمة", "قرار المحكمة", "تأجيل الجلسة", "حجز القضية")):
            decisions_list.append(ref)
        if any(k in para for k in ("طلب المدعي", "التمس", "يطلب", "طلبات")):
            requests_list.append(ref)
        if any(k in para for k in ("الشاهد", "شهد")):
            witness_quotes.append(ref)
        if any(k in para for k in ("المتهم", "المدعى عليه")):
            defendant_quotes.append(ref)
        if "المدعي" in para and "المدعى عليه" not in para:
            plaintiff_quotes.append(ref)
        if "النيابة" in para:
            prosecution_reqs.append(ref)
        if any(k in para for k in ("متابعة", "تقديم", "إحضار", "تأجيل", "مهلة")):
            followups.append(ref)

    return {
        "source_label": source_label,
        "detected_dates": dates,
        "requests": requests_list,
        "court_decisions": decisions_list,
        "witness_statements": witness_quotes,
        "defendant_statements": defendant_quotes,
        "plaintiff_statements": plaintiff_quotes,
        "prosecution_requests": prosecution_reqs,
        "follow_up_points": followups,
        "summary_note": f"تم تحليل {len(paragraphs)} فقرة مع ربط كل عنصر بالصفحة والفقرة الأصلية.",
        "verification_notice": "يخضع التحليل لمراجعة المحامي ومطابقته مع المحضر الأصلي.",
    }


def compare_two_statements(stmt_a: dict[str, Any], stmt_b: dict[str, Any]) -> dict[str, Any]:
    """Compare two statements side-by-side using the 7 approved difference categories (Section 13)."""
    text_a = stmt_a["statement_text"]
    text_b = stmt_b["statement_text"]

    dates_a = set(re.findall(r"\b(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b", text_a))
    dates_b = set(re.findall(r"\b(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b", text_b))
    nums_a = set(re.findall(r"\b\d+\b", text_a))
    nums_b = set(re.findall(r"\b\d+\b", text_b))

    similarity = round(difflib.SequenceMatcher(None, text_a, text_b).ratio(), 3)
    findings = []

    if dates_a and dates_b and dates_a != dates_b:
        findings.append({
            "category": "TEMPORAL_DIFF",
            "label_ar": "اختلاف زمني",
            "detail": f"اختلاف التواريخ المذكورة: {sorted(dates_a)} مقابل {sorted(dates_b)}",
        })

    negation_markers = ("لم ", "لا ", "أنكر", "ينفي", "ما حضر", "غير صحيح")
    has_neg_a = any(m in text_a for m in negation_markers)
    has_neg_b = any(m in text_b for m in negation_markers)
    if has_neg_a != has_neg_b:
        findings.append({
            "category": "POTENTIAL_MATERIAL_CONTRADICTION",
            "label_ar": "تناقض جوهري محتمل",
            "detail": "تباين بين الإثبات والنفي في الروايتين حول الواقعة المذكورة — يحتاج تحققاً.",
        })
    elif nums_a != nums_b:
        findings.append({
            "category": "DETAIL_DIFF",
            "label_ar": "اختلاف تفصيلي",
            "detail": f"تباين في الأرقام أو التفاصيل الكمية: {sorted(nums_a)} مقابل {sorted(nums_b)}",
        })
    elif similarity < 0.85:
        findings.append({
            "category": "VERBAL_DIFF",
            "label_ar": "اختلاف لفظي",
            "detail": "اختلاف في الصياغة اللفظية دون تعارض صريح مؤكد.",
        })

    if not findings:
        findings.append({
            "category": "NEEDS_VERIFICATION",
            "label_ar": "تطابق ظاهري (يحتاج مراجعة السياق)",
            "detail": "الروايتان متقاربتان نصياً بنسبة عالية.",
        })

    return {
        "similarity_ratio": similarity,
        "findings": findings,
        "side_by_side": {
            "statement_a": {
                "speaker": stmt_a["speaker_name"],
                "source": stmt_a["source_label"],
                "page": stmt_a["page_number"],
                "paragraph": stmt_a["paragraph_ref"],
                "text": text_a,
            },
            "statement_b": {
                "speaker": stmt_b["speaker_name"],
                "source": stmt_b["source_label"],
                "page": stmt_b["page_number"],
                "paragraph": stmt_b["paragraph_ref"],
                "text": text_b,
            },
        },
        "professional_disclaimer": "التصنيفات مساعدة ولا تصف أي اختلاف بأنه كذب أو إدانة؛ المرجع النهائي تقدير المحامي والمحكمة.",
    }


def diff_document_texts(text_v1: str, text_v2: str) -> dict[str, Any]:
    """Compare two document versions showing added and deleted paragraphs (Section 20)."""
    lines1 = [l.strip() for l in text_v1.splitlines() if l.strip()]
    lines2 = [l.strip() for l in text_v2.splitlines() if l.strip()]
    diff = list(difflib.unified_diff(lines1, lines2, lineterm=""))
    added = [l[1:] for l in diff if l.startswith("+") and not l.startswith("+++")]
    removed = [l[1:] for l in diff if l.startswith("-") and not l.startswith("---")]
    return {
        "identical": len(added) == 0 and len(removed) == 0,
        "added_paragraphs": added,
        "removed_paragraphs": removed,
        "forensic_limitation_notice": "مقارنة النصوص الرقمية أداة فحص مساعدة ولا تُعدّ بمفردها دليلاً جنائياً قاطعاً.",
    }
