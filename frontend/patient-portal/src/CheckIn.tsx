import { useEffect, useMemo, useState } from "react";
import { Check, CircleHelp, Phone, Send, X } from "lucide-react";
import { api, type Question, type StartInfo } from "./api";
import { t } from "./strings";
import { BigButton, ErrorNote, Screen, Steps, SymptomIcon, VoiceButton, errorText } from "./ui";

type Answer = "yes" | "no" | "not_sure";
type Step = "emergency" | "call" | "pictures" | "questions" | "concern" | "review" | "done";
const STEP_INDEX: Record<Step, number> = { emergency: 0, call: 0, pictures: 1, questions: 2, concern: 2, review: 3, done: 3 };
type Cursor = { qi: number; fi: number }; // fi = -1 is the main question, 0.. are its follow-ups

export function CheckIn({ onHome, onMedicines }: { onHome: () => void; onMedicines: () => void }) {
  const [info, setInfo] = useState<StartInfo | null>(null);
  const [step, setStep] = useState<Step>("emergency");
  const [signs, setSigns] = useState<string[]>([]);
  const [pictures, setPictures] = useState<string[]>([]);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [answers, setAnswers] = useState<Record<string, Answer>>({});
  const [followups, setFollowups] = useState<Record<string, Record<string, string>>>({});
  const [cursor, setCursor] = useState<Cursor>({ qi: 0, fi: -1 });
  const [trail, setTrail] = useState<Cursor[]>([]);
  const [concern, setConcern] = useState("");
  const [ownWords, setOwnWords] = useState(false); // the "Something else" card is open
  const [understood, setUnderstood] = useState<{ key: string; label: string }[]>([]);
  const [understoodFor, setUnderstoodFor] = useState("");
  const [helper, setHelper] = useState("");
  const [result, setResult] = useState<{ message: string } | null>(null);
  const [emergencyId, setEmergencyId] = useState<string | null>(null); // details are added to this report
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<StartInfo>("/checkins/start").then(setInfo).catch((e) => setError(errorText(e)));
  }, []);

  const toggle = (list: string[], set: (v: string[]) => void, key: string) =>
    set(list.includes(key) ? list.filter((k) => k !== key) : [...list, key]);

  const submit = async (emergencyOnly = false) => {
    setBusy(true);
    setError("");
    try {
      const body = emergencyOnly
        ? { emergency_signs: signs }
        : {
            emergency_signs: signs, picture_keys: pictures, concern, helper_name: helper.trim() || null,
            add_to: emergencyId,
            answers: questions.filter((q) => answers[q.key]).map((q) => ({
              key: q.key, answer: answers[q.key], followups: answers[q.key] === "yes" ? followups[q.key] ?? {} : {},
            })),
          };
      const r = await api<{ message: string; checkin_id: string }>("/checkins", { body });
      setResult(r);
      if (emergencyOnly) setEmergencyId(r.checkin_id);
      else setStep("done");
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const loadQuestions = async () => {
    setBusy(true);
    setError("");
    try {
      const r = await api<{ questions: Question[]; understood: { key: string; label: string }[] }>(
        "/checkins/questions", { body: { picture_keys: pictures, concern } });
      setQuestions(r.questions);
      setUnderstood(r.understood ?? []);
      setUnderstoodFor(concern);
      setCursor({ qi: 0, fi: -1 });
      setTrail([]);
      setStep(r.questions.length ? "questions" : afterQuestions());
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  // own words already given on the pictures screen: go straight to checking the answers
  const afterQuestions = (): Step => (concern.trim() ? "review" : "concern");

  // ---- moving through the questions one screen at a time ----
  const advance = (from: Cursor, answer?: Answer) => {
    const q = questions[from.qi];
    const a = answer ?? answers[q.key];
    let next: Cursor | null = null;
    if (from.fi === -1 && a === "yes" && q.followups.length) next = { qi: from.qi, fi: 0 };
    else if (from.fi >= 0 && from.fi < q.followups.length - 1) next = { qi: from.qi, fi: from.fi + 1 };
    else if (from.qi < questions.length - 1) next = { qi: from.qi + 1, fi: -1 };
    setTrail((tr) => [...tr, from]);
    if (next) setCursor(next);
    else setStep(afterQuestions());
  };

  const goBack = () => {
    if (step === "questions") {
      if (!trail.length) return setStep("pictures");
      setCursor(trail[trail.length - 1]);
      setTrail((tr) => tr.slice(0, -1));
      return;
    }
    // review -> own words -> questions (or pictures) -> pictures -> safety
    const prev: Partial<Record<Step, Step>> = {
      pictures: emergencyId ? "call" : "emergency", concern: questions.length ? "questions" : "pictures",
      review: "concern",
    };
    setStep(prev[step] ?? "emergency");
  };

  const addWords = (text: string) => setConcern((c) => (c.trim() ? `${c.trim()} ${text}` : text));

  const steps = <Steps names={t.stepNames} current={STEP_INDEX[step]} />;

  const pictureLabels = useMemo(
    () => Object.fromEntries((info?.pictures ?? []).map((p) => [p.key, p.label])), [info]);

  if (!info) {
    return <Screen title={t.howYouFeel} onBack={onHome}>{error ? <ErrorNote message={error} /> : <p>{t.loading}</p>}</Screen>;
  }

  // ---- 1. emergency signs come first ----
  if (step === "emergency") {
    return (
      <Screen title={t.emergencyTitle} onBack={onHome} steps={steps}
              speakText={`${t.emergencyTitle} ${info.emergency_signs.map((s) => s.text).join(". ")}`}>
        <p className="lead">{t.emergencyHint}</p>
        <div className="choice-grid emergency">
          {info.emergency_signs.map((s) => (
            <button key={s.key} type="button" className={`choice-card ${signs.includes(s.key) ? "on" : ""}`}
                    aria-pressed={signs.includes(s.key)} onClick={() => toggle(signs, setSigns, s.key)}>
              <SymptomIcon name={s.icon} />
              <span>{s.text}</span>
            </button>
          ))}
        </div>
        <ErrorNote message={error} />
        <div className="stack">
          {signs.length > 0 ? (
            <BigButton kind="danger" disabled={busy} onClick={() => { setStep("call"); submit(true); }}>
              {t.getHelp}
            </BigButton>
          ) : (
            <BigButton onClick={() => setStep("pictures")}>{t.noneOfThese}</BigButton>
          )}
        </div>
      </Screen>
    );
  }

  if (step === "call") {
    return (
      <Screen title={info.emergency_message} speakText={info.emergency_message}>
        <a className="big-button danger call" href={`tel:${info.emergency_number}`}>
          <Phone aria-hidden size={34} />
          <span>{t.callNow}</span>
        </a>
        <ErrorNote message={error} />
        {result && <p className="lead">{t.emergencyAfter}</p>}
        <div className="stack">
          <BigButton kind="secondary" disabled={!emergencyId} onClick={() => setStep("pictures")}>{t.tellUsMore}</BigButton>
          <BigButton kind="quiet" onClick={onHome}>{t.goHome}</BigButton>
        </div>
      </Screen>
    );
  }

  // ---- 2. picture cards ----
  if (step === "pictures") {
    return (
      <Screen title={t.picturesTitle} onBack={goBack} steps={steps}
              speakText={`${t.picturesTitle} ${t.picturesHint} ${info.pictures.map((p) => p.label).join(". ")}`}>
        <p className="lead">{t.picturesHint}</p>
        {!info.has_medications && <p className="hint-box">{t.noMedsNote}</p>}
        <div className="choice-grid">
          {info.pictures.map((p) => (
            <button key={p.key} type="button" className={`choice-card ${pictures.includes(p.key) ? "on" : ""}`}
                    aria-pressed={pictures.includes(p.key)} onClick={() => toggle(pictures, setPictures, p.key)}>
              <SymptomIcon name={p.icon} />
              <span>{p.label}</span>
              {pictures.includes(p.key) && <Check aria-hidden className="tick" size={26} />}
            </button>
          ))}
          <button type="button" className={`choice-card ${ownWords ? "on" : ""}`} aria-pressed={ownWords}
                  aria-expanded={ownWords} onClick={() => setOwnWords((v) => !v)}>
            <SymptomIcon name="other" />
            <span>{t.somethingElse}</span>
            {ownWords && <Check aria-hidden className="tick" size={26} />}
          </button>
        </div>
        {ownWords && (
          <div className="own-words">
            <p className="lead">{t.somethingElseHint}</p>
            <textarea className="concern" rows={4} maxLength={2000} placeholder={t.concernPlaceholder} value={concern}
                      aria-label={t.somethingElse} autoFocus onChange={(e) => setConcern(e.target.value)} />
            <VoiceButton onText={addWords} />
          </div>
        )}
        <ErrorNote message={error} />
        <BigButton disabled={busy} onClick={loadQuestions}>
          {busy ? t.loading : pictures.length || concern.trim() ? t.next : t.iFeelFine}
        </BigButton>
      </Screen>
    );
  }

  // ---- 3. one question per screen ----
  if (step === "questions") {
    const q = questions[cursor.qi];
    const progress = t.questionOf(cursor.qi + 1, questions.length);
    if (cursor.fi === -1) {
      const pick = (a: Answer) => {
        setAnswers((s) => ({ ...s, [q.key]: a }));
        advance(cursor, a);
      };
      return (
        <Screen title={q.text} speakText={q.text} onBack={goBack} steps={steps}>
          <p className="progress" aria-live="polite">{progress}</p>
          <div className="answer-row">
            <AnswerButton on={answers[q.key] === "yes"} onClick={() => pick("yes")} icon={<Check size={34} />}>{t.yes}</AnswerButton>
            <AnswerButton on={answers[q.key] === "no"} onClick={() => pick("no")} icon={<X size={34} />}>{t.no}</AnswerButton>
            <AnswerButton on={answers[q.key] === "not_sure"} onClick={() => pick("not_sure")} icon={<CircleHelp size={34} />}>{t.notSure}</AnswerButton>
          </div>
        </Screen>
      );
    }
    const f = q.followups[cursor.fi];
    const current = followups[q.key]?.[f.id] ?? "";
    const setValue = (v: string) => setFollowups((s) => ({ ...s, [q.key]: { ...s[q.key], [f.id]: v } }));
    const pick = (v: string) => {
      setValue(v);
      advance(cursor);
    };
    return (
      <Screen title={f.text} speakText={`${f.text} ${f.options?.join(". ") ?? ""}`} onBack={goBack} steps={steps}>
        <p className="progress">{progress}</p>
        {f.type === "choice" && (
          <div className="stack">
            {f.options?.map((o) => (
              <BigButton key={o} kind={current === o ? "primary" : "secondary"} onClick={() => pick(o)}
                         icon={f.id === "severity" && t.howBadFaces[o]
                           ? <span className="face" aria-hidden>{t.howBadFaces[o]}</span> : undefined}>
                {o}
              </BigButton>
            ))}
          </div>
        )}
        {f.type === "yes_no" && (
          <div className="answer-row two">
            <AnswerButton on={current === "yes"} onClick={() => pick("yes")} icon={<Check size={34} />}>{t.yes}</AnswerButton>
            <AnswerButton on={current === "no"} onClick={() => pick("no")} icon={<X size={34} />}>{t.no}</AnswerButton>
          </div>
        )}
        {f.type === "numeric" && (
          <form className="form" onSubmit={(e) => { e.preventDefault(); advance(cursor); }}>
            <input aria-label={f.text} className="number-input" type="text" inputMode="decimal" value={current}
                   onChange={(e) => setValue(e.target.value.replace(/[^\d.]/g, ""))} />
            <BigButton type="submit">{t.next}</BigButton>
          </form>
        )}
      </Screen>
    );
  }

  // ---- 4. own words, then who is helping ----
  if (step === "concern") {
    return (
      <Screen title={t.concernTitle} speakText={`${t.concernTitle} ${t.concernHint}`} onBack={goBack} steps={steps}>
        <p className="lead">{t.concernHint}</p>
        <textarea className="concern" rows={5} maxLength={2000} placeholder={t.concernPlaceholder} value={concern}
                  aria-label={t.concernTitle} onChange={(e) => setConcern(e.target.value)} />
        <VoiceButton onText={addWords} />
        <BigButton onClick={() => setStep("review")}>{t.next}</BigButton>
      </Screen>
    );
  }

  // ---- 5. review and send ----
  if (step === "review") {
    const yes = questions.filter((q) => answers[q.key] === "yes");
    const felt = pictures.map((k) => pictureLabels[k] ?? k);
    // only plain-word symptoms, only if the words have not changed since we read them
    const noted = understoodFor === concern
      ? understood.filter((u) => pictureLabels[u.key] && !pictures.includes(u.key)).map((u) => u.label) : [];
    const nothing = !yes.length && !felt.length && !concern.trim();
    const spoken = [t.reviewTitle, felt.length ? `${t.youFeel} ${felt.join(", ")}` : "",
      yes.length ? `${t.youAnsweredYes} ${yes.map((q) => q.text).join(" ")}` : "",
      nothing ? t.noProblems : "", t.reviewIntro].join(". ");
    return (
      <Screen title={t.reviewTitle} speakText={spoken} onBack={goBack} steps={steps}>
        <div className="review">
          {felt.length > 0 && (<><h2>{t.youFeel}</h2><ul>{felt.map((l) => <li key={l}>{l}</li>)}</ul></>)}
          {yes.length > 0 && (<><h2>{t.youAnsweredYes}</h2><ul>{yes.map((q) => <li key={q.key}>{q.text}</li>)}</ul></>)}
          {concern.trim() && (<><h2>{t.yourWords}</h2><p className="quote">{concern}</p></>)}
          {noted.length > 0 && (<><h2>{t.fromYourWords}</h2><ul>{noted.map((l) => <li key={l}>{l}</li>)}</ul></>)}
          {nothing && <p className="lead">{t.noProblems}</p>}
        </div>
        <label className="field helper-field">
          <span>{t.helperTitle}</span>
          <input className="wide-input" placeholder={t.helperPlaceholder} maxLength={120}
                 value={helper} onChange={(e) => setHelper(e.target.value)} />
        </label>
        <p className="lead">{t.reviewIntro}</p>
        <ErrorNote message={error} />
        <BigButton icon={<Send aria-hidden size={28} />} disabled={busy} onClick={() => submit()}>
          {busy ? t.sending : t.send}
        </BigButton>
      </Screen>
    );
  }

  return (
    <Screen title={t.thankYou} speakText={`${t.thankYou}. ${result?.message ?? ""}`}>
      <p className="lead">{result?.message}</p>
      <div className="stack">
        {!info.has_medications && <BigButton kind="secondary" onClick={onMedicines}>{t.addMedsAfter}</BigButton>}
        <BigButton onClick={onHome}>{t.goHome}</BigButton>
      </div>
    </Screen>
  );
}

function AnswerButton({ on, onClick, icon, children }: {
  on: boolean; onClick: () => void; icon: React.ReactNode; children: React.ReactNode;
}) {
  return (
    <button type="button" className={`answer-button ${on ? "on" : ""}`} aria-pressed={on} onClick={onClick}>
      <span aria-hidden>{icon}</span>
      <span>{children}</span>
    </button>
  );
}
