def _init_and_login_admin(client):
    r_init = client.post(
        "/api/v1/auth/setup-initial-admin",
        json={
            "username": "sysadmin",
            "full_name": "مدير النظام الرئيسي",
            "password": "AdminPassword#2026",
            "branch_name": "فرع عدن الرئيسي",
            "branch_city": "عدن",
        },
    )
    assert r_init.status_code == 201
    r_login = client.post(
        "/api/v1/auth/login",
        json={"username": "sysadmin", "password": "AdminPassword#2026"},
    )
    assert r_login.status_code == 200
    token = r_login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_initial_setup_and_duplicate_blocked(client):
    assert client.get("/api/v1/auth/setup-status").json()["initialized"] is False
    _init_and_login_admin(client)
    assert client.get("/api/v1/auth/setup-status").json()["initialized"] is True

    dup = client.post(
        "/api/v1/auth/setup-initial-admin",
        json={
            "username": "secondadmin",
            "full_name": "محاولة ثانية",
            "password": "AnotherPassword#2026",
            "branch_name": "فرع",
        },
    )
    assert dup.status_code == 409


def test_failed_login_lockout_and_admin_reset(client):
    admin_hdr = _init_and_login_admin(client)
    r_u = client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={
            "username": "lawyer1",
            "full_name": "المحامي أحمد",
            "password": "LawyerPass#2026",
            "role_code": "lawyer",
        },
    )
    assert r_u.status_code == 201
    user_id = r_u.json()["id"]

    # 3 failed attempts trigger lockout (configured in test fixture)
    for _ in range(3):
        res = client.post("/api/v1/auth/login", json={"username": "lawyer1", "password": "WrongPassword"})
        assert res.status_code == 401

    locked = client.post("/api/v1/auth/login", json={"username": "lawyer1", "password": "LawyerPass#2026"})
    assert locked.status_code == 423

    # Admin resets password -> unlocks account
    reset = client.post(
        f"/api/v1/users/{user_id}/reset-password",
        headers=admin_hdr,
        json={"new_password": "NewLawyerPass#2026"},
    )
    assert reset.status_code == 200

    ok = client.post("/api/v1/auth/login", json={"username": "lawyer1", "password": "NewLawyerPass#2026"})
    assert ok.status_code == 200
    assert ok.json()["user"]["must_change_password"] is True


def test_user_suspension_immediately_revokes_session_and_dashboard_is_non_financial(client):
    admin_hdr = _init_and_login_admin(client)
    u = client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={
            "username": "assoc1",
            "full_name": "محامٍ مساعد",
            "password": "AssocPass#2026",
            "role_code": "associate_lawyer",
        },
    ).json()

    assoc_token = client.post(
        "/api/v1/auth/login",
        json={"username": "assoc1", "password": "AssocPass#2026"},
    ).json()["access_token"]
    assoc_hdr = {"Authorization": f"Bearer {assoc_token}"}
    assert client.get("/api/v1/auth/me", headers=assoc_hdr).status_code == 200

    # Suspend user
    sus = client.patch(f"/api/v1/users/{u['id']}", headers=admin_hdr, json={"is_active": False})
    assert sus.status_code == 200

    # Active token must now be rejected immediately
    assert client.get("/api/v1/auth/me", headers=assoc_hdr).status_code == 401

    # Dashboard must work and expose zero financial metrics
    dash = client.get("/api/v1/dashboard/summary", headers=admin_hdr)
    assert dash.status_code == 200
    body = dash.json()
    assert body["mode"] == "OFFLINE_LOCAL"
    assert body["security"]["audit_chain_valid"] is True
    for forbidden_key in ("fees", "expenses", "revenues", "invoices", "billing"):
        assert forbidden_key not in str(body).lower()
