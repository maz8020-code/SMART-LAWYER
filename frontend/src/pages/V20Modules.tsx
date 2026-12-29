import React, { useEffect, useState } from "react";
import type { CaseCatalogItem, UserProfile } from "../types/api";

interface V20Props {
  token: string;
  user: UserProfile;
}

const API = "/api/v1";

async function apiJson(url: string, token: string, init?: RequestInit) {
  const res = await fetch(url, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let msg = `خطأ (${res.status})`;
    try { msg = (await res.json()).detail || msg; } catch {}
    throw new Error(msg);
  }
  return res.json();
}

export function OperationsRoomPage({ token }: V20Props) {
  const [brief, setBrief] = useState<any>(null);
  const [neglected, setNeglected] = useState<any>(null);
  const [notifs, setNotifs] = useState<any>(null);
  const [idleDays, setIdleDays] = useState(30);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    try {
      const [b, n, c] = await Promise.all([
        apiJson(`${API}/briefs/morning`, token),
        apiJson(`${API}/cases-neglected?idle_days=${idleDays}`, token),
        apiJson(`${API}/notifications/center`, token),
      ]);
      setBrief(b); setNeglected(n); setNotifs(c);
    } catch (e) { setErr((e as Error).message); }
  };
  useEffect(() => { load(); }, [token, idleDays]);

  return (
    <div>
      <div className="page-header">
        <h1>غرفة العمليات والموجز القانوني الصباحي</h1>
        <button type="button" className="btn btn-primary btn-sm" onClick={load}>تحديث فوري</button>
      </div>
      {err && <div className="alert alert-err">{err}</div>}

      {brief && (
        <div className="kpi-grid">
          <div className="kpi-card"><div className="kpi-label">تاريخ اليوم (هجري)</div><div style={{ fontSize: 16, fontWeight: 700, color: "#0f2942" }}>{brief.date_hijri}</div><div className="mono" style={{ fontSize: 12, color: "#64748b" }}>{brief.date_gregorian}</div></div>
          <div className="kpi-card accent"><div className="kpi-label">جلسات اليوم</div><div className="kpi-value">{brief.today_sessions.length}</div></div>
          <div className="kpi-card"><div className="kpi-label">مهام متأخرة</div><div className="kpi-value">{brief.overdue_tasks_count}</div></div>
          <div className="kpi-card"><div className="kpi-label">جلسات بدون نتيجة</div><div className="kpi-value">{brief.sessions_missing_outcome_count}</div></div>
          <div className="kpi-card ok"><div className="kpi-label">مواعيد خلال 7 أيام</div><div className="kpi-value">{brief.upcoming_deadlines_7d.length}</div></div>
        </div>
      )}

      <div className="card">
        <h2>مركز التنبيهات الذكية (7 أيام / 72 س / 48 س / 24 س / اليوم)</h2>
        {notifs && notifs.notifications?.length > 0 ? (
          <div className="table-wrap">
            <table>
              <thead><tr><th>النافذة</th><th>الإجراء المطلوب</th><th>القضية</th><th>التاريخ (هجري / ميلادي)</th></tr></thead>
              <tbody>
                {notifs.notifications.map((x: any, idx: number) => (
                  <tr key={idx}>
                    <td><span className={`pill ${x.severity === "CRITICAL" ? "pill-err" : x.severity === "HIGH" ? "pill-warn" : "pill-info"}`}>{x.window_label}</span></td>
                    <td>{x.action_ar}</td>
                    <td><strong>{x.case_number}</strong> — {x.case_title}</td>
                    <td>{x.hijri_ar} <span className="mono">({x.session_date})</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p style={{ fontSize: 13, color: "#64748b" }}>لا توجد تنبيهات جلسات خلال الأيام السبعة القادمة.</p>}
      </div>

      <div className="card" style={{ borderInlineStart: "4px solid #b45309" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
          <h2 style={{ margin: 0 }}>كاشف القضايا المهملة تلقائياً</h2>
          <label style={{ fontSize: 13, display: "flex", alignItems: "center", gap: 6 }}>
            مدة الركود (أيام):
            <input type="number" min={7} max={365} value={idleDays} onChange={(e) => setIdleDays(Number(e.target.value) || 30)} style={{ width: 80 }} />
          </label>
        </div>
        {neglected && neglected.cases?.length > 0 ? (
          <div className="table-wrap" style={{ marginTop: 10 }}>
            <table>
              <thead><tr><th>القضية</th><th>المحكمة</th><th>أسباب التنبيه</th></tr></thead>
              <tbody>
                {neglected.cases.map((c: any) => (
                  <tr key={c.case_id}>
                    <td><strong>{c.case_number}</strong> — {c.title}</td>
                    <td>{c.court_name || "—"}</td>
                    <td>{c.reasons.join(" | ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p style={{ fontSize: 13, color: "#047857", marginTop: 8 }}>✓ لا توجد قضايا مهملة حالياً.</p>}
      </div>
    </div>
  );
}

export function ConflictAndReadinessPage({ token }: V20Props) {
  const [name, setName] = useState("");
  const [natId, setNatId] = useState("");
  const [conflictRes, setConflictRes] = useState<any>(null);
  const [cases, setCases] = useState<CaseCatalogItem[]>([]);
  const [selCase, setSelCase] = useState("");
  const [readiness, setReadiness] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    apiJson(`${API}/cases?limit=200`, token)
      .then((d) => setCases(Array.isArray(d) ? d : d.items || []))
      .catch(() => {});
  }, [token]);

  const checkConflict = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(null);
    try {
      const url = `${API}/conflicts/check-client?name=${encodeURIComponent(name)}${natId ? `&national_id=${encodeURIComponent(natId)}` : ""}`;
      setConflictRes(await apiJson(url, token));
    } catch (ex) { setErr((ex as Error).message); }
  };

  const checkReadiness = async (cid: string) => {
    setSelCase(cid); setErr(null);
    if (!cid) { setReadiness(null); return; }
    try { setReadiness(await apiJson(`${API}/cases/${cid}/readiness`, token)); }
    catch (ex) { setErr((ex as Error).message); }
  };

  return (
    <div>
      <div className="page-header"><h1>فحص تعارض المصالح وتقييم جاهزية القضية</h1></div>
      {err && <div className="alert alert-err">{err}</div>}

      <div className="card">
        <h2>كاشف تعارض المصالح (بحث عربي ذكي يحترم الصلاحيات)</h2>
        <form onSubmit={checkConflict} className="form-grid">
          <input placeholder="اسم الموكل أو الشركة أو الخصم" value={name} onChange={(e) => setName(e.target.value)} required minLength={2} />
          <input placeholder="رقم الهوية أو السجل التجاري (اختياري)" value={natId} onChange={(e) => setNatId(e.target.value)} />
          <button type="submit" className="btn btn-primary">فحص التعارض</button>
        </form>
        {conflictRes && (
          <div style={{ marginTop: 12 }}>
            <div className={`alert ${conflictRes.has_potential_conflict ? "alert-err" : "alert-ok"}`}>
              {conflictRes.has_potential_conflict ? `⚠ تم العثور على ${conflictRes.matches.length} تشابه محتمل — ${conflictRes.disclaimer_ar}` : "✓ لم يُعثر على أي تشابه أو تعارض محتمل في السجلات."}
            </div>
            {conflictRes.matches?.length > 0 && (
              <div className="table-wrap">
                <table>
                  <thead><tr><th>نوع السجل</th><th>النتيجة</th><th>سبب التنبيه</th></tr></thead>
                  <tbody>
                    {conflictRes.matches.map((m: any, i: number) => (
                      <tr key={i}><td>{m.match_type}</td><td>{m.display_name}</td><td>{m.reason}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>

      <div className="card">
        <h2>مؤشر جاهزية القضية للجلسة (0 – 100 درجة)</h2>
        <select value={selCase} onChange={(e) => checkReadiness(e.target.value)} style={{ maxWidth: 420 }}>
          <option value="">— اختر قضية لتقييم جاهزيتها الإدارية —</option>
          {cases.map((c) => <option key={c.id} value={c.id}>{c.case_number} — {c.title}</option>)}
        </select>
        {readiness && (
          <div style={{ marginTop: 14 }}>
            <div style={{ fontSize: 22, fontWeight: 700, color: readiness.readiness_score >= 80 ? "#047857" : "#b45309" }}>
              نسبة الجاهزية: {readiness.readiness_score} / 100
            </div>
            <p style={{ fontSize: 12.5, color: "#64748b", margin: "4px 0 10px" }}>{readiness.note_ar}</p>
            <div className="table-wrap">
              <table>
                <thead><tr><th>المعيار</th><th>الوزن</th><th>الحالة</th></tr></thead>
                <tbody>
                  {readiness.checks.map((ch: any, i: number) => (
                    <tr key={i}>
                      <td>{ch.label_ar}</td>
                      <td>{ch.weight}</td>
                      <td>{ch.passed ? <span className="pill pill-ok">مكتمل ✓</span> : <span className="pill pill-warn">ناقص</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export function FinanceManagementPage({ token }: V20Props) {
  const [ledger, setLedger] = useState<any>(null);
  const [partners, setPartners] = useState<any[]>([]);
  const [entryType, setEntryType] = useState("RECEIPT");
  const [description, setDescription] = useState("");
  const [amount, setAmount] = useState("");
  const [currency, setCurrency] = useState("YER");
  const [entryDate, setEntryDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [partnerName, setPartnerName] = useState("");
  const [sharePercent, setSharePercent] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    try {
      const [l, p] = await Promise.all([
        apiJson(`${API}/finance/ledger`, token),
        apiJson(`${API}/finance/partners`, token),
      ]);
      setLedger(l); setPartners(p.partners || []);
    } catch (ex) { setErr((ex as Error).message); }
  };
  useEffect(() => { load(); }, [token]);

  const addEntry = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(null); setMsg(null);
    try {
      await apiJson(`${API}/finance/entries`, token, {
        method: "POST",
        body: JSON.stringify({ entry_type: entryType, description, amount, currency, entry_date: entryDate }),
      });
      setDescription(""); setAmount("");
      setMsg("✓ تم تسجيل القيد المالي بدقة Decimal في دفتر المكتب المستقل.");
      await load();
    } catch (ex) { setErr((ex as Error).message); }
  };

  const addPartner = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(null); setMsg(null);
    try {
      await apiJson(`${API}/finance/partners`, token, {
        method: "POST",
        body: JSON.stringify({ partner_name: partnerName, share_percent: sharePercent }),
      });
      setPartnerName(""); setSharePercent("");
      setMsg("✓ تم تحديث سجل الشركاء.");
      await load();
    } catch (ex) { setErr((ex as Error).message); }
  };

  return (
    <div>
      <div className="page-header"><h1>النظام المالي والمحاسبي وإدارة الشراكة (v2.0)</h1></div>
      {err && <div className="alert alert-err">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}

      {ledger && (
        <div className="kpi-grid">
          {Object.entries(ledger.summary_by_currency || {}).map(([cur, vals]: [string, any]) => (
            <div className="kpi-card" key={cur}>
              <div className="kpi-label">صافي المكتب ({cur})</div>
              <div className="kpi-value" style={{ fontSize: 20 }}>{vals.net_firm_balance}</div>
              <div style={{ fontSize: 12, color: "#047857" }}>الأمانات (منفصلة): {vals.trust_balance} {cur}</div>
            </div>
          ))}
        </div>
      )}

      <div className="card">
        <h2>تسجيل قيد مالي (فصل أموال المكتب عن أمانات الموكلين)</h2>
        <form onSubmit={addEntry} className="form-grid">
          <select value={entryType} onChange={(e) => setEntryType(e.target.value)}>
            <option value="FEE_AGREEMENT">اتفاقية أتعاب</option>
            <option value="RECEIPT">سند قبض (أموال المكتب)</option>
            <option value="EXPENSE">سند صرف / مصروفات</option>
            <option value="TRUST_DEPOSIT">إيداع أمانة موكل (منفصل)</option>
            <option value="TRUST_DISBURSEMENT">صرف من أمانة موكل</option>
          </select>
          <input placeholder="البيان / الوصف" value={description} onChange={(e) => setDescription(e.target.value)} required />
          <input placeholder="المبلغ (مثال: 1500.50)" value={amount} onChange={(e) => setAmount(e.target.value)} required />
          <select value={currency} onChange={(e) => setCurrency(e.target.value)}>
            <option value="YER">ريال يمني (YER)</option>
            <option value="SAR">ريال سعودي (SAR)</option>
            <option value="USD">دولار أمريكي (USD)</option>
            <option value="AED">درهم إماراتي (AED)</option>
          </select>
          <input type="date" value={entryDate} onChange={(e) => setEntryDate(e.target.value)} required />
          <button type="submit" className="btn btn-primary">حفظ القيد المالي</button>
        </form>
      </div>

      <div className="card">
        <h2>إدارة الشركاء ونسب توزيع الأرباح</h2>
        <form onSubmit={addPartner} className="form-grid">
          <input placeholder="اسم الشريك" value={partnerName} onChange={(e) => setPartnerName(e.target.value)} required />
          <input placeholder="النسبة % (مثال: 25.00)" value={sharePercent} onChange={(e) => setSharePercent(e.target.value)} required />
          <button type="submit" className="btn btn-primary">إضافة / تحديث شريك</button>
        </form>
        <div className="table-wrap" style={{ marginTop: 10 }}>
          <table>
            <thead><tr><th>الشريك</th><th>النسبة %</th><th>تاريخ السريان</th></tr></thead>
            <tbody>
              {partners.map((p) => (
                <tr key={p.id}><td><strong>{p.partner_name}</strong></td><td className="mono">{p.share_percent}%</td><td className="mono">{p.effective_date}</td></tr>
              ))}
              {partners.length === 0 && <tr><td colSpan={3}>لم يتم تسجيل شركاء بعد.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
