import React, { useEffect, useState } from "react";
import { api } from "./services/api";
import type { AuditEntry, DashboardSummary, RoleItem, UserProfile } from "./types/api";

type Tab = "dashboard" | "users" | "audit";

export function App() {
  const [lang, setLang] = useState<"ar" | "en">("ar");
  const [initialized, setInitialized] = useState<boolean | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [tab, setTab] = useState<Tab>("dashboard");
  const [error, setError] = useState<string | null>(null);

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
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await api.login(username, password);
      setToken(res.access_token);
      setUser(res.user);
      setPassword("");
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
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !user) return;
    setError(null);
    try {
      await api.createUser(token, {
        username: newUsername,
        full_name: newFullName,
        password: newPassword,
        role_code: newRoleCode,
      });
      setNewUsername("");
      setNewFullName("");
      setNewPassword("");
      await refreshData(token, user);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  if (initialized === false) {
    return (
      <div style={{ maxWidth: 460, margin: "64px auto", fontFamily: "sans-serif", padding: 24, border: "1px solid #cbd5e1" }}>
        <h1>SMART LAWYER – التهيئة الأولية</h1>
        <p>أنشئ حساب مدير النظام المحلي لبدء استخدام البرنامج دون إنترنت.</p>
        {error && <p style={{ color: "#991b1b" }}>{error}</p>}
        <form onSubmit={handleInitialSetup} style={{ display: "grid", gap: 12 }}>
          <input placeholder="اسم المستخدم (مثال: admin)" value={username} onChange={(e) => setUsername(e.target.value)} required />
          <input placeholder="الاسم الكامل" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
          <input placeholder="اسم الفرع الرئيسي" value={branchName} onChange={(e) => setBranchName(e.target.value)} required />
          <input type="password" placeholder="كلمة مرور قوية (8 أحرف فأكثر)" value={password} onChange={(e) => setPassword(e.target.value)} required />
          <button type="submit">إنشاء مدير النظام</button>
        </form>
      </div>
    );
  }

  if (!token || !user) {
    return (
      <div style={{ maxWidth: 420, margin: "80px auto", fontFamily: "sans-serif", padding: 24, border: "1px solid #cbd5e1" }}>
        <h1>SMART LAWYER – المحامي الذكي</h1>
        <p style={{ color: "#065f46" }}>● وضع التشغيل المحلي الآمن (Offline-First)</p>
        {error && <p style={{ color: "#991b1b" }}>{error}</p>}
        <form onSubmit={handleLogin} style={{ display: "grid", gap: 12 }}>
          <input placeholder="اسم المستخدم" value={username} onChange={(e) => setUsername(e.target.value)} required />
          <input type="password" placeholder="كلمة المرور" value={password} onChange={(e) => setPassword(e.target.value)} required />
          <button type="submit">تسجيل الدخول</button>
        </form>
      </div>
    );
  }

  return (
    <div style={{ display: "grid", gridTemplateColumns: "240px 1fr", minHeight: "100vh", fontFamily: "sans-serif" }}>
      <aside style={{ background: "#0f172a", color: "#fff", padding: 20 }}>
        <h2 style={{ marginTop: 0 }}>المحامي الذكي</h2>
        <p style={{ fontSize: 13, color: "#94a3b8" }}>{user.full_name} ({user.role_name_ar})</p>
        <nav style={{ display: "grid", gap: 8, marginTop: 20 }}>
          <button onClick={() => setTab("dashboard")}>لوحة التحكم</button>
          {user.permissions.includes("users:read") && <button onClick={() => setTab("users")}>إدارة المستخدمين والصلاحيات</button>}
          {user.permissions.includes("audit:read") && <button onClick={() => setTab("audit")}>سجل التدقيق والأمان</button>}
          <button onClick={() => setLang(lang === "ar" ? "en" : "ar")}>تبديل اللغة ({lang.toUpperCase()})</button>
          <button onClick={handleLogout}>قفل / تسجيل الخروج</button>
        </nav>
      </aside>

      <main style={{ padding: 28, background: "#f8fafc" }}>
        {error && <p style={{ color: "#991b1b" }}>{error}</p>}

        {tab === "dashboard" && summary && (
          <section>
            <h1>لوحة التحكم التشغيلية (غير مالية)</h1>
            <p>الوضع: <strong>{summary.mode}</strong> | سلامة سجل التدقيق: <strong>{summary.security.audit_chain_valid ? "سليم ✓" : "تحذير!"}</strong></p>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 16 }}>
              <div><strong>المستخدمون النشطون:</strong> {summary.metrics.active_users} / {summary.metrics.total_users}</div>
              <div><strong>الفروع:</strong> {summary.metrics.total_branches}</div>
              <div><strong>الأدوار المعتمدة:</strong> {summary.metrics.configured_roles}</div>
              <div><strong>سجلات التدقيق:</strong> {summary.security.audit_entries_count}</div>
            </div>
          </section>
        )}

        {tab === "users" && (
          <section>
            <h1>إدارة المستخدمين والصلاحيات</h1>
            <form onSubmit={handleCreateUser} style={{ display: "flex", gap: 8, marginBottom: 20, flexWrap: "wrap" }}>
              <input placeholder="اسم المستخدم" value={newUsername} onChange={(e) => setNewUsername(e.target.value)} required />
              <input placeholder="الاسم الكامل" value={newFullName} onChange={(e) => setNewFullName(e.target.value)} required />
              <input type="password" placeholder="كلمة مرور مؤقتة" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} required />
              <select value={newRoleCode} onChange={(e) => setNewRoleCode(e.target.value)}>
                {roles.map((r) => <option key={r.code} value={r.code}>{r.name_ar}</option>)}
              </select>
              <button type="submit">إضافة مستخدم</button>
            </form>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead><tr><th>المستخدم</th><th>الاسم</th><th>الدور</th><th>الحالة</th><th>إجراء</th></tr></thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id}>
                    <td>{u.username}</td>
                    <td>{u.full_name}</td>
                    <td>{u.role_name_ar}</td>
                    <td>{u.is_active ? "نشط" : "موقوف"}</td>
                    <td>
                      <button onClick={() => api.toggleUserActive(token, u.id, !u.is_active).then(() => refreshData(token, user))}>
                        {u.is_active ? "إيقاف" : "تفعيل"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        {tab === "audit" && (
          <section>
            <h1>سجل التدقيق الأمني (للقراءة فقط)</h1>
            <p>نتيجة التحقق من سلسلة SHA-256: <strong>{chainValid ? "متسلسلة وسليمة 100%" : "تم اكتشاف تلاعب!"}</strong></p>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead><tr><th>#</th><th>المستخدم</th><th>العملية</th><th>الهدف</th><th>البصمة</th></tr></thead>
              <tbody>
                {auditLogs.map((a) => (
                  <tr key={a.seq_id}>
                    <td>{a.seq_id}</td>
                    <td>{a.actor_username}</td>
                    <td>{a.action_type}</td>
                    <td>{a.target_entity}</td>
                    <td style={{ fontFamily: "monospace", fontSize: 12 }}>{a.row_hash.slice(0, 16)}...</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
      </main>
    </div>
  );
}
export default App;
