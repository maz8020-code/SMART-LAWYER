export interface UserProfile {
  id: string;
  username: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  role_code: string;
  role_name_ar: string;
  branch_id: string | null;
  is_active: boolean;
  must_change_password: boolean;
  last_login_at: string | null;
  permissions: string[];
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  idle_lock_minutes: number;
  user: UserProfile;
}

export interface RoleItem {
  id: string;
  code: string;
  name_ar: string;
  name_en: string;
  description: string | null;
  permissions: string[];
}

export interface AuditEntry {
  seq_id: number;
  actor_username: string;
  action_type: string;
  target_entity: string;
  target_id: string | null;
  details_json: string | null;
  row_hash: string;
  created_at: string;
}

export interface DashboardSummary {
  mode: string;
  phase: string;
  metrics: {
    total_users: number;
    active_users: number;
    total_branches: number;
    configured_roles: number;
    cases_total: number;
    cases_active: number;
    upcoming_sessions: number;
    overdue_tasks: number;
  };
  security: {
    audit_chain_valid: boolean;
    audit_entries_count: number;
    idle_lock_minutes: number;
  };
  recent_activity: Array<{
    seq_id: number;
    actor_username: string;
    action_type: string;
    target_entity: string;
    created_at: string;
  }>;
}
