import type {
  AuditEntry,
  BackupItem,
  CaseAclGrant,
  StorageInfo,
  StorageMigrateResult,
  CaseCatalogItem,
  CaseItem,
  ClientItem,
  ContractItem,
  DashboardSummary,
  DocumentItem,
  LawPresetItem,
  LegalArticleItem,
  LegalLibraryDocItem,
  LoginResponse,
  RoleItem,
  SessionItem,
  TaskItem,
  UserProfile,
} from "../types/api";

const API_BASE =
  typeof window !== "undefined" && window.location.origin.startsWith("http")
    ? `${window.location.origin}/api/v1`
    : "http://127.0.0.1:8765/api/v1";

async function request<T>(path: string, options: RequestInit = {}, token?: string | null): Promise<T> {
  const isForm = typeof FormData !== "undefined" && options.body instanceof FormData;
  const headers: Record<string, string> = {
    ...(isForm ? {} : { "Content-Type": "application/json" }),
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: "خطأ في الاتصال بالخادم المحلي." }));
    const msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    throw new Error(msg || `HTTP ${res.status}`);
  }
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) {
    return res.json() as Promise<T>;
  }
  return (await res.text()) as unknown as T;
}

export const api = {
  baseUrl: API_BASE,
  setupStatus: () => request<{ initialized: boolean; offline_only: boolean }>("/auth/setup-status"),
  setupInitialAdmin: (data: { username: string; full_name: string; password: string; branch_name: string }) =>
    request<UserProfile>("/auth/setup-initial-admin", { method: "POST", body: JSON.stringify(data) }),
  login: (username: string, password: string) =>
    request<LoginResponse>("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  logout: (token: string) => request("/auth/logout", { method: "POST" }, token),
  dashboard: (token: string) => request<DashboardSummary>("/dashboard/summary", {}, token),
  networkInfo: () => request<{ lan_enabled: boolean; bind_host: string; port: number; local_url: string; lan_urls: string[]; note_ar: string }>("/network/info"),

  // Users, Roles & Case ACL
  listUsers: (token: string) => request<UserProfile[]>("/users", {}, token),
  listRoles: (token: string) => request<RoleItem[]>("/roles", {}, token),
  createUser: (
    token: string,
    payload: { username: string; full_name: string; password: string; role_code: string }
  ) => request<UserProfile>("/users", { method: "POST", body: JSON.stringify(payload) }, token),
  toggleUserActive: (token: string, userId: string, is_active: boolean) =>
    request<UserProfile>(`/users/${userId}`, { method: "PATCH", body: JSON.stringify({ is_active }) }, token),
  resetUserPassword: (token: string, userId: string, new_password: string) =>
    request<{ status: string }>(`/users/${userId}/reset-password`, { method: "POST", body: JSON.stringify({ new_password }) }, token),
  deleteUser: (token: string, userId: string) =>
    request<{ deleted: boolean; id: string; username: string }>(`/users/${userId}`, { method: "DELETE" }, token),
  listCaseAclGrants: (token: string) =>
    request<CaseAclGrant[]>("/case-access", {}, token),
  listCasesCatalog: (token: string) =>
    request<CaseCatalogItem[]>("/case-access/cases-catalog", {}, token),
  grantCaseAcl: (
    token: string,
    userId: string,
    caseId: string,
    payload: {
      can_view: boolean;
      can_edit: boolean;
      can_add_documents: boolean;
      can_edit_documents: boolean;
      can_delete_documents: boolean;
    }
  ) => request(`/users/${userId}/case-access/${caseId}`, { method: "PUT", body: JSON.stringify(payload) }, token),
  revokeCaseAcl: (token: string, userId: string, caseId: string) =>
    request<{ revoked: boolean }>(`/users/${userId}/case-access/${caseId}`, { method: "DELETE" }, token),

  // Clients & Cases
  listClients: (token: string, q = "") =>
    request<ClientItem[]>(`/clients${q ? `?q=${encodeURIComponent(q)}` : ""}`, {}, token),
  createClient: (token: string, payload: Record<string, unknown>) =>
    request<ClientItem>("/clients", { method: "POST", body: JSON.stringify(payload) }, token),
  listCases: (token: string, status = "") =>
    request<CaseItem[]>(`/cases${status ? `?status=${encodeURIComponent(status)}` : ""}`, {}, token),
  createCase: (token: string, payload: Record<string, unknown>) =>
    request<CaseItem>("/cases", { method: "POST", body: JSON.stringify(payload) }, token),
  updateCaseStatus: (token: string, caseId: string, status: string) =>
    request<CaseItem>(`/cases/${caseId}`, { method: "PATCH", body: JSON.stringify({ status }) }, token),

  // Sessions, Tasks & Contracts
  listCalendar: (token: string) => request<{ sessions: SessionItem[]; tasks: TaskItem[] }>("/calendar", {}, token),
  createSession: (token: string, payload: Record<string, unknown>) =>
    request<SessionItem>("/sessions", { method: "POST", body: JSON.stringify(payload) }, token),
  listTasks: (token: string) => request<TaskItem[]>("/tasks", {}, token),
  createTask: (token: string, payload: Record<string, unknown>) =>
    request<TaskItem>("/tasks", { method: "POST", body: JSON.stringify(payload) }, token),
  updateTaskStatus: (token: string, taskId: string, status: string) =>
    request<TaskItem>(`/tasks/${taskId}`, { method: "PATCH", body: JSON.stringify({ status }) }, token),
  listContracts: (token: string) => request<ContractItem[]>("/contracts", {}, token),
  createContract: (token: string, payload: Record<string, unknown>) =>
    request<ContractItem>("/contracts", { method: "POST", body: JSON.stringify(payload) }, token),

  // Documents & OCR
  listDocuments: (token: string) => request<DocumentItem[]>("/documents", {}, token),
  uploadDocument: (token: string, formData: FormData) =>
    request<DocumentItem>("/documents/upload", { method: "POST", body: formData }, token),
  runOcr: (token: string, docId: string) => request<DocumentItem>(`/documents/${docId}/ocr`, { method: "POST" }, token),
  verifyDocument: (token: string, docId: string) =>
    request<{ document_id: string; intact: boolean; sha256_hash?: string }>(`/documents/${docId}/verify-integrity`, {}, token),
  fetchDocumentBlob: async (token: string, docId: string, download = false): Promise<Blob> => {
    const res = await fetch(`${API_BASE}/documents/${docId}/file?download=${download}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({ detail: "تعذر فتح المستند." }));
      throw new Error(typeof body.detail === "string" ? body.detail : `HTTP ${res.status}`);
    }
    return res.blob();
  },

  // Yemeni Legal Library (Articles + Uploaded Law PDFs/Images + Presets)
  listLawPresets: (token: string) =>
    request<LawPresetItem[]>("/legal-library/presets", {}, token),
  searchArticles: (token: string, q = "") =>
    request<LegalArticleItem[]>(`/legal-library/search${q ? `?q=${encodeURIComponent(q)}` : ""}`, {}, token),
  createArticle: (token: string, payload: Record<string, unknown>) =>
    request<LegalArticleItem>("/legal-library/articles", { method: "POST", body: JSON.stringify(payload) }, token),
  listLegalDocuments: (token: string, q = "", lawCategory = "ALL") => {
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (lawCategory && lawCategory !== "ALL") params.set("law_category", lawCategory);
    const qs = params.toString();
    return request<LegalLibraryDocItem[]>(`/legal-library/documents${qs ? `?${qs}` : ""}`, {}, token);
  },
  uploadLegalDocuments: (token: string, formData: FormData) =>
    request<{ uploaded_count: number; legal_status: string; documents: LegalLibraryDocItem[] }>(
      "/legal-library/documents/upload",
      { method: "POST", body: formData },
      token
    ),
  fetchLegalDocumentBlob: async (token: string, docId: string, download = false): Promise<Blob> => {
    const res = await fetch(`${API_BASE}/legal-library/documents/${docId}/file?download=${download}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({ detail: "تعذر فتح الملف." }));
      throw new Error(typeof body.detail === "string" ? body.detail : `HTTP ${res.status}`);
    }
    return res.blob();
  },
  deleteLegalDocument: (token: string, docId: string) =>
    request<{ deleted: boolean; id: string }>(`/legal-library/documents/${docId}`, { method: "DELETE" }, token),

  // Legal Analysis, CASE LAB & MULTI-AI
  getAiProviders: (token: string) =>
    request<{ external_kill_switch: boolean; providers: Array<{ id: string; name: string; is_external: boolean; enabled: boolean }> }>("/ai/providers", {}, token),
  setKillSwitch: (token: string, blocked: boolean) =>
    request<{ external_kill_switch: boolean }>(`/ai/kill-switch?blocked=${blocked}`, { method: "POST" }, token),
  runCaseLab: (token: string, caseId: string) =>
    request<Record<string, unknown>>(`/analysis/case-lab/${caseId}`, { method: "POST" }, token),
  runMootCourt: (token: string, caseId: string, defense_argument: string) =>
    request<Record<string, unknown>>(
      "/analysis/moot-court",
      { method: "POST", body: JSON.stringify({ case_id: caseId, defense_argument }) },
      token
    ),
  runSecondOpinion: (token: string, caseId: string, draft_text: string) =>
    request<Record<string, unknown>>(
      "/analysis/second-opinion",
      { method: "POST", body: JSON.stringify({ case_id: caseId, draft_text }) },
      token
    ),

  // Unified Search & Exportable Reports
  unifiedSearch: (token: string, q: string) =>
    request<{ query: string; total_hits: number; results: Record<string, Array<Record<string, unknown>>> }>(
      `/search/unified?q=${encodeURIComponent(q)}`,
      {},
      token
    ),
  exportCasesReport: (token: string, format: "json" | "csv" | "html") =>
    request<string | Record<string, unknown>>(`/reports/cases?format=${format}`, {}, token),

  // Encrypted Local Backups
  listBackups: (token: string) => request<BackupItem[]>("/backups", {}, token),
  createBackup: (token: string, passphrase: string) =>
    request<BackupItem>("/backups", { method: "POST", body: JSON.stringify({ passphrase, backup_type: "MANUAL" }) }, token),
  verifyBackup: (token: string, backupId: string, passphrase: string) =>
    request<{ backup_id: string; integrity_valid: boolean }>(
      `/backups/${backupId}/verify`,
      { method: "POST", body: JSON.stringify({ passphrase }) },
      token
    ),
  restoreBackup: (token: string, backupId: string, passphrase: string, target_dir: string) =>
    request<{ target_dir: string; restored_files_count: number }>(
      `/backups/${backupId}/restore`,
      { method: "POST", body: JSON.stringify({ passphrase, target_dir }) },
      token
    ),

  // Safe Non-OS Storage
  getStorageInfo: (token: string) => request<StorageInfo>("/storage/info", {}, token),
  migrateStorage: (token: string, target_root: string, allow_system_drive = false) =>
    request<StorageMigrateResult>(
      "/storage/migrate",
      { method: "POST", body: JSON.stringify({ target_root, allow_system_drive }) },
      token
    ),

  // Audit
  listAuditLogs: (token: string) => request<AuditEntry[]>("/audit-logs?limit=80", {}, token),
  verifyAuditChain: (token: string) =>
    request<{ valid: boolean; total_entries: number; broken_at_seq_id: number | null }>("/audit-logs/verify", {}, token),

  // v1.8.0 Court Calendar & Proactive Alerts
  getCalendarEvents: (token: string, year: number, month: number) =>
    request<{ start_date: string; end_date: string; count: number; events: Array<Record<string, any>> }>(
      `/calendar/events?year=${year}&month=${month}`,
      {},
      token
    ),
  getProactiveAlerts: (token: string) =>
    request<{
      as_of: string;
      total_alerts: number;
      sessions_48h: Array<Record<string, any>>;
      upcoming_deadlines: Array<Record<string, any>>;
      expiring_poas: Array<Record<string, any>>;
    }>("/calendar/alerts", {}, token),
  getWeeklySchedule: (token: string, startDate?: string) =>
    request<Record<string, any>>(
      `/calendar/weekly-schedule${startDate ? `?start_date=${encodeURIComponent(startDate)}` : ""}`,
      {},
      token
    ),

  // v1.8.0 Yemeni Legal Templates (.docx) & Case Dossier PDF
  listTemplates: (token: string) =>
    request<Array<{ key: string; title_ar: string; category: string; description: string }>>("/templates", {}, token),
  exportTemplateDocx: async (token: string, payload: Record<string, unknown>) => {
    const res = await fetch(`${API_BASE}/templates/export-docx`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "تعذر تصدير الملف" }));
      throw new Error(err.detail || "تعذر تصدير الملف");
    }
    const blob = await res.blob();
    return { blob, filename: `SMART-LAWYER-${payload.template_key || "template"}.docx` };
  },
  exportCaseDossierPdf: async (token: string, caseId: string) => {
    const res = await fetch(`${API_BASE}/cases/${caseId}/dossier/pdf`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "تعذر توليد ملف القضية الشامل" }));
      throw new Error(err.detail || "تعذر توليد ملف القضية الشامل");
    }
    const blob = await res.blob();
    return { blob, filename: `SMART-LAWYER-Dossier-${caseId.slice(0, 8)}.pdf` };
  },

  // v1.8.0 Firm Identity, LAN HTTPS & Auto-Backup Schedule
  getFirmSettings: (token: string) => request<Record<string, any>>("/settings/firm", {}, token),
  updateFirmSettings: (token: string, payload: Record<string, unknown>) =>
    request<Record<string, any>>("/settings/firm", { method: "PUT", body: JSON.stringify(payload) }, token),
  uploadFirmLogo: async (token: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`${API_BASE}/settings/firm/logo`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: fd,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "فشل رفع الشعار" }));
      throw new Error(err.detail || "فشل رفع الشعار");
    }
    return res.json();
  },
  getLanHttpsStatus: (token: string) => request<Record<string, any>>("/settings/lan-https", {}, token),
  setLanHttpsStatus: (token: string, enabled: boolean) =>
    request<Record<string, any>>("/settings/lan-https", { method: "PUT", body: JSON.stringify({ enabled }) }, token),
  downloadLanCert: async (token: string) => {
    const res = await fetch(`${API_BASE}/settings/lan-https/cert`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) throw new Error("تعذر تنزيل الشهادة");
    return res.blob();
  },
  getBackupSchedule: (token: string) => request<Record<string, any>>("/backups/schedule", {}, token),
  updateBackupSchedule: (token: string, payload: Record<string, unknown>) =>
    request<Record<string, any>>("/backups/schedule", { method: "PUT", body: JSON.stringify(payload) }, token),
  runBackupScheduleNow: (token: string) =>
    request<Record<string, any>>("/backups/schedule/run-now", { method: "POST" }, token),

};
