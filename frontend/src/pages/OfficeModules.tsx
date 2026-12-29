import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import type { CaseItem, ClientItem, ContractItem, SessionItem, TaskItem, UserProfile } from "../types/api";

const CASE_STATUSES: Array<[string, string]> = [
  ["NEW", "جديدة"],
  ["UNDER_STUDY", "قيد الدراسة"],
  ["IN_PLEADING", "قيد المرافعة"],
  ["POSTPONED", "مؤجلة"],
  ["RESERVED_FOR_JUDGMENT", "محجوزة للحكم"],
  ["JUDGMENT_ISSUED", "صدر حكم"],
  ["APPEAL", "استئناف"],
  ["CASSATION", "نقض"],
  ["CLOSED", "مغلقة"],
  ["ARCHIVED", "مؤرشفة"],
];

function getAdenTodayIso(): string {
  try {
    return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Aden" }).format(new Date());
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

export function ClientsPage({ token, readOnly = false }: { token: string; readOnly?: boolean }) {
  const [items, setItems] = useState<ClientItem[]>([]);
  const [q, setQ] = useState("");
  const [fullName, setFullName] = useState("");
  const [clientType, setClientType] = useState("INDIVIDUAL");
  const [natId, setNatId] = useState("");
  const [phone, setPhone] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async (search = q) => {
    try {
      setItems(await api.listClients(token, search));
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  useEffect(() => { load(""); }, [token]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null); setMsg(null);
    try {
      await api.createClient(token, {
        full_name: fullName,
        client_type: clientType,
        national_id_or_passport: natId || null,
        phone: phone || null,
      });
      setFullName(""); setNatId(""); setPhone("");
      setMsg("تم تسجيل الموكل بنجاح.");
      await load();
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  return (
    <div>
      <div className="page-header"><h1>إدارة الموكلين</h1></div>
      {err && <div className="alert alert-err">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}
      {!readOnly && (
      <div className="card">
        <h2>إضافة موكل جديد (مع منع التكرار تلقائياً)</h2>
        <form onSubmit={submit} className="form-grid" autoComplete="off">
          <label className="field-label">الاسم الكامل<input value={fullName} onChange={(e) => setFullName(e.target.value)} required /></label>
          <label className="field-label">النوع
            <select value={clientType} onChange={(e) => setClientType(e.target.value)}>
              <option value="INDIVIDUAL">فرد</option>
              <option value="COMPANY">شركة</option>
              <option value="INSTITUTION">مؤسسة</option>
            </select>
          </label>
          <label className="field-label">الرقم الوطني / الجواز<input value={natId} onChange={(e) => setNatId(e.target.value)} /></label>
          <label className="field-label">الهاتف<input value={phone} onChange={(e) => setPhone(e.target.value)} /></label>
          <button className="btn btn-primary" type="submit">حفظ الموكل</button>
        </form>
      </div>
      )}
      <div className="card">
        <h2>سجل الموكلين ({items.length})</h2>
        <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
          <input placeholder="بحث بالاسم أو الرقم الوطني..." value={q} onChange={(e) => setQ(e.target.value)} />
          <button className="btn btn-outline" onClick={() => load(q)}>بحث</button>
        </div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>الاسم</th><th>النوع</th><th>الهوية/الجواز</th><th>الهاتف</th><th>الحالة</th></tr></thead>
            <tbody>
              {items.map((c) => (
                <tr key={c.id}>
                  <td><strong>{c.full_name}</strong></td>
                  <td>{c.client_type}</td>
                  <td className="mono">{c.national_id_or_passport || "—"}</td>
                  <td className="mono">{c.phone || "—"}</td>
                  <td><span className="pill pill-ok">{c.relationship_status}</span></td>
                </tr>
              ))}
              {items.length === 0 && <tr><td colSpan={5}>لا يوجد موكلون مسجلون بعد.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function CasesPage({ token, user, readOnly = false }: { token: string; user: UserProfile; readOnly?: boolean }) {
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [clients, setClients] = useState<ClientItem[]>([]);
  const [caseNumber, setCaseNumber] = useState("");
  const [title, setTitle] = useState("");
  const [caseType, setCaseType] = useState("مدني");
  const [legalCategory, setLegalCategory] = useState("عقاري");
  const [courtName, setCourtName] = useState("");
  const [clientId, setClientId] = useState("");
  const [opponentName, setOpponentName] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    try {
      const [cs, cls] = await Promise.all([api.listCases(token), api.listClients(token)]);
      setCases(cs); setClients(cls);
      if (!clientId && cls.length > 0) setClientId(cls[0].id);
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  useEffect(() => { load(); }, [token]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null); setMsg(null);
    try {
      await api.createCase(token, {
        case_number: caseNumber,
        title,
        case_type: caseType,
        legal_category: legalCategory,
        court_name: courtName,
        client_id: clientId,
        lead_lawyer_id: user.id,
        opponent_name: opponentName || null,
      });
      setCaseNumber(""); setTitle(""); setCourtName(""); setOpponentName("");
      setMsg("تم فتح القضية بنجاح.");
      await load();
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  return (
    <div>
      <div className="page-header"><h1>إدارة القضايا (مع عزل الصلاحيات ACL)</h1></div>
      {err && <div className="alert alert-err">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}
      {!readOnly && (
      <div className="card">
        <h2>فتح قضية جديدة</h2>
        <form onSubmit={submit} className="form-grid" autoComplete="off">
          <label className="field-label">رقم القضية<input value={caseNumber} onChange={(e) => setCaseNumber(e.target.value)} placeholder="2026/01" required /></label>
          <label className="field-label">عنوان القضية<input value={title} onChange={(e) => setTitle(e.target.value)} required /></label>
          <label className="field-label">الموكل
            <select value={clientId} onChange={(e) => setClientId(e.target.value)} required>
              <option value="">— اختر موكلاً —</option>
              {clients.map((c) => <option key={c.id} value={c.id}>{c.full_name}</option>)}
            </select>
          </label>
          <label className="field-label">النوع<input value={caseType} onChange={(e) => setCaseType(e.target.value)} required /></label>
          <label className="field-label">التصنيف<input value={legalCategory} onChange={(e) => setLegalCategory(e.target.value)} required /></label>
          <label className="field-label">المحكمة<input value={courtName} onChange={(e) => setCourtName(e.target.value)} required /></label>
          <label className="field-label">الخصم<input value={opponentName} onChange={(e) => setOpponentName(e.target.value)} /></label>
          <button className="btn btn-primary" type="submit">إنشاء القضية</button>
        </form>
      </div>
      )}
      <div className="card">
        <h2>القضايا المصرّح لك بها ({cases.length})</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>الرقم</th><th>العنوان</th><th>المحكمة</th><th>النوع</th><th>الحالة</th><th>الجلسة القادمة</th></tr></thead>
            <tbody>
              {cases.map((c) => (
                <tr key={c.id}>
                  <td className="mono">{c.case_number}</td>
                  <td><strong>{c.title}</strong></td>
                  <td>{c.court_name}</td>
                  <td>{c.case_type}</td>
                  <td>
                    <select
                      value={c.status}
                      onChange={(e) => api.updateCaseStatus(token, c.id, e.target.value).then(load).catch((ex) => setErr(ex.message))}
                    >
                      {CASE_STATUSES.map(([code, label]) => <option key={code} value={code}>{label}</option>)}
                    </select>
                  </td>
                  <td className="mono">{c.next_session_date || "—"}</td>
                </tr>
              ))}
              {cases.length === 0 && <tr><td colSpan={6}>لا توجد قضايا متاحة حالياً.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function SessionsTasksPage({ token, readOnly = false }: { token: string; readOnly?: boolean }) {
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [caseId, setCaseId] = useState("");
  const [sessionCaseId, setSessionCaseId] = useState("");
  const [taskCaseId, setTaskCaseId] = useState("");
  const [taskPriority, setTaskPriority] = useState("NORMAL");
  const [sessionDate, setSessionDate] = useState("");
  const [courtName, setCourtName] = useState("");
  const [purpose, setPurpose] = useState("");
  const [taskTitle, setTaskTitle] = useState("");
  const [taskDue, setTaskDue] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    try {
      const [cs, cal] = await Promise.all([api.listCases(token), api.listCalendar(token)]);
      setCases(cs); setSessions(cal.sessions || []); setTasks(cal.tasks || []);
      // v2.0: Never auto-select first case without explicit user choice
    } catch (e) {
      setErr((e as Error).message);
    }
  };
  useEffect(() => { load(); }, [token]);

  const addSession = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(null); setMsg(null);
    try {
      if (!sessionCaseId) { setErr("يرجى اختيار القضية للجلسة يدوياً."); return; }
      if (!sessionDate) { setErr("يرجى تحديد تاريخ الجلسة."); return; }
      await api.createSession(token, { case_id: sessionCaseId, session_date: sessionDate, court_name: courtName || "المحكمة المختصة", purpose });
      setPurpose(""); setMsg("تم تسجيل الجلسة وتحديث جدول القضية."); await load();
    } catch (e) { setErr((e as Error).message); }
  };

  const addTask = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(null); setMsg(null);
    try {
      if (!taskDue) { setErr("يرجى تحديد تاريخ استحقاق المهمة."); return; }
      await api.createTask(token, { case_id: taskCaseId || null, title: taskTitle, due_date: taskDue, priority: taskPriority });
      setTaskTitle(""); setMsg("تمت إضافة المهمة القانونية."); await load();
    } catch (e) { setErr((e as Error).message); }
  };

  return (
    <div>
      <div className="page-header"><h1>الجلسات والمهام والتقويم المحلي</h1></div>
      {err && <div className="alert alert-err">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}
      {!readOnly && (
      <div className="card">
        <h2>إضافة جلسة محكمة</h2>
        <form onSubmit={addSession} className="form-grid" autoComplete="off">
          <label className="field-label">القضية
            <select value={sessionCaseId} onChange={(e) => setSessionCaseId(e.target.value)} required>
              <option value="">— اختر قضية —</option>
              {cases.map((c) => <option key={c.id} value={c.id}>{c.case_number} – {c.title}</option>)}
            </select>
          </label>
          <label className="field-label">تاريخ الجلسة ({getAdenTodayIso()})<input type="date" value={sessionDate} onChange={(e) => setSessionDate(e.target.value)} required /></label>
          <label className="field-label">المحكمة<input value={courtName} onChange={(e) => setCourtName(e.target.value)} required /></label>
          <label className="field-label">الغرض / المطلوب<input value={purpose} onChange={(e) => setPurpose(e.target.value)} /></label>
          <button className="btn btn-primary" type="submit">حفظ الجلسة</button>
        </form>
      </div>
      )}
      {!readOnly && (
      <div className="card">
        <h2>إضافة مهمة قانونية</h2>
        <form onSubmit={addTask} className="form-grid" autoComplete="off">
          <label className="field-label">القضية (اختياري ومستقل)
            <select value={taskCaseId} onChange={(e) => setTaskCaseId(e.target.value)}>
              <option value="">— مهمة عامة غير مرتبطة بقضية —</option>
              {cases.map((c) => <option key={c.id} value={c.id}>{c.case_number} – {c.title}</option>)}
            </select>
          </label>
          <label className="field-label">درجة الأولوية
            <select value={taskPriority} onChange={(e) => setTaskPriority(e.target.value)}>
              <option value="NORMAL">عادية</option>
              <option value="MEDIUM">متوسطة</option>
              <option value="HIGH">عالية</option>
              <option value="URGENT">عاجلة</option>
              <option value="CRITICAL">حرجة</option>
            </select>
          </label>
          <label className="field-label">عنوان المهمة<input value={taskTitle} onChange={(e) => setTaskTitle(e.target.value)} required /></label>
          <label className="field-label">تاريخ الاستحقاق<input type="date" value={taskDue} onChange={(e) => setTaskDue(e.target.value)} /></label>
          <button className="btn btn-accent" type="submit">إضافة المهمة</button>
        </form>
      </div>
      )}
      <div className="card">
        <h2>الجلسات المجدولة ({sessions.length}) والمهام ({tasks.length})</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>النوع</th><th>التاريخ</th><th>الوصف / المحكمة</th><th>الحالة</th></tr></thead>
            <tbody>
              {sessions.map((s) => (
                <tr key={s.id}><td><span className="pill pill-info">جلسة</span></td><td className="mono">{s.session_date}</td><td>{s.court_name} — {s.purpose || ""}</td><td>{s.status}</td></tr>
              ))}
              {tasks.map((t) => (
                <tr key={t.id}>
                  <td><span className="pill pill-warn">مهمة</span></td>
                  <td className="mono">{t.due_date || "—"}</td>
                  <td>{t.title}</td>
                  <td>
                    {t.status !== "COMPLETED" ? (
                      <button className="btn btn-outline btn-sm" onClick={() => api.updateTaskStatus(token, t.id, "COMPLETED").then(load)}>إنجاز</button>
                    ) : <span className="pill pill-ok">منجزة</span>}
                  </td>
                </tr>
              ))}
              {sessions.length === 0 && tasks.length === 0 && <tr><td colSpan={4}>لا توجد جلسات أو مهام حالياً.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function ContractsPage({ token, readOnly = false }: { token: string; readOnly?: boolean }) {
  const [contracts, setContracts] = useState<ContractItem[]>([]);
  const [clients, setClients] = useState<ClientItem[]>([]);
  const [clientId, setClientId] = useState("");
  const [title, setTitle] = useState("");
  const [contractType, setContractType] = useState("POA");
  const [expiryDate, setExpiryDate] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    try {
      const [ct, cl] = await Promise.all([api.listContracts(token), api.listClients(token)]);
      setContracts(ct); setClients(cl);
      if (!clientId && cl.length > 0) setClientId(cl[0].id);
    } catch (e) { setErr((e as Error).message); }
  };
  useEffect(() => { load(); }, [token]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(null); setMsg(null);
    try {
      await api.createContract(token, { client_id: clientId, title, contract_type: contractType, expiry_date: expiryDate || null });
      setTitle(""); setMsg("تم حفظ العقد/التوكيل بنجاح."); await load();
    } catch (e) { setErr((e as Error).message); }
  };

  return (
    <div>
      <div className="page-header"><h1>العقود والتوكيلات (غير مالية)</h1></div>
      {err && <div className="alert alert-err">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}
      {!readOnly && (
      <div className="card">
        <h2>إضافة عقد أو توكيل</h2>
        <form onSubmit={submit} className="form-grid" autoComplete="off">
          <label className="field-label">الموكل
            <select value={clientId} onChange={(e) => setClientId(e.target.value)} required>
              <option value="">— اختر موكلاً —</option>
              {clients.map((c) => <option key={c.id} value={c.id}>{c.full_name}</option>)}
            </select>
          </label>
          <label className="field-label">العنوان<input value={title} onChange={(e) => setTitle(e.target.value)} required /></label>
          <label className="field-label">النوع
            <select value={contractType} onChange={(e) => setContractType(e.target.value)}>
              <option value="POA">توكيل رسمي</option>
              <option value="CONTRACT">عقد قانوني</option>
              <option value="AGREEMENT">اتفاقية</option>
            </select>
          </label>
          <label className="field-label">تاريخ الانتهاء<input type="date" value={expiryDate} onChange={(e) => setExpiryDate(e.target.value)} /></label>
          <button className="btn btn-primary" type="submit">حفظ</button>
        </form>
      </div>
      )}
      <div className="card">
        <h2>السجل ({contracts.length})</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>العنوان</th><th>النوع</th><th>تاريخ الانتهاء</th><th>الحالة</th></tr></thead>
            <tbody>
              {contracts.map((c) => (
                <tr key={c.id}><td><strong>{c.title}</strong></td><td>{c.contract_type}</td><td className="mono">{c.expiry_date || "—"}</td><td><span className="pill pill-ok">{c.status}</span></td></tr>
              ))}
              {contracts.length === 0 && <tr><td colSpan={4}>لا توجد عقود أو توكيلات مسجلة بعد.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
