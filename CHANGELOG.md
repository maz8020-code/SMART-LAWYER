# Changelog

## [0.2.0-phase-b] - 2026-12-19
### Added
- **Phase A Approved Specification:** Stored full SRS, Architecture, ERD, Schema, Test Plan, and Risk Analysis under `documentation/`.
- **Phase B Core System:**
  - Modular repository structure (`backend/`, `frontend/`, `desktop/`, `migrations/`, `tests/`, `.github/workflows/`).
  - SQLAlchemy 2.x + Alembic database layer supporting local SQLite WAL and local PostgreSQL 16.
  - Argon2id password hashing, JWT local session tokens, failed-login lockout, and idle auto-lock settings.
  - 8-Role RBAC + Case-Level ACL enforcing Least Privilege (`system_admin`, `office_manager`, `lawyer`, `associate_lawyer`, `legal_researcher`, `admin_staff`, `archivist`, `read_only`).
  - Tamper-evident SHA-256 hash-chained `audit_logs` with verification endpoint.
  - User Management API & Admin controls (create, edit, role/branch assignment, case ACL, suspend/activate, password reset).
  - Non-financial Dashboard summary API and RTL React/TypeScript Desktop UI + Tauri 2 shell config.
  - Automated unit, integration, and security test suite (`pytest`).
