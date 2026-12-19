import type { AuditEntry, DashboardSummary, LoginResponse, RoleItem, UserProfile } from "../types/api";

const API_BASE = "http://127.0.0.1:8765/api/v1";

async function request<T>(path: string, options: RequestInit = {}, token?: string | null): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: "خطأ في الاتصال بالخادم المحلي." }));
    throw new Error(body.detail || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  setupStatus: () => request<{ initialized: boolean; offline_only: boolean }>("/auth/setup-status"),
  setupInitialAdmin: (data: {
    username: string;
    full_name: string;
    password: string;
    branch_name: string;
  }) => request<UserProfile>("/auth/setup-initial-admin", { method: "POST", body: JSON.stringify(data) }),
  login: (username: string, password: string) =>
    request<LoginResponse>("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  logout: (token: string) => request("/auth/logout", { method: "POST" }, token),
  dashboard: (token: string) => request<DashboardSummary>("/dashboard/summary", {}, token),
  listUsers: (token: string) => request<UserProfile[]>("/users", {}, token),
  listRoles: (token: string) => request<RoleItem[]>("/roles", {}, token),
  createUser: (
    token: string,
    payload: { username: string; full_name: string; password: string; role_code: string }
  ) => request<UserProfile>("/users", { method: "POST", body: JSON.stringify(payload) }, token),
  toggleUserActive: (token: string, userId: string, is_active: boolean) =>
    request<UserProfile>(`/users/${userId}`, { method: "PATCH", body: JSON.stringify({ is_active }) }, token),
  listAuditLogs: (token: string) => request<AuditEntry[]>("/audit-logs?limit=50", {}, token),
  verifyAuditChain: (token: string) =>
    request<{ valid: boolean; total_entries: number; broken_at_seq_id: number | null }>("/audit-logs/verify", {}, token),
};
