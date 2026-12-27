import json
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.ai_engine.gateway import (
    AIGatewayPolicyError,
    analyze_session_minutes_text,
    compare_two_statements,
    diff_document_texts,
    gateway,
)
from backend.core.config import get_settings
from backend.core.database import get_db
from backend.models.core import User, UserSession
from backend.models.documents import Document
from backend.models.legal_ai import AIAnalysisRun, EvidenceItem, LegalArticle, LegalDraft, RecordedStatement, Witness
from backend.models.office import Case
from backend.security.rbac import assert_case_access, get_current_user, require_permission
from backend.services.audit_service import record_audit_event

router = APIRouter(tags=["Legal Analysis, CASE LAB, MULTI-AI & Legal Drafting"])


class MinutesAnalyzeRequest(BaseModel):
    case_id: str | None = None
    source_label: str
    minutes_text: str = Field(min_length=10)


class CompareStatementsRequest(BaseModel):
    statement_a_id: str
    statement_b_id: str


class IndictmentFactInput(BaseModel):
    fact: str
    legal_element: str
    evidence_ref: str | None = None
    evidence_source: str | None = None


class IndictmentAnalyzeRequest(BaseModel):
    case_id: str
    accused_name: str
    legal_text_cited: str
    items: list[IndictmentFactInput]


class SecondOpinionRequest(BaseModel):
    case_id: str
    draft_text: str = Field(min_length=10)
    cited_article_ids: list[str] = Field(default_factory=list)


class MootCourtRequest(BaseModel):
    case_id: str
    defense_argument: str = Field(min_length=10)


class DraftCreateRequest(BaseModel):
    case_id: str
    draft_type: Literal["LEGAL_MEMO", "DEFENSE_MEMO", "PLEADING", "APPEAL", "OBJECTION", "COURT_REQUEST"] = "DEFENSE_MEMO"
    title: str
    original_text: str = Field(min_length=10)
    cited_article_ids: list[str] = Field(default_factory=list)


class ExternalAICallRequest(BaseModel):
    provider_id: str
    explicit_client_data_consent: bool = False
    prompt_summary: str


class DiffDocumentsRequest(BaseModel):
    text_v1: str
    text_v2: str


@router.get("/ai/providers")
def list_ai_providers(_current: tuple[User, UserSession] = Depends(get_current_user)):
    return gateway.list_providers()


@router.post("/ai/kill-switch")
def toggle_ai_kill_switch(
    blocked: bool,
    actor: User = Depends(require_permission("ai:configure")),
    db: Session = Depends(get_db),
):
    gateway.set_kill_switch(blocked)
    record_audit_event(
        db, actor_user_id=actor.id, actor_username=actor.username,
        action_type="AI_KILL_SWITCH_UPDATED", target_entity="ai_gateway",
        details={"external_kill_switch": blocked},
    )
    db.commit()
    return {"external_kill_switch": gateway.external_kill_switch}


@router.post("/ai/check-authorization")
def check_ai_provider_authorization(
    payload: ExternalAICallRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    _user, _ = current
    try:
        provider = gateway.authorize_provider(payload.provider_id, payload.explicit_client_data_consent)
        return {"authorized": True, "provider": provider}
    except AIGatewayPolicyError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/analysis/session-minutes")
def analyze_minutes(
    payload: MinutesAnalyzeRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    result = analyze_session_minutes_text(payload.minutes_text, payload.source_label)
    db.add(
        AIAnalysisRun(
            case_id=payload.case_id,
            analysis_type="SESSION_MINUTES",
            provider_id="local_rule_engine",
            result_json=json.dumps(result, ensure_ascii=False),
            created_by_id=user.id,
        )
    )
    db.commit()
    return result


@router.post("/analysis/compare-statements")
def compare_statements(
    payload: CompareStatementsRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _user, _ = current
    a = db.execute(select(RecordedStatement).where(RecordedStatement.id == payload.statement_a_id)).scalar_one_or_none()
    b = db.execute(select(RecordedStatement).where(RecordedStatement.id == payload.statement_b_id)).scalar_one_or_none()
    if not a or not b:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="أحد الأقوال المحددة غير موجود.")
    return compare_two_statements(
        {
            "speaker_name": a.speaker_name, "source_label": a.source_label,
            "page_number": a.page_number, "paragraph_ref": a.paragraph_ref, "statement_text": a.statement_text,
        },
        {
            "speaker_name": b.speaker_name, "source_label": b.source_label,
            "page_number": b.page_number, "paragraph_ref": b.paragraph_ref, "statement_text": b.statement_text,
        },
    )


@router.post("/analysis/indictment")
def analyze_indictment(
    payload: IndictmentAnalyzeRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    """Indictment analysis table without issuing guilt/innocence verdict (Section 14)."""
    _user, _ = current
    matrix = []
    for item in payload.items:
        has_ev = bool(item.evidence_ref and item.evidence_source)
        matrix.append({
            "fact": item.fact,
            "legal_element": item.legal_element,
            "evidence": item.evidence_ref or "غير مرفق",
            "evidence_source": item.evidence_source or "يحتاج إلى تحقق",
            "notes": "مرتبط بمصدر موثق" if has_ev else "قصور محتمل: الواقعة غير مسندة بدليل موثق المصدر",
            "strengths_and_weaknesses": "نقطة قوة أولية للادعاء" if has_ev else "ثغرة محتملة لصالح الدفاع",
        })
    return {
        "case_id": payload.case_id,
        "accused_name": payload.accused_name,
        "legal_text_cited": payload.legal_text_cited,
        "mapping_table": matrix,
        "non_verdict_disclaimer": "هذا تحليل قانوني هيكلي ولا يُصدر حكماً بالإدانة أو البراءة.",
    }


@router.post("/analysis/case-lab/{case_id}")
def run_case_lab(
    case_id: str,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """CASE LAB: Defense vs Prosecution perspective grounded strictly in case records (Section 21)."""
    user, _ = current
    assert_case_access(db, user, case_id, "view")
    case = db.execute(select(Case).where(Case.id == case_id)).scalar_one_or_none()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="القضية غير موجودة.")

    evidences = db.execute(select(EvidenceItem).where(EvidenceItem.case_id == case_id)).scalars().all()
    witnesses = db.execute(select(Witness).where(Witness.case_id == case_id)).scalars().all()
    statements = db.execute(select(RecordedStatement).where(RecordedStatement.case_id == case_id)).scalars().all()
    docs = db.execute(select(Document).where(Document.case_id == case_id)).scalars().all()

    missing_info = []
    if not evidences:
        missing_info.append("لا توجد أدلة مسجلة بعد في سجل الأدلة.")
    if not witnesses:
        missing_info.append("لا يوجد شهود مسجلون في ملف القضية.")
    if not docs:
        missing_info.append("لا توجد مستندات مؤرشفة مرتبطة بالقضية.")

    comparison_table = [
        {
            "issue": "اكتمال ملف الأدلة والمستندات",
            "supporting": f"{len(evidences)} دليل مسجل، {len(docs)} مستند مؤرشف",
            "opposing": "أي نقص في سلسلة الحيازة أو غياب الأصول يضعف الحجية",
            "source": "سجل الأدلة والأرشيف المحلي",
            "confidence": "مرتفعة" if evidences and docs else "منخفضة",
            "needs_verification": len(missing_info) > 0,
        },
        {
            "issue": "اتساق أقوال الشهود والأطراف",
            "supporting": f"{len(statements)} قول موثق بالصفحة والفقرة",
            "opposing": "يجب مقارنة الروايات عبر وحدة كشف التناقضات قبل المرافعة",
            "source": "سجل الأقوال والمحاضر",
            "confidence": "متوسطة" if statements else "غير متوفرة",
            "needs_verification": True,
        },
    ]

    result = {
        "case_id": case.id,
        "case_number": case.case_number,
        "summary": f"قضية ({case.title}) أمام {case.court_name} بحالة {case.status}.",
        "counts": {"evidences": len(evidences), "witnesses": len(witnesses), "statements": len(statements), "documents": len(docs)},
        "defense_perspective": "التركيز على فحص سلامة سلسلة الحيازة، واكتشاف أي فجوات زمنية أو نقص في إسناد الوقائع.",
        "prosecution_perspective": "التركيز على ربط الأدلة المؤرشفة والأقوال المتطابقة بأركان المطالبة أو الاتهام.",
        "missing_information": missing_info,
        "comparison_table": comparison_table,
        "grounding_notice": "جميع النقاط مستندة حصراً إلى سجلات القضية الفعلية دون اختلاق أي وقائع أو أدلة.",
    }
    db.add(
        AIAnalysisRun(
            case_id=case.id,
            analysis_type="CASE_LAB",
            provider_id="local_rule_engine",
            result_json=json.dumps(result, ensure_ascii=False),
            created_by_id=user.id,
        )
    )
    db.commit()
    return result


@router.post("/analysis/second-opinion")
def second_legal_opinion(
    payload: SecondOpinionRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Independent critical review flagging unverified citations & hasty conclusions (Section 23)."""
    _user, _ = current
    critiques = []
    unverified_articles = []

    if payload.cited_article_ids:
        arts = db.execute(select(LegalArticle).where(LegalArticle.id.in_(payload.cited_article_ids))).scalars().all()
        for a in arts:
            if a.legal_status in ("UNVERIFIED", "REPEALED"):
                unverified_articles.append({"article_number": a.article_number, "legislation": a.legislation_name, "status": a.legal_status})
                critiques.append(f"تحذير حرج: الاستناد إلى المادة ({a.article_number}) من {a.legislation_name} وحالتها ({a.legal_status}).")
    else:
        critiques.append("ثغرة منهجية: لم يتم ربط المسودة بأي مواد قانونية موثقة من المكتبة القانونية.")

    if any(w in payload.draft_text for w in ("قطعاً", "بلا أدنى شك", "إدانة مؤكدة", "براءة حتمية")):
        critiques.append("استنتاج متسرع: وردت صياغات جازمة غير مسندة بحكم قضائي بات.")

    return {
        "case_id": payload.case_id,
        "independent_critique": critiques,
        "flagged_articles": unverified_articles,
        "requires_lawyer_revision": len(critiques) > 0,
    }


@router.post("/analysis/moot-court")
def moot_court_simulation(
    payload: MootCourtRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    """Training simulation of judge questions & opponent objections (Section 25)."""
    _user, _ = current
    return {
        "case_id": payload.case_id,
        "judge_questions": [
            "ما هو المستند الأصلي ورقم الصفحة اللذان يسندان هذا الدفع تحديداً؟",
            "هل النص القانوني المستشهد به نافذ ولم يطرأ عليه تعديل لاحق؟",
        ],
        "opponent_objections": [
            "الاعتراض على عمومية الدفع وطلب تحديد الصلة المباشرة بين الدليل والواقعة.",
        ],
        "training_disclaimer": "هذه محاكاة تدريبية للاستعداد للجلسة وليست توقعاً مؤكداً لقرار المحكمة.",
    }


@router.post("/documents/compare-texts")
def compare_document_versions(
    payload: DiffDocumentsRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    _user, _ = current
    return diff_document_texts(payload.text_v1, payload.text_v2)


@router.post("/drafts", status_code=status.HTTP_201_CREATED)
def create_legal_draft(
    payload: DraftCreateRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    assert_case_access(db, user, payload.case_id, "edit")
    warnings = []
    if payload.cited_article_ids:
        arts = db.execute(select(LegalArticle).where(LegalArticle.id.in_(payload.cited_article_ids))).scalars().all()
        for a in arts:
            if a.legal_status != "IN_FORCE":
                warnings.append(f"المادة {a.article_number} ({a.legislation_name}) حالتها {a.legal_status} ولا تُدرج كنص نافذ دون تحقق.")

    draft = LegalDraft(
        case_id=payload.case_id,
        draft_type=payload.draft_type,
        title=payload.title.strip(),
        original_text=payload.original_text,
        cited_sources_json=json.dumps(payload.cited_article_ids),
        review_status="PENDING_LAWYER_REVIEW",
        created_by_id=user.id,
    )
    db.add(draft)
    db.flush()
    record_audit_event(
        db, actor_user_id=user.id, actor_username=user.username,
        action_type="LEGAL_DRAFT_CREATED", target_entity="legal_draft", target_id=draft.id,
    )
    db.commit()
    return {
        "id": draft.id,
        "title": draft.title,
        "review_status": draft.review_status,
        "citation_warnings": warnings,
        "mandatory_notice": "يجب مراجعة هذه المسودة واعتمادها من المحامي قبل استخدامها أو تصديرها.",
    }
