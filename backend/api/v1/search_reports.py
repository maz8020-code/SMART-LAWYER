import csv
import io
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from backend.api.v1.cases import _authorized_case_ids
from backend.core.database import get_db
from backend.models.core import User, UserSession
from backend.models.documents import Document
from backend.models.legal_ai import EvidenceItem, LegalArticle, RecordedStatement, Witness
from backend.models.office import Case, Client, ContractOrPOA, Task
from backend.security.rbac import get_current_user, require_permission

router = APIRouter(tags=["Unified Search & Exportable Reports"])


@router.get("/search/unified")
def unified_search(
    q: str = Query(min_length=1, max_length=120),
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Unified Arabic/English search across all modules respecting RBAC & Case-Level ACL (Section 32)."""
    user, _ = current
    like_q = f"%{q.strip()}%"
    allowed_case_ids = _authorized_case_ids(db, user)

    # 1. Cases (ACL-scoped)
    c_stmt = select(Case).where(
        or_(Case.title.ilike(like_q), Case.case_number.ilike(like_q), Case.court_name.ilike(like_q), Case.opponent_name.ilike(like_q))
    )
    if allowed_case_ids is not None:
        c_stmt = c_stmt.where(Case.id.in_(allowed_case_ids)) if allowed_case_ids else c_stmt.where(False)
    cases = [
        {"id": c.id, "title": f"{c.case_number} – {c.title}", "status": c.status, "open_route": f"/cases/{c.id}"}
        for c in db.execute(c_stmt.limit(20)).scalars().all()
    ]

    # 2. Clients (restricted from legal_researcher)
    clients = []
    if user.role.code != "legal_researcher":
        cl_rows = db.execute(
            select(Client).where(
                or_(Client.full_name.ilike(like_q), Client.national_id_or_passport.ilike(like_q), Client.phone.ilike(like_q))
            ).limit(20)
        ).scalars().all()
        clients = [{"id": cl.id, "title": cl.full_name, "type": cl.client_type, "open_route": f"/clients/{cl.id}"} for cl in cl_rows]

    # 3. Documents (ACL-scoped when tied to case)
    d_stmt = select(Document).where(
        or_(Document.original_filename.ilike(like_q), Document.keywords.ilike(like_q), Document.ocr_text.ilike(like_q))
    )
    if allowed_case_ids is not None:
        d_stmt = d_stmt.where(or_(Document.case_id.is_(None), Document.case_id.in_(allowed_case_ids))) if allowed_case_ids else d_stmt.where(Document.case_id.is_(None))
    documents = [
        {"id": d.id, "title": d.original_filename, "category": d.doc_category, "open_route": f"/documents/{d.id}"}
        for d in db.execute(d_stmt.limit(20)).scalars().all()
    ]

    # 4. Legal Library
    articles = [
        {"id": a.id, "title": f"{a.legislation_name} – المادة {a.article_number}", "status": a.legal_status, "open_route": f"/legal-library/{a.id}"}
        for a in db.execute(
            select(LegalArticle).where(
                or_(LegalArticle.legislation_name.ilike(like_q), LegalArticle.article_text.ilike(like_q), LegalArticle.article_number.ilike(like_q))
            ).limit(20)
        ).scalars().all()
    ]

    # 5. Contracts & POAs
    contracts = [
        {"id": ct.id, "title": ct.title, "type": ct.record_type, "open_route": f"/contracts/{ct.id}"}
        for ct in db.execute(
            select(ContractOrPOA).where(
                or_(ContractOrPOA.title.ilike(like_q), ContractOrPOA.obligations_text.ilike(like_q), ContractOrPOA.terms_text.ilike(like_q))
            ).limit(20)
        ).scalars().all()
    ]

    # 6. Witnesses, Statements, Evidence & Tasks (ACL-scoped)
    w_stmt = select(Witness).where(or_(Witness.full_name.ilike(like_q), Witness.notes.ilike(like_q)))
    s_stmt = select(RecordedStatement).where(or_(RecordedStatement.statement_text.ilike(like_q), RecordedStatement.speaker_name.ilike(like_q)))
    e_stmt = select(EvidenceItem).where(or_(EvidenceItem.evidence_code.ilike(like_q), EvidenceItem.description.ilike(like_q)))
    t_stmt = select(Task).where(or_(Task.title.ilike(like_q), Task.description.ilike(like_q)))
    if allowed_case_ids is not None:
        if allowed_case_ids:
            w_stmt = w_stmt.where(Witness.case_id.in_(allowed_case_ids))
            s_stmt = s_stmt.where(RecordedStatement.case_id.in_(allowed_case_ids))
            e_stmt = e_stmt.where(EvidenceItem.case_id.in_(allowed_case_ids))
            t_stmt = t_stmt.where(or_(Task.case_id.is_(None), Task.case_id.in_(allowed_case_ids)))
        else:
            w_stmt = w_stmt.where(False)
            s_stmt = s_stmt.where(False)
            e_stmt = e_stmt.where(False)
            t_stmt = t_stmt.where(Task.assigned_to_id == user.id)

    witnesses = [{"id": w.id, "title": w.full_name, "open_route": f"/witnesses/{w.id}"} for w in db.execute(w_stmt.limit(15)).scalars().all()]
    statements = [{"id": s.id, "title": f"{s.speaker_name} ({s.source_label} ص {s.page_number})", "open_route": f"/statements/{s.id}"} for s in db.execute(s_stmt.limit(15)).scalars().all()]
    evidences = [{"id": e.id, "title": f"{e.evidence_code} – {e.evidence_type}", "open_route": f"/evidence/{e.id}"} for e in db.execute(e_stmt.limit(15)).scalars().all()]
    tasks = [{"id": t.id, "title": t.title, "status": t.status, "open_route": f"/tasks/{t.id}"} for t in db.execute(t_stmt.limit(15)).scalars().all()]

    total_hits = sum(len(x) for x in (cases, clients, documents, articles, contracts, witnesses, statements, evidences, tasks))
    return {
        "query": q,
        "total_hits": total_hits,
        "results": {
            "cases": cases,
            "clients": clients,
            "documents": documents,
            "legal_articles": articles,
            "contracts": contracts,
            "witnesses": witnesses,
            "statements": statements,
            "evidences": evidences,
            "tasks": tasks,
        },
    }


@router.get("/reports/cases")
def export_cases_report(
    export_format: str = Query(default="json", pattern="^(json|csv|html)$"),
    status_filter: str | None = None,
    case_type: str | None = None,
    court_name: str | None = None,
    _actor: User = Depends(require_permission("dashboard:view")),
    db: Session = Depends(get_db),
):
    """Filterable, exportable & printable non-financial cases report (Section 31)."""
    stmt = select(Case).order_by(Case.created_at.desc())
    if status_filter:
        stmt = stmt.where(Case.status == status_filter)
    if case_type:
        stmt = stmt.where(Case.case_type == case_type)
    if court_name:
        stmt = stmt.where(Case.court_name.ilike(f"%{court_name}%"))

    rows = db.execute(stmt).scalars().all()
    records = [
        {
            "case_number": c.case_number,
            "title": c.title,
            "case_type": c.case_type,
            "court_name": c.court_name,
            "status": c.status,
            "confidentiality_level": c.confidentiality_level,
            "filing_date": str(c.filing_date or ""),
            "next_session_date": str(c.next_session_date or ""),
        }
        for c in rows
    ]

    if export_format == "csv":
        buf = io.StringIO()
        buf.write("\ufeff")  # UTF-8 BOM for Arabic Excel compatibility
        writer = csv.DictWriter(buf, fieldnames=list(records[0].keys()) if records else ["case_number", "title", "case_type", "court_name", "status"])
        writer.writeheader()
        writer.writerows(records)
        return Response(content=buf.getvalue(), media_type="text/csv; charset=utf-8")

    if export_format == "html":
        trs = "".join(
            f"<tr><td>{r['case_number']}</td><td>{r['title']}</td><td>{r['case_type']}</td><td>{r['court_name']}</td><td>{r['status']}</td></tr>"
            for r in records
        )
        html = f"<!DOCTYPE html><html lang='ar' dir='rtl'><head><meta charset='utf-8'><title>تقرير القضايا</title></head><body><h1>تقرير القضايا – SMART LAWYER (غير مالي)</h1><table border='1' cellpadding='6'><thead><tr><th>رقم القضية</th><th>العنوان</th><th>النوع</th><th>المحكمة</th><th>الحالة</th></tr></thead><tbody>{trs}</tbody></table></body></html>"
        return Response(content=html, media_type="text/html; charset=utf-8")

    return {"financial_data_excluded": True, "count": len(records), "records": records}
