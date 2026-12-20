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

## [0.3.0-phase-c] - 2026-12-19
### Added
- **Phase C (Office & Case Management):**
  - Alembic migration `0002_phase_c_office_and_cases` (`clients`, `cases`, `court_sessions`, `tasks`, `contracts_and_poas`, `staff_profiles`).
  - Client Management API with normalized Arabic & National ID duplicate prevention.
  - Case Management API supporting all 10 official statuses, multi-criteria filtering, confidentiality audit logging, and strict Case-Level ACL isolation.
  - Court Sessions, Tasks, Local Calendar, and Legal Deadline guardrails (requiring explicit legal basis, start event, holiday rules, and mandatory lawyer-review disclaimer).
  - Contracts & Powers of Attorney module with content search and expiry alerts.
  - Non-financial Staff Profiles & Team Workload/Performance report + live non-financial Dashboard metrics.

## [0.4.0-phase-d] - 2026-12-19
### Added
- **Phase D (Smart Archiving, OCR, PDF & Hardware Devices):**
  - Alembic migration `0003_phase_d_documents_ocr` (`documents`, `document_derivatives`).
  - Write-once immutable document vault (`vault/originals/`), magic-byte validation, SHA-256 integrity verification, and isolated derivative copies (`vault/derivatives/`).
  - Local OCR & preprocessing pipeline (OpenCV/Pillow deskew & contrast enhancement, pypdf native extraction, Tesseract local hook, confidence scoring, mandatory manual-review flag, and Arabic/English legal entity extraction).
  - `.NET 8` C# `SmartLawyer.DeviceHelper` Windows bridge + FastAPI `/api/v1/devices` endpoints supporting Canon, Sharp, and Epson scanners/printers with GitHub Actions Windows build job.

## [0.5.0-phase-e] - 2026-12-19
### Added
- **Phase E (Legal Analysis, Yemeni Legal Library & MULTI-AI):**
  - Alembic migration `0004_phase_e_legal_ai`.
  - Yemeni Legal Library (`YE` default, multi-country extensible) enforcing `UNVERIFIED` status when official source is absent.
  - Evidence Management & Chain of Custody with SHA-256 integrity disclaimer, Witness Profiles, Source-Anchored Statements, and Automatic Case Timeline.
  - Session Minutes Parser, Side-by-Side Statement Comparison (7 approved categories), Indictment Analysis Table (non-verdict), Document Version Diff, CASE LAB (Defense vs Prosecution), Second Legal Opinion, Moot Court AI, Legal Drafts (mandatory lawyer review), and MULTI-AI Gateway with Offline Kill-Switch & Explicit Consent Gate.

## [0.6.0-phase-f] - 2026-12-20
### Added
- **Phase F (Unified Search, Exportable Reports & Encrypted Local Backup/Recovery):**
  - Alembic migration `0005_phase_f_backups` (`backup_records`).
  - Unified Arabic/English search (`/api/v1/search/unified`) across all 9 modules with RBAC/ACL enforcement and direct-open routes.
  - Filterable, exportable & printable non-financial reports (`/api/v1/reports/cases` in JSON, UTF-8 BOM CSV, and RTL HTML).
  - Local `AES-256-GCM` encrypted backup service (`PBKDF2-HMAC-SHA256` 200k iterations, safe online SQLite snapshot + vault files + SHA-256 verification + actual restore verification).
