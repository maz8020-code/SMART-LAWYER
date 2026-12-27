import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import type { CaseCatalogItem, UserProfile } from "../types/api";

interface PageProps {
  token: string;
  user: UserProfile;
}

function triggerBlobDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function CourtCalendarPage({ token, user }: PageProps) {
  const isReadOnly = user.role_code === "read_only";
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [viewMode, setViewMode] = useState<"month" | "week">("month");
  const [events, setEvents] = useState<Array<Record<string, any>>>([]);
  const [alerts, setAlerts] = useState<Record<string, any> | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    setErr(null);
    try {
      const [evRes, alRes] = await Promise.all([
        api.getCalendarEvents(token, year, month),
        api.getProactiveAlerts(token),
      ]);
      setEvents(evRes.events || []);
      setAlerts(alRes);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [year, month]);

  const handlePrintWeekly = async () => {
    if (isReadOnly) return;
    try {
      const data = await api.getWeeklySchedule(token);
      const firm = data.firm || {};
      const rowsHtml = (data.sessions || [])
        .map(
          (s: any) => `
          <tr>
            <td>${s.session_date}</td>
            <td>${s.session_time || "-"}</td>
            <td>${s.case_number}</td>
            <td>${s.case_title}</td>
            <td>${s.client_name}</td>
            <td>${s.court_name} ${s.circuit_name && s.circuit_name !== "-" ? `(${s.circuit_name})` : ""}</td>
            <td>${s.notes || "-"}</td>
          </tr>`
        )
        .join("");

      const html = `<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"/>
        <title>كشف جلسات الأسبوع</title>
        <style>
          body{font-family:Tahoma,Arial,sans-serif;direction:rtl;padding:24px;color:#0f172a}
          .hdr{border-bottom:3px solid #d97706;padding-bottom:10px;margin-bottom:16px}
          h1{margin:0 0 4px 0;color:#1a365d;font-size:20px}
          .sub{color:#475569;font-size:13px}
          table{width:100%;border-collapse:collapse;margin-top:14px;font-size:13px}
          th{background:#1a365d;color:#fff;padding:8px;border:1px solid #cbd5e1;text-align:right}
          td{padding:7px;border:1px solid #cbd5e1;vertical-align:top}
          tr:nth-child(even){background:#f8fafc}
          @media print{.no-print{display:none}}
        </style></head><body>
        <div class="hdr">
          <h1>${firm.firm_name || "مكتب المحاماة والاستشارات القانونية"}</h1>
          <div class="sub">${firm.managing_lawyer ? `إدارة: ${firm.managing_lawyer} | ` : ""}${firm.phone || ""} ${firm.address ? `| ${firm.address}` : ""}</div>
        </div>
        <h2>كشف جلسات الأسبوع للمحامين (${data.start_date} إلى ${data.end_date})</h2>
        ${
          rowsHtml
            ? `<table><thead><tr><th>التاريخ</th><th>الوقت</th><th>رقم القضية</th><th>عنوان القضية</th><th>الموكل</th><th>المحكمة / الدائرة</th><th>ملاحظات</th></tr></thead><tbody>${rowsHtml}</tbody></table>`
            : `<p>لا توجد جلسات مجدولة خلال هذا الأسبوع.</p>`
        }
        <script>window.onload=function(){window.print();}</script>
      </body></html>`;
      const win = window.open("", "_blank");
      if (win) {
        win.document.write(html);
        win.document.close();
      }
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  // Build month grid
  const daysInMonth = new Date(year, month, 0).getDate();
  const eventsByDay: Record<string, Array<Record<string, any>>> = {};
  for (const ev of events) {
    if (!eventsByDay[ev.date]) eventsByDay[ev.date] = [];
    eventsByDay[ev.date].push(ev);
  }

  const todayIso = new Date().toISOString().slice(0, 10);
  const weekEndIso = new Date(Date.now() + 6 * 86400000).toISOString().slice(0, 10);
  const weeklyEvents = events.filter((e) => e.date >= todayIso && e.date <= weekEndIso);

  const monthNames = [
    "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
    "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
  ];

  const prevMonth = () => {
    if (month === 1) { setMonth(12); setYear(year - 1); } else setMonth(month - 1);
  };
  const nextMonth = () => {
    if (month === 12) { setMonth(1); setYear(year + 1); } else setMonth(month + 1);
  };

  return (
    <div className="panel">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
        <div>
          <h2 style={{ margin: 0 }}>تقويم الجلسات ومواعيد الطعن والتنبيهات</h2>
          <p className="muted" style={{ margin: "4px 0 0 0" }}>
            عرض شهري وأسبوعي مرئي لجلسات المحاكم ومواعيد الاستئناف والنقض والوكالات القريبة من الانتهاء
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button className={`btn btn-sm ${viewMode === "month" ? "btn-primary" : "btn-outline"}`} onClick={() => setViewMode("month")}>
            عرض شهري
          </button>
          <button className={`btn btn-sm ${viewMode === "week" ? "btn-primary" : "btn-outline"}`} onClick={() => setViewMode("week")}>
            عرض أسبوعي (7 أيام)
          </button>
          {!isReadOnly && (
            <button className="btn btn-sm btn-primary" style={{ background: "#047857" }} onClick={handlePrintWeekly}>
              طباعة «كشف جلسات الأسبوع»
            </button>
          )}
        </div>
      </div>

      {err && <div className="alert error" style={{ marginTop: 10 }}>{err}</div>}

      {alerts && alerts.total_alerts > 0 && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 10, marginTop: 14 }}>
          <div className="card" style={{ borderInlineStart: "4px solid #dc2626", padding: 12 }}>
            <strong>جلسات خلال 48 ساعة ({alerts.sessions_48h.length})</strong>
            {alerts.sessions_48h.slice(0, 3).map((s: any) => (
              <div key={s.id} style={{ fontSize: 12.5, marginTop: 4 }}>
                • {s.session_date} {s.session_time} — {s.case_title} ({s.court_name})
              </div>
            ))}
          </div>
          <div className="card" style={{ borderInlineStart: "4px solid #d97706", padding: 12 }}>
            <strong>مواعيد طعن/قانونية قريبة ({alerts.upcoming_deadlines.length})</strong>
            {alerts.upcoming_deadlines.slice(0, 3).map((d: any) => (
              <div key={d.id} style={{ fontSize: 12.5, marginTop: 4 }}>
                • {d.due_date} — {d.title} {d.is_overdue ? "(متأخر!)" : ""}
              </div>
            ))}
          </div>
          <div className="card" style={{ borderInlineStart: "4px solid #7c3aed", padding: 12 }}>
            <strong>وكالات/عقود قريبة الانتهاء ({alerts.expiring_poas.length})</strong>
            {alerts.expiring_poas.slice(0, 3).map((p: any) => (
              <div key={p.id} style={{ fontSize: 12.5, marginTop: 4 }}>
                • {p.expiry_date} — {p.title} ({p.client_name})
              </div>
            ))}
          </div>
        </div>
      )}

      {viewMode === "month" ? (
        <div style={{ marginTop: 16 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
            <button className="btn btn-outline btn-sm" onClick={prevMonth}>الشهر السابق</button>
            <strong style={{ fontSize: 16 }}>{monthNames[month - 1]} {year}</strong>
            <button className="btn btn-outline btn-sm" onClick={nextMonth}>الشهر التالي</button>
          </div>
          {loading ? (
            <p className="muted">جاري تحميل التقويم...</p>
          ) : (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(7, minmax(0, 1fr))", gap: 6 }}>
              {Array.from({ length: daysInMonth }, (_, i) => {
                const dayNum = i + 1;
                const iso = `${year}-${String(month).padStart(2, "0")}-${String(dayNum).padStart(2, "0")}`;
                const dayEvents = eventsByDay[iso] || [];
                const isToday = iso === todayIso;
                return (
                  <div
                    key={iso}
                    style={{
                      minHeight: 86,
                      background: isToday ? "#eff6ff" : "#fff",
                      border: isToday ? "2px solid #1a365d" : "1px solid #e2e8f0",
                      borderRadius: 8,
                      padding: 6,
                    }}
                  >
                    <div style={{ fontWeight: 700, fontSize: 12.5, color: isToday ? "#1a365d" : "#475569", marginBottom: 4 }}>
                      {dayNum}
                    </div>
                    {dayEvents.map((ev) => {
                      const bg = ev.event_type === "SESSION" ? "#dbeafe" : ev.event_type === "LEGAL_DEADLINE" ? "#fef3c7" : "#f3e8ff";
                      const fg = ev.event_type === "SESSION" ? "#1e3a8a" : ev.event_type === "LEGAL_DEADLINE" ? "#92400e" : "#6b21a8";
                      return (
                        <div
                          key={ev.id}
                          title={`${ev.title} — ${ev.court_name || ev.notes}`}
                          style={{
                            background: bg,
                            color: fg,
                            borderRadius: 4,
                            padding: "2px 4px",
                            fontSize: 10.5,
                            marginBottom: 3,
                            overflow: "hidden",
                            textOverflow: "ellipsis",
                            whiteSpace: "nowrap",
                          }}
                        >
                          {ev.time ? `${ev.time} ` : ""}{ev.title}
                        </div>
                      );
                    })}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      ) : (
        <div style={{ marginTop: 16 }}>
          <h3>مواعيد وجلسات الأيام السبعة القادمة ({todayIso} إلى {weekEndIso})</h3>
          {weeklyEvents.length === 0 ? (
            <p className="muted">لا توجد جلسات أو مواعيد مسجلة خلال الأيام السبعة القادمة.</p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>التاريخ</th>
                  <th>النوع</th>
                  <th>العنوان</th>
                  <th>المحكمة / التفاصيل</th>
                  <th>الحالة</th>
                </tr>
              </thead>
              <tbody>
                {weeklyEvents.map((ev) => (
                  <tr key={ev.id}>
                    <td>{ev.date} {ev.time}</td>
                    <td>{ev.event_type === "SESSION" ? "جلسة محكمة" : ev.event_type === "LEGAL_DEADLINE" ? "موعد طعن/قانوني" : "انتهاء وكالة"}</td>
                    <td>{ev.title}</td>
                    <td>{ev.court_name || ev.notes || "-"}</td>
                    <td>{ev.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
}

export function LegalTemplatesPage({ token, user }: PageProps) {
  const isReadOnly = user.role_code === "read_only";
  const [templates, setTemplates] = useState<Array<{ key: string; title_ar: string; category: string; description: string }>>([]);
  const [cases, setCases] = useState<CaseCatalogItem[]>([]);
  const [selectedTpl, setSelectedTpl] = useState("claim_petition");
  const [selectedCaseId, setSelectedCaseId] = useState("");
  const [customTitle, setCustomTitle] = useState("");
  const [factsText, setFactsText] = useState("");
  const [requestsText, setRequestsText] = useState("");
  const [dossierCaseId, setDossierCaseId] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.listTemplates(token), api.listCasesCatalog(token)])
      .then(([tpls, cs]) => {
        setTemplates(tpls);
        setCases(cs);
        if (cs.length > 0) {
          setSelectedCaseId(cs[0].id);
          setDossierCaseId(cs[0].id);
        }
      })
      .catch((e) => setErr((e as Error).message));
  }, [token]);

  const handleExportDocx = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isReadOnly) return;
    setBusy(true); setErr(null); setMsg(null);
    try {
      const { blob, filename } = await api.exportTemplateDocx(token, {
        template_key: selectedTpl,
        case_id: selectedCaseId || undefined,
        custom_title: customTitle || undefined,
        facts_text: factsText || undefined,
        requests_text: requestsText || undefined,
      });
      triggerBlobDownload(blob, filename);
      setMsg(`تم تصدير ملف Word بنجاح بترويسة المكتب (${filename}).`);
    } catch (ex) {
      setErr((ex as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleExportDossier = async () => {
    if (isReadOnly || !dossierCaseId) return;
    setBusy(true); setErr(null); setMsg(null);
    try {
      const { blob, filename } = await api.exportCaseDossierPdf(token, dossierCaseId);
      triggerBlobDownload(blob, filename);
      setMsg(`تم توليد وتنزيل «ملف القضية الشامل» بصيغة PDF (${filename}).`);
    } catch (ex) {
      setErr((ex as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: "grid", gap: 16 }}>
      {msg && <div className="alert success">{msg}</div>}
      {err && <div className="alert error">{err}</div>}
      {isReadOnly && (
        <div className="alert error">حساب «القراءة فقط» محظور من تصدير ملفات Word أو PDF.</div>
      )}

      <div className="panel">
        <h2 style={{ marginTop: 0 }}>قوالب المذكرات والعقود اليمنية الجاهزة (Word .docx بترويسة المكتب)</h2>
        <p className="muted">اختر القالب والقضية ليسحب النظام تلقائياً بيانات الموكل والخصم والمحكمة وشعار المكتب.</p>
        <form onSubmit={handleExportDocx} style={{ display: "grid", gap: 10, maxWidth: 760 }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
            <label>
              نوع القالب اليمني
              <select value={selectedTpl} onChange={(e) => setSelectedTpl(e.target.value)}>
                {templates.map((t) => (
                  <option key={t.key} value={t.key}>{t.title_ar} — {t.category}</option>
                ))}
              </select>
            </label>
            <label>
              ربط بقضية (لسحب البيانات تلقائياً)
              <select value={selectedCaseId} onChange={(e) => setSelectedCaseId(e.target.value)}>
                <option value="">-- بدون ربط بقضية --</option>
                {cases.map((c) => (
                  <option key={c.id} value={c.id}>{c.case_number} — {c.title}</option>
                ))}
              </select>
            </label>
          </div>
          <label>
            عنوان مخصص للمذكرة (اختياري)
            <input value={customTitle} onChange={(e) => setCustomTitle(e.target.value)} placeholder="اتركه فارغاً لاستخدام العنوان الرسمي للقالب" />
          </label>
          <label>
            الوقائع والأسباب (اختياري — يتضمن القالب صياغة افتراضية جاهزة)
            <textarea rows={3} value={factsText} onChange={(e) => setFactsText(e.target.value)} />
          </label>
          <label>
            الطلبات الختامية (اختياري)
            <textarea rows={2} value={requestsText} onChange={(e) => setRequestsText(e.target.value)} />
          </label>
          <div>
            <button type="submit" className="btn btn-primary" disabled={busy || isReadOnly}>
              تصدير ملف Word (.docx) بترويسة المكتب
            </button>
          </div>
        </form>
      </div>

      <div className="panel">
        <h2 style={{ marginTop: 0 }}>تصدير «ملف قضية شامل» (Case Dossier PDF)</h2>
        <p className="muted">
          يولّد ملف PDF رسمي بضغطة زر يضم ترويسة وشعار المكتب، ملخص القضية والأطراف، الجدول الزمني للجلسات، قائمة الأدلة والشهود، وفهرس المستندات ببصمة SHA-256.
        </p>
        <div style={{ display: "flex", gap: 10, alignItems: "flex-end", flexWrap: "wrap" }}>
          <label style={{ minWidth: 320 }}>
            اختر القضية
            <select value={dossierCaseId} onChange={(e) => setDossierCaseId(e.target.value)}>
              {cases.map((c) => (
                <option key={c.id} value={c.id}>{c.case_number} — {c.title}</option>
              ))}
            </select>
          </label>
          <button className="btn btn-primary" style={{ background: "#047857" }} disabled={busy || isReadOnly || !dossierCaseId} onClick={handleExportDossier}>
            توليد وتنزيل ملف القضية الشامل (PDF)
          </button>
        </div>
      </div>
    </div>
  );
}

export function FirmSettingsPage({ token }: PageProps) {
  const [firm, setFirm] = useState<Record<string, any>>({});
  const [httpsInfo, setHttpsInfo] = useState<Record<string, any> | null>(null);
  const [sched, setSched] = useState<Record<string, any>>({
    enabled: false,
    frequency: "DAILY",
    run_time: "02:00",
    weekday: 4,
    destination_dir: "",
    retention_count: 7,
  });
  const [schedPass, setSchedPass] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const loadAll = async () => {
    try {
      const [f, h, s] = await Promise.all([
        api.getFirmSettings(token),
        api.getLanHttpsStatus(token),
        api.getBackupSchedule(token).catch(() => null),
      ]);
      setFirm(f);
      setHttpsInfo(h);
      if (s) setSched(s);
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  useEffect(() => {
    loadAll();
  }, [token]);

  const saveFirm = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null); setMsg(null);
    try {
      const res = await api.updateFirmSettings(token, {
        firm_name: firm.firm_name,
        managing_lawyer: firm.managing_lawyer,
        license_number: firm.license_number,
        address: firm.address,
        phone: firm.phone,
        email: firm.email,
        footer_note: firm.footer_note,
      });
      setFirm(res);
      setMsg("تم حفظ بيانات هوية المكتب بنجاح.");
    } catch (ex) {
      setErr((ex as Error).message);
    }
  };

  const handleLogoUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setErr(null); setMsg(null);
    try {
      const res = await api.uploadFirmLogo(token, file);
      setFirm(res);
      setMsg("تم رفع شعار المكتب بنجاح وسيظهر تلقائياً في المذكرات وملفات PDF.");
    } catch (ex) {
      setErr((ex as Error).message);
    }
  };

  const toggleHttps = async () => {
    if (!httpsInfo) return;
    setErr(null); setMsg(null);
    try {
      const res = await api.setLanHttpsStatus(token, !httpsInfo.enabled);
      setHttpsInfo(res);
      setMsg(res.enabled ? "تم تفعيل LAN HTTPS وتوليد الشهادة المحلية. أعد تشغيل البرنامج لتفعيل المنفذ المشفّر." : "تم تعطيل LAN HTTPS.");
    } catch (ex) {
      setErr((ex as Error).message);
    }
  };

  const downloadCert = async () => {
    try {
      const blob = await api.downloadLanCert(token);
      triggerBlobDownload(blob, "SMART-LAWYER-LAN-Cert.crt");
    } catch (ex) {
      setErr((ex as Error).message);
    }
  };

  const saveSchedule = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null); setMsg(null);
    try {
      const res = await api.updateBackupSchedule(token, {
        enabled: Boolean(sched.enabled),
        frequency: sched.frequency,
        run_time: sched.run_time,
        weekday: Number(sched.weekday),
        destination_dir: sched.destination_dir || undefined,
        retention_count: Number(sched.retention_count),
        passphrase: schedPass || undefined,
      });
      setSched(res);
      setSchedPass("");
      setMsg("تم حفظ جدول النسخ الاحتياطي التلقائي المشفّر بنجاح.");
    } catch (ex) {
      setErr((ex as Error).message);
    }
  };

  const runNow = async () => {
    setErr(null); setMsg(null);
    try {
      const res = await api.runBackupScheduleNow(token);
      setMsg(`تم تنفيذ النسخ التلقائي بنجاح: ${res.archive_filename}`);
      await loadAll();
    } catch (ex) {
      setErr((ex as Error).message);
    }
  };

  return (
    <div style={{ display: "grid", gap: 16 }}>
      {msg && <div className="alert success">{msg}</div>}
      {err && <div className="alert error">{err}</div>}

      <div className="panel">
        <h2 style={{ marginTop: 0 }}>إعدادات هوية المكتب والشعار</h2>
        <form onSubmit={saveFirm} style={{ display: "grid", gap: 10, maxWidth: 740 }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
            <label>اسم المكتب<input value={firm.firm_name || ""} onChange={(e) => setFirm({ ...firm, firm_name: e.target.value })} /></label>
            <label>اسم المحامي المدير<input value={firm.managing_lawyer || ""} onChange={(e) => setFirm({ ...firm, managing_lawyer: e.target.value })} /></label>
            <label>رقم الترخيص / القيد<input value={firm.license_number || ""} onChange={(e) => setFirm({ ...firm, license_number: e.target.value })} /></label>
            <label>رقم الهاتف<input value={firm.phone || ""} onChange={(e) => setFirm({ ...firm, phone: e.target.value })} /></label>
          </div>
          <label>العنوان<input value={firm.address || ""} onChange={(e) => setFirm({ ...firm, address: e.target.value })} /></label>
          <label>شعار المكتب (PNG أو JPG — حد أقصى 3MB)
            <input type="file" accept="image/png,image/jpeg" onChange={handleLogoUpload} />
          </label>
          {firm.has_logo && <span className="muted" style={{ color: "#047857" }}>✓ يوجد شعار محفوظ حالياً على القرص المنفصل.</span>}
          <div><button type="submit" className="btn btn-primary">حفظ هوية المكتب</button></div>
        </form>
      </div>

      {httpsInfo && (
        <div className="panel">
          <h2 style={{ marginTop: 0 }}>تفعيل الاتصال المشفّر عبر شبكة المكتب المحلية (LAN HTTPS)</h2>
          <p className="muted">{httpsInfo.note_ar}</p>
          <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", marginTop: 8 }}>
            <button className="btn btn-primary" style={{ background: httpsInfo.enabled ? "#b45309" : "#047857" }} onClick={toggleHttps}>
              {httpsInfo.enabled ? "تعطيل LAN HTTPS" : "تفعيل LAN HTTPS وتوليد الشهادة"}
            </button>
            <button className="btn btn-outline" onClick={downloadCert}>
              تنزيل شهادة المكتب (.crt) للأجهزة الموثوقة
            </button>
          </div>
          {httpsInfo.cert_sha256 && (
            <p className="mono" style={{ fontSize: 11.5, marginTop: 8 }}>
              بصمة الشهادة (SHA-256): {httpsInfo.cert_sha256}
            </p>
          )}
        </div>
      )}

      <div className="panel">
        <h2 style={{ marginTop: 0 }}>النسخ الاحتياطي التلقائي المجدول (AES-256-GCM)</h2>
        <form onSubmit={saveSchedule} style={{ display: "grid", gap: 10, maxWidth: 740 }}>
          <label style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <input type="checkbox" checked={Boolean(sched.enabled)} onChange={(e) => setSched({ ...sched, enabled: e.target.checked })} style={{ width: "auto" }} />
            <strong>تفعيل النسخ الاحتياطي التلقائي المجدول</strong>
          </label>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 10 }}>
            <label>التكرار
              <select value={sched.frequency || "DAILY"} onChange={(e) => setSched({ ...sched, frequency: e.target.value })}>
                <option value="DAILY">يومياً</option>
                <option value="WEEKLY">أسبوعياً</option>
              </select>
            </label>
            <label>وقت التنفيذ (24 ساعة)
              <input value={sched.run_time || "02:00"} onChange={(e) => setSched({ ...sched, run_time: e.target.value })} placeholder="02:00" />
            </label>
            <label>الاحتفاظ بآخر (عدد نسخ)
              <input type="number" min={1} max={60} value={sched.retention_count || 7} onChange={(e) => setSched({ ...sched, retention_count: Number(e.target.value) })} />
            </label>
          </div>
          <label>مجلد الحفظ (القرص المنفصل D:/E: أو فلاشة USB خارجية)
            <input value={sched.destination_dir || ""} onChange={(e) => setSched({ ...sched, destination_dir: e.target.value })} placeholder="مثال: D:\SMART-LAWYER-DATA\backups أو F:\OfficeBackups" />
          </label>
          <label>كلمة مرور تشفير النسخ التلقائي {sched.has_passphrase ? "(محفوظة ومشفّرة — اتركها فارغة للإبقاء عليها)" : "(مطلوبة — 8 أحرف على الأقل)"}
            <input type="password" value={schedPass} onChange={(e) => setSchedPass(e.target.value)} placeholder="كلمة مرور قوية للتشفير" />
          </label>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button type="submit" className="btn btn-primary">حفظ جدول النسخ التلقائي</button>
            <button type="button" className="btn btn-outline" onClick={runNow}>تنفيذ نسخة مجدولة الآن</button>
          </div>
          {sched.last_run_at && (
            <p className="muted" style={{ margin: 0 }}>
              آخر تنفيذ: {sched.last_run_at} — الحالة: <strong>{sched.last_status}</strong> {sched.last_archive_filename ? `(${sched.last_archive_filename})` : ""}
            </p>
          )}
        </form>
      </div>
    </div>
  );
}
