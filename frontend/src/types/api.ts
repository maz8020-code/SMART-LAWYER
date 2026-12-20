export interface UserProfile {
  id: string;
  username: string;
  full_name: string;
  email: string | null;
  role_code: string;
  role_name_ar: string;
  branch_id: string | null;
  is_active: boolean;
  must_change_password: boolean;
  permissions: string[];
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  idle_lock_minutes: number;
  user: UserProfile;
}

export interface RoleItem {
  code: string;
  name_ar: string;
  name_en: string;
  description: string | null;
  permissions: string[];
}

export interface AuditEntry {
  seq_id: number;
  actor_username: string | null;
  action_type: string;
  target_entity: string;
  target_id: string | null;
  details: string | null;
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
    total_clients: number;
    cases_total: number;
    cases_active: number;
    cases_closed: number;
    upcoming_sessions: number;
    overdue_tasks: number;
    expiring_contracts_30d: number;
  };
  breakdowns: {
    cases_by_type: Record<string, number>;
    cases_by_court: Record<string, number>;
  };
  security: {
    audit_chain_valid: boolean;
    audit_entries_count: number;
    idle_lock_minutes: number;
  };
  recent_activity: Array<{
    seq_id: number;
    actor_username: string | null;
    action_type: string;
    target_entity: string;
    created_at: string;
  }>;
}

export interface ClientItem {
  id: string;
  full_name: string;
  national_id_or_passport: string | null;
  phone: string | null;
  email: string | null;
  client_type: string;
  relationship_status: string;
  notes: string | null;
}

export interface CaseItem {
  id: string;
  case_number: string;
  title: string;
  case_type: string;
  legal_category: string;
  court_name: string;
  client_id: string;
  lead_lawyer_id: string;
  opponent_name: string | null;
  status: string;
  confidentiality_level: string;
  next_session_date: string | null;
}

export interface SessionItem {
  id: string;
  case_id: string;
  session_date: string;
  session_time: string | null;
  court_name: string;
  purpose: string | null;
  status: string;
}

export interface TaskItem {
  id: string;
  case_id: string | null;
  title: string;
  priority: string;
  status: string;
  due_date: string | null;
}

export interface ContractItem {
  id: string;
  contract_type: string;
  title: string;
  client_id: string;
  case_id: string | null;
  start_date: string | null;
  expiry_date: string | null;
  status: string;
}

export interface DocumentItem {
  id: string;
  case_id: string | null;
  doc_category: string;
  original_filename: string;
  file_extension: string;
  file_size_bytes: number;
  sha256_hash: string;
  ocr_status: string;
  ocr_confidence_score: number | null;
  requires_manual_review: boolean;
  ocr_warning: string;
  extracted_entities: Record<string, unknown>;
}

export interface LegalArticleItem {
  id: string;
  jurisdiction_code: string;
  legislation_name: string;
  legislation_type: string;
  article_number: string;
  article_text: string;
  official_source: string | null;
  legal_status: string;
  needs_verification: boolean;
}

export interface BackupItem {
  id: string;
  backup_type: string;
  file_path: string;
  sha256_hash: string;
  file_size_bytes: number;
  encryption_algorithm: string;
  status: string;
  created_at: string;
}

export interface LawPresetItem {
  code: string;
  title_ar: string;
  legislation_type: string;
  default_law_number: string | null;
  default_issue_year: number | null;
}

export interface LegalLibraryDocItem {
  id: string;
  jurisdiction_code: string;
  law_category: string;
  law_category_label: string;
  legislation_name: string;
  law_number: string | null;
  issue_year: number | null;
  official_source: string | null;
  legal_status: string;
  needs_verification: boolean;
  original_filename: string;
  mime_type: string;
  file_extension: string;
  file_size_bytes: number;
  sha256_hash: string;
  ocr_status: string;
  ocr_confidence_score: number | null;
  requires_manual_review: boolean;
  ocr_warning: string;
  has_extracted_text: boolean;
  extracted_preview: string | null;
  notes: string | null;
  uploaded_at: string;
}

export interface CaseCatalogItem {
  id: string;
  case_number: string;
  title: string;
}

export interface CaseAclGrant {
  id: string;
  user_id: string;
  username: string;
  full_name: string;
  role_code: string;
  role_name_ar: string;
  case_id: string;
  case_number: string;
  case_title: string;
  can_view: boolean;
  can_edit: boolean;
  can_add_documents: boolean;
  can_edit_documents: boolean;
  can_delete_documents: boolean;
}

export interface DriveInfo {
  letter: string;
  root: string;
  drive_type: string;
  is_system_drive: boolean;
  free_gb: number;
  total_gb: number;
  recommended_path: string;
}

export interface StorageInfo {
  data_root: string;
  db_path: string;
  vault_dir: string;
  backup_dir: string;
  system_drive: string;
  on_system_drive: boolean;
  configured_next_root: string;
  available_drives: DriveInfo[];
}

export interface StorageMigrateResult {
  new_root: string;
  db_path: string;
  vault_dir: string;
  backup_dir: string;
  copied_vault_files: number;
  copied_backup_files: number;
  on_system_drive: boolean;
  restart_required: boolean;
  message: string;
}
