import React, { useEffect, useState } from "react";
import type { UserProfile } from "../types/api";

const API_BASE = "/api/v1";

function getAdenTodayIso(): string {
  try {
    return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Aden" }).format(new Date());
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

async function apiReq(path: string, token: string, opts: RequestInit = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    ...opts,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      ...(opts.headers || {}),
    },
  });
  if (!res.ok) {
    let msg = `خطأ ${res.status}`;
    try {
      const data = await res.json();
      if (data?.detail) msg = String(data.detail);
    } catch { /* ignore */ }
    throw new Error(msg);
  }
  return res.json();
}

export function V21EnhancementsPage({ token, user }: { token: string; user: UserProfile }) {
  const [subTab, setSubTab] = useState<"alerts" | "finance" | "recycle">("alerts");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isManager = user.role_code === "system_admin" || user.role_code === "office_manager";
  const canFinance = isManager || user.role_code === "accountant";

  // Track 1: Alerts & Escalation
  const [alertSettings, setAlertSettings] = useState<any>(null);
  const [dueAlerts, setDueAlerts] = useState<any[]>([]);

  // Track 2: Finance Vouchers, Installments & Partner Report
  const [ledgerEntries, setLedgerEntries] = useState<any[]>([]);
  const [installments, setInstallments] = useState<any[]>([]);
  const [overdueCount, setOverdueCount] = useState(0);
  const [instClient, setInstClient] = useState("");
  const [instTitle, setInstTitle] = useState("");
  const [instAmount, setInstAmount] = useState("");
  const [instCurrency, setInstCurrency] = useState("YER");
  const [instDueDate, setInstDueDate] = useState(getAdenTodayIso());
  const [reportCurrency, setReportCurrency] = useState("YER");
  const [partnerReport, setPartnerReport] = useState<any>(null);

  // Track 3: Recycle Bin & Auto-Drafts
  const [binItems, setBinItems] = useState<any[]>([]);
  const [drafts, setDrafts] = useState<any[]>([]);
  const [draftKey, setDraftKey] = useState("quick_note");
  const [draftText, setDraftText] = useState("");

  const loadAll = async () => {
    setError(null);
    try {
      const [st, due] = await Promise.all([
        apiReq("/v21/notifications/settings", token),
        apiReq("/v21/notifications/due?include_private=true", token),
      ]);
      setAlertSettings(st);
      setDueAlerts(due.alerts || []);

      if (canFinance) {
        const [led, inst] = await Promise.all([
          apiReq("/finance/ledger", token).catch(() => ({ entries: [] })),
          apiReq("/v21/finance/installments", token).catch(() => ({ installments: [], overdue_count: 0 })),
        ]);
        setLedgerEntries(led.entries || []);
        setInstallments(inst.installments || []);
        setOverdueCount(inst.overdue_count || 0);
      }

      const [rb, dr] = await Promise.all([
        apiReq("/v21/recycle-bin", token).catch(() => ({ items: [] })),
        apiReq("/v21/drafts", token).catch(() => ({ drafts: [] })),
      ]);
      setBinItems(rb.items || []);
      setDrafts(dr.drafts || []);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  useEffect(() => { loadAll(); }, [token]);

  const downloadVoucherPdf = async (entryId: string) => {
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/v21/finance/vouchers/${entryId}/pdf`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("تعذّر توليد سند PDF.");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `voucher_${entryId.slice(0, 8)}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
      setNotice("تم تحميل السند بصيغة PDF بنجاح.");
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const handleAck = async (alertKey: string) => {
    try {
      await apiReq("/v21/notifications/ack", token, {
        method: "POST",
        body: JSON.stringify({ alert_key: alertKey, state: "ACKNOWLEDGED", ack_note: "تم الاطلاع والتأكيد" }),
      });
      setNotice("تم تأكيد استلام التنبيه.");
      loadAll();
    } catch (e) { setError((e as Error).message); }
  };

  const handleEscalate = async () => {
    try {
      const r = await apiReq("/v21/notifications/escalate", token, { method: "POST" });
      setNotice(`تم فحص التصعيد: ${r.escalated_count} تنبيه مُصعّد.`);
      loadAll();
    } catch (e) { setError((e as Error).message); }
  };

  const handleSaveSettings = async () => {
    if (!alertSettings) return;
    try {
      await apiReq("/v21/notifications/settings", token, {
        method: "PUT",
        body: JSON.stringify(alertSettings),
      });
      setNotice("تم حفظ إعدادات التنبيهات والتصعيد.");
    } catch (e) { setError((e as Error).message); }
  };

  const handleAddInstallment = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiReq("/v21/finance/installments", token, {
        method: "POST",
        body: JSON.stringify({
          client_name: instClient,
          title: instTitle,
          amount: instAmount,
          currency: instCurrency,
          due_date: instDueDate,
        }),
      });
      setInstClient(""); setInstTitle(""); setInstAmount("");
      setNotice("تمت جدولة دفعة الأتعاب بنجاح.");
      loadAll();
    } catch (err) { setError((err as Error).message); }
  };

  const handlePayInstallment = async (id: string) => {
    try {
      await apiReq(`/v21/finance/installments/${id}/pay`, token, {
        method: "POST",
        body: JSON.stringify({ paid_date: getAdenTodayIso() }),
      });
      setNotice("تم تسجيل سداد الدفعة وإصدار سند قبض في دفتر الأستاذ.");
      loadAll();
    } catch (err) { setError((err as Error).message); }
  };

  const handleLoadPartnerReport = async () => {
    try {
      const r = await apiReq(`/v21/finance/partner-report?currency=${reportCurrency}`, token);
      setPartnerReport(r);
    } catch (err) { setError((err as Error).message); }
  };

  const handleRestoreBin = async (id: string) => {
    try {
      await apiReq(`/v21/recycle-bin/${id}/restore`, token, { method: "POST" });
      setNotice("تمت استعادة العنصر من سلة المحذوفات.");
      loadAll();
    } catch (err) { setError((err as Error).message); }
  };

  const handlePurgeBin = async (id: string) => {
    if (!window.confirm("تحذير: هل تريد الحذف النهائي لهذا العنصر من سلة المحذوفات؟")) return;
    try {
      await apiReq(`/v21/recycle-bin/${id}?confirm=true`, token, { method: "DELETE" });
      setNotice("تم الحذف النهائي بنجاح.");
      loadAll();
    } catch (err) { setError((err as Error).message); }
  };

  const handleSaveDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiReq(`/v21/drafts/${encodeURIComponent(draftKey)}`, token, {
        method: "PUT",
        body: JSON.stringify({ payload: { text: draftText } }),
      });
      setNotice("تم حفظ المسودة تلقائياً على الخادم المحلي.");
      loadAll();
    } catch (err) { setError((err as Error).message); }
  };

  return (
    <div>
      <div className="page-header">
        <h1>إضافات SMART LAWYER v2.1.0</h1>
        <div className="row-actions">
          <button type="button" className={`btn ${subTab === "alerts" ? "btn-primary" : "btn-outline"}`} onClick={() => setSubTab("alerts")}>التنبيهات والتصعيد</button>
          {canFinance && (
            <button type="button" className={`btn ${subTab === "finance" ? "btn-primary" : "btn-outline"}`} onClick={() => setSubTab("finance")}>السندات والدفعات والشركاء</button>
          )}
          <button type="button" className={`btn ${subTab === "recycle" ? "btn-primary" : "btn-outline"}`} onClick={() => setSubTab("recycle")}>سلة المحذوفات والمسودات</button>
        </div>
      </div>

      {notice && <div className="alert alert-ok">{notice}</div>}
      {error && <div className="alert alert-err">{error}</div>}

      {subTab === "alerts" && (
        <div className="card">
          <h2>مركز التنبيهات الخلفية والتصعيد</h2>
          <p style={{ fontSize: 13, color: "#475569" }}>
            لتشغيل إشعارات ويندوز في الخلفية حتى عند إغلاق المتصفح، شغّل <span className="mono">scripts\smart_lawyer_tray_notifier.ps1</span>.
          </p>
          {alertSettings && isManager && (
            <div style={{ display: "flex", gap: 16, flexWrap: "wrap", alignItems: "center", marginBottom: 14 }}>
              <label style={{ display: "flex", gap: 6, alignItems: "center" }}>
                <input type="checkbox" style={{ width: "auto" }} checked={!!alertSettings.sound_enabled} onChange={(e) => setAlertSettings({ ...alertSettings, sound_enabled: e.target.checked })} />
                تنبيه صوتي
              </label>
              <label style={{ display: "flex", gap: 6, alignItems: "center" }}>
                <input type="checkbox" style={{ width: "auto" }} checked={!!alertSettings.lockscreen_privacy} onChange={(e) => setAlertSettings({ ...alertSettings, lockscreen_privacy: e.target.checked })} />
                إخفاء تفاصيل القضية على شاشة القفل
              </label>
              <label>مهلة التصعيد (دقائق):
                <input type="number" style={{ width: 90, marginInlineStart: 6 }} value={alertSettings.escalation_timeout_minutes} onChange={(e) => setAlertSettings({ ...alertSettings, escalation_timeout_minutes: Number(e.target.value) })} />
              </label>
              <button type="button" className="btn btn-primary btn-sm" onClick={handleSaveSettings}>حفظ الإعدادات</button>
              <button type="button" className="btn btn-outline btn-sm" onClick={handleEscalate}>فحص التصعيد الآن</button>
            </div>
          )}
          <div className="table-wrap">
            <table>
              <thead><tr><th>التنبيه</th><th>الموعد</th><th>الحالة</th><th>إجراء</th></tr></thead>
              <tbody>
                {dueAlerts.map((a) => (
                  <tr key={a.alert_key}>
                    <td><strong>{a.title}</strong><div style={{ fontSize: 12, color: "#64748b" }}>{a.action_ar}</div></td>
                    <td className="mono">{a.session_date}</td>
                    <td><span className={`pill ${a.state === "ACKNOWLEDGED" ? "pill-ok" : a.state === "ESCALATED" ? "pill-err" : "pill-warn"}`}>{a.state}</span></td>
                    <td>
                      {a.state !== "ACKNOWLEDGED" && (
                        <button type="button" className="btn btn-primary btn-sm" onClick={() => handleAck(a.alert_key)}>تأكيد الاستلام</button>
                      )}
                    </td>
                  </tr>
                ))}
                {dueAlerts.length === 0 && <tr><td colSpan={4}>لا توجد تنبيهات جلسات مستحقة حالياً.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === "finance" && canFinance && (
        <div>
          <div className="card">
            <h2>جدولة دفعات الأتعاب (المتأخرة: {overdueCount})</h2>
            <form onSubmit={handleAddInstallment} className="form-grid" style={{ marginBottom: 14 }}>
              <input placeholder="اسم الموكل" value={instClient} onChange={(e) => setInstClient(e.target.value)} required />
              <input placeholder="بيان الدفعة (مثال: دفعة ثانية)" value={instTitle} onChange={(e) => setInstTitle(e.target.value)} required />
              <input placeholder="المبلغ" value={instAmount} onChange={(e) => setInstAmount(e.target.value)} required />
              <select value={instCurrency} onChange={(e) => setInstCurrency(e.target.value)}>
                <option value="YER">YER</option><option value="SAR">SAR</option><option value="USD">USD</option><option value="AED">AED</option>
              </select>
              <input type="date" value={instDueDate} onChange={(e) => setInstDueDate(e.target.value)} required />
              <button className="btn btn-primary" type="submit">إضافة دفعة</button>
            </form>
            <div className="table-wrap">
              <table>
                <thead><tr><th>الموكل</th><th>البيان</th><th>المبلغ</th><th>الاستحقاق</th><th>الحالة</th><th>إجراء</th></tr></thead>
                <tbody>
                  {installments.map((i) => (
                    <tr key={i.id}>
                      <td>{i.client_name}</td>
                      <td>{i.title}</td>
                      <td className="mono">{i.amount} {i.currency}</td>
                      <td className="mono">{i.due_date}</td>
                      <td><span className={`pill ${i.status === "PAID" ? "pill-ok" : i.status === "OVERDUE" ? "pill-err" : "pill-warn"}`}>{i.status}</span></td>
                      <td>
                        {i.status !== "PAID" ? (
                          <button type="button" className="btn btn-primary btn-sm" onClick={() => handlePayInstallment(i.id)}>تحصيل وإصدار سند</button>
                        ) : i.receipt_entry_id ? (
                          <button type="button" className="btn btn-outline btn-sm" onClick={() => downloadVoucherPdf(i.receipt_entry_id)}>PDF السند</button>
                        ) : "مدفوع"}
                      </td>
                    </tr>
                  ))}
                  {installments.length === 0 && <tr><td colSpan={6}>لا توجد دفعات مجدولة بعد.</td></tr>}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <h2>طباعة السندات PDF للقيود المالية</h2>
            <div className="table-wrap">
              <table>
                <thead><tr><th>التاريخ</th><th>النوع</th><th>البيان</th><th>المبلغ</th><th>سند</th></tr></thead>
                <tbody>
                  {ledgerEntries.slice(0, 20).map((e) => (
                    <tr key={e.id}>
                      <td className="mono">{e.entry_date}</td>
                      <td>{e.entry_type}</td>
                      <td>{e.description}</td>
                      <td className="mono">{e.amount} {e.currency}</td>
                      <td><button type="button" className="btn btn-outline btn-sm" onClick={() => downloadVoucherPdf(e.id)}>تحميل PDF</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <h2>تقرير صافي الأرباح وحصص الشركاء</h2>
            <div className="row-actions" style={{ marginBottom: 12 }}>
              <select value={reportCurrency} onChange={(e) => setReportCurrency(e.target.value)} style={{ width: 120 }}>
                <option value="YER">YER</option><option value="SAR">SAR</option><option value="USD">USD</option><option value="AED">AED</option>
              </select>
              <button type="button" className="btn btn-primary btn-sm" onClick={handleLoadPartnerReport}>توليد التقرير</button>
            </div>
            {partnerReport && (
              <div>
                <p style={{ fontSize: 13 }}>
                  المقبوضات: <strong className="mono">{partnerReport.firm_receipts} {partnerReport.currency}</strong> |
                  المصروفات: <strong className="mono">{partnerReport.firm_expenses} {partnerReport.currency}</strong> |
                  صافي الربح: <strong className="mono">{partnerReport.net_firm_profit} {partnerReport.currency}</strong>
                </p>
                <p style={{ fontSize: 12, color: "#64748b" }}>{partnerReport.note_ar}</p>
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>الشريك</th><th>النسبة %</th><th>الحصة المخصّصة</th></tr></thead>
                    <tbody>
                      {(partnerReport.partner_distribution || []).map((p: any) => (
                        <tr key={p.partner_id}>
                          <td>{p.partner_name}</td>
                          <td className="mono">{p.share_percent}%</td>
                          <td className="mono">{p.allocated_profit} {p.currency}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {subTab === "recycle" && (
        <div>
          <div className="card">
            <h2>سلة المحذوفات الآمنة</h2>
            <div className="table-wrap">
              <table>
                <thead><tr><th>العنوان</th><th>النوع</th><th>السبب</th><th>بواسطة</th><th>الحالة</th><th>إجراءات</th></tr></thead>
                <tbody>
                  {binItems.map((b) => (
                    <tr key={b.id}>
                      <td><strong>{b.title_ar}</strong></td>
                      <td className="mono">{b.entity_type}</td>
                      <td>{b.reason || "—"}</td>
                      <td>{b.deleted_by}</td>
                      <td><span className={`pill ${b.status === "RESTORED" ? "pill-ok" : "pill-warn"}`}>{b.status}</span></td>
                      <td>
                        <div className="row-actions">
                          {b.status === "BINNED" && (
                            <button type="button" className="btn btn-primary btn-sm" onClick={() => handleRestoreBin(b.id)}>استعادة</button>
                          )}
                          {isManager && (
                            <button type="button" className="btn btn-danger btn-sm" onClick={() => handlePurgeBin(b.id)}>حذف نهائي</button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                  {binItems.length === 0 && <tr><td colSpan={6}>سلة المحذوفات فارغة.</td></tr>}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <h2>المسودات التلقائية (ضد انقطاع الكهرباء)</h2>
            <form onSubmit={handleSaveDraft} className="form-grid" style={{ marginBottom: 12 }}>
              <input value={draftKey} onChange={(e) => setDraftKey(e.target.value)} placeholder="مفتاح المسودة" required />
              <input value={draftText} onChange={(e) => setDraftText(e.target.value)} placeholder="محتوى المسودة المؤقتة" required />
              <button type="submit" className="btn btn-primary">حفظ مسودة</button>
            </form>
            <div className="table-wrap">
              <table>
                <thead><tr><th>المفتاح</th><th>المحتوى</th><th>آخر تحديث</th></tr></thead>
                <tbody>
                  {drafts.map((d) => (
                    <tr key={d.form_key}>
                      <td className="mono">{d.form_key}</td>
                      <td>{d.payload?.text || JSON.stringify(d.payload)}</td>
                      <td className="mono">{d.updated_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
