from sqlalchemy import text


def _setup_admin(client):
    client.post(
        "/api/v1/auth/setup-initial-admin",
        json={
            "username": "admin_sec",
            "full_name": "مدير الأمن",
            "password": "SecAdmin#2026",
            "branch_name": "المقر الرئيسي",
        },
    )
    token = client.post(
        "/api/v1/auth/login",
        json={"username": "admin_sec", "password": "SecAdmin#2026"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_eight_roles_seeded_and_least_privilege_enforced(client):
    admin_hdr = _setup_admin(client)
    roles = client.get("/api/v1/roles", headers=admin_hdr).json()
    role_codes = {r["code"] for r in roles}
    assert role_codes == {
        "system_admin",
        "office_manager",
        "lawyer",
        "associate_lawyer",
        "legal_researcher",
        "admin_staff",
        "archivist",
        "read_only",
    }

    # Create a read-only user and a lawyer
    lawyer = client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={
            "username": "lawyer_acl",
            "full_name": "المحامي خالد",
            "password": "LawyerAcl#2026",
            "role_code": "lawyer",
        },
    ).json()

    lawyer_token = client.post(
        "/api/v1/auth/login",
        json={"username": "lawyer_acl", "password": "LawyerAcl#2026"},
    ).json()["access_token"]
    lawyer_hdr = {"Authorization": f"Bearer {lawyer_token}"}

    # Lawyer cannot access admin user management or audit logs
    assert client.get("/api/v1/users", headers=lawyer_hdr).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=lawyer_hdr).status_code == 403

    # Case-Level ACL: denied by default for unassigned case
    denied = client.get("/api/v1/cases/CASE-2026-001/access-check?action=view", headers=lawyer_hdr)
    assert denied.status_code == 403

    # Admin grants view + add_document, but NOT delete_document
    grant = client.put(
        f"/api/v1/users/{lawyer['id']}/case-access/CASE-2026-001",
        headers=admin_hdr,
        json={
            "can_view": True,
            "can_edit": True,
            "can_add_documents": True,
            "can_edit_documents": False,
            "can_delete_documents": False,
        },
    )
    assert grant.status_code == 200

    assert client.get("/api/v1/cases/CASE-2026-001/access-check?action=view", headers=lawyer_hdr).status_code == 200
    assert client.get("/api/v1/cases/CASE-2026-001/access-check?action=delete_document", headers=lawyer_hdr).status_code == 403


def test_audit_log_is_append_only_and_detects_tampering(client, db_session):
    admin_hdr = _setup_admin(client)

    # Confirm no DELETE or PUT allowed on audit logs
    assert client.delete("/api/v1/audit-logs", headers=admin_hdr).status_code == 405

    # Verify chain is valid before tampering
    verify_ok = client.get("/api/v1/audit-logs/verify", headers=admin_hdr).json()
    assert verify_ok["valid"] is True
    assert verify_ok["total_entries"] >= 2

    # Simulate malicious direct DB tampering on seq_id = 1
    db_session.execute(text("UPDATE audit_logs SET action_type = 'TAMPERED_ACTION' WHERE seq_id = 1"))
    db_session.commit()

    verify_broken = client.get("/api/v1/audit-logs/verify", headers=admin_hdr).json()
    assert verify_broken["valid"] is False
    assert verify_broken["broken_at_seq_id"] == 1
    assert verify_broken["reason"] == "row_hash_tampered"
