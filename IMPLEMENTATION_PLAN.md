# SMART LAWYER 2.0 — IMPLEMENTATION_PLAN.md

خطة التطوير الشاملة المبنية على فحص الكود الحالي (`v1.8.2` -> `v2.0.0`) مع الحفاظ التام على جميع الوظائف والبيانات الحالية (**بدون حذف أو تعارض**).

## حالة المراحل والأولويات

| المرحلة | الوصف | الأولوية | الحالة الحالية | الملفات الرئيسية |
|---|---|---|---|---|
| **1. Critical Fixes** | إزالة التواريخ الثابتة (`2026-12-28`, `2026-12-30`, `2027-06-30`)، فصل المهام عن الجلسات، منع اختيار أول قضية تلقائياً، كشف تعارض الجلسات، تسجيل نتيجة الجلسة وجدولة التالية | **P0** | **منفّذ ومختبر** | `OfficeModules.tsx`, `conflict_service.py`, `v20_core.py` |
| **2. Smart Notification Center** | مركز تنبيهات ذكي بنوافذ مخصّصة (7 أيام / 72 س / 48 س / 24 س / صباح الجلسة / ساعتين / 30 د / ما بعد الجلسة) مع حالة التأكيد | **P0** | **منفّذ (داخلي + أندرويد محلي)** | `v20_core.py`, `V20Modules.tsx`, `SessionAlertNotifier.kt` |
| **3. Yemeni Legal Deadline Engine** | حاسبة مواعيد الطعن مع التاريخ الهجري/الميلادي المزدوج وترحيل عطلة الجمعة/السبت والتحذير بوجوب مراجعة المحامي | **P0** | **منفّذ ومختبر** | `hijri_service.py`, `v19_features.py`, `V19Modules.tsx` |
| **4. Case 360° & Timeline** | الخط الزمني الهجري/الميلادي التفاعلي + تصدير ملف قضية شامل PDF + أرشيف مشفّر `.slcase` | **P1** | **منفّذ (أساسي)** | `v19_features.py`, `pdf_dossier_service.py`, `case_export_service.py` |
| **5. Legal Financial Management** | وحدة مالية مستقلة بدقة `Decimal` تدعم `YER / SAR / USD / AED`، فصل أموال المكتب عن الأمانات، وسجل نسب الشركاء | **P1** | **منفّذ ومختبر (قاعدة مستقلة `v20_finance.db`)** | `finance_v20_service.py`, `v20_core.py`, `V20Modules.tsx` |
| **6. Legal AI Copilot** | تحليل source-anchored وCASE LAB موجود مسبقاً؛ التوسع بـ RAG محلي وكاشف تناقض الشهود | **P1** | **جزئي / قيد التوسعة** | `analysis_ai.py` |
| **7. Yemeni Legal Library** | مكتبة من 13 تصنيفاً + بحث عربي ذكي (`arabic_search_service.py`)؛ التوسع بالبحث الدلالي والمقارنات | **P1** | **منفّذ (أساسي)** | `legal_library.py`, `arabic_search_service.py` |
| **8. Smart Archiving & PDF Toolkit** | OCR، SHA-256، دمج/تقسيم/تدوير/ضغط PDF، إصدارات المسودات | **P1** | **منفّذ ومختبر** | `documents.py`, `pdf_toolkit_service.py`, `v19_features.py` |
| **9. Conflict of Interest Checker** | فحص تعارض المصالح بالتطبيع العربي مع احترام صلاحيات ACL وعدم كشف الملفات غير المصرح بها | **P1** | **منفّذ ومختبر** | `v20_core.py`, `V20Modules.tsx` |
| **10. Corporate Clients** | تقارير أداء المكتب والشركات (غير مالية + مالية منفصلة) | **P1** | **مخطط للمرحلة التالية** | `V19Modules.tsx` |
| **11. Staff & RBAC** | 8 أدوار وظيفية + صلاحيات لكل قضية (Case ACL) + سجل تدقيق SHA-256 | **P1** | **منفّذ مسبقاً** | `users.py`, `rbac.py` |
| **12. Dashboard & Reports** | تقارير أداء غير مالية + بحث سريع `Ctrl+K` + الوضع الليلي + ألوان كحلي/ذهبي/أبيض | **P1** | **منفّذ** | `App.tsx`, `V19Modules.tsx`, `V20Modules.tsx` |
| **13. Mobile & Offline Sync** | تطبيق Android LAN Assistant (`v2.0.0`) مع QR Pairing + ذاكرة محلية دون واي فاي + تنبيهات محلية | **P1** | **منفّذ (Android)؛ iOS مخطط لاحقاً** | `android-lan-assistant/` |
| **14. Client Portal** | بوابة الموكل الإلكترونية (تحتاج بيئة استضافة آمنة اختيارية) | **P2** | **مخطط للمرحلة التالية** | — |
| **15. Security & Backups** | نسخ تلقائي مشفّر `AES-256-GCM`، علامة مائية خادمية PDF، `LAN HTTPS`، `FLAG_SECURE` | **P0** | **منفّذ ومختبر** | `auto_backup_scheduler.py`, `firm_settings_service.py` |
| **16. Extraordinary Features** | الموجز الصباحي الذكي، كاشف القضايا المهملة، تقييم جاهزية القضية (0–100)، منشئ القوالب المخصّصة | **P2** | **منفّذ ومختبر** | `v20_core.py`, `custom_templates_service.py`, `V20Modules.tsx` |
| **17. QA & Release** | اختبارات pytest شاملة + بناء React `tsc && vite build` + بناء Windows EXE وAndroid APK عبر GitHub Actions | **P0** | **جارٍ التحقق** | `tests/integration/test_v20_core.py` |

## قواعد السلامة المطبقة
- لم يُحذف أي جدول أو ملف أو وظيفة قائمة من `v1.8.2`.
- جميع إضافات النظام المالي معزولة في قاعدة SQLite مستقلة (`v20_finance.db`) لتجنب أي تعديل خطر على قاعدة البيانات الحالية.
- جميع الحسابات المالية تستخدم `decimal.Decimal` نصياً لمنع أخطاء الأعداد العشرية.
