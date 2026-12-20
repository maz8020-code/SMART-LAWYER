import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import type { BackupItem, StorageInfo, CaseItem, DocumentItem, LawPresetItem, LegalArticleItem, LegalLibraryDocItem } from "../types/api";

export function DocumentsPage({ token, readOnly = false }: { token: string; readOnly?: boolean }) {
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
      fd.append("doc_category", category);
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
      {!readOnly && (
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
      )}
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
                      <button className="btn btn-primary btn-sm" onClick={async () => { try { const blob = await api.fetchDocumentBlob(token, d.id, false); const url = URL.createObjectURL(blob); window.open(url, "_blank", "noopener,noreferrer"); setTimeout(() => URL.revokeObjectURL(url), 60000); } catch (e) { setErr((e as Error).message); } }}>عرض</button>
                      {!readOnly && (
                        <>
                          <button className="btn btn-outline btn-sm" onClick={() => api.runOcr(token, d.id).then(() => { setMsg("اكتمل OCR المحلي؛ يرجى مراجعة النص يدوياً."); load(); }).catch((e) => setErr(e.message))}>تشغيل OCR</button>
                          <button className="btn btn-outline btn-sm" onClick={() => api.verifyDocument(token, d.id).then((r) => setMsg(r.intact ? "✓ الأصل سليم ولم يتعرض لأي تعديل (SHA-256 متطابق)." : "⚠ تحذير: فشل التحقق من سلامة الملف!")).catch((e) => setErr(e.message))}>فحص SHA-256</button>
                        </>
                      )}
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

export function LegalLibraryPage({ token, readOnly = false }: { token: string; readOnly?: boolean }) {
  const [subTab, setSubTab] = useState<"files" | "articles">("files");
  const [presets, setPresets] = useState<LawPresetItem[]>([]);
  const [lawDocs, setLawDocs] = useState<LegalLibraryDocItem[]>([]);
  const [articles, setArticles] = useState<LegalArticleItem[]>([]);

  // File upload state
  const [selectedPreset, setSelectedPreset] = useState("PENAL_CODE");
  const [docLawName, setDocLawName] = useState("قانون الجرائم والعقوبات اليمني");
  const [docLawNumber, setDocLawNumber] = useState("12");
  const [docIssueYear, setDocIssueYear] = useState("1994");
  const [docSource, setDocSource] = useState("");
  const [docStatus, setDocStatus] = useState("IN_FORCE");
  const [docNotes, setDocNotes] = useState("");
  const [autoExtract, setAutoExtract] = useState(true);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [uploading, setUploading] = useState(false);

  // Filter state for uploaded law files
  const [filterCat, setFilterCat] = useState("ALL");
  const [docSearch, setDocSearch] = useState("");

  // Text article form state
  const [q, setQ] = useState("");
  const [artPreset, setArtPreset] = useState("PENAL_CODE");
  const [lawName, setLawName] = useState("قانون الجرائم والعقوبات اليمني");
  const [artNum, setArtNum] = useState("");
  const [artText, setArtText] = useState("");
  const [source, setSource] = useState("");
  const [status, setStatus] = useState("IN_FORCE");

  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const loadAll = async (searchDocs = docSearch, cat = filterCat, searchArts = q) => {
    try {
      const [ps, ds, arts] = await Promise.all([
        api.listLawPresets(token),
        api.listLegalDocuments(token, searchDocs, cat),
        api.searchArticles(token, searchArts),
      ]);
      setPresets(ps);
      setLawDocs(ds);
      setArticles(arts);
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  useEffect(() => {
    loadAll("", "ALL", "");
  }, [token]);

  const applyDocPreset = (code: string) => {
    setSelectedPreset(code);
    const found = presets.find((p) => p.code === code);
    if (found) {
      setDocLawName(code === "CUSTOM" ? "" : found.title_ar);
      setDocLawNumber(found.default_law_number || "");
      setDocIssueYear(found.default_issue_year ? String(found.default_issue_year) : "");
    }
  };

  const applyArticlePreset = (code: string) => {
    setArtPreset(code);
    const found = presets.find((p) => p.code === code);
    if (found) {
      setLawName(code === "CUSTOM" ? "" : found.title_ar);
    }
  };

  const handleUploadFiles = async (e: React.FormEvent) => {
    e.preventDefault();
    if (selectedFiles.length === 0) {
      setErr("يرجى اختيار صورة قانون أو ملف PDF أو مجموعة ملفات أولاً.");
      return;
    }
    setErr(null);
    setMsg(null);
    setUploading(true);
    try {
      const fd = new FormData();
      selectedFiles.forEach((f) => fd.append("files", f));
      fd.append("law_category", selectedPreset);
      fd.append("legislation_name", docLawName.trim());
      if (docLawNumber.trim()) fd.append("law_number", docLawNumber.trim());
      if (docIssueYear.trim()) fd.append("issue_year", docIssueYear.trim());
      if (docSource.trim()) fd.append("official_source", docSource.trim());
      fd.append("legal_status", docStatus);
      if (docNotes.trim()) fd.append("notes", docNotes.trim());
      fd.append("auto_extract_text", String(autoExtract));

      const res = await api.uploadLegalDocuments(token, fd);
      setSelectedFiles([]);
      setDocNotes("");
      const inputEl = document.getElementById("legal-lib-file-input") as HTMLInputElement | null;
      if (inputEl) inputEl.value = "";
      setMsg(
        res.legal_status === "UNVERIFIED"
          ? `تم حفظ ${res.uploaded_count} ملف/ملفات في المكتبة القانونية مع بصمة SHA-256 (بوسم UNVERIFIED لعدم إدخال المصدر الرسمي).`
          : `تم حفظ ${res.uploaded_count} ملف/ملفات موثّقة في المكتبة القانونية بنجاح مع بصمة SHA-256.`
      );
      await loadAll(docSearch, filterCat, q);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setUploading(false);
    }
  };

  const openOrDownloadDoc = async (doc: LegalLibraryDocItem, download: boolean) => {
    setErr(null);
    try {
      const blob = await api.fetchLegalDocumentBlob(token, doc.id, download);
      const url = URL.createObjectURL(blob);
      if (download) {
        const a = document.createElement("a");
        a.href = url;
        a.download = doc.original_filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
      } else {
        window.open(url, "_blank", "noopener,noreferrer");
      }
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  const removeDoc = async (doc: LegalLibraryDocItem) => {
    setErr(null);
    setMsg(null);
    try {
      await api.deleteLegalDocument(token, doc.id);
      setMsg(`تم حذف الملف "${doc.original_filename}" من المكتبة.`);
      await loadAll(docSearch, filterCat, q);
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  const submitArticle = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    try {
      const created = await api.createArticle(token, {
        jurisdiction_code: "YE",
        legislation_name: lawName,
        article_number: artNum,
        article_text: artText,
        official_source: source || null,
        legal_status: status,
      });
      setArtNum("");
      setArtText("");
      setSource("");
      setMsg(
        created.legal_status === "UNVERIFIED"
          ? "تم الحفظ بوسم UNVERIFIED تلقائياً لعدم إدخال مصدر رسمي موثّق."
          : "تم حفظ المادة القانونية الموثّقة بنجاح."
      );
      await loadAll(docSearch, filterCat, q);
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  const formatSize = (bytes: number) => {
    if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
    return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  };

  return (
    <div>
      <div className="page-header">
        <h1>المكتبة القانونية اليمنية (YE)</h1>
        <div className="row-actions">
          <button
            type="button"
            className={`btn ${subTab === "files" ? "btn-primary" : "btn-outline"}`}
            onClick={() => setSubTab("files")}
          >
            ملفات وصور القوانين ({lawDocs.length})
          </button>
          <button
            type="button"
            className={`btn ${subTab === "articles" ? "btn-primary" : "btn-outline"}`}
            onClick={() => setSubTab("articles")}
          >
            المواد القانونية النصية ({articles.length})
          </button>
        </div>
      </div>

      {err && <div className="alert alert-err">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}

      {subTab === "files" && (
        <>
          {!readOnly && (
          <div className="card">
            <h2>رفع صورة قانون أو ملف PDF أو مجموعة ملفات</h2>
            <form onSubmit={handleUploadFiles}>
              <div className="form-grid">
                <label className="field-label">
                  تهيئة سريعة للقانون (التصنيف)
                  <select value={selectedPreset} onChange={(e) => applyDocPreset(e.target.value)}>
                    {presets.map((p) => (
                      <option key={p.code} value={p.code}>{p.title_ar}</option>
                    ))}
                  </select>
                </label>
                <label className="field-label">
                  اسم القانون / التشريع
                  <input
                    value={docLawName}
                    onChange={(e) => setDocLawName(e.target.value)}
                    placeholder="مثال: قانون الجرائم والعقوبات اليمني"
                    required
                  />
                </label>
                <label className="field-label">
                  رقم القانون (اختياري)
                  <input
                    value={docLawNumber}
                    onChange={(e) => setDocLawNumber(e.target.value)}
                    placeholder="مثال: 12"
                  />
                </label>
                <label className="field-label">
                  سنة الإصدار (اختياري)
                  <input
                    type="number"
                    value={docIssueYear}
                    onChange={(e) => setDocIssueYear(e.target.value)}
                    placeholder="1994"
                  />
                </label>
                <label className="field-label">
                  المصدر الرسمي (الجريدة الرسمية / المرجع)
                  <input
                    value={docSource}
                    onChange={(e) => setDocSource(e.target.value)}
                    placeholder="يُوسم UNVERIFIED إن تُرك فارغاً"
                  />
                </label>
                <label className="field-label">
                  الحالة القانونية
                  <select value={docStatus} onChange={(e) => setDocStatus(e.target.value)}>
                    <option value="IN_FORCE">ساري (IN_FORCE)</option>
                    <option value="AMENDED">معدّل (AMENDED)</option>
                    <option value="REPEALED">ملغى (REPEALED)</option>
                    <option value="UNVERIFIED">غير موثّق (UNVERIFIED)</option>
                  </select>
                </label>
              </div>

              <div className="form-grid" style={{ marginTop: 12 }}>
                <label className="field-label" style={{ gridColumn: "1 / -1" }}>
                  اختيار ملف PDF أو صورة قانون أو مجموعة ملفات دفعة واحدة (PDF / PNG / JPG / TIFF / DOCX)
                  <input
                    id="legal-lib-file-input"
                    type="file"
                    multiple
                    accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,.docx,.doc"
                    onChange={(e) => setSelectedFiles(Array.from(e.target.files || []))}
                  />
                </label>
                <label className="field-label" style={{ gridColumn: "1 / -1" }}>
                  ملاحظات حول الملفات (اختياري)
                  <input
                    value={docNotes}
                    onChange={(e) => setDocNotes(e.target.value)}
                    placeholder="مثال: النسخة الكاملة مع تعديلات 2020 أو صفحات الباب الثالث..."
                  />
                </label>
              </div>

              {selectedFiles.length > 0 && (
                <div style={{ marginTop: 10, padding: 10, background: "#f8fafc", borderRadius: 8, border: "1px solid #e2e8f0" }}>
                  <strong style={{ fontSize: 13 }}>الملفات المحددة للرفع ({selectedFiles.length}):</strong>
                  <ul style={{ margin: "6px 0 0", paddingRight: 18, fontSize: 12.5 }}>
                    {selectedFiles.map((f, idx) => (
                      <li key={`${f.name}-${idx}`}>
                        {f.name} <span style={{ color: "#64748b" }}>({formatSize(f.size)})</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div style={{ marginTop: 12, display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
                <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={autoExtract}
                    onChange={(e) => setAutoExtract(e.target.checked)}
                    style={{ width: "auto" }}
                  />
                  استخراج النص تلقائياً من PDF/الصور لتفعيل البحث داخل محتوى القانون
                </label>
                <button className="btn btn-primary" type="submit" disabled={uploading}>
                  {uploading ? "جاري الرفع والأرشفة..." : `رفع وحفظ في المكتبة (${selectedFiles.length || 1})`}
                </button>
              </div>
            </form>
          </div>
          )}

          <div className="card">
            <h2>مكتبة ملفات القوانين المحفوظة ({lawDocs.length})</h2>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 12 }}>
              <button
                type="button"
                className={`btn btn-sm ${filterCat === "ALL" ? "btn-primary" : "btn-outline"}`}
                onClick={() => {
                  setFilterCat("ALL");
                  loadAll(docSearch, "ALL", q);
                }}
              >
                الكل
              </button>
              {presets.map((p) => (
                <button
                  key={p.code}
                  type="button"
                  className={`btn btn-sm ${filterCat === p.code ? "btn-primary" : "btn-outline"}`}
                  onClick={() => {
                    setFilterCat(p.code);
                    loadAll(docSearch, p.code, q);
                  }}
                >
                  {p.title_ar}
                </button>
              ))}
            </div>

            <div className="row-actions" style={{ marginBottom: 12 }}>
              <input
                style={{ flex: 1 }}
                value={docSearch}
                onChange={(e) => setDocSearch(e.target.value)}
                placeholder="ابحث باسم القانون أو اسم الملف أو داخل نص ملفات PDF..."
              />
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => loadAll(docSearch, filterCat, q)}
              >
                بحث
              </button>
            </div>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>القانون والتصنيف</th>
                    <th>الملف والحجم</th>
                    <th>الحالة</th>
                    <th>استخراج النص / البصمة</th>
                    <th>إجراءات</th>
                  </tr>
                </thead>
                <tbody>
                  {lawDocs.map((d) => (
                    <tr key={d.id}>
                      <td>
                        <strong>{d.legislation_name}</strong>
                        <div style={{ fontSize: 11.5, color: "#64748b" }}>
                          {d.law_category_label}
                          {d.law_number ? ` — رقم ${d.law_number}` : ""}
                          {d.issue_year ? ` لسنة ${d.issue_year}` : ""}
                        </div>
                        {d.notes && <div style={{ fontSize: 11.5, color: "#475569", marginTop: 2 }}>{d.notes}</div>}
                      </td>
                      <td>
                        <div>{d.original_filename}</div>
                        <div style={{ fontSize: 11.5, color: "#64748b" }}>{formatSize(d.file_size_bytes)} • {d.file_extension.toUpperCase()}</div>
                      </td>
                      <td>
                        <span className={`pill ${d.legal_status === "IN_FORCE" ? "pill-ok" : "pill-warn"}`}>
                          {d.legal_status}
                        </span>
                      </td>
                      <td>
                        <span className="pill pill-info">{d.ocr_status}</span>
                        <div className="mono" style={{ fontSize: 11, color: "#64748b", marginTop: 3 }}>
                          SHA: {d.sha256_hash.slice(0, 14)}...
                        </div>
                      </td>
                      <td>
                        <div className="row-actions">
                          <button type="button" className="btn btn-primary btn-sm" onClick={() => openOrDownloadDoc(d, false)}>
                            عرض
                          </button>
                          {!readOnly && (
                            <>
                              <button type="button" className="btn btn-outline btn-sm" onClick={() => openOrDownloadDoc(d, true)}>
                                تحميل
                              </button>
                              <button type="button" className="btn btn-danger btn-sm" onClick={() => removeDoc(d)}>
                                حذف
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                  {lawDocs.length === 0 && (
                    <tr>
                      <td colSpan={5}>لا توجد ملفات قوانين مرفوعة في هذا التصنيف بعد. استخدم النموذج أعلاه لرفع ملفات PDF أو صور القوانين.</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {subTab === "articles" && (
        <>
          {!readOnly && (
          <div className="card">
            <h2>إضافة مادة قانونية نصية</h2>
            <form onSubmit={submitArticle}>
              <div className="form-grid">
                <label className="field-label">
                  تهيئة سريعة للقانون
                  <select value={artPreset} onChange={(e) => applyArticlePreset(e.target.value)}>
                    {presets.map((p) => (
                      <option key={p.code} value={p.code}>{p.title_ar}</option>
                    ))}
                  </select>
                </label>
                <label className="field-label">
                  اسم القانون / التشريع
                  <input value={lawName} onChange={(e) => setLawName(e.target.value)} required />
                </label>
                <label className="field-label">
                  رقم المادة
                  <input value={artNum} onChange={(e) => setArtNum(e.target.value)} required />
                </label>
                <label className="field-label">
                  المصدر الرسمي (الجريدة الرسمية / المرجع)
                  <input value={source} onChange={(e) => setSource(e.target.value)} placeholder="يُوسم UNVERIFIED إن تُرك فارغاً" />
                </label>
                <label className="field-label">
                  الحالة
                  <select value={status} onChange={(e) => setStatus(e.target.value)}>
                    <option value="IN_FORCE">ساري (IN_FORCE)</option>
                    <option value="AMENDED">معدّل (AMENDED)</option>
                    <option value="REPEALED">ملغى (REPEALED)</option>
                    <option value="UNVERIFIED">غير موثّق (UNVERIFIED)</option>
                  </select>
                </label>
              </div>
              <label className="field-label" style={{ marginTop: 10 }}>
                نص المادة
                <textarea rows={3} value={artText} onChange={(e) => setArtText(e.target.value)} required />
              </label>
              <div style={{ marginTop: 10 }}>
                <button className="btn btn-primary" type="submit">حفظ في المكتبة</button>
              </div>
            </form>
          </div>
          )}
          <div className="card">
            <h2>البحث في المواد ({articles.length})</h2>
            <div className="row-actions" style={{ marginBottom: 12 }}>
              <input style={{ flex: 1 }} value={q} onChange={(e) => setQ(e.target.value)} placeholder="ابحث باسم القانون أو نص المادة..." />
              <button className="btn btn-outline" onClick={() => loadAll(docSearch, filterCat, q)}>بحث</button>
            </div>
            <div className="table-wrap">
              <table>
                <thead><tr><th>القانون</th><th>المادة</th><th>النص</th><th>الحالة</th></tr></thead>
                <tbody>
                  {articles.map((a) => (
                    <tr key={a.id}>
                      <td><strong>{a.legislation_name}</strong></td>
                      <td>مادة {a.article_number}</td>
                      <td>{a.article_text}</td>
                      <td><span className={`pill ${a.legal_status === "IN_FORCE" ? "pill-ok" : "pill-warn"}`}>{a.legal_status}</span></td>
                    </tr>
                  ))}
                  {articles.length === 0 && <tr><td colSpan={4}>لا توجد مواد قانونية مضافة بعد.</td></tr>}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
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

export function SearchReportsPage({ token, readOnly = false }: { token: string; readOnly?: boolean }) {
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
      {!readOnly && (
      <div className="card">
        <h2>تصدير تقارير القضايا (غير مالية)</h2>
        <div className="row-actions">
          <button className="btn btn-primary" onClick={() => downloadReport("html")}>تصدير HTML للطباعة</button>
          <button className="btn btn-accent" onClick={() => downloadReport("csv")}>تصدير CSV (Excel)</button>
          <button className="btn btn-outline" onClick={() => downloadReport("json")}>تصدير JSON</button>
        </div>
      </div>
      )}
    </div>
  );
}

export function BackupsPage({ token }: { token: string }) {
  const [backups, setBackups] = useState<BackupItem[]>([]);
  const [storageInfo, setStorageInfo] = useState<StorageInfo | null>(null);
  const [targetRoot, setTargetRoot] = useState("");
  const [migrating, setMigrating] = useState(false);
  const [passphrase, setPassphrase] = useState("");
  const [restoreDir, setRestoreDir] = useState("D:\\SMART-LAWYER-RESTORE-TEST");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    try {
      const [bList, sInfo] = await Promise.all([
        api.listBackups(token),
        api.getStorageInfo(token).catch(() => null),
      ]);
      setBackups(bList);
      if (sInfo) {
        setStorageInfo(sInfo);
        const nonOs = sInfo.available_drives.find((d) => !d.is_system_drive);
        if (!targetRoot) {
          setTargetRoot(nonOs ? nonOs.recommended_path : sInfo.configured_next_root);
        }
        if (nonOs) {
          setRestoreDir(`${nonOs.root}SMART-LAWYER-RESTORE-TEST`);
        }
      }
    } catch (e) {
      setErr((e as Error).message);
    }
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

  const handleMigrateStorage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!targetRoot.trim()) return;
    setErr(null); setMsg(null); setMigrating(true);
    try {
      const res = await api.migrateStorage(token, targetRoot.trim(), false);
      setMsg(`${res.message} (ملفات الخزنة المنقولة: ${res.copied_vault_files} | النسخ الاحتياطية: ${res.copied_backup_files})`);
      await load();
    } catch (ex) {
      setErr((ex as Error).message);
    } finally {
      setMigrating(false);
    }
  };

  return (
    <div>
      <div className="page-header"><h1>مسار التخزين الآمن والنسخ الاحتياطي المشفّر (AES-256-GCM)</h1></div>
      {err && <div className="alert alert-err">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}

      {storageInfo && (
        <div
          className="card"
          style={{
            borderInlineStart: storageInfo.on_system_drive ? "4px solid #b45309" : "4px solid #047857",
          }}
        >
          <h2>مسار حفظ القضايا والملفات والقوانين (حماية من فرمتة ويندوز)</h2>
          <p style={{ margin: "0 0 10px", fontSize: 13.5, color: "#475569" }}>
            يحفظ التطبيق قاعدة البيانات وخزنة الملفات والقوانين تلقائياً على قرص منفصل عن قرص نظام ويندوز ({storageInfo.system_drive || "C:"}) حتى لا تتعرض البيانات للمسح عند إعادة تثبيت أو فرمتة ويندوز.
          </p>
          <div style={{ display: "grid", gap: 6, marginBottom: 12, fontSize: 13.5 }}>
            <div>
              <strong>الحالة الحالية: </strong>
              {storageInfo.on_system_drive ? (
                <span className="pill warn">⚠️ محفوظ على قرص ويندوز ({storageInfo.system_drive}) — يُنصح بالنقل لقرص آخر</span>
              ) : (
                <span className="pill ok">✓ آمن ومحفوظ خارج قرص ويندوز ({storageInfo.system_drive || "C:"})</span>
              )}
            </div>
            <div><strong>المجلد النشط حالياً: </strong><span className="mono">{storageInfo.data_root}</span></div>
            <div><strong>مجلد الخزنة (الملفات والقوانين): </strong><span className="mono">{storageInfo.vault_dir}</span></div>
            {storageInfo.configured_next_root !== storageInfo.data_root && (
              <div className="alert alert-ok" style={{ marginTop: 6 }}>
                المسار المجهّز للتشغيل القادم: <span className="mono">{storageInfo.configured_next_root}</span> — أعد تشغيل التطبيق لتفعيله.
              </div>
            )}
          </div>

          {storageInfo.available_drives.filter((d) => !d.is_system_drive).length > 0 && (
            <div style={{ marginBottom: 12 }}>
              <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 6 }}>الأقراص المتاحة خارج قرص ويندوز (اضغط لاختيار القرص):</div>
              <div className="row-actions" style={{ flexWrap: "wrap" }}>
                {storageInfo.available_drives
                  .filter((d) => !d.is_system_drive)
                  .map((d) => (
                    <button
                      key={d.letter}
                      type="button"
                      className={`btn btn-sm ${targetRoot === d.recommended_path ? "btn-primary" : "btn-outline"}`}
                      onClick={() => setTargetRoot(d.recommended_path)}
                    >
                      {d.recommended_path} ({d.free_gb} GB متاحة)
                    </button>
                  ))}
              </div>
            </div>
          )}

          <form onSubmit={handleMigrateStorage} className="form-grid" autoComplete="off">
            <label className="field-label" style={{ gridColumn: "span 2" }}>مسار الحفظ المطلوب (يجب أن يكون خارج قرص ويندوز)
              <input
                value={targetRoot}
                onChange={(e) => setTargetRoot(e.target.value)}
                placeholder="مثال: D:\SMART-LAWYER-DATA أو E:\SMART-LAWYER-DATA"
                required
              />
            </label>
            <button className="btn btn-primary" type="submit" disabled={migrating}>
              {migrating ? "جارٍ نقل البيانات بأمان..." : "نقل وحفظ البيانات إلى هذا القرص"}
            </button>
          </form>
        </div>
      )}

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
