# SMART LAWYER – المحامي الذكي

نظام سطح مكتب محلي (Windows 10/11 64-bit) لإدارة مكاتب المحاماة والأرشفة والتحليل القانوني الذكي الموثّق بالمصادر، يعمل **دون إنترنت (100% Local-First)** مع عزل تام للخدمات السحابية والوحدات المالية وتطبيق الهاتف عن الإصدار الأول (`v1.0`).

## الحالة الحالية للمشروع
- **المرحلة A (التحليل والمعمارية والتصميم):** مكتملة ومعتمدة (`documentation/PHASE_A_SPEC.md`).
- **المرحلة B (نواة النظام):** قيد التنفيذ (المصادقة Argon2id، الصلاحيات الثمانية RBAC + Case ACL، سجل التدقيق المتسلسل Hash-Chained Audit Log، إدارة المستخدمين، لوحة التحكم العربية RTL).

## النطاق المعتمد للإصدار الأول (Desktop v1.0)
- واجهة سطح مكتب عربية **RTL** (مع دعم الإنجليزية **LTR**) مبنية بـ **Tauri 2 + React + TypeScript**.
- نواة خلفية محلية بـ **Python 3.11+ / FastAPI / SQLAlchemy 2 + Alembic**.
- قاعدة بيانات محلية: **PostgreSQL 16** لتعدد المستخدمين داخل المكتب، أو **SQLite (WAL)** للعمل الفردي الفوري.
- **المستبعد تماماً من الإصدار الأول:** إدارة الأتعاب، المصروفات، الإيرادات، التشغيل/المزامنة السحابية، وتطبيق Android (مؤجل للمرحلة الثانية عبر LAN فقط).

## التشغيل المحلي والاختبارات

### 1. النواة الخلفية (Backend)
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn backend.main:app --host 127.0.0.1 --port 8765
```

### 2. تشغيل الاختبارات الآلية
```bash
pytest -v tests/
```

### 3. الواجهة الأمامية (Frontend RTL)
```bash
cd frontend
npm install
npm run dev
```
