import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, BookOpen, MessageSquare, StickyNote, UserCheck } from "lucide-react";
import { api } from "./api";
import { EvidencePanel } from "./Evidence";
import { MedicationList, SafetyPanel } from "./Medications";
import type { CaseDetail } from "./types";
import { ErrorNote, Panel, PriorityPill, StatusPill, cap, dateTime, errorText, label } from "./ui";

const ANSWER_TEXT = { yes: "Yes", no: "No", not_sure: "Not sure" } as const;

export function CaseView({ id, me }: { id: string; me: { clinician_id: string } }) {
  const [d, setD] = useState<CaseDetail | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<CaseDetail>(`/clinical/cases/${id}`).then(setD).catch((e) => setError(errorText(e)));
  }, [id]);
  useEffect(load, [load]);

  const act = async (path: string, body?: unknown) => {
    setError("");
    try {
      await api(`/clinical/cases/${id}/${path}`, { method: "POST", body });
      load();
    } catch (e) {
      setError(errorText(e));
    }
  };

  if (!d) return error ? <ErrorNote message={error} /> : <p className="muted">Loading…</p>;
  const { case: c, patient: p, checkin: ch } = d;
  const yes = ch.answers.filter((a) => a.answer !== "no");
  const no = ch.answers.filter((a) => a.answer === "no");

  return (
    <div className="case">
      <header className="case-head">
        <div>
          <p className="crumb"><a href="#/cases">Case queue</a> / Case</p>
          <h1>{p.name} <span className="muted">· {p.record_number ?? "no MRN"} · {p.age ?? "?"} y · {p.sex ?? ""}</span></h1>
          <p className="muted">
            Reported {dateTime(ch.submitted_at)}
            {ch.helper_name && <> · with help from <strong>{ch.helper_name}</strong></>}
            {" · "}<a href={`#/patients/${p.id}`}>Patient profile</a>
          </p>
          {p.conditions.length > 0 && <p className="chips">{p.conditions.map((x) => <span key={x} className="chip">{x}</span>)}</p>}
        </div>
        <div className="case-status">
          <PriorityPill p={c.priority} /> <StatusPill s={c.status} />
          <p className="muted small">{c.assigned_to ? `Assigned to ${c.assigned_to.name}` : "Unassigned"}</p>
        </div>
      </header>
      <ErrorNote message={error} />

      <div className="case-grid">
        <div className="col">
          {ch.emergency_signs.length > 0 && (
            <div className="alert">
              <AlertTriangle aria-hidden />
              <div><strong>Emergency warning signs reported</strong>
                <ul>{ch.emergency_signs.map((s) => <li key={s}>{s}</li>)}</ul>
                <p className="small">The patient was told to call 911.</p></div>
            </div>
          )}

          <Panel title="Why this case is here">
            <ul className="reasons">{c.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
          </Panel>

          <Panel title="What the patient reported">
            {ch.pictures.length > 0 && <p><strong>Tapped pictures:</strong> {ch.pictures.join(", ")}</p>}
            {ch.concern && <blockquote>“{ch.concern}”</blockquote>}
            {(ch.words_symptoms?.length ?? 0) > 0 && (
              <p className="words-symptoms"><strong>Found in their words:</strong>{" "}
                {ch.words_symptoms!.map((w) => <span key={w} className="chip">{w}</span>)}
              </p>
            )}
            <table className="answers">
              <thead><tr><th>Question</th><th>Answer</th><th>Details</th><th>Linked medicines</th></tr></thead>
              <tbody>
                {yes.map((a) => (
                  <tr key={a.key} className={`ans-${a.answer} ${a.tier === "serious" ? "serious" : ""}`}>
                    <td><strong>{label(a.key)}</strong>{a.tier === "serious" && <span className="pill pri-urgent tiny">serious</span>}
                      <div className="muted small">{a.question}</div></td>
                    <td>{ANSWER_TEXT[a.answer]}</td>
                    <td>{Object.entries(a.followups).map(([k, v]) => <div key={k}><span className="muted">{label(k)}:</span> {v}</div>)}</td>
                    <td>{a.triggering_medications.join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {no.length > 0 && <p className="muted small">Answered No: {no.map((a) => label(a.key)).join(", ")}</p>}
          </Panel>

          <EvidencePanel caseId={c.id} evidence={d.evidence} onDone={load} />

          <MedicationList meds={d.medications} linked={d.linked_medications} />
          <SafetyPanel safety={d.safety} />
        </div>

        <div className="col side">
          <Panel title="Review">
            {c.assigned_to?.id !== me.clinician_id && (
              <button type="button" className="btn primary wide" onClick={() => act("assign")}>
                <UserCheck size={16} aria-hidden /> Assign to me
              </button>
            )}
            <label className="lbl">Status
              <select value={c.status} onChange={(e) => act("status", { status: e.target.value })}>
                {d.status_options.map((s) => <option key={s} value={s}>{label(s)}</option>)}
              </select>
            </label>
            <label className="lbl">Clinical assessment
              <select value={c.assessment} onChange={(e) => act("assessment", { assessment: e.target.value })}>
                {d.assessment_options.map((s) => <option key={s} value={s}>{label(s)}</option>)}
              </select>
            </label>
          </Panel>

          <NotePanel onSend={(text, to_patient) => act("notes", { text, to_patient })} />

          <Naranjo meds={d.medications.filter((m) => m.status === "active").map((m) => m.name)}
                   suggested={Object.keys(d.linked_medications)[0]}
                   onSave={(medication_name, answers) => act("causality", { medication_name, answers })} />
          {d.causality.length > 0 && (
            <Panel title="Causality assessments">
              <ul className="plain">
                {d.causality.map((a) => (
                  <li key={a.id}><strong>{a.medication_name}</strong>: Naranjo {a.score} ({cap(a.category)})
                    <span className="muted small"> · {dateTime(a.at)}</span></li>
                ))}
              </ul>
            </Panel>
          )}

          <Panel title="Timeline">
            <ol className="timeline">
              {d.timeline.map((e, i) => (
                <li key={i} className={`ev-${e.kind}`}>
                  <span className="muted small">{dateTime(e.at)} · {e.by}</span>
                  <div>{describe(e)}</div>
                </li>
              ))}
            </ol>
          </Panel>
        </div>
      </div>
    </div>
  );
}

function describe(e: CaseDetail["timeline"][number]) {
  const det = e.details as Record<string, string | number>;
  switch (e.kind) {
    case "status": return e.text || `Status: ${label(String(det.from))} → ${label(String(det.to))}`;
    case "assigned": return `Assigned to ${det.to}`;
    case "assessment": return `Assessment: ${label(String(det.to))}`;
    case "causality": return `Naranjo for ${det.medication}: ${det.score} (${det.category})`;
    case "evidence": return <><BookOpen size={14} aria-hidden /> {e.text}</>;
    case "message": return <><MessageSquare size={14} aria-hidden /> To patient: {e.text}</>;
    default: return <><StickyNote size={14} aria-hidden /> {e.text}</>;
  }
}

function NotePanel({ onSend }: { onSend: (text: string, toPatient: boolean) => Promise<void> }) {
  const [text, setText] = useState("");
  const [toPatient, setToPatient] = useState(false);
  const send = async () => {
    if (!text.trim()) return;
    await onSend(text.trim(), toPatient);
    setText("");
    setToPatient(false);
  };
  return (
    <Panel title="Note or message">
      <textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} aria-label="Note text"
                placeholder={toPatient ? "Message the patient will see. Use plain, short words." : "Internal note (patient does not see it)"} />
      <label className="checkline">
        <input type="checkbox" checked={toPatient} onChange={(e) => setToPatient(e.target.checked)} />
        Send to the patient (shows in their reports)
      </label>
      <button type="button" className="btn primary wide" disabled={!text.trim()} onClick={send}>
        {toPatient ? "Send message to patient" : "Add internal note"}
      </button>
    </Panel>
  );
}

type NaranjoAnswer = "yes" | "no" | "unknown";

function Naranjo({ meds, suggested, onSave }: {
  meds: string[]; suggested?: string; onSave: (med: string, answers: NaranjoAnswer[]) => Promise<void>;
}) {
  const [questions, setQuestions] = useState<string[]>([]);
  const [open, setOpen] = useState(false);
  const [med, setMed] = useState(suggested ?? meds[0] ?? "");
  const [answers, setAnswers] = useState<NaranjoAnswer[]>([]);
  useEffect(() => {
    if (open && !questions.length) {
      api<{ questions: string[] }>("/clinical/naranjo").then((r) => {
        setQuestions(r.questions);
        setAnswers(r.questions.map(() => "unknown"));
      });
    }
  }, [open, questions.length]);
  return (
    <Panel title="Naranjo causality worksheet" actions={
      <button type="button" className="btn small" onClick={() => setOpen(!open)}>{open ? "Hide" : "Open"}</button>}>
      {!open ? <p className="muted small">Score how likely one medicine caused this event. A clinician decides; the app only adds up the score.</p> : (
        <>
          <label className="lbl">Medicine
            <select value={med} onChange={(e) => setMed(e.target.value)}>
              {meds.map((m) => <option key={m}>{m}</option>)}
            </select>
          </label>
          <ol className="naranjo">
            {questions.map((q, i) => (
              <li key={i}>
                <span>{q}</span>
                <div className="seg" role="radiogroup" aria-label={q}>
                  {(["yes", "no", "unknown"] as const).map((v) => (
                    <button key={v} type="button" role="radio" aria-checked={answers[i] === v}
                            className={answers[i] === v ? "on" : ""}
                            onClick={() => setAnswers(answers.map((a, j) => (j === i ? v : a)))}>
                      {v === "unknown" ? "Don't know" : cap(v)}
                    </button>
                  ))}
                </div>
              </li>
            ))}
          </ol>
          <button type="button" className="btn primary wide" disabled={!med || !questions.length}
                  onClick={() => onSave(med, answers).then(() => setOpen(false))}>Save score</button>
          <p className="source">Naranjo CA et al. Clin Pharmacol Ther. 1981;30(2):239-245.</p>
        </>
      )}
    </Panel>
  );
}
