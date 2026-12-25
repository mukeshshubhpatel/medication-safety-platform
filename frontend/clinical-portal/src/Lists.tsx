// Dashboard, case queue, patient list and patient profile.
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, Plus, Search } from "lucide-react";
import { api } from "./api";
import { MedicationList, SafetyPanel } from "./Medications";
import type { CaseRow, PatientProfile, PatientSummary, Priority } from "./types";
import { ErrorNote, Panel, PriorityPill, StatusPill, ago, dateTime, errorText, label } from "./ui";

type Dashboard = {
  patients: number; open_by_priority: Partial<Record<Priority, number>>; by_status: Record<string, number>;
  assigned_to_me: number; name: string; professional_type: string;
};

export function DashboardView() {
  const [d, setD] = useState<Dashboard | null>(null);
  const [urgent, setUrgent] = useState<CaseRow[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    api<Dashboard>("/clinical/dashboard").then(setD).catch((e) => setError(errorText(e)));
    api<{ cases: CaseRow[] }>("/clinical/cases?priority=urgent").then((r) => setUrgent(r.cases.slice(0, 5))).catch(() => {});
  }, []);
  if (!d) return error ? <ErrorNote message={error} /> : <p className="muted">Loading…</p>;
  const tile = (n: number | undefined, text: string, href: string, cls = "") => (
    <a className={`tile ${cls}`} href={href}><strong>{n ?? 0}</strong><span>{text}</span></a>
  );
  return (
    <>
      <h1>Good to see you, {d.name}</h1>
      <div className="tiles">
        {tile(d.open_by_priority.urgent, "Urgent, open", "#/cases?priority=urgent", "urgent")}
        {tile(d.open_by_priority.review, "To review, open", "#/cases?priority=review", "review")}
        {tile(d.assigned_to_me, "Assigned to me", "#/cases?mine_only=true")}
        {tile(d.patients, "Patients on my care team", "#/patients")}
      </div>
      <Panel title="Urgent cases" actions={<a href="#/cases">Full queue →</a>}>
        {urgent.length === 0 ? <p className="muted">No urgent open cases.</p> : <CaseTable rows={urgent} />}
      </Panel>
      <Panel title="All cases by status">
        <p className="chips">{Object.entries(d.by_status).map(([s, n]) => (
          <a key={s} href={`#/cases?state=${s}`} className="chip">{label(s)}: {n}</a>))}</p>
      </Panel>
    </>
  );
}

function CaseTable({ rows }: { rows: CaseRow[] }) {
  return (
    <table className="grid">
      <thead><tr><th>Priority</th><th>Patient</th><th>Why</th><th>Status</th><th>Assessment</th><th>Reported</th></tr></thead>
      <tbody>
        {rows.map((c) => (
          <tr key={c.id} onClick={() => (location.hash = `#/cases/${c.id}`)} className="clickable">
            <td><PriorityPill p={c.priority} />{c.emergency && <AlertTriangle className="emerg" size={16} aria-label="Emergency sign" />}</td>
            <td><a href={`#/cases/${c.id}`}><strong>{c.patient.name}</strong></a>
              <div className="muted small">{c.patient.record_number} · {c.patient.age ?? "?"} y</div></td>
            <td className="small">{c.reasons.join("; ")}</td>
            <td><StatusPill s={c.status} /></td>
            <td className="small">{c.assessment === "not_assessed" ? <span className="muted">Not assessed</span> : label(c.assessment)}</td>
            <td className="small" title={dateTime(c.created_at)}>{ago(c.created_at)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function QueueView({ params }: { params: URLSearchParams }) {
  const [rows, setRows] = useState<CaseRow[] | null>(null);
  const [error, setError] = useState("");
  const state = params.get("state") ?? "open";
  const priority = params.get("priority") ?? "";
  const mine = params.get("mine_only") === "true";
  useEffect(() => {
    const q = new URLSearchParams({ state, ...(priority ? { priority } : {}), ...(mine ? { mine_only: "true" } : {}) });
    setRows(null);
    api<{ cases: CaseRow[] }>(`/clinical/cases?${q}`).then((r) => setRows(r.cases)).catch((e) => setError(errorText(e)));
  }, [state, priority, mine]);
  const go = (k: string, v: string) => {
    const q = new URLSearchParams(params);
    if (v) q.set(k, v); else q.delete(k);
    location.hash = `#/cases?${q}`;
  };
  return (
    <>
      <h1>Case queue</h1>
      <div className="filters">
        <label>State <select value={state} onChange={(e) => go("state", e.target.value)}>
          <option value="open">All open</option>
          {["new", "under_review", "needs_attention", "resolved", "closed"].map((s) => <option key={s} value={s}>{label(s)}</option>)}
          <option value="all">Everything</option>
        </select></label>
        <label>Priority <select value={priority} onChange={(e) => go("priority", e.target.value)}>
          <option value="">Any</option><option value="urgent">Urgent</option><option value="review">Review</option>
        </select></label>
        <label className="checkline"><input type="checkbox" checked={mine} onChange={(e) => go("mine_only", e.target.checked ? "true" : "")} /> Assigned to me</label>
      </div>
      <ErrorNote message={error} />
      {rows === null ? <p className="muted">Loading…</p> : rows.length === 0 ? <p className="muted">No cases match.</p> : <CaseTable rows={rows} />}
    </>
  );
}

export function PatientsView() {
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<(PatientSummary & { open_cases: number })[] | null>(null);
  const [error, setError] = useState("");
  const load = useCallback((term: string) => {
    api<{ patients: (PatientSummary & { open_cases: number })[] }>(`/clinical/patients?q=${encodeURIComponent(term)}`)
      .then((r) => setRows(r.patients)).catch((e) => setError(errorText(e)));
  }, []);
  useEffect(() => load(""), [load]);
  return (
    <>
      <h1>Patients</h1>
      <form className="filters" onSubmit={(e) => { e.preventDefault(); load(q); }}>
        <label className="search"><Search size={16} aria-hidden />
          <input placeholder="Name or MRN" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search patients" /></label>
        <button className="btn" type="submit">Search</button>
      </form>
      <ErrorNote message={error} />
      {rows && (
        <table className="grid">
          <thead><tr><th>Patient</th><th>MRN</th><th>Age</th><th>Conditions</th><th>Open cases</th></tr></thead>
          <tbody>
            {rows.map((p) => (
              <tr key={p.id} className="clickable" onClick={() => (location.hash = `#/patients/${p.id}`)}>
                <td><a href={`#/patients/${p.id}`}><strong>{p.name}</strong></a></td>
                <td>{p.record_number}</td><td>{p.age ?? "?"}</td>
                <td className="small">{p.conditions.join(", ")}</td>
                <td>{p.open_cases ? <span className="pill pri-review">{p.open_cases}</span> : <span className="muted">0</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

export function PatientView({ id }: { id: string }) {
  const [d, setD] = useState<PatientProfile | null>(null);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState(false);
  const load = useCallback(() => {
    api<PatientProfile>(`/clinical/patients/${id}`).then(setD).catch((e) => setError(errorText(e)));
  }, [id]);
  useEffect(load, [load]);

  const verify = async (pmId: string) => {
    try {
      await api(`/clinical/patients/${id}/medications/${pmId}/verify`, { method: "POST" });
      load();
    } catch (e) {
      setError(errorText(e));
    }
  };

  if (!d) return error ? <ErrorNote message={error} /> : <p className="muted">Loading…</p>;
  const p = d.patient;
  return (
    <div className="case">
      <p className="crumb"><a href="#/patients">Patients</a> / Profile</p>
      <h1>{p.name} <span className="muted">· {p.record_number ?? "no MRN"} · {p.age ?? "?"} y · {p.sex ?? ""}</span></h1>
      {p.conditions.length > 0 && <p className="chips">{p.conditions.map((x) => <span key={x} className="chip">{x}</span>)}</p>}
      <ErrorNote message={error} />
      <div className="case-grid">
        <div className="col">
          <MedicationList meds={d.medications} onVerify={verify} actions={
            <button type="button" className="btn small" onClick={() => setAdding(!adding)}><Plus size={14} aria-hidden /> Add</button>} />
          {adding && <AddMedication patientId={id} onDone={() => { setAdding(false); load(); }} />}
          <SafetyPanel safety={d.safety} />
        </div>
        <div className="col side">
          <Panel title="Check-ins">
            {d.checkins.length === 0 ? <p className="muted">No check-ins yet.</p> : (
              <ul className="plain">
                {d.checkins.map((c) => (
                  <li key={c.id}>
                    <PriorityPill p={c.priority} /> {dateTime(c.submitted_at)}
                    <div className="small">{c.reported.length ? c.reported.map(label).join(", ") : <span className="muted">Nothing reported</span>}</div>
                    {c.case_id && <a className="small" href={`#/cases/${c.case_id}`}>Open case ({label(c.status ?? "")}) →</a>}
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          <Panel title="Clinical notes (synthetic EHR)">
            <p className="notes">{p.clinical_notes || <span className="muted">None</span>}</p>
          </Panel>
        </div>
      </div>
    </div>
  );
}

function AddMedication({ patientId, onDone }: { patientId: string; onDone: () => void }) {
  const [name, setName] = useState("");
  const [dose, setDose] = useState("");
  const [error, setError] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api(`/clinical/patients/${patientId}/medications`, { body: { name, dose } });
      onDone();
    } catch (err) {
      setError(errorText(err));
    }
  };
  return (
    <Panel title="Add medication (verified)">
      <form className="inline-form" onSubmit={submit}>
        <input required minLength={2} placeholder="Medicine" value={name} onChange={(e) => setName(e.target.value)} aria-label="Medicine" />
        <input placeholder="Dose and frequency" value={dose} onChange={(e) => setDose(e.target.value)} aria-label="Dose" />
        <button className="btn primary" type="submit">Add</button>
      </form>
      <ErrorNote message={error} />
    </Panel>
  );
}
