// Shared panels: the medication list (with drug information and change history)
// and the rule-based safety screen.
import { useState } from "react";
import { BadgeCheck, ExternalLink, History } from "lucide-react";
import type { MedicationView, Safety } from "./types";
import { Level, Panel, dateTime, label } from "./ui";

export function MedicationList({ meds, linked = {}, onVerify, actions }: {
  meds: MedicationView[]; linked?: Record<string, string[]>; onVerify?: (id: string) => void;
  actions?: React.ReactNode;
}) {
  const [open, setOpen] = useState<string | null>(null);
  const active = meds.filter((m) => m.status === "active");
  const stopped = meds.filter((m) => m.status !== "active");
  const row = (m: MedicationView) => (
    <li key={m.id} className={`med ${m.status !== "active" ? "stopped" : ""}`}>
      <div className="med-line">
        <button type="button" className="med-name" onClick={() => setOpen(open === m.id ? null : m.id)}
                aria-expanded={open === m.id}>
          <strong>{m.name}</strong> <span className="muted">{m.dose}</span>
        </button>
        <span className="muted small">{m.info.drug_class}</span>
        {linked[m.name] && <span className="pill lvl-high" title="Linked to symptoms answered Yes">
          Linked: {linked[m.name].map(label).join(", ")}</span>}
        {m.verified
          ? <span className="verified"><BadgeCheck size={16} aria-hidden /> Verified</span>
          : onVerify
            ? <button type="button" className="btn small" onClick={() => onVerify(m.id)}>Verify</button>
            : <span className="pill lvl-moderate">Unverified ({m.source})</span>}
      </div>
      {open === m.id && (
        <div className="med-detail">
          <div className="cols-2">
            <div>
              <h4>Common side effects</h4>
              <ul>{m.info.common_side_effects.map((s) => <li key={s}>{s}</li>)}</ul>
            </div>
            <div>
              <h4>Important side effects</h4>
              <ul>{m.info.important_side_effects.map((s) => <li key={s}>{s}</li>)}</ul>
            </div>
          </div>
          <p className="source">Source: {m.info.side_effect_source}</p>
          <p className="links">
            {m.info.links.map((l) => (
              <a key={l.url} href={l.url} target="_blank" rel="noreferrer">{l.label} <ExternalLink size={13} aria-hidden /></a>
            ))}
          </p>
          <h4><History size={15} aria-hidden /> History</h4>
          <ul className="history">
            {m.history.map((h, i) => (
              <li key={i}>{dateTime(h.at)} · {label(h.change)}
                {Object.keys(h.details ?? {}).length > 0 &&
                  <span className="muted"> ({Object.entries(h.details).map(([k, v]) => `${k}: ${v}`).join(", ")})</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </li>
  );
  return (
    <Panel title={`Medications (${active.length} active)`} actions={actions}>
      <ul className="med-list">{active.map(row)}</ul>
      {stopped.length > 0 && (
        <details>
          <summary className="muted">Stopped ({stopped.length})</summary>
          <ul className="med-list">{stopped.map(row)}</ul>
        </details>
      )}
    </Panel>
  );
}

export function SafetyPanel({ safety }: { safety: Safety }) {
  const { interactions, hypoglycemia_risk: hypo, anticholinergic_burden: acb, sedative_load: sed,
          prescribing_cascades: cascades } = safety;
  return (
    <Panel title="Safety screen">
      <dl className="flags">
        <div><dt>Hypoglycemia risk</dt><dd><Level level={hypo.level} /> score {hypo.score}
          {hypo.factors.length > 0 && <span className="muted"> · {hypo.factors.join("; ")}</span>}</dd></div>
        <div><dt>Anticholinergic burden</dt><dd><Level level={acb.level} /> ACB {acb.score}
          {acb.items.length > 0 && <span className="muted"> · {acb.items.map(([d, s]) => `${d} (${s})`).join(", ")}</span>}</dd></div>
        <div><dt>Sedative load</dt><dd><Level level={sed.level} /> {sed.count}
          {sed.drugs.length > 0 && <span className="muted"> · {sed.drugs.join(", ")}</span>}</dd></div>
      </dl>
      <h3>Interactions ({interactions.length})</h3>
      {interactions.length === 0 ? <p className="muted">None found in the rule table.</p> : (
        <ul className="findings">
          {interactions.map((x) => (
            <li key={x.pair}>
              <Level level={x.severity} /> <strong>{x.pair}</strong>
              <p>{x.mechanism}</p>
              <p className="rec">{x.recommendation}</p>
            </li>
          ))}
        </ul>
      )}
      {cascades.length > 0 && (
        <>
          <h3>Possible prescribing cascades</h3>
          <ul className="findings">
            {cascades.map((c, i) => (
              <li key={i}><strong>{c.index_drugs.join(", ")} → {c.added_drugs.join(", ")}</strong><p>{c.pattern}</p></li>
            ))}
          </ul>
        </>
      )}
      <p className="source">{safety.source}</p>
    </Panel>
  );
}
