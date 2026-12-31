import { useState } from "react";
import { BookOpen, ExternalLink, RefreshCw, Sparkles } from "lucide-react";
import { api } from "./api";
import { ErrorNote, Panel, cap, dateTime, errorText } from "./ui";

export type EvidenceItem = {
  id: string; type: "rule" | "sider" | "label"; medicine: string; symptom_key: string; symptom: string;
  text: string; snippet?: string; section?: string; label_title?: string; url?: string; source: string;
};
export type EvidencePair = {
  symptom_key: string; symptom: string; medicine: string; sources: string[]; evidence_ids: string[];
  support: "strong" | "some" | "weak"; score: number;
};
type AiMedicine = { medicine: string; likelihood: string; explanation: string; evidence_ids: string[] };
type Ai = {
  model?: string; summary?: string; error?: string; checks?: string[]; limitations?: string;
  symptoms?: { symptom: string; possible_medicines: AiMedicine[]; other_explanations: string }[];
  dropped_medicines?: string[];
};
export type CaseEvidence = {
  id: string; created_at: string; by: string; generated_at: string; ai_available: boolean; ai: Ai | null;
  symptoms: { key: string; label: string; answer: string }[]; medicines: string[];
  pairs: EvidencePair[]; evidence: EvidenceItem[];
  unrecognised?: string[];
  labels: { medicine: string; found: boolean; title: string; url: string; effective_time: string }[];
  sources: Record<string, string>;
};

const SOURCE_NAME: Record<string, string> = { rule: "Rule table", sider: "SIDER", label: "FDA label" };
const SUPPORT_CLASS = { strong: "lvl-high", some: "lvl-moderate", weak: "lvl-low" } as const;
const LIKELIHOOD_CLASS: Record<string, string> = {
  higher: "lvl-high", possible: "lvl-moderate", lower: "lvl-low", no_evidence: "lvl-unknown",
};
const LIKELIHOOD_TEXT: Record<string, string> = { no_evidence: "No evidence" };

export function EvidencePanel({ caseId, evidence, onDone }: {
  caseId: string; evidence: CaseEvidence | null; onDone: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [focus, setFocus] = useState("");

  const run = async () => {
    setBusy(true);
    setError("");
    try {
      await api(`/clinical/cases/${caseId}/evidence`, { method: "POST", body: { use_ai: true } });
      onDone();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const show = (id: string) => {
    setFocus(id);
    setTimeout(() => document.getElementById(`ev-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" }), 50);
  };

  const byId = Object.fromEntries((evidence?.evidence ?? []).map((e) => [e.id, e]));
  const symptoms = evidence?.symptoms ?? [];

  return (
    <Panel title="Possible medicine causes" className="evidence" actions={
      <button type="button" className={`btn small ${evidence ? "" : "primary"}`} onClick={run} disabled={busy}>
        {busy ? <><RefreshCw size={14} className="spin" aria-hidden /> Searching…</>
          : evidence ? <><RefreshCw size={14} aria-hidden /> Refresh</> : <><BookOpen size={14} aria-hidden /> Find evidence</>}
      </button>
    }>
      <ErrorNote message={error} />
      {!evidence && !busy && (
        <p className="muted">Check each reported symptom against the patient's medicines in the rule table, SIDER and
          the FDA labels{" "}and, when an OpenAI key is set, get a short AI summary that cites them.</p>
      )}
      {busy && <p className="muted small">Reading FDA labels for each medicine. The first search for a medicine can take
        up to half a minute.</p>}

      {evidence && (
        <>
          {evidence.ai && !evidence.ai.error && <AiSummary ai={evidence.ai} onCite={show} />}
          {evidence.ai?.error && <p className="note">{evidence.ai.error}</p>}
          {!evidence.ai_available && (
            <p className="note">AI summary is off. Add an OpenAI key (<code>OPENAI_API_KEY</code>) to the server
              settings to turn it on. The evidence below does not need it.</p>
          )}

          {(evidence.unrecognised?.length ?? 0) > 0 && (
            <p className="ev-unknown" role="note">
              <strong>Not recognised:</strong> {evidence.unrecognised!.join(", ")}. Not found in SIDER or the FDA
              labels, so it could not be checked. Check the spelling in the medicine list, then Refresh.
            </p>
          )}
          {symptoms.length === 0 && <p className="muted">The patient reported no symptoms to explain.</p>}
          {symptoms.map((s) => {
            const pairs = evidence.pairs.filter((p) => p.symptom_key === s.key);
            return (
              <div key={s.key} className="ev-symptom">
                <h3>{s.label} <span className="muted small">({s.answer})</span></h3>
                {pairs.length === 0 && <p className="muted small">None of the patient's medicines is linked to this
                  symptom in the rule table, SIDER or the FDA labels found.</p>}
                {pairs.map((p) => (
                  <details key={p.medicine} className="ev-pair"
                           open={p.support !== "weak" || p.evidence_ids.includes(focus)}>
                    <summary>
                      <strong>{p.medicine}</strong>
                      <span className={`pill ${SUPPORT_CLASS[p.support]}`}>{cap(p.support)} support</span>
                      <span className="chips inline">{p.sources.map((x) => <span key={x} className="chip">{SOURCE_NAME[x]}</span>)}</span>
                    </summary>
                    <ul className="ev-items">
                      {p.evidence_ids.map((id) => byId[id]).filter(Boolean).map((e) => (
                        <li key={e.id} id={`ev-${e.id}`} className={e.id === focus ? "focus" : ""}>
                          <span className="ev-id">{e.id}</span>
                          <span className="chip">{SOURCE_NAME[e.type]}{e.section ? `: ${e.section}` : ""}</span>{" "}
                          {e.type === "label" ? <q>{e.snippet || e.text}</q> : e.text}
                          {e.url && <> <a href={e.url} target="_blank" rel="noreferrer" className="small">
                            {e.type === "label" ? "Open label" : "Source"} <ExternalLink size={11} aria-hidden /></a></>}
                        </li>
                      ))}
                    </ul>
                  </details>
                ))}
              </div>
            );
          })}

          <p className="source">
            FDA labels found: {evidence.labels.map((l) => (
              <span key={l.medicine}>{l.found ? <a href={l.url} target="_blank" rel="noreferrer">{l.medicine}</a>
                : <span className="muted">{l.medicine} (none)</span>}{" "}</span>
            ))}
            <br />Sources: {Object.values(evidence.sources).join(" · ")}.
            <br />Gathered {dateTime(evidence.created_at)} by {evidence.by}. A screening aid: the clinician decides.
          </p>
        </>
      )}
    </Panel>
  );
}

function Cited({ text, onCite }: { text: string; onCite: (id: string) => void }) {
  const parts = text.split(/(\[?E\d+\]?)/g);
  return <>{parts.map((part, i) => {
    const m = part.match(/^\[?(E\d+)\]?$/);
    return m ? <button key={i} type="button" className="cite" onClick={() => onCite(m[1])}>{m[1]}</button> : part;
  })}</>;
}

function AiSummary({ ai, onCite }: { ai: Ai; onCite: (id: string) => void }) {
  return (
    <div className="ai-box">
      <p className="ai-tag"><Sparkles size={14} aria-hidden /> AI summary ({ai.model}). It uses only the evidence
        below; check the cited sources before acting.</p>
      {ai.summary && <p><Cited text={ai.summary} onCite={onCite} /></p>}
      {ai.symptoms?.map((s) => (
        <div key={s.symptom} className="ai-symptom">
          <h4>{s.symptom}</h4>
          <ul className="plain">
            {s.possible_medicines.map((m) => (
              <li key={m.medicine}>
                <strong>{m.medicine}</strong>{" "}
                <span className={`pill ${LIKELIHOOD_CLASS[m.likelihood] ?? "lvl-moderate"}`}>{LIKELIHOOD_TEXT[m.likelihood] ?? cap(m.likelihood)}</span>{" "}
                <Cited text={m.explanation} onCite={onCite} />{" "}
                {m.evidence_ids.map((id) => <button key={id} type="button" className="cite" onClick={() => onCite(id)}>{id}</button>)}
              </li>
            ))}
          </ul>
          {s.other_explanations && <p className="muted small">Other explanations: {s.other_explanations}</p>}
        </div>
      ))}
      {ai.checks && ai.checks.length > 0 && (
        <><h4>Things to check</h4><ul>{ai.checks.map((c) => <li key={c}>{c}</li>)}</ul></>
      )}
      {ai.limitations && <p className="muted small">Limits: {ai.limitations}</p>}
    </div>
  );
}
