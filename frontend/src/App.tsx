import React, { useEffect, useState } from "react";
import { api } from "./services/api";
import { CasesPage, ClientsPage, ContractsPage, SessionsTasksPage } from "./pages/OfficeModules";
import { AnalysisAiPage, BackupsPage, DocumentsPage, LegalLibraryPage, SearchReportsPage } from "./pages/LegalAiModules";
import { CourtCalendarPage, FirmSettingsPage, LegalTemplatesPage } from "./pages/V18Modules";
import { LanQrCode } from "./components/LanQrCode";
import { DeadlinesAndTimelinePage, ProductivityReportsPage, ToolkitAndCustomTemplatesPage } from "./pages/V19Modules";
import { ConflictAndReadinessPage, FinanceManagementPage, OperationsRoomPage } from "./pages/V20Modules";
import { V21EnhancementsPage } from "./pages/V21Modules";
import type { AuditEntry, CaseAclGrant, StorageInfo, CaseCatalogItem, DashboardSummary, RoleItem, UserProfile } from "./types/api";

type Tab =
  | "dashboard"
  | "clients"
  | "cases"
  | "sessions"
  | "calendar"
  | "templates"
  | "deadlines"
  | "toolkit"
  | "productivity"
  | "ops_room"
  | "conflicts"
  | "finance"
  | "ops_v21"
  | "settings"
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
  const [resetTarget, setResetTarget] = useState<UserProfile | null>(null);
  const [resetPwd, setResetPwd] = useState("");
  const [userNotice, setUserNotice] = useState<string | null>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [darkMode, setDarkMode] = useState(() => localStorage.getItem("sl_dark") === "1");
  const [quickSearchOpen, setQuickSearchOpen] = useState(false);
  const [quickQuery, setQuickQuery] = useState("");
  const [quickHits, setQuickHits] = useState<any>(null);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setQuickSearchOpen((v) => !v); }
      if (e.key === "Escape") setQuickSearchOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const [netInfo, setNetInfo] = useState<{ lan_enabled: boolean; lan_urls: string[]; local_url: string; port: number; note_ar: string } | null>(null);
  const [copiedUrl, setCopiedUrl] = useState<string | null>(null);
  const [storageInfo, setStorageInfo] = useState<StorageInfo | null>(null);
  const [proactiveAlerts, setProactiveAlerts] = useState<{ total_alerts: number; sessions_48h: any[]; upcoming_deadlines: any[]; expiring_poas: any[] } | null>(null);
  const [privacyShield, setPrivacyShield] = useState(false);
  const [aclGrants, setAclGrants] = useState<CaseAclGrant[]>([]);
  const [casesCatalog, setCasesCatalog] = useState<CaseCatalogItem[]>([]);
  const [aclUserId, setAclUserId] = useState("");
  const [aclCaseId, setAclCaseId] = useState("");
  const [aclCanView, setAclCanView] = useState(true);
  const [aclCanEdit, setAclCanEdit] = useState(false);
  const [aclCanAddDocs, setAclCanAddDocs] = useState(false);
  const [aclCanEditDocs, setAclCanEditDocs] = useState(false);
  const [aclCanDelDocs, setAclCanDelDocs] = useState(false);

  const isReadOnly = user?.role_code === "read_only";

  useEffect(() => {
    if (!isReadOnly) {
      document.body.classList.remove("read-only-protected");
      setPrivacyShield(false);
      return;
    }
    document.body.classList.add("read-only-protected");

    const blockKey = (e: KeyboardEvent) => {
      const k = e.key.toLowerCase();
      if (
        e.key === "PrintScreen" ||
        ((e.ctrlKey || e.metaKey) && (k === "p" || k === "s" || k === "c" || k === "u"))
      ) {
        e.preventDefault();
        e.stopPropagation();
        if (e.key === "PrintScreen") {
          setPrivacyShield(true);
          setTimeout(() => setPrivacyShield(false), 3000);
        }
      }
    };
    const blockEvent = (e: Event) => {
      e.preventDefault();
    };
    const onBlur = () => setPrivacyShield(true);
    const onFocus = () => setPrivacyShield(false);
    const onVis = () => setPrivacyShield(document.hidden);

    window.addEventListener("keydown", blockKey, true);
    window.addEventListener("keyup", blockKey, true);
    window.addEventListener("contextmenu", blockEvent, true);
    window.addEventListener("copy", blockEvent, true);
    window.addEventListener("blur", onBlur);
    const observer = new MutationObserver(() => {
      const wm = document.querySelector(".ro-watermark") as HTMLElement | null;
      if (!wm) {
        setPrivacyShield(true);
        return;
      }
      const cs = window.getComputedStyle(wm);
      if (cs.display === "none" || cs.visibility === "hidden" || Number(cs.opacity) < 0.05) {
        setPrivacyShield(true);
      }
    });
    observer.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["style", "class", "hidden"] });
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onVis);

    return () => {
      document.body.classList.remove("read-only-protected");
      window.removeEventListener("keydown", blockKey, true);
      window.removeEventListener("keyup", blockKey, true);
      window.removeEventListener("contextmenu", blockEvent, true);
      window.removeEventListener("copy", blockEvent, true);
      observer.disconnect();
      window.removeEventListener("blur", onBlur);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onVis);
    };
  }, [isReadOnly]);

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
    const [dash, ni, si] = await Promise.all([
      api.dashboard(activeToken),
      api.networkInfo().catch(() => null),
      api.getStorageInfo(activeToken).catch(() => null),
    ]);
    setSummary(dash);
    if (ni) setNetInfo(ni);
    if (si) setStorageInfo(si);
    api.getProactiveAlerts(activeToken).then(setProactiveAlerts).catch(() => {});
    if (activeUser.permissions.includes("users:read")) {
      const [uList, rList] = await Promise.all([api.listUsers(activeToken), api.listRoles(activeToken)]);
      setUsers(uList);
      setRoles(rList);
      if (activeUser.permissions.includes("users:manage")) {
        const [grants, cat] = await Promise.all([
          api.listCaseAclGrants(activeToken).catch(() => []),
          api.listCasesCatalog(activeToken).catch(() => []),
        ]);
        setAclGrants(grants);
        setCasesCatalog(cat);
      }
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

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !user || !resetTarget) return;
    setError(null);
    setUserNotice(null);
    try {
      await api.resetUserPassword(token, resetTarget.id, resetPwd);
      setUserNotice(`تمت إعادة تعيين كلمة المرور وفك قفل الحساب "${resetTarget.username}" بنجاح.`);
      setResetTarget(null);
      setResetPwd("");
      await refreshData(token, user);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const handleDeleteUser = async (target: UserProfile) => {
    if (!token || !user) return;
    if (!window.confirm(`هل أنت متأكد من إزالة المستخدم "${target.full_name}" (${target.username})؟`)) return;
    setError(null);
    setUserNotice(null);
    try {
      await api.deleteUser(token, target.id);
      setUserNotice(`تمت إزالة المستخدم "${target.username}" بنجاح.`);
      if (resetTarget?.id === target.id) setResetTarget(null);
      await refreshData(token, user);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const handleGrantCaseAcl = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !user || !aclUserId || !aclCaseId) {
      setError("يرجى اختيار المستخدم والقضية أولاً.");
      return;
    }
    setError(null);
    setUserNotice(null);
    const targetUser = users.find((x) => x.id === aclUserId);
    const targetReadOnly = targetUser?.role_code === "read_only";
    try {
      await api.grantCaseAcl(token, aclUserId, aclCaseId, {
        can_view: aclCanView,
        can_edit: targetReadOnly ? false : aclCanEdit,
        can_add_documents: targetReadOnly ? false : aclCanAddDocs,
        can_edit_documents: targetReadOnly ? false : aclCanEditDocs,
        can_delete_documents: targetReadOnly ? false : aclCanDelDocs,
      });
      setUserNotice("تم حفظ صلاحية الوصول للقضية والملفات بنجاح.");
      await refreshData(token, user);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleRevokeCaseAcl = async (uId: string, cId: string) => {
    if (!token || !user) return;
    setError(null);
    setUserNotice(null);
    try {
      await api.revokeCaseAcl(token, uId, cId);
      setUserNotice("تم سحب صلاحية الوصول للقضية بنجاح.");
      await refreshData(token, user);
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
          {isReadOnly && (
          <div className="ro-banner">
            🔒 وضع القراءة فقط: يمكنك الاطلاع على القضايا والملفات المصرّح لك بها فقط؛ الإضافة والتعديل والحذف والتحميل والطباعة والنسخ محظورة على هذا الحساب.
          </div>
        )}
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
          <p className="auth-sub" style={{ color: "#047857", fontWeight: 600 }}>● وضع التشغيل المحلي الآمن (Offline-First v2.1.0)</p>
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
    { id: "calendar", label: "تقويم الجلسات والتنبيهات", show: true },
    { id: "templates", label: "قوالب المذكرات وملف القضية", show: true },
    { id: "deadlines", label: "مواعيد الطعن والخط الزمني الهجري", show: true },
    { id: "toolkit", label: "قوالب المكتب وأدوات PDF", show: true },
    { id: "productivity", label: "تقارير الأداء وجدار الحماية", show: true },
    { id: "ops_room", label: "غرفة العمليات والموجز الصباحي", show: true },
    { id: "conflicts", label: "تعارض المصالح وجاهزية القضية", show: true },
    { id: "finance", label: "النظام المالي والشراكة", show: user.role_code === "system_admin" || user.role_code === "office_manager" || user.role_code === "accountant" },
    { id: "ops_v21", label: "إضافات v2.1: التنبيهات والسندات والسلة", show: user.role_code !== "read_only" },
    { id: "contracts", label: "العقود والتوكيلات", show: hasPerm("cases:read") || user.role_code !== "system_admin" },
    { id: "documents", label: "الأرشفة الذكية وOCR", show: hasPerm("documents:read") || user.role_code !== "system_admin" },
    { id: "library", label: "المكتبة القانونية اليمنية", show: true },
    { id: "analysis", label: "CASE LAB وMULTI-AI", show: user.role_code !== "system_admin" && user.role_code !== "read_only" },
    { id: "search", label: "البحث الموحّد والتقارير", show: true },
    { id: "backups", label: "النسخ الاحتياطي المشفّر", show: hasPerm("backup:manage") },
    { id: "settings", label: "هوية المكتب وHTTPS والنسخ التلقائي", show: user.role_code === "system_admin" || user.role_code === "office_manager" || hasPerm("backup:manage") },
    { id: "users", label: "إدارة المستخدمين والصلاحيات", show: hasPerm("users:read") },
    { id: "audit", label: "سجل التدقيق والأمان", show: hasPerm("audit:read") },
  ];

  return (
    <div>
      {isReadOnly && (
        <div className="ro-watermark" aria-hidden="true">
          {Array.from({ length: 9 }).map((_, idx) => (
            <span key={idx}>{user.full_name} ({user.username}) — قراءة فقط</span>
          ))}
        </div>
      )}
      {isReadOnly && privacyShield && (
        <div className="ro-privacy-shield" onClick={() => setPrivacyShield(false)}>
          <h2>تم إخفاء المحتوى مؤقتاً للحماية</h2>
          <p>حساب القراءة فقط محمي ضد النسخ والطباعة والتقاط الشاشة. انقر هنا للعودة إلى نافذة البرنامج.</p>
        </div>
      )}
      <header className="mobile-topbar">
        <button type="button" className="mobile-menu-btn" onClick={() => setMobileMenuOpen((v) => !v)}>
          {mobileMenuOpen ? "✕ إغلاق" : "☰ القائمة"}
        </button>
        <strong>المحامي الذكي</strong>
        <span style={{ fontSize: 12, color: "#cbd5e1" }}>{user.full_name}</span>
      </header>
      <div className={`sidebar-backdrop ${mobileMenuOpen ? "mobile-open" : ""}`} onClick={() => setMobileMenuOpen(false)}></div>
      <div className={`app-layout ${darkMode ? "sl-dark" : ""}`}>
      <aside className={`sidebar ${mobileMenuOpen ? "mobile-open" : ""}`}>
        <div className="brand-box">
          <h2 className="brand-title">المحامي الذكي</h2>
          <span className="brand-badge">SMART LAWYER v2.0.0</span>
          <div className="user-chip">{user.full_name} — {user.role_name_ar}</div>
        </div>
        {navItems.filter((n) => n.show).map((item) => (
          <button key={item.id} className={`nav-btn ${tab === item.id ? "active" : ""}`} onClick={() => { setTab(item.id); setMobileMenuOpen(false); }}>
            {item.label}
          </button>
        ))}
        <div className="sidebar-footer">
          <button className="nav-btn" onClick={() => setQuickSearchOpen(true)}>بحث سريع (Ctrl+K)</button>
          <button className="nav-btn" onClick={() => { const next = !darkMode; setDarkMode(next); localStorage.setItem("sl_dark", next ? "1" : "0"); }}>{darkMode ? "الوضع النهاري ☀" : "الوضع الليلي ☾"}</button>
          <button className="nav-btn" onClick={() => setLang(lang === "ar" ? "en" : "ar")}>تبديل اللغة ({lang.toUpperCase()})</button>
          <button className="btn btn-danger" onClick={handleLogout}>قفل / تسجيل الخروج</button>
        </div>
      </aside>

      <main className="main-content">
        {error && <div className="alert alert-err">{error}</div>}
        {notice && <div className="alert alert-ok">{notice}</div>}

                {proactiveAlerts && proactiveAlerts.total_alerts > 0 && (
          <div className="alert" style={{ background: "#fffbeb", border: "1px solid #f59e0b", color: "#92400e", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 12 }}>
            <div>
              <strong>تنبيهات استباقية فورية ({proactiveAlerts.total_alerts}):</strong>{" "}
              {proactiveAlerts.sessions_48h.length > 0 && <span>جلسات خلال 48 ساعة: <strong>{proactiveAlerts.sessions_48h.length}</strong> | </span>}
              {proactiveAlerts.upcoming_deadlines.length > 0 && <span>مواعيد طعن/قانونية: <strong>{proactiveAlerts.upcoming_deadlines.length}</strong> | </span>}
              {proactiveAlerts.expiring_poas.length > 0 && <span>وكالات قريبة الانتهاء: <strong>{proactiveAlerts.expiring_poas.length}</strong></span>}
            </div>
            <button type="button" className="btn btn-sm btn-primary" onClick={() => setTab("calendar")}>فتح تقويم الجلسات</button>
          </div>
        )}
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
            {storageInfo && (
              <div
                className="card"
                style={{
                  borderInlineStart: storageInfo.on_system_drive ? "4px solid #b45309" : "4px solid #047857",
                }}
              >
                <h2>مسار الحفظ الآمن (حماية من فرمتة ويندوز)</h2>
                <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10, fontSize: 13.5 }}>
                  {storageInfo.on_system_drive ? (
                    <span className="pill warn">⚠️ البيانات على قرص ويندوز ({storageInfo.system_drive})</span>
                  ) : (
                    <span className="pill ok">✓ القضايا والملفات والقوانين محفوظة خارج قرص ويندوز ({storageInfo.system_drive || "C:"})</span>
                  )}
                  <span className="mono" style={{ fontWeight: 700, color: "#1a365d" }}>{storageInfo.data_root}</span>
                  {hasPerm("backup:manage") && (
                    <button type="button" className="btn btn-outline btn-sm" onClick={() => setTab("backups")}>
                      تغيير القرص / النسخ الاحتياطي
                    </button>
                  )}
                </div>
              </div>
            )}
            {netInfo && (
              <div className="card" style={{ borderInlineStart: "4px solid #047857" }}>
                <h2>رابط دخول أجهزة المكتب والجوالات (الشبكة المحلية LAN)</h2>
                <p style={{ margin: "0 0 8px", fontSize: 13.5, color: "#475569" }}>{netInfo.note_ar}</p>
                {netInfo.lan_urls.length > 0 ? (
                  netInfo.lan_urls.map((u) => (
                    <div
                      key={u}
                      className="lan-url-box"
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        gap: 16,
                        flexWrap: "wrap",
                        padding: 12,
                      }}
                    >
                      <div style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
                        <LanQrCode value={u} size={140} />
                        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                          <span className="mono" style={{ fontSize: 16, fontWeight: 700, color: "#1a365d" }}>{u}</span>
                          <span style={{ fontSize: 13, color: "#047857", fontWeight: 600 }}>
                            امسح رمز QR من تطبيق «المحامي الذكي» أو كاميرا هاتفك للاتصال التلقائي فوراً بدون إدخال يدوي.
                          </span>
                          <div>
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              onClick={() => {
                                navigator.clipboard?.writeText(u).catch(() => {});
                                setCopiedUrl(u);
                                setTimeout(() => setCopiedUrl(null), 2500);
                              }}
                            >
                              {copiedUrl === u ? "✓ تم النسخ" : "نسخ الرابط"}
                            </button>
                          </div>
                        </div>
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="lan-url-box">
                    <span className="mono">{netInfo.local_url}</span>
                    <span style={{ fontSize: 12.5, color: "#64748b" }}>(تأكد من اتصال الجهاز بشبكة الواي فاي/المكتب ليظهر عنوان IP المحلي)</span>
                  </div>
                )}
                <div style={{ fontSize: 12, color: "#64748b", marginTop: 8 }}>
                  ملاحظة: إذا منع جدار حماية Windows اتصال الأجهزة الأخرى، شغّل ملف <span className="mono">scripts\enable_office_lan_firewall.ps1</span> كمسؤول مرة واحدة فقط.
                </div>
              </div>
            )}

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

        {tab === "clients" && <ClientsPage token={token} readOnly={isReadOnly} />}
        {tab === "cases" && <CasesPage token={token} user={user} readOnly={isReadOnly} />}
        {tab === "sessions" && <SessionsTasksPage token={token} readOnly={isReadOnly} />}
        {tab === "calendar" && <CourtCalendarPage token={token} user={user} />}
        {tab === "templates" && <LegalTemplatesPage token={token} user={user} />}
        {tab === "deadlines" && <DeadlinesAndTimelinePage token={token} user={user} />}
        {tab === "toolkit" && <ToolkitAndCustomTemplatesPage token={token} user={user} />}
        {tab === "productivity" && <ProductivityReportsPage token={token} />}
        {tab === "ops_room" && <OperationsRoomPage token={token} user={user} />}
        {tab === "conflicts" && <ConflictAndReadinessPage token={token} user={user} />}
        {tab === "finance" && <FinanceManagementPage token={token} user={user} />}
        {tab === "ops_v21" && <V21EnhancementsPage token={token} user={user} />}
        {tab === "contracts" && <ContractsPage token={token} readOnly={isReadOnly} />}
        {tab === "documents" && <DocumentsPage token={token} readOnly={isReadOnly} />}
        {tab === "library" && <LegalLibraryPage token={token} readOnly={isReadOnly} />}
        {tab === "analysis" && <AnalysisAiPage token={token} />}
        {tab === "search" && <SearchReportsPage token={token} readOnly={isReadOnly} />}
        {tab === "backups" && <BackupsPage token={token} />}
        {tab === "settings" && <FirmSettingsPage token={token} user={user} />}

        {tab === "users" && (
          <div>
            <div className="page-header"><h1>إدارة المستخدمين والصلاحيات</h1></div>
            {userNotice && <div className="alert alert-ok">{userNotice}</div>}
            <div className="card">
              <h2>إضافة مستخدم جديد</h2>
              <form onSubmit={handleCreateUser} className="form-grid" autoComplete="off">
                <label className="field-label">اسم المستخدم (يُستخدم لتسجيل الدخول)
                  <input
                    name="new_staff_username"
                    autoComplete="off"
                    placeholder="مثال: lawyer1 أو office_manager"
                    value={newUsername}
                    onChange={(e) => setNewUsername(e.target.value)}
                    required
                  />
                </label>
                <label className="field-label">الاسم الكامل
                  <input
                    name="new_staff_fullname"
                    autoComplete="off"
                    placeholder="مثال: محمد سعيد"
                    value={newFullName}
                    onChange={(e) => setNewFullName(e.target.value)}
                    required
                  />
                </label>
                <label className="field-label">كلمة مرور مؤقتة (8 أحرف فأكثر)
                  <input
                    type="password"
                    name="new_staff_secret"
                    autoComplete="new-password"
                    minLength={8}
                    placeholder="8 أحرف على الأقل"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    required
                  />
                </label>
                <label className="field-label">الدور الوظيفي
                  <select value={newRoleCode} onChange={(e) => setNewRoleCode(e.target.value)}>
                    {roles.map((r) => <option key={r.code} value={r.code}>{r.name_ar}</option>)}
                  </select>
                </label>
                <button className="btn btn-primary" type="submit">إضافة مستخدم</button>
              </form>
            </div>

            {resetTarget && (
              <div className="card" style={{ border: "1px solid #d97706", background: "#fffbeb" }}>
                <h2>إعادة تعيين كلمة المرور وفك القفل: {resetTarget.full_name} ({resetTarget.username})</h2>
                <form onSubmit={handleResetPassword} className="form-grid" autoComplete="off">
                  <label className="field-label">كلمة المرور الجديدة (8 أحرف على الأقل)
                    <input
                      type="password"
                      name="reset_staff_secret"
                      autoComplete="new-password"
                      minLength={8}
                      value={resetPwd}
                      onChange={(e) => setResetPwd(e.target.value)}
                      required
                    />
                  </label>
                  <div className="row-actions" style={{ alignItems: "flex-end" }}>
                    <button className="btn btn-primary" type="submit">حفظ وفك القفل</button>
                    <button
                      type="button"
                      className="btn btn-outline"
                      onClick={() => { setResetTarget(null); setResetPwd(""); }}
                    >
                      إلغاء
                    </button>
                  </div>
                </form>
              </div>
            )}

            <div className="card">
              <h2>فريق المكتب ({users.length})</h2>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>اسم الدخول (المستخدم)</th><th>الاسم الكامل</th><th>الدور</th><th>الحالة</th><th>إجراءات</th></tr></thead>
                  <tbody>
                    {users.map((u) => (
                      <tr key={u.id}>
                        <td className="mono">{u.username}</td>
                        <td><strong>{u.full_name}</strong></td>
                        <td>{u.role_name_ar}</td>
                        <td><span className={`pill ${u.is_active ? "pill-ok" : "pill-err"}`}>{u.is_active ? "نشط" : "موقوف"}</span></td>
                        <td>
                          <div className="row-actions">
                            <button
                              type="button"
                              className="btn btn-outline btn-sm"
                              onClick={() => { setResetTarget(u); setResetPwd(""); setUserNotice(null); setError(null); }}
                            >
                              تعيين كلمة المرور / فك القفل
                            </button>
                            {u.id !== user.id && (
                              <>
                                <button
                                  type="button"
                                  className="btn btn-outline btn-sm"
                                  onClick={() => api.toggleUserActive(token, u.id, !u.is_active).then(() => { setUserNotice(`تم تحديث حالة "${u.username}".`); return refreshData(token, user); }).catch((e) => setError(e.message))}
                                >
                                  {u.is_active ? "إيقاف" : "تفعيل"}
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-danger btn-sm"
                                  onClick={() => handleDeleteUser(u)}
                                >
                                  إزالة
                                </button>
                              </>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {hasPerm("users:manage") && (
              <div className="card" style={{ borderInlineStart: "4px solid #1a365d" }}>
                <h2>تحديد صلاحيات دخول القضايا والملفات (Case-Level ACL)</h2>
                <p style={{ margin: "0 0 12px", fontSize: 13, color: "#475569" }}>
                  حدّد بالضبط أي مستخدم يُسمح له بدخول قضية معيّنة والاطلاع على ملفاتها (مثلاً: السماح لمستخدم محدد بدخول «قضية أحمد» فقط).
                </p>
                <form onSubmit={handleGrantCaseAcl}>
                  <div className="form-grid">
                    <label className="field-label">
                      المستخدم
                      <select value={aclUserId} onChange={(e) => setAclUserId(e.target.value)} required>
                        <option value="">— اختر المستخدم —</option>
                        {users.filter((u) => u.role_code !== "system_admin" && u.role_code !== "office_manager").map((u) => (
                          <option key={u.id} value={u.id}>{u.full_name} ({u.username}) — {u.role_name_ar}</option>
                        ))}
                      </select>
                    </label>
                    <label className="field-label">
                      القضية
                      <select value={aclCaseId} onChange={(e) => setAclCaseId(e.target.value)} required>
                        <option value="">— اختر القضية —</option>
                        {casesCatalog.map((c) => (
                          <option key={c.id} value={c.id}>{c.case_number} — {c.title}</option>
                        ))}
                      </select>
                    </label>
                  </div>

                  {(() => {
                    const selUser = users.find((u) => u.id === aclUserId);
                    const selIsRo = selUser?.role_code === "read_only";
                    return (
                      <div style={{ display: "flex", flexWrap: "wrap", gap: 14, marginTop: 12, alignItems: "center" }}>
                        <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
                          <input type="checkbox" style={{ width: "auto" }} checked={aclCanView} onChange={(e) => setAclCanView(e.target.checked)} />
                          عرض القضية وملفاتها
                        </label>
                        {!selIsRo && (
                          <>
                            <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
                              <input type="checkbox" style={{ width: "auto" }} checked={aclCanEdit} onChange={(e) => setAclCanEdit(e.target.checked)} />
                              تعديل القضية
                            </label>
                            <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
                              <input type="checkbox" style={{ width: "auto" }} checked={aclCanAddDocs} onChange={(e) => setAclCanAddDocs(e.target.checked)} />
                              رفع مستندات
                            </label>
                            <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
                              <input type="checkbox" style={{ width: "auto" }} checked={aclCanEditDocs} onChange={(e) => setAclCanEditDocs(e.target.checked)} />
                              تعديل مستندات
                            </label>
                            <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
                              <input type="checkbox" style={{ width: "auto" }} checked={aclCanDelDocs} onChange={(e) => setAclCanDelDocs(e.target.checked)} />
                              حذف مستندات
                            </label>
                          </>
                        )}
                        {selIsRo && <span className="pill pill-warn">حساب قراءة فقط: يُمنح صلاحية العرض فقط</span>}
                        <button className="btn btn-primary" type="submit">حفظ صلاحية القضية</button>
                      </div>
                    );
                  })()}
                </form>

                <div className="table-wrap" style={{ marginTop: 14 }}>
                  <table>
                    <thead>
                      <tr>
                        <th>المستخدم</th>
                        <th>القضية</th>
                        <th>الصلاحيات الممنوحة</th>
                        <th>إجراء</th>
                      </tr>
                    </thead>
                    <tbody>
                      {aclGrants.map((g) => (
                        <tr key={g.id}>
                          <td><strong>{g.full_name}</strong> <span className="mono" style={{ color: "#64748b" }}>({g.username})</span></td>
                          <td>{g.case_number} — {g.case_title}</td>
                          <td>
                            {g.can_view && <span className="pill pill-ok" style={{ marginInlineEnd: 4 }}>عرض</span>}
                            {g.can_edit && <span className="pill pill-info" style={{ marginInlineEnd: 4 }}>تعديل</span>}
                            {g.can_add_documents && <span className="pill pill-info" style={{ marginInlineEnd: 4 }}>رفع ملفات</span>}
                            {g.can_delete_documents && <span className="pill pill-warn">حذف ملفات</span>}
                          </td>
                          <td>
                            <button type="button" className="btn btn-danger btn-sm" onClick={() => handleRevokeCaseAcl(g.user_id, g.case_id)}>
                              سحب الصلاحية
                            </button>
                          </td>
                        </tr>
                      ))}
                      {aclGrants.length === 0 && (
                        <tr><td colSpan={4}>لا توجد صلاحيات قضايا مخصصة مضافة بعد.</td></tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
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
        {quickSearchOpen && token && (
          <div style={{ position: "fixed", inset: 0, background: "rgba(15,23,42,0.55)", zIndex: 9999, display: "flex", alignItems: "flex-start", justifyContent: "center", paddingTop: "10vh" }} onClick={() => setQuickSearchOpen(false)}>
            <div style={{ background: "#fff", color: "#0f172a", width: "92%", maxWidth: 560, borderRadius: 14, padding: 18, boxShadow: "0 20px 50px rgba(0,0,0,0.3)" }} onClick={(e) => e.stopPropagation()}>
              <div style={{ display: "flex", gap: 8 }}>
                <input
                  autoFocus
                  placeholder="ابحث بالبحث العربي الذكي (يتجاهل الهمزات والتاء المربوطة)..."
                  value={quickQuery}
                  onChange={async (e) => {
                    const v = e.target.value;
                    setQuickQuery(v);
                    if (v.trim().length < 2) { setQuickHits(null); return; }
                    try {
                      const r = await fetch(`/api/v1/search/unified?q=${encodeURIComponent(v.trim())}`, { headers: { Authorization: `Bearer ${token}` } });
                      if (r.ok) setQuickHits(await r.json());
                    } catch {}
                  }}
                />
                <button type="button" className="btn btn-outline btn-sm" onClick={() => setQuickSearchOpen(false)}>إغلاق</button>
              </div>
              {quickHits && (
                <div style={{ marginTop: 12, maxHeight: 280, overflowY: "auto", fontSize: 13 }}>
                  <div style={{ marginBottom: 6, color: "#047857", fontWeight: 700 }}>عدد النتائج: {quickHits.total_hits}</div>
                  {(quickHits.results?.cases || []).map((c: any) => (
                    <div key={c.id} style={{ padding: "6px 8px", borderBottom: "1px solid #e2e8f0", cursor: "pointer" }} onClick={() => { setTab("cases"); setQuickSearchOpen(false); }}>
                      📁 قضية: <strong>{c.title}</strong>
                    </div>
                  ))}
                  {(quickHits.results?.clients || []).map((cl: any) => (
                    <div key={cl.id} style={{ padding: "6px 8px", borderBottom: "1px solid #e2e8f0", cursor: "pointer" }} onClick={() => { setTab("clients"); setQuickSearchOpen(false); }}>
                      👤 موكّل: <strong>{cl.title}</strong>
                    </div>
                  ))}
                  {(quickHits.results?.documents || []).map((d: any) => (
                    <div key={d.id} style={{ padding: "6px 8px", borderBottom: "1px solid #e2e8f0", cursor: "pointer" }} onClick={() => { setTab("documents"); setQuickSearchOpen(false); }}>
                      📄 مستند: <strong>{d.title}</strong>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </main>
      </div>
    </div>
  );
}
export default App;
