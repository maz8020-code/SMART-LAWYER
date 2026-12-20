import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import type { BackupItem, CaseItem, DocumentItem, LegalArticleItem } from "../types/api";

export function DocumentsPage({ token }: { token: string }) {
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [caseId, setCaseId] = useState("");
  const [category, setCategory] = useState("evidence");
  const [file, setFile] = useState<File | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    try {
      const [ds, cs] = await Promise.all([api.listDocuments(token), api.listCases(token)]);
      setDocs(ds); setCases(cs);
      if (!caseId && cs.length > 0) setCaseId(cs[0].id);
    } catch (e) { setErr((e as Error).message); }
  };
  useEffect(() => { load(); }, [token]);

  const upload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setErr(null); setMsg(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      if (caseId) fd.append("case_id", caseId);
      fd.append("category", category);
      await api.uploadDocument(token, fd);
      setFile(null);
      setMsg("تم حفظ الأصل في الخزينة للقراءة فقط مع بصمة SHA-256.");
      await load();
    } catch (e) { setErr((e as Error).message); }
  };

  return (
    <div>
      <div className="page-header"><h1>الأرشفة الذكية وOCR (خزينة أصول SHA-256)</h1></div>
      {err && <div className="alert alert-err">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}
      <div className="card">
        <h2>رفع مستند أصلي (PDF / صورة)</h2>
        <form onSubmit={upload} className="form-grid">
          <label className="field-label">القضية
            <select value={caseId} onChange={(e) => setCaseId(e.target.value)}>
              <option value="">— أرشيف عام —</option>
              {cases.map((c) => <option key={c.id} value={c.id}>{c.case_number} – {c.title}</option>)}
            </select>
          </label>
          <label className="field-label">التصنيف
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="evidence">دليل / مستند</option>
              <option value="deed">بصيرة / ملكية</option>
              <option value="minutes">محضر جلسة</option>
              <option value="memo">مذكرة قانونية</option>
            </select>
          </label>
          <label className="field-label">الملف<input type="file" onChange={(e) => setFile(e.target.files?.[0] || null)} required /></label>
          <button className="btn btn-primary" type="submit">حفظ في الخزينة</button>
        </form>
      </div>
      <div className="card">
        <h2>المستندات المؤرشفة ({docs.length})</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>الملف</th><th>بصمة SHA-256</th><th>حالة OCR</th><th>إجراءات</th></tr></thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id}>
                  <td><strong>{d.original_filename}</strong><div style={{ fontSize: 11.5, color: "#64748b" }}>{d.doc_category}</div></td>
                  <td className="mono">{d.sha256_hash.slice(0, 18)}...</td>
                  <td>
                    <span className="pill pill-info">{d.ocr_status}</span>
                    {d.requires_manual_review && <div style={{ fontSize: 11, color: "#b45309", marginTop: 3 }}>يتطلب مراجعة يدوية</div>}
                  </td>
                  <td>
                    <div className="row-actions">
                      <button className="btn btn-outline btn-sm" onClick={() => api.runOcr(token, d.id).then(() => { setMsg("اكتمل OCR المحلي؛ يرجى مراجعة النص يدوياً."); load(); }).catch((e) => setErr(e.message))}>تشغيل OCR</button>
                      <button className="btn btn-primary btn-sm" onClick={() => api.verifyDocument(token, d.id).then((r) => setMsg(r.intact ? "✓ الأصل سليم ولم يتعرض لأي تعديل (SHA-256 متطابق)." : "⚠ تحذير: فشل التحقق من سلامة الملف!")).catch((e) => setErr(e.message))}>فحص SHA-256</button>
                    </div>
                  </td>
                </tr>
              ))}
              {docs.length === 0 && <tr><td colSpan={4}>لا توجد مستندات مؤرشفة بعد.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function LegalLibraryPage({ token }: { token: string }) {
  const [articles, setArticles] = useState<LegalArticleItem[]>([]);
  const [q, setQ] = useState("");
  const [lawName, setLawName] = useState("");
  const [artNum, setArtNum] = useState("");
  const [artText, setArtText] = useState("");
  const [source, setSource] = useState("");
  const [status, setStatus] = useState("IN_FORCE");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async (search = q) => {
    try { setArticles(await api.searchArticles(token, search)); }
    catch (e) { setErr((e as Error).message); }
  };
  useEffect(() => { load(""); }, [token]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(null); setMsg(null);
    try {
      const created = await api.createArticle(token, {
        jurisdiction_code: "YE",
        legislation_name: lawName,
        article_number: artNum,
        article_text: artText,
        official_source: source || null,
        legal_status: status,
      });
      setLawName(""); setArtNum(""); setArtText(""); setSource("");
      setMsg(created.legal_status === "UNVERIFIED"
        ? "تم الحفظ بوسم UNVERIFIED تلقائياً لعدم إدخال مصدر رسمي موثّق."
        : "تم حفظ المادة القانونية الموثّقة بنجاح.");
      await load();
    } catch (e) { setErr((e as Error).message); }
  };

  return (
    <div>
      <div className="page-header"><h1>المكتبة القانونية اليمنية (YE)</h1></div>
      {err && <div className="alert alert-err">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}
      <div className="card">
        <h2>إضافة مادة قانونية</h2>
        <form onSubmit={submit} className="form-stack" autoComplete="off">
          <div className="form-grid">
            <label className="field-label">اسم القانون / التشريع<input value={lawName} onChange={(e) => setLawName(e.target.value)} required /></label>
            <label className="field-label">رقم المادة<input value={artNum} onChange={(e) => setArtNum(e.target.value)} required /></label>
            <label className="field-label">المصدر الرسمي (الجريدة الرسمية / المرجع)<input value={source} onChange={(e) => setSource(e.target.value)} placeholder="يُوسم UNVERIFIED إن تُرك فارغاً" /></label>
            <label className="field-label">الحالة
              <select value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="IN_FORCE">ساري (IN_FORCE)</option>
                <option value="AMENDED">معدّل (AMENDED)</option>
                <option value="REPEALED">ملغى (REPEALED)</option>
                <option value="UNVERIFIED">غير موثّق (UNVERIFIED)</option>
              </select>
            </label>
          </div>
          <label className="field-label">نص المادة<textarea value={artText} onChange={(e) => setArtText(e.target.value)} required /></label>
          <div><button className="btn btn-primary" type="submit">حفظ في المكتبة</button></div>
        </form>
      </div>
      <div className="card">
        <h2>البحث في المواد ({articles.length})</h2>
        <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
          <input placeholder="ابحث باسم القانون أو نص المادة..." value={q} onChange={(e) => setQ(e.target.value)} />
          <button className="btn btn-outline" onClick={() => load(q)}>بحث</button>
        </div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>القانون</th><th>المادة</th><th>النص</th><th>الحالة</th></tr></thead>
            <tbody>
              {articles.map((a) => (
                <tr key={a.id}>
                  <td><strong>{a.legislation_name}</strong><div style={{ fontSize: 11.5, color: "#64748b" }}>{a.official_source || "بدون مصدر رسمي"}</div></td>
                  <td className="mono">{a.article_number}</td>
                  <td>{a.article_text}</td>
                  <td><span className={`pill ${a.legal_status === "IN_FORCE" ? "pill-ok" : "pill-warn"}`}>{a.legal_status}</span></td>
                </tr>
              ))}
              {articles.length === 0 && <tr><td colSpan={4}>لا توجد مواد قانونية مضافة بعد.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function AnalysisAiPage({ token }: { token: string }) {
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [caseId, setCaseId] = useState("");
  const [argText, setArgText] = useState("");
  const [killSwitch, setKillSwitch] = useState<boolean>(true);
  const [result, setResult] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    try {
      const [cs, prov] = await Promise.all([api.listCases(token), api.getAiProviders(token)]);
      setCases(cs); setKillSwitch(prov.external_kill_switch);
      if (!caseId && cs.length > 0) setCaseId(cs[0].id);
    } catch (e) { setErr((e as Error).message); }
  };
  useEffect(() => { load(); }, [token]);

  const toggleKs = async () => {
    setErr(null);
    try {
      const r = await api.setKillSwitch(token, !killSwitch);
      setKillSwitch(r.external_kill_switch);
    } catch (e) { setErr((e as Error).message); }
  };

  return (
    <div>
      <div className="page-header"><h1>مختبر القضية (CASE LAB) وبوابة MULTI-AI</h1></div>
      {err && <div className="alert alert-err">{err}</div>}
      <div className="card">
        <h2>مفتاح الإيقاف المحلي للذكاء الاصطناعي الخارجي (Offline Kill-Switch)</h2>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 12 }}>
          <div>
            الحالة الحالية:{" "}
            <span className={`pill ${killSwitch ? "pill-ok" : "pill-warn"}`}>
              {killSwitch ? "مغلق ومحمي محلياً (100% Offline)" : "مسموح للمزود الخارجي بموافقة صريحة"}
            </span>
          </div>
          <button className="btn btn-outline" onClick={toggleKs}>{killSwitch ? "تعديل حالة الحظر" : "إعادة تفعيل الحظر المحلي"}</button>
        </div>
      </div>
      <div className="card">
        <h2>تشغيل التحليل القانوني المسنود بالمصادر</h2>
        <div className="form-stack">
          <label className="field-label">اختر القضية
            <select value={caseId} onChange={(e) => setCaseId(e.target.value)}>
              <option value="">— اختر قضية —</option>
              {cases.map((c) => <option key={c.id} value={c.id}>{c.case_number} – {c.title}</option>)}
            </select>
          </label>
          <label className="field-label">الدفع القانوني أو نص المسودة (للمحكمة الصورية / الرأي الثاني)
            <textarea value={argText} onChange={(e) => setArgText(e.target.value)} placeholder="اكتب الدفع أو نص المذكرة لمراجعتها..." />
          </label>
          <div className="row-actions">
            <button className="btn btn-primary" disabled={!caseId} onClick={() => api.runCaseLab(token, caseId).then((r) => setResult(JSON.stringify(r, null, 2))).catch((e) => setErr(e.message))}>تشغيل CASE LAB</button>
            <button className="btn btn-accent" disabled={!caseId || argText.length < 10} onClick={() => api.runMootCourt(token, caseId, argText).then((r) => setResult(JSON.stringify(r, null, 2))).catch((e) => setErr(e.message))}>المحكمة الصورية (Moot Court)</button>
            <button className="btn btn-outline" disabled={!caseId || argText.length < 10} onClick={() => api.runSecondOpinion(token, caseId, argText).then((r) => setResult(JSON.stringify(r, null, 2))).catch((e) => setErr(e.message))}>الرأي القانوني الثاني</button>
          </div>
        </div>
        {result && <pre style={{ background: "#0f172a", color: "#e2e8f0", padding: 14, borderRadius: 8, overflowX: "auto", marginTop: 14, direction: "ltr", fontSize: 12 }}>{result}</pre>}
      </div>
    </div>
  );
}

export function SearchReportsPage({ token }: { token: string }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<{ total_hits: number; results: Record<string, Array<Record<string, unknown>>> } | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const runSearch = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(null);
    try { setHits(await api.unifiedSearch(token, q)); }
    catch (ex) { setErr((ex as Error).message); }
  };

  const downloadReport = async (fmt: "json" | "csv" | "html") => {
    setErr(null);
    try {
      const data = await api.exportCasesReport(token, fmt);
      const content = typeof data === "string" ? data : JSON.stringify(data, null, 2);
      const mime = fmt === "html" ? "text/html;charset=utf-8" : fmt === "csv" ? "text/csv;charset=utf-8" : "application/json;charset=utf-8";
      const blob = new Blob([content], { type: mime });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `smart-lawyer-cases-report.${fmt}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (ex) { setErr((ex as Error).message); }
  };

  return (
    <div>
      <div className="page-header"><h1>البحث الموحّد والتقارير غير المالية</h1></div>
      {err && <div className="alert alert-err">{err}</div>}
      <div className="card">
        <h2>البحث الموحّد عبر 9 وحدات (مع عزل ACL)</h2>
        <form onSubmit={runSearch} style={{ display: "flex", gap: 8 }}>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="ابحث برقم القضية، اسم الموكل، مادة قانونية، مستند، أو شاهد..." required />
          <button className="btn btn-primary" type="submit">بحث شامل</button>
        </form>
        {hits && (
          <div style={{ marginTop: 14 }}>
            <p><strong>إجمالي النتائج المطابقة:</strong> {hits.total_hits}</p>
            <pre style={{ background: "#f8fafc", border: "1px solid #cbd5e1", padding: 12, borderRadius: 8, overflowX: "auto", fontSize: 12, direction: "ltr" }}>
              {JSON.stringify(hits.results, null, 2)}
            </pre>
          </div>
        )}
      </div>
      <div className="card">
        <h2>تصدير تقارير القضايا (غير مالية)</h2>
        <div className="row-actions">
          <button className="btn btn-primary" onClick={() => downloadReport("html")}>تصدير HTML للطباعة</button>
          <button className="btn btn-accent" onClick={() => downloadReport("csv")}>تصدير CSV (Excel)</button>
          <button className="btn btn-outline" onClick={() => downloadReport("json")}>تصدير JSON</button>
        </div>
      </div>
    </div>
  );
}

export function BackupsPage({ token }: { token: string }) {
  const [backups, setBackups] = useState<BackupItem[]>([]);
  const [passphrase, setPassphrase] = useState("");
  const [restoreDir, setRestoreDir] = useState("C:\Temp\SmartLawyerRestoreTest");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    try { setBackups(await api.listBackups(token)); }
    catch (e) { setErr((e as Error).message); }
  };
  useEffect(() => { load(); }, [token]);

  const create = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(null); setMsg(null);
    try {
      await api.createBackup(token, passphrase);
      setMsg("تم إنشاء نسخة احتياطية مشفّرة (AES-256-GCM) بنجاح.");
      await load();
    } catch (ex) { setErr((ex as Error).message); }
  };

  return (
    <div>
      <div className="page-header"><h1>النسخ الاحتياطي المشفّر والاستعادة (AES-256-GCM)</h1></div>
      {err && <div className="alert alert-err">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}
      <div className="card">
        <h2>إنشاء نسخة احتياطية محلية مشفّرة</h2>
        <form onSubmit={create} className="form-grid" autoComplete="off">
          <label className="field-label">عبارة مرور التشفير (8 أحرف فأكثر)
            <input type="password" autoComplete="new-password" value={passphrase} onChange={(e) => setPassphrase(e.target.value)} required />
          </label>
          <label className="field-label">مجلد اختبار الاستعادة
            <input value={restoreDir} onChange={(e) => setRestoreDir(e.target.value)} />
          </label>
          <button className="btn btn-primary" type="submit">إنشاء نسخة مشفّرة</button>
        </form>
      </div>
      <div className="card">
        <h2>النسخ الاحتياطية المحفوظة ({backups.length})</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>التاريخ</th><th>الحجم</th><th>التشفير</th><th>البصمة</th><th>إجراءات</th></tr></thead>
            <tbody>
              {backups.map((b) => (
                <tr key={b.id}>
                  <td className="mono">{b.created_at}</td>
                  <td>{(b.file_size_bytes / 1024).toFixed(1)} KB</td>
                  <td className="mono">{b.encryption_algorithm}</td>
                  <td className="mono">{b.sha256_hash.slice(0, 14)}...</td>
                  <td>
                    <div className="row-actions">
                      <button className="btn btn-outline btn-sm" disabled={passphrase.length < 8} onClick={() => api.verifyBackup(token, b.id, passphrase).then((r) => setMsg(r.integrity_valid ? "✓ النسخة سليمة وكلمة المرور صحيحة." : "فشل التحقق.")).catch((e) => setErr(e.message))}>تحقق</button>
                      <button className="btn btn-accent btn-sm" disabled={passphrase.length < 8} onClick={() => api.restoreBackup(token, b.id, passphrase, restoreDir).then((r) => setMsg(`✓ تمت الاستعادة إلى ${r.target_dir} (${r.restored_files_count} ملف).`)).catch((e) => setErr(e.message))}>اختبار الاستعادة</button>
                    </div>
                  </td>
                </tr>
              ))}
              {backups.length === 0 && <tr><td colSpan={5}>لا توجد نسخ احتياطية بعد.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
