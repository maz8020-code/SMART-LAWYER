from datetime import date
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from backend.core.database import get_db
from backend.models.core import User, UserSession
from backend.models.legal_ai import LegalArticle
from backend.security.rbac import get_current_user
from backend.services.audit_service import record_audit_event

router = APIRouter(prefix="/legal-library", tags=["Yemeni Legal Library & Search"])


class LegalArticleCreate(BaseModel):
    jurisdiction_code: str = Field(default="YE", min_length=2, max_length=8)
    legislation_name: str = Field(min_length=2, max_length=255)
    legislation_type: Literal[
        "LAW", "REPUBLICAN_DECREE", "EXECUTIVE_REGULATION",
        "MINISTERIAL_DECISION", "JUDICIAL_PRINCIPLE", "VERIFIED_RULING", "PROCEDURAL_TEXT"
    ] = "LAW"
    law_number: str | None = None
    issue_year: int | None = None
    publication_date: date | None = None
    effective_date: date | None = None
    official_source: str | None = None
    article_number: str = Field(min_length=1, max_length=32)
    article_text: str = Field(min_length=5)
    consolidated_text: str | None = None
    amendments_note: str | None = None
    legal_status: Literal["IN_FORCE", "AMENDED", "REPEALED", "UNVERIFIED"] = "UNVERIFIED"
    case_type_tags: str | None = None


def _serialize_article(a: LegalArticle) -> dict:
    needs_verification = a.legal_status == "UNVERIFIED" or not a.official_source
    return {
        "id": a.id,
        "jurisdiction_code": a.jurisdiction_code,
        "legislation_name": a.legislation_name,
        "legislation_type": a.legislation_type,
        "law_number": a.law_number,
        "issue_year": a.issue_year,
        "publication_date": a.publication_date,
        "effective_date": a.effective_date,
        "official_source": a.official_source,
        "article_number": a.article_number,
        "article_text": a.article_text,
        "amendments_note": a.amendments_note,
        "legal_status": a.legal_status,
        "needs_verification": needs_verification,
        "verification_alert": "تنبيه: النص يحتاج إلى تحقق من المصدر الرسمي قبل الاستناد إليه كنص نافذ." if needs_verification else None,
    }


@router.post("/articles", status_code=status.HTTP_201_CREATED)
def add_legal_article(
    payload: LegalArticleCreate,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="غير مصرح بإضافة نصوص للمكتبة القانونية.")

    # Rule Section 15: Never mark a law IN_FORCE without an official source!
    effective_status = payload.legal_status
    if effective_status == "IN_FORCE" and not (payload.official_source and payload.official_source.strip()):
        effective_status = "UNVERIFIED"

    art = LegalArticle(
        jurisdiction_code=payload.jurisdiction_code.upper(),
        legislation_name=payload.legislation_name.strip(),
        legislation_type=payload.legislation_type,
        law_number=payload.law_number,
        issue_year=payload.issue_year,
        publication_date=payload.publication_date,
        effective_date=payload.effective_date,
        official_source=payload.official_source,
        article_number=payload.article_number.strip(),
        article_text=payload.article_text.strip(),
        consolidated_text=payload.consolidated_text,
        amendments_note=payload.amendments_note,
        legal_status=effective_status,
        case_type_tags=payload.case_type_tags,
        created_by_id=user.id,
    )
    db.add(art)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="LEGAL_ARTICLE_ADDED",
        target_entity="legal_article",
        target_id=art.id,
        details={"jurisdiction": art.jurisdiction_code, "article": art.article_number, "status": art.legal_status},
    )
    db.commit()
    db.refresh(art)
    return _serialize_article(art)


@router.get("/search")
def search_legal_library(
    q: str | None = Query(default=None),
    jurisdiction_code: str = "YE",
    article_number: str | None = None,
    legislation_name: str | None = None,
    case_type: str | None = None,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _user, _ = current
    stmt = select(LegalArticle).where(LegalArticle.jurisdiction_code == jurisdiction_code.upper())
    if article_number:
        stmt = stmt.where(LegalArticle.article_number == article_number.strip())
    if legislation_name:
        stmt = stmt.where(LegalArticle.legislation_name.ilike(f"%{legislation_name.strip()}%"))
    if case_type:
        stmt = stmt.where(LegalArticle.case_type_tags.ilike(f"%{case_type.strip()}%"))
    if q:
        like_q = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                LegalArticle.article_text.ilike(like_q),
                LegalArticle.legislation_name.ilike(like_q),
                LegalArticle.article_number.ilike(like_q),
            )
        )
    rows = db.execute(stmt.order_by(LegalArticle.legislation_name.asc(), LegalArticle.article_number.asc())).scalars().all()
    return [_serialize_article(r) for r in rows]
