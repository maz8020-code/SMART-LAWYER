import React, { useEffect, useState } from "react";
import type { CaseCatalogItem, UserProfile } from "../types/api";

interface V19Props {
  token: string;
  user: UserProfile;
}

const API_BASE = "/api/v1";

async function reqJson(url: string, token: string, init?: RequestInit) {
  const res = await fetch(url, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(init?.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let msg = `خطأ (${res.status})`;
    try {
      const data = await res.json();
      msg = data.detail || msg;
    } catch {}
    throw new Error(msg);
  }
  return res.json();
}

async function reqBlobDownload(url: string, token: string, fallbackName: string, init?: RequestInit) {
  const res = await fetch(url, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(init?.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let msg = `فشل التحميل (${res.status})`;
    try {
      const data = await res.json();
      msg = data.detail || msg;
    } catch {}
    throw new Error(msg);
  }
  const blob = await res.blob();
  const cd = res.headers.get("Content-Disposition") || "";
  let filename = fallbackName;
  const utfMatch = cd.match(/filename\*=UTF-8''([^;]+)/i);
  const stdMatch = cd.match(/filename="?([^";]+)"?/i);
  if (utfMatch) filename = decodeURIComponent(utfMatch[1]);
  else if (stdMatch) filename = stdMatch[1];

  const objUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(objUrl), 1000);
}

export function DeadlinesAndTimelinePage({ token, user }: V19Props) {
  const isReadOnly = user.role_code === "read_only";
  const [cases, setCases] = useState<CaseCatalogItem[]>([]);
  const [notificationDate, setNotificationDate] = useState(new Date().toISOString().slice(0, 10));
  const [caseType, setCaseType] = useState("civil_appeal");
  const [customDays, setCustomDays] = useState(30);
  const [skipWeekend, setSkipWeekend] = useState(true);
  const [selectedCaseId, setSelectedCaseId] = useState("");
  const [addToCalendar, setAddToCalendar] = useState(true);
  const [calcResult, setCalcResult] = useState<any>(null);
  const [timeline, setTimeline] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    reqJson(`${API_BASE}/cases?limit=200`, token)
      .then((data) => setCases(Array.isArray(data) ? data : data.items || []))
      .catch(() => {});
  }, [token]);

  const handleCalculate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null); setMsg(null);
    try {
      const res = await reqJson(`${API_BASE}/deadlines/calculate`, token, {
        method: "POST",
        body: JSON.stringify({
          notification_date: notificationDate,
          case_type: caseType,
          custom_days: caseType === "custom" ? Number(customDays) : undefined,
          skip_weekend: skipWeekend,
          case_id: selectedCaseId || null,
          add_to_calendar: !isReadOnly && addToCalendar,
        }),
      });
      setCalcResult(res);
      if (res.created_task_id) {
        setMsg("✓ تم حساب الموعد وإضافته مباشرةً إلى تقويم المهام والتنبيهات.");
      }
    } catch (ex) {
      setErr((ex as Error).message);
    }
  };

  const loadTimeline = async (cid: string) => {
    setSelectedCaseId(cid);
    if (!cid) { setTimeline(null); return; }
    try {
      const data = await reqJson(`${API_BASE}/cases/${cid}/timeline-hijri`, token);
      setTimeline(data);
    } catch (ex) {
      setErr((ex as Error).message);
    }
  };

  return (
    <div>
      <div className="page-header">
        <h1>حاسبة مواعيد الطعن والخط الزمني الهجري</h1>
      </div>
      {err && <div className="alert alert-err">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}

      <div className="card">
        <h2>حاسبة مواعيد الطعن الذكية (هجري + ميلادي)</h2>
        <form onSubmit={handleCalculate} className="form-grid">
          <label className="field-label">
            تاريخ إعلان/استلام الحكم
            <input type="date" value={notificationDate} onChange={(e) => setNotificationDate(e.target.value)} required />
          </label>
          <label className="field-label">
            نوع الطعن / القضية
            <select value={caseType} onChange={(e) => setCaseType(e.target.value)}>
              <option value="civil_appeal">استئناف مدني (60 يوماً)</option>
              <option value="civil_cassation">طعن بالنقض مدني (60 يوماً)</option>
              <option value="commercial_appeal">استئناف تجاري (30 يوماً)</option>
              <option value="personal_status_appeal">استئناف أحوال شخصية (30 يوماً)</option>
              <option value="criminal_appeal">استئناف جزائي (15 يوماً)</option>
              <option value="criminal_cassation">طعن بالنقض جزائي (40 يوماً)</option>
              <option value="custom">مدة مخصّصة يدوياً</option>
            </select>
          </label>
          {caseType === "custom" && (
            <label className="field-label">
              عدد الأيام المخصّص
              <input type="number" min={1} max={730} value={customDays} onChange={(e) => setCustomDays(Number(e.target.value))} />
            </label>
          )}
          <label className="field-label">
            ربط بقضية (اختياري)
            <select value={selectedCaseId} onChange={(e) => loadTimeline(e.target.value)}>
              <option value="">— بدون ربط بقضية —</option>
              {cases.map((c) => (
                <option key={c.id} value={c.id}>{c.case_number} — {c.title}</option>
              ))}
            </select>
          </label>
          <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
            <input type="checkbox" style={{ width: "auto" }} checked={skipWeekend} onChange={(e) => setSkipWeekend(e.target.checked)} />
            ترحيل الموعد عن عطلة الجمعة/السبت
          </label>
          {!isReadOnly && (
            <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
              <input type="checkbox" style={{ width: "auto" }} checked={addToCalendar} onChange={(e) => setAddToCalendar(e.target.checked)} />
              إضافة تلقائياً إلى تنبيهات المكتب
            </label>
          )}
          <div>
            <button type="submit" className="btn btn-primary">حساب الموعد القانوني</button>
          </div>
        </form>

        {calcResult && (
          <div style={{ marginTop: 14, padding: 14, borderRadius: 10, background: "#ecfdf5", border: "1px solid #a7f3d0" }}>
            <div style={{ fontSize: 15, fontWeight: 700, color: "#065f46" }}>
              آخر موعد لـ {calcResult.label_ar}: <span className="mono">{calcResult.final_due_date}</span> — {calcResult.final_due_hijri}
            </div>
            <div style={{ fontSize: 13, color: "#334155", marginTop: 4 }}>
              تاريخ الإعلان: <span className="mono">{calcResult.notification_date}</span> ({calcResult.notification_hijri}) • المدة: {calcResult.days_counted} يوماً
              {calcResult.weekend_shifted && " • تم الترحيل من عطلة نهاية الأسبوع."}
            </div>
            <div style={{ fontSize: 12, color: "#475569", marginTop: 4 }}>{calcResult.note_ar}</div>
          </div>
        )}
      </div>

      <div className="card">
        <h2>الخط الزمني المرئي للقضية (هجري / ميلادي)</h2>
        <select value={selectedCaseId} onChange={(e) => loadTimeline(e.target.value)} style={{ maxWidth: 420, marginBottom: 12 }}>
          <option value="">— اختر قضية لعرض خطها الزمني —</option>
          {cases.map((c) => (
            <option key={c.id} value={c.id}>{c.case_number} — {c.title}</option>
          ))}
        </select>

        {timeline && timeline.events?.length > 0 ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {timeline.events.map((ev: any, idx: number) => (
              <div key={idx} style={{ display: "flex", gap: 12, padding: 10, borderInlineStart: "4px solid #1a365d", background: "#f8fafc", borderRadius: 8 }}>
                <div style={{ minWidth: 150, fontSize: 12.5, color: "#047857", fontWeight: 700 }}>
                  <div className="mono">{ev.event_date}</div>
                  <div>{ev.hijri_ar}</div>
                </div>
                <div>
                  <span className="pill pill-info" style={{ marginInlineEnd: 6 }}>{ev.label_ar}</span>
                  <strong>{ev.title}</strong>
                  {ev.detail && <div style={{ fontSize: 12.5, color: "#475569", marginTop: 3 }}>{ev.detail}</div>}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p style={{ fontSize: 13, color: "#64748b" }}>اختر قضية لعرض التسلسل الزمني الكامل للوكالة والجلسات والأدلة والمستندات ومواعيد الطعن.</p>
        )}
      </div>
    </div>
  );
}

export function ToolkitAndCustomTemplatesPage({ token, user }: V19Props) {
  const isReadOnly = user.role_code === "read_only";
  const [templates, setTemplates] = useState<any[]>([]);
  const [placeholders, setPlaceholders] = useState<string[]>([]);
  const [cases, setCases] = useState<CaseCatalogItem[]>([]);
  const [tplName, setTplName] = useState("");
  const [tplFile, setTplFile] = useState<File | null>(null);
  const [renderCaseId, setRenderCaseId] = useState("");
  const [mergeFiles, setMergeFiles] = useState<FileList | null>(null);
  const [splitFile, setSplitFile] = useState<File | null>(null);
  const [splitPages, setSplitPages] = useState("1-2");
  const [rotateFile, setRotateFile] = useState<File | null>(null);
  const [rotateAngle, setRotateAngle] = useState("90");
  const [compressFile, setCompressFile] = useState<File | null>(null);
  const [exportCaseId, setExportCaseId] = useState("");
  const [exportPass, setExportPass] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const loadTemplates = () => {
    reqJson(`${API_BASE}/custom-templates`, token)
      .then((d) => { setTemplates(d.templates || []); setPlaceholders(d.placeholders || []); })
      .catch(() => {});
  };

  useEffect(() => {
    loadTemplates();
    reqJson(`${API_BASE}/cases?limit=200`, token)
      .then((d) => setCases(Array.isArray(d) ? d : d.items || []))
      .catch(() => {});
  }, [token]);

  const handleUploadTpl = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tplFile) return;
    setErr(null); setMsg(null);
    const fd = new FormData();
    fd.append("name", tplName);
    fd.append("file", tplFile);
    try {
      await reqJson(`${API_BASE}/custom-templates/upload`, token, { method: "POST", body: fd });
      setTplName(""); setTplFile(null);
      setMsg("✓ تم رفع القالب المخصّص وحفظه بنجاح.");
      loadTemplates();
    } catch (ex) {
      setErr((ex as Error).message);
    }
  };

  const handleRenderTpl = async (tid: string, name: string) => {
    setErr(null); setMsg(null);
    try {
      await reqBlobDownload(`${API_BASE}/custom-templates/${tid}/render`, token, `${name}.docx`, {
        method: "POST",
        body: JSON.stringify({ case_id: renderCaseId || null }),
      });
      setMsg("✓ تم توليد مستند Word من القالب المخصّص.");
    } catch (ex) {
      setErr((ex as Error).message);
    }
  };

  const handleMerge = async () => {
    if (!mergeFiles || mergeFiles.length < 2) return setErr("اختر ملفي PDF على الأقل للدمج.");
    setErr(null); setMsg(null);
    const fd = new FormData();
    Array.from(mergeFiles).forEach((f) => fd.append("files", f));
    try {
      await reqBlobDownload(`${API_BASE}/pdf-tools/merge`, token, "merged.pdf", { method: "POST", body: fd });
      setMsg("✓ تم دمج ملفات PDF بنجاح.");
    } catch (ex) { setErr((ex as Error).message); }
  };

  const handleSplit = async () => {
    if (!splitFile) return setErr("اختر ملف PDF للتقسيم.");
    setErr(null); setMsg(null);
    const fd = new FormData();
    fd.append("file", splitFile);
    fd.append("pages", splitPages);
    try {
      await reqBlobDownload(`${API_BASE}/pdf-tools/split`, token, "extracted.pdf", { method: "POST", body: fd });
      setMsg("✓ تم استخراج الصفحات المحددة بنجاح.");
    } catch (ex) { setErr((ex as Error).message); }
  };

  const handleRotate = async () => {
    if (!rotateFile) return setErr("اختر ملف PDF للتدوير.");
    setErr(null); setMsg(null);
    const fd = new FormData();
    fd.append("file", rotateFile);
    fd.append("angle", rotateAngle);
    try {
      await reqBlobDownload(`${API_BASE}/pdf-tools/rotate`, token, "rotated.pdf", { method: "POST", body: fd });
      setMsg("✓ تم تدوير صفحات PDF بنجاح.");
    } catch (ex) { setErr((ex as Error).message); }
  };

  const handleCompress = async () => {
    if (!compressFile) return setErr("اختر ملف PDF للضغط.");
    setErr(null); setMsg(null);
    const fd = new FormData();
    fd.append("file", compressFile);
    try {
      await reqBlobDownload(`${API_BASE}/pdf-tools/compress`, token, "compressed.pdf", { method: "POST", body: fd });
      setMsg("✓ تم ضغط ملف PDF بنجاح.");
    } catch (ex) { setErr((ex as Error).message); }
  };

  const handleExportCase = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!exportCaseId) return;
    setErr(null); setMsg(null);
    try {
      await reqBlobDownload(`${API_BASE}/cases/${exportCaseId}/export-encrypted`, token, "case_bundle.slcase", {
        method: "POST",
        body: JSON.stringify({ passphrase: exportPass }),
      });
      setExportPass("");
      setMsg("✓ تم تصدير حزمة القضية المشفّرة (AES-256-GCM) بنجاح.");
    } catch (ex) { setErr((ex as Error).message); }
  };

  return (
    <div>
      <div className="page-header"><h1>قوالب المكتب المخصّصة وأدوات PDF وتصدير القضية المشفّر</h1></div>
      {err && <div className="alert alert-err">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}

      <div className="card">
        <h2>محرر قوالب المكتب المخصّصة (Word .docx)</h2>
        <p style={{ fontSize: 12.5, color: "#475569" }}>
          يمكنك وضع هذه المتغيرات داخل أي ملف Word: {placeholders.map((p) => <code key={p} className="mono" style={{ marginInlineEnd: 6 }}>{p}</code>)}
        </p>
        {!isReadOnly && (
          <form onSubmit={handleUploadTpl} className="form-grid" style={{ marginTop: 10 }}>
            <input placeholder="اسم القالب (مثال: إنذار إخلاء مخصّص)" value={tplName} onChange={(e) => setTplName(e.target.value)} required />
            <input type="file" accept=".docx" onChange={(e) => setTplFile(e.target.files?.[0] || null)} required />
            <button type="submit" className="btn btn-primary">رفع قالب المكتب</button>
          </form>
        )}
        <div style={{ marginTop: 12, display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
          <span style={{ fontSize: 13 }}>القضية للتعبئة التلقائية:</span>
          <select value={renderCaseId} onChange={(e) => setRenderCaseId(e.target.value)} style={{ maxWidth: 340 }}>
            <option value="">— تعبئة بيانات المكتب والتاريخ فقط —</option>
            {cases.map((c) => <option key={c.id} value={c.id}>{c.case_number} — {c.title}</option>)}
          </select>
        </div>
        <div className="table-wrap" style={{ marginTop: 10 }}>
          <table>
            <thead><tr><th>اسم القالب</th><th>الملف الأصلي</th><th>إجراء</th></tr></thead>
            <tbody>
              {templates.map((t) => (
                <tr key={t.id}>
                  <td><strong>{t.name}</strong></td>
                  <td className="mono">{t.original_filename}</td>
                  <td>
                    <button type="button" className="btn btn-sm btn-primary" disabled={isReadOnly} onClick={() => handleRenderTpl(t.id, t.name)}>
                      توليد Word
                    </button>
                  </td>
                </tr>
              ))}
              {templates.length === 0 && <tr><td colSpan={3}>لم يتم رفع قوالب مخصّصة بعد.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <h2>أدوات PDF المحلية المدمجة (بدون إنترنت)</h2>
        <div className="form-grid">
          <div style={{ padding: 10, background: "#f8fafc", borderRadius: 8 }}>
            <strong>1. دمج عدة ملفات PDF</strong>
            <input type="file" accept="application/pdf" multiple onChange={(e) => setMergeFiles(e.target.files)} style={{ marginTop: 6 }} />
            <button type="button" className="btn btn-sm btn-primary" disabled={isReadOnly} onClick={handleMerge} style={{ marginTop: 6 }}>دمج وتحميل</button>
          </div>
          <div style={{ padding: 10, background: "#f8fafc", borderRadius: 8 }}>
            <strong>2. استخراج / تقسيم صفحات</strong>
            <input type="file" accept="application/pdf" onChange={(e) => setSplitFile(e.target.files?.[0] || null)} style={{ marginTop: 6 }} />
            <input value={splitPages} onChange={(e) => setSplitPages(e.target.value)} placeholder="مثال: 1-3,5" style={{ marginTop: 6 }} />
            <button type="button" className="btn btn-sm btn-primary" disabled={isReadOnly} onClick={handleSplit} style={{ marginTop: 6 }}>استخراج</button>
          </div>
          <div style={{ padding: 10, background: "#f8fafc", borderRadius: 8 }}>
            <strong>3. تدوير الصفحات</strong>
            <input type="file" accept="application/pdf" onChange={(e) => setRotateFile(e.target.files?.[0] || null)} style={{ marginTop: 6 }} />
            <select value={rotateAngle} onChange={(e) => setRotateAngle(e.target.value)} style={{ marginTop: 6 }}>
              <option value="90">90° يمين</option>
              <option value="180">180°</option>
              <option value="270">270° يسار</option>
            </select>
            <button type="button" className="btn btn-sm btn-primary" disabled={isReadOnly} onClick={handleRotate} style={{ marginTop: 6 }}>تدوير</button>
          </div>
          <div style={{ padding: 10, background: "#f8fafc", borderRadius: 8 }}>
            <strong>4. ضغط حجم PDF</strong>
            <input type="file" accept="application/pdf" onChange={(e) => setCompressFile(e.target.files?.[0] || null)} style={{ marginTop: 6 }} />
            <button type="button" className="btn btn-sm btn-primary" disabled={isReadOnly} onClick={handleCompress} style={{ marginTop: 6 }}>ضغط وتحميل</button>
          </div>
        </div>
      </div>

      <div className="card">
        <h2>تصدير قضية كاملة كأرشيف مشفّر (.slcase — AES-256-GCM)</h2>
        <form onSubmit={handleExportCase} className="form-grid">
          <select value={exportCaseId} onChange={(e) => setExportCaseId(e.target.value)} required>
            <option value="">— اختر القضية —</option>
            {cases.map((c) => <option key={c.id} value={c.id}>{c.case_number} — {c.title}</option>)}
          </select>
          <input type="password" placeholder="كلمة مرور التشفير (6 أحرف فأكثر)" value={exportPass} onChange={(e) => setExportPass(e.target.value)} required minLength={6} />
          <button type="submit" className="btn btn-primary" disabled={isReadOnly}>تصدير حزمة مشفّرة</button>
        </form>
      </div>
    </div>
  );
}

export function ProductivityReportsPage({ token }: { token: string }) {
  const [report, setReport] = useState<any>(null);
  const [fw, setFw] = useState<any>(null);

  useEffect(() => {
    reqJson(`${API_BASE}/reports/productivity`, token).then(setReport).catch(() => {});
    reqJson(`${API_BASE}/settings/firewall-helper`, token).then(setFw).catch(() => {});
  }, [token]);

  return (
    <div>
      <div className="page-header">
        <h1>تقارير أداء المكتب والمحامين (غير مالية)</h1>
        <button type="button" className="btn btn-primary btn-sm" onClick={() => window.print()}>طباعة التقرير</button>
      </div>
      {report && (
        <>
          <div className="kpi-grid">
            <div className="kpi-card"><div className="kpi-label">إجمالي القضايا</div><div className="kpi-value">{report.totals.total_cases}</div></div>
            <div className="kpi-card accent"><div className="kpi-label">قضايا نشطة</div><div className="kpi-value">{report.totals.active_cases}</div></div>
            <div className="kpi-card ok"><div className="kpi-label">قضايا منتهية</div><div className="kpi-value">{report.totals.closed_cases}</div></div>
            <div className="kpi-card"><div className="kpi-label">جلسات مؤجّلة</div><div className="kpi-value">{report.totals.postponed_sessions}</div></div>
            <div className="kpi-card"><div className="kpi-label">مهام متأخرة</div><div className="kpi-value">{report.totals.overdue_tasks}</div></div>
            <div className="kpi-card ok"><div className="kpi-label">مستندات مؤرشفة هذا الشهر</div><div className="kpi-value">{report.totals.documents_archived_this_month}</div></div>
          </div>

          <div className="card">
            <h2>توزيع القضايا حسب المحامي ({report.generated_hijri})</h2>
            <div className="table-wrap">
              <table>
                <thead><tr><th>المحامي</th><th>الإجمالي</th><th>النشطة</th><th>المنتهية</th></tr></thead>
                <tbody>
                  {(report.by_lawyer || []).map((l: any, i: number) => (
                    <tr key={i}>
                      <td><strong>{l.lawyer_name}</strong></td>
                      <td>{l.total_cases}</td>
                      <td>{l.active_cases}</td>
                      <td>{l.closed_cases}</td>
                    </tr>
                  ))}
                  {(!report.by_lawyer || report.by_lawyer.length === 0) && <tr><td colSpan={4}>لا توجد قضايا مسجّلة بعد.</td></tr>}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {fw && (
        <div className="card" style={{ borderInlineStart: "4px solid #b45309" }}>
          <h2>مساعد فتح منفذ الشبكة المحلية (جدار حماية Windows)</h2>
          <p style={{ fontSize: 13, color: "#475569" }}>{fw.note_ar}</p>
          <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
            <code className="mono" style={{ background: "#f1f5f9", padding: "6px 10px", borderRadius: 6, fontSize: 12.5 }}>{fw.powershell_command}</code>
            <button type="button" className="btn btn-outline btn-sm" onClick={() => navigator.clipboard?.writeText(fw.powershell_command).catch(() => {})}>
              نسخ الأمر
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
