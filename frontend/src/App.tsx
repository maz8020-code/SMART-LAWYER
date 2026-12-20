import React, { useEffect, useState } from "react";
import { api } from "./services/api";
import { CasesPage, ClientsPage, ContractsPage, SessionsTasksPage } from "./pages/OfficeModules";
import { AnalysisAiPage, BackupsPage, DocumentsPage, LegalLibraryPage, SearchReportsPage } from "./pages/LegalAiModules";
import type { AuditEntry, DashboardSummary, RoleItem, UserProfile } from "./types/api";

type Tab =
  | "dashboard"
  | "clients"
  | "cases"
  | "sessions"
  | "contracts"
  | "documents"
  | "library"
  | "analysis"
  | "search"
  | "backups"
  | "users"
  | "audit";

export function App() {
  const [lang, setLang] = useState<"ar" | "en">("ar");
  const [initialized, setInitialized] = useState<boolean | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [tab, setTab] = useState<Tab>("dashboard");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [branchName, setBranchName] = useState("المقر الرئيسي");

  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [roles, setRoles] = useState<RoleItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditEntry[]>([]);
  const [chainValid, setChainValid] = useState<boolean | null>(null);

  const [newUsername, setNewUsername] = useState("");
  const [newFullName, setNewFullName] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRoleCode, setNewRoleCode] = useState("lawyer");

  useEffect(() => {
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    document.documentElement.lang = lang;
  }, [lang]);

  useEffect(() => {
    api.setupStatus()
      .then((res) => setInitialized(res.initialized))
      .catch((e) => setError(e.message));
  }, []);

  const refreshData = async (activeToken: string, activeUser: UserProfile) => {
    const dash = await api.dashboard(activeToken);
    setSummary(dash);
    if (activeUser.permissions.includes("users:read")) {
      const [uList, rList] = await Promise.all([api.listUsers(activeToken), api.listRoles(activeToken)]);
      setUsers(uList);
      setRoles(rList);
    }
    if (activeUser.permissions.includes("audit:read")) {
      const [logs, verify] = await Promise.all([
        api.listAuditLogs(activeToken),
        api.verifyAuditChain(activeToken),
      ]);
      setAuditLogs(logs);
      setChainValid(verify.valid);
    }
  };

  const handleInitialSetup = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.setupInitialAdmin({ username, full_name: fullName, password, branch_name: branchName });
      setInitialized(true);
      setPassword("");
      setNotice("تم إنشاء حساب مدير النظام بنجاح؛ أدخل كلمة المرور لتسجيل الدخول.");
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null); setNotice(null);
    try {
      const res = await api.login(username, password);
      setToken(res.access_token);
      setUser(res.user);
      setPassword("");
      setTab("dashboard");
      await refreshData(res.access_token, res.user);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleLogout = async () => {
    if (token) {
      await api.logout(token).catch(() => undefined);
    }
    setToken(null);
    setUser(null);
    setSummary(null);
    setNotice(null);
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !user) return;
    setError(null); setNotice(null);
    try {
      await api.createUser(token, {
        username: newUsername,
        full_name: newFullName,
        password: newPassword,
        role_code: newRoleCode,
      });
      setNewUsername(""); setNewFullName(""); setNewPassword("");
      setNotice("تمت إضافة المستخدم بنجاح.");
      await refreshData(token, user);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  if (initialized === false) {
    return (
      <div className="auth-shell">
        <div className="auth-card">
          <h1>SMART LAWYER – التهيئة الأولية</h1>
          <p className="auth-sub">أنشئ حساب مدير النظام المحلي لبدء استخدام البرنامج دون إنترنت.</p>
          {error && <div className="alert alert-err">{error}</div>}
          <form onSubmit={handleInitialSetup} className="form-stack" autoComplete="off">
            <input placeholder="اسم المستخدم (مثال: admin)" value={username} onChange={(e) => setUsername(e.target.value)} required />
            <input placeholder="الاسم الكامل" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
            <input placeholder="اسم الفرع الرئيسي" value={branchName} onChange={(e) => setBranchName(e.target.value)} required />
            <input type="password" autoComplete="new-password" placeholder="كلمة مرور قوية (8 أحرف فأكثر)" value={password} onChange={(e) => setPassword(e.target.value)} required />
            <button className="btn btn-primary" type="submit">إنشاء مدير النظام</button>
          </form>
        </div>
      </div>
    );
  }

  if (!token || !user) {
    return (
      <div className="auth-shell">
        <div className="auth-card">
          <h1>SMART LAWYER – المحامي الذكي</h1>
          <p className="auth-sub" style={{ color: "#047857", fontWeight: 600 }}>● وضع التشغيل المحلي الآمن (Offline-First v1.1.0)</p>
          {notice && <div className="alert alert-ok">{notice}</div>}
          {error && <div className="alert alert-err">{error}</div>}
          <form onSubmit={handleLogin} className="form-stack">
            <input placeholder="اسم المستخدم" value={username} onChange={(e) => setUsername(e.target.value)} required />
            <input type="password" placeholder="كلمة المرور" value={password} onChange={(e) => setPassword(e.target.value)} required />
            <button className="btn btn-primary" type="submit">تسجيل الدخول</button>
          </form>
        </div>
      </div>
    );
  }

  const hasPerm = (p: string) => user.permissions.includes(p);

  const navItems: Array<{ id: Tab; label: string; show: boolean }> = [
    { id: "dashboard", label: "لوحة التحكم", show: true },
    { id: "clients", label: "الموكلون", show: hasPerm("cases:read") || hasPerm("clients:read") || user.role_code !== "system_admin" },
    { id: "cases", label: "القضايا", show: hasPerm("cases:read") || user.role_code !== "system_admin" },
    { id: "sessions", label: "الجلسات والمهام", show: hasPerm("cases:read") || user.role_code !== "system_admin" },
    { id: "contracts", label: "العقود والتوكيلات", show: hasPerm("cases:read") || user.role_code !== "system_admin" },
    { id: "documents", label: "الأرشفة الذكية وOCR", show: hasPerm("documents:read") || user.role_code !== "system_admin" },
    { id: "library", label: "المكتبة القانونية اليمنية", show: true },
    { id: "analysis", label: "CASE LAB وMULTI-AI", show: user.role_code !== "system_admin" },
    { id: "search", label: "البحث الموحّد والتقارير", show: true },
    { id: "backups", label: "النسخ الاحتياطي المشفّر", show: hasPerm("backup:manage") },
    { id: "users", label: "إدارة المستخدمين والصلاحيات", show: hasPerm("users:read") },
    { id: "audit", label: "سجل التدقيق والأمان", show: hasPerm("audit:read") },
  ];

  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="brand-box">
          <h2 className="brand-title">المحامي الذكي</h2>
          <span className="brand-badge">SMART LAWYER v1.1.0</span>
          <div className="user-chip">{user.full_name} — {user.role_name_ar}</div>
        </div>
        {navItems.filter((n) => n.show).map((item) => (
          <button key={item.id} className={`nav-btn ${tab === item.id ? "active" : ""}`} onClick={() => setTab(item.id)}>
            {item.label}
          </button>
        ))}
        <div className="sidebar-footer">
          <button className="nav-btn" onClick={() => setLang(lang === "ar" ? "en" : "ar")}>تبديل اللغة ({lang.toUpperCase()})</button>
          <button className="btn btn-danger" onClick={handleLogout}>قفل / تسجيل الخروج</button>
        </div>
      </aside>

      <main className="main-content">
        {error && <div className="alert alert-err">{error}</div>}
        {notice && <div className="alert alert-ok">{notice}</div>}

        {tab === "dashboard" && summary && (
          <div>
            <div className="page-header">
              <h1>لوحة التحكم التشغيلية (غير مالية)</h1>
              <span className={`pill ${summary.security.audit_chain_valid ? "pill-ok" : "pill-err"}`}>
                سلسلة التدقيق SHA-256: {summary.security.audit_chain_valid ? "سليمة ✓" : "تحذير!"}
              </span>
            </div>
            <div className="kpi-grid">
              <div className="kpi-card"><div className="kpi-label">الموكلون</div><div className="kpi-value">{summary.metrics.total_clients}</div></div>
              <div className="kpi-card accent"><div className="kpi-label">القضايا النشطة</div><div className="kpi-value">{summary.metrics.cases_active}</div></div>
              <div className="kpi-card"><div className="kpi-label">الجلسات القادمة</div><div className="kpi-value">{summary.metrics.upcoming_sessions}</div></div>
              <div className="kpi-card"><div className="kpi-label">المهام المتأخرة</div><div className="kpi-value">{summary.metrics.overdue_tasks}</div></div>
              <div className="kpi-card"><div className="kpi-label">عقود تنتهي خلال 30 يوماً</div><div className="kpi-value">{summary.metrics.expiring_contracts_30d}</div></div>
              <div className="kpi-card ok"><div className="kpi-label">المستخدمون النشطون</div><div className="kpi-value">{summary.metrics.active_users} / {summary.metrics.total_users}</div></div>
            </div>
            <div className="card">
              <h2>آخر العمليات المسجّلة</h2>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>#</th><th>المستخدم</th><th>العملية</th><th>الهدف</th><th>الوقت</th></tr></thead>
                  <tbody>
                    {summary.recent_activity.map((ev) => (
                      <tr key={ev.seq_id}>
                        <td className="mono">{ev.seq_id}</td>
                        <td>{ev.actor_username || "system"}</td>
                        <td className="mono">{ev.action_type}</td>
                        <td>{ev.target_entity}</td>
                        <td className="mono">{ev.created_at}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {tab === "clients" && <ClientsPage token={token} />}
        {tab === "cases" && <CasesPage token={token} user={user} />}
        {tab === "sessions" && <SessionsTasksPage token={token} />}
        {tab === "contracts" && <ContractsPage token={token} />}
        {tab === "documents" && <DocumentsPage token={token} />}
        {tab === "library" && <LegalLibraryPage token={token} />}
        {tab === "analysis" && <AnalysisAiPage token={token} />}
        {tab === "search" && <SearchReportsPage token={token} />}
        {tab === "backups" && <BackupsPage token={token} />}

        {tab === "users" && (
          <div>
            <div className="page-header"><h1>إدارة المستخدمين والصلاحيات</h1></div>
            <div className="card">
              <h2>إضافة مستخدم جديد</h2>
              <form onSubmit={handleCreateUser} className="form-grid" autoComplete="off">
                <label className="field-label">اسم المستخدم
                  <input name="new_staff_username" autoComplete="off" value={newUsername} onChange={(e) => setNewUsername(e.target.value)} required />
                </label>
                <label className="field-label">الاسم الكامل
                  <input name="new_staff_fullname" autoComplete="off" value={newFullName} onChange={(e) => setNewFullName(e.target.value)} required />
                </label>
                <label className="field-label">كلمة مرور مؤقتة
                  <input type="password" name="new_staff_secret" autoComplete="new-password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} required />
                </label>
                <label className="field-label">الدور الوظيفي
                  <select value={newRoleCode} onChange={(e) => setNewRoleCode(e.target.value)}>
                    {roles.map((r) => <option key={r.code} value={r.code}>{r.name_ar}</option>)}
                  </select>
                </label>
                <button className="btn btn-primary" type="submit">إضافة مستخدم</button>
              </form>
            </div>
            <div className="card">
              <h2>فريق المكتب ({users.length})</h2>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>المستخدم</th><th>الاسم</th><th>الدور</th><th>الحالة</th><th>إجراء</th></tr></thead>
                  <tbody>
                    {users.map((u) => (
                      <tr key={u.id}>
                        <td className="mono">{u.username}</td>
                        <td><strong>{u.full_name}</strong></td>
                        <td>{u.role_name_ar}</td>
                        <td><span className={`pill ${u.is_active ? "pill-ok" : "pill-err"}`}>{u.is_active ? "نشط" : "موقوف"}</span></td>
                        <td>
                          <button className="btn btn-outline btn-sm" onClick={() => api.toggleUserActive(token, u.id, !u.is_active).then(() => refreshData(token, user))}>
                            {u.is_active ? "إيقاف" : "تفعيل"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {tab === "audit" && (
          <div>
            <div className="page-header">
              <h1>سجل التدقيق الأمني (للقراءة فقط)</h1>
              <span className={`pill ${chainValid ? "pill-ok" : "pill-err"}`}>
                {chainValid ? "متسلسلة وسليمة 100% (SHA-256)" : "تحذير: تم اكتشاف تلاعب!"}
              </span>
            </div>
            <div className="card">
              <div className="table-wrap">
                <table>
                  <thead><tr><th>#</th><th>المستخدم</th><th>العملية</th><th>الهدف</th><th>البصمة</th></tr></thead>
                  <tbody>
                    {auditLogs.map((a) => (
                      <tr key={a.seq_id}>
                        <td className="mono">{a.seq_id}</td>
                        <td>{a.actor_username || "system"}</td>
                        <td className="mono">{a.action_type}</td>
                        <td>{a.target_entity}</td>
                        <td className="mono">{a.row_hash.slice(0, 18)}...</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
export default App;
