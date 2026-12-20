# سجل التغييرات – SMART LAWYER (المحامي الذكي)

## [1.4.0] - 2026-12-20
### Added
- **Case-Level & Document-Level ACL UI + API:** Added `GET /api/v1/case-access`, `GET /api/v1/case-access/cases-catalog`, `DELETE /api/v1/users/{user_id}/case-access/{case_id}`, strict Case-Level ACL filtering on `GET /api/v1/documents` and `GET /api/v1/documents/{id}/file`, plus a full in-UI **صلاحيات دخول القضايا والملفات (Case-Level ACL)** management panel inside Users & Permissions.
- **Strict Read-Only Protection:** Automatically hides all create/upload/edit/delete/download/export forms & buttons for `read_only` users, blocks file downloads (`download=true`) on the backend (`403`), blocks printing (`@media print`) and copy/context-menu/shortcuts, adds a dynamic user watermark, and activates a focus-loss / `PrintScreen` privacy shield.

## [1.3.0] - 2026-12-20
### Added
- **Single-Host Office LAN & Mobile Access:** Main Windows PC now binds to `0.0.0.0:8765` by default with RFC1918 private-LAN CORS, SQLite `WAL + busy_timeout=10000`, `GET /api/v1/network/info`, a live copyable Office LAN URL card on the Dashboard, and `scripts/enable_office_lan_firewall.ps1` (private network profile only).
- **Mobile-Responsive Arabic RTL UI:** Added sticky mobile header and slide-in navigation drawer so lawyers and staff can sign in and edit cases, clients, sessions, and law library files from any smartphone or PC on the office Wi-Fi, saving directly to the single central database.

## [1.2.1] - 2026-12-20
### Added
- **User Password Reset, Unlock & Removal:** Added `DELETE /api/v1/users/{user_id}` with self-delete/last-admin protection and foreign-key safety guard, plus in-UI buttons in **إدارة المستخدمين والصلاحيات** to reset any user's password & clear login lockouts, toggle active status, or remove a user with confirmation.
- **Clearer Add-User Placeholders:** Distinguished login username vs. full name clearly in the Add User form.

## [1.2.0] - 2026-12-20
### Added
- **Yemeni Legal Library File & Batch Upload:** Added `legal_library_documents` vault-backed storage and endpoints (`GET /api/v1/legal-library/presets`, `POST /api/v1/legal-library/documents/upload`, `GET /api/v1/legal-library/documents`, `GET /api/v1/legal-library/documents/{id}/file`, `DELETE /api/v1/legal-library/documents/{id}`).
- **Built-in Yemeni Law Presets:** 13 ready-to-select categories (Penal Code, Criminal Procedure, Civil Code, Civil Procedure, Labor Code, Personal Status, Evidence, Commercial, Arbitration, Constitution, Administrative, Supreme Court Principles, Custom) that auto-populate law metadata without fabricating any article text.
- **Single & Multi-File Batch Upload UI:** Upload law images (PNG/JPG/TIFF), PDFs, or entire batches of law files at once with SHA-256 vault integrity, optional local PDF/OCR text extraction, category filter chips, in-browser viewing, and direct download.
### Fixed
- Aligned `DocumentsPage` FormData field (`doc_category`) with the backend archiving endpoint.

## [1.1.0] – 2026-12-20
### الواجهة الرسومية العربية الكاملة لجميع وحدات المكتب القانوني
- إضافة شاشات رسومية عربية كاملة داخل واجهة React 18 RTL لـ: **الموكلين، القضايا (10 حالات)، الجلسات والمهام، العقود والتوكيلات، الأرشفة الذكية وOCR وفحص SHA-256، المكتبة القانونية اليمنية، مختبر القضية CASE LAB والمحكمة الصورية ومفتاح الإيقاف المحلي MULTI-AI، البحث الموحّد والتقارير القابلة للتصدير (HTML/CSV/JSON)، والنسخ الاحتياطي المشفّر (AES-256-GCM) مع التحقق والاستعادة**.
- تصميم عصري متكامل بالاتجاه العربي RTL مع بطاقات مؤشرات تشغيلية غير مالية وإصلاح مشكلة الملء التلقائي للمتصفح في نموذج إضافة المستخدمين.

## [1.0.1] – 2026-12-20
### إصلاح تشغيل المثبّت على Windows 64-bit
- إصلاح تغليف PyInstaller بإضافة `--paths .` و`--collect-submodules backend` وتضمين `argon2` و`cryptography` لضمان تشغيل `SmartLawyerBackend.exe` فور الضغط على أيقونة سطح المكتب.
- إضافة كشف التشغيل المسبق لفتح المتصفح تلقائياً إذا كان الخادم يعمل بالفعل، مع انتظار جاهزية `/api/v1/health` وتسجيل الأخطاء في `%LOCALAPPDATA%\SMART-LAWYER\logs\launcher.log`.
- إضافة اختبار تشغيل حي (`Live Smoke Test`) لملف `SmartLawyerBackend.exe` داخل GitHub Actions قبل توليد المثبّت.

## [1.0.0] – 2026-12-20
### الإصدار التجاري الأول (Windows 10/11 64-bit – Local-First)
- **المرحلة B (النواة والأمان):** مصادقة Argon2id، جلسات JWT محلية، قفل الخمول التلقائي، قفل المحاولات الفاشلة، 8 أدوار RBAC + عزل صلاحيات القضايا (Case ACL)، وسجل تدقيق مرتبط بسلسلة SHA-256.
- **المرحلة C (إدارة المكتب والقضايا):** إدارة الموكلين مع منع التكرار العربي/الوطني، 10 حالات للقضايا، الجلسات والتقويم، حاسبة المواعيد القانونية بضوابط المراجعة، العقود والتوكيلات، وأداء الفريق غير المالي.
- **المرحلة D (الأرشفة الذكية وOCR والأجهزة):** خزينة أصول غير قابلة للتعديل (SHA-256 + فحص Magic Bytes)، معالجة OCR محلية مع تنبيه المراجعة اليدوية، وجسر `.NET 8` لطابعات وماسحات Canon وSharp وEpson.
- **المرحلة E (المكتبة اليمنية والتحليل وMULTI-AI):** المكتبة القانونية اليمنية (`UNVERIFIED` افتراضياً دون مصدر رسمي)، الأدلة وسلسلة الحيازة، الشهود والأقوال، مقارنة الأقوال، جدول الاتهام، CASE LAB، الرأي الثاني، المحكمة الصورية، المسودات (`PENDING_LAWYER_REVIEW`)، وبوابة MULTI-AI مع Offline Kill-Switch.
- **المرحلة F (البحث والتقارير والنسخ الاحتياطي):** بحث موحّد بالعربية والإنجليزية عبر 9 وحدات (`<300ms`) مع احترام ACL، تقارير غير مالية (JSON/CSV/HTML)، ونسخ احتياطي مشفّر (`AES-256-GCM`) مع استعادة فعلية.
- **المرحلة G (اختبارات الجودة والإطلاق):** اختبارات شاملة للامتثال لنطاق v1.0 والتحصين الأمني ورحلة العمل الكاملة (`24/24 pytest`) وتقرير QA + قائمة UAT.
- **المرحلة H (حزمة Windows 64-bit والتوثيق):** مُشغّل Windows مستقل، سكربت مثبّت Inno Setup 6، مسار GitHub Actions لبناء مثبّت Windows 64-bit وحزمة Portable مع `SHA256SUMS.txt`، ودليل المستخدم ودليل المدير بالعربية.
