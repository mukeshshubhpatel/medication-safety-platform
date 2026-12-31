import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { CircleCheck, Clock, Pill, Plus } from "lucide-react";
import { api, ApiError, type Medicine } from "./api";
import { t } from "./strings";
import { BigButton, ErrorNote, Screen, errorText } from "./ui";

type Suggestion = { name: string; rxcui: string | null };

/** The medicine list. Inside the check-in it gets the step bar and a Next button (onNext). */
export function Medicines({ onBack, onNext, steps }: { onBack: () => void; onNext?: () => void; steps?: ReactNode }) {
  const [meds, setMeds] = useState<Medicine[] | null>(null);
  const [adding, setAdding] = useState(false);
  const [stopping, setStopping] = useState<Medicine | null>(null);
  const [error, setError] = useState("");

  const load = () =>
    api<{ medications: Medicine[] }>("/patients/me/medications")
      .then((r) => setMeds(r.medications))
      .catch((e) => setError(errorText(e)));
  useEffect(() => {
    load();
  }, []);

  const stop = async (m: Medicine) => {
    try {
      await api(`/patients/me/medications/${m.id}/stop`, { method: "POST" });
      setStopping(null);
      load();
    } catch (e) {
      setError(errorText(e));
    }
  };

  if (adding) return <AddMedicine onDone={() => { setAdding(false); load(); }} />;

  if (stopping) {
    return (
      <Screen title={t.stopConfirm(stopping.name)} speakText={`${t.stopConfirm(stopping.name)} ${t.talkBeforeStopping}`}
              onBack={() => setStopping(null)}>
        <p className="lead">{t.talkBeforeStopping}</p>
        <div className="stack">
          <BigButton kind="danger" onClick={() => stop(stopping)}>{t.yesStopped}</BigButton>
          <BigButton kind="secondary" onClick={() => setStopping(null)}>{t.cancel}</BigButton>
        </div>
      </Screen>
    );
  }

  const active = (meds ?? []).filter((m) => m.status === "active");
  const stopped = (meds ?? []).filter((m) => m.status === "stopped");
  const spoken = `${t.medsTitle}. ${active.map((m) => `${m.name} ${m.dose}`).join(". ") || t.medsEmpty}`;

  return (
    <Screen title={onNext ? t.medsCheckTitle : t.medsTitle} speakText={spoken} onBack={onBack} steps={steps}>
      <ErrorNote message={error} />
      {meds === null ? <p>{t.loading}</p> : (
        <>
          <p className="lead">{onNext ? (active.length ? t.medsCheckIntro : t.medsCheckEmpty)
            : active.length ? t.medsIntro : t.medsEmpty}</p>
          <ul className="med-list">
            {active.map((m) => (
              <li key={m.id} className="med-card">
                <Pill aria-hidden size={36} className="med-icon" />
                <div className="med-body">
                  <strong>{m.name}</strong>
                  {m.dose && <span className="med-dose">{m.dose}</span>}
                  <span className={`badge ${m.verified ? "ok" : "wait"}`}>
                    {m.verified ? <CircleCheck aria-hidden size={18} /> : <Clock aria-hidden size={18} />}
                    {m.verified ? t.checkedByTeam : t.notCheckedYet}
                  </span>
                  <button type="button" className="link-button small" onClick={() => setStopping(m)}>
                    {t.stopMedicine}
                  </button>
                </div>
              </li>
            ))}
          </ul>
          <BigButton icon={<Plus aria-hidden size={28} />} kind={onNext ? "secondary" : "primary"}
                     onClick={() => setAdding(true)}>{t.addMedicine}</BigButton>
          {stopped.length > 0 && (
            <details className="stopped">
              <summary>{t.stoppedMeds} ({stopped.length})</summary>
              <ul>{stopped.map((m) => <li key={m.id}>{m.name} {m.dose}</li>)}</ul>
            </details>
          )}
          {onNext && (
            <div className="next-row">
              <BigButton onClick={onNext}>{active.length ? t.medsRight : t.next}</BigButton>
            </div>
          )}
        </>
      )}
    </Screen>
  );
}

function AddMedicine({ onDone }: { onDone: () => void }) {
  const [name, setName] = useState("");
  const [rxcui, setRxcui] = useState<string | null>(null);
  const [dose, setDose] = useState("");
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (name.trim().length < 2 || rxcui) {
      setSuggestions([]);
      return;
    }
    const timer = window.setTimeout(() => {
      api<{ results: Suggestion[] }>(`/medications/search?q=${encodeURIComponent(name.trim())}`)
        .then((r) => setSuggestions(r.results.slice(0, 6)))
        .catch(() => setSuggestions([]));
    }, 300);
    return () => window.clearTimeout(timer);
  }, [name, rxcui]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/patients/me/medications", { body: { name: name.trim(), dose: dose.trim(), rxcui } });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError && err.status === 409 ? t.alreadyOnList : errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen title={t.addMedicine} speakText={`${t.addMedicine}. ${t.medNameHint}`} onBack={onDone}>
      <form className="form" onSubmit={submit}>
        <label className="field" htmlFor="med-name">
          <span>{t.medName}</span>
          <input id="med-name" autoComplete="off" required minLength={2} value={name}
                 onChange={(e) => { setName(e.target.value); setRxcui(null); }} />
        </label>
        <p className="hint">{t.medNameHint}</p>
        {suggestions.length > 0 && (
          <ul className="suggestions" role="listbox" aria-label={t.medName}>
            {suggestions.map((s) => (
              <li key={s.name}>
                <button type="button" role="option" aria-selected={false}
                        onClick={() => { setName(s.name); setRxcui(s.rxcui); setSuggestions([]); }}>
                  {s.name}
                </button>
              </li>
            ))}
          </ul>
        )}
        <label className="field" htmlFor="med-dose">
          <span>{t.medDose}</span>
          <input id="med-dose" autoComplete="off" value={dose} onChange={(e) => setDose(e.target.value)} />
        </label>
        <ErrorNote message={error} />
        <BigButton type="submit" disabled={busy || name.trim().length < 2}>{busy ? t.loading : t.save}</BigButton>
      </form>
    </Screen>
  );
}
