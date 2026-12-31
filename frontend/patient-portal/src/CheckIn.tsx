import { useEffect, useMemo, useRef, useState } from "react";
import { Check, CircleHelp, Phone, Send, TriangleAlert, X } from "lucide-react";
import { api, type Question, type StartInfo } from "./api";
import { Medicines } from "./Medicines";
import { t } from "./strings";
import { BigButton, ErrorNote, Screen, Steps, SymptomIcon, VoiceButton, errorText } from "./ui";

// The check-in is five steps, always in this order:
//   1. safety    - urgent signs; tapping one shows Call 911 at once, and Next tells the care team
//   2. feel      - every symptom picture and the patient's own words (type or speak), on one page
//   3. medicines - check the medicine list (the questions depend on it)
//   4. questions - personal questions, one per screen
//   5. review    - check and send
// An urgent sign never ends the check-in: everything after it is added to that same urgent report.

type Answer = "yes" | "no" | "not_sure";
type Step = "safety" | "feel" | "medicines" | "questions" | "review" | "done";
const STEP_INDEX: Record<Step, number> = { safety: 0, feel: 1, medicines: 2, questions: 3, review: 4, done: 4 };
type Cursor = { qi: number; fi: number }; // fi = -1 is the main question, 0.. are its follow-ups

export function CheckIn({ onHome, onMedicines }: { onHome: () => void; onMedicines: () => void }) {
  const [info, setInfo] = useState<StartInfo | null>(null);
  const [step, setStep] = useState<Step>("safety");
  const [signs, setSigns] = useState<string[]>([]);
  const [pictures, setPictures] = useState<string[]>([]);
  const [concern, setConcern] = useState("");
  const [questions, setQuestions] = useState<Question[]>([]);
  const [answers, setAnswers] = useState<Record<string, Answer>>({});
  const [followups, setFollowups] = useState<Record<string, Record<string, string>>>({});
  const [cursor, setCursor] = useState<Cursor>({ qi: 0, fi: -1 });
  const [trail, setTrail] = useState<Cursor[]>([]);
  const [understood, setUnderstood] = useState<{ key: string; label: string }[]>([]);
  const [helper, setHelper] = useState("");
  const [emergencyId, setEmergencyId] = useState<string | null>(null); // the rest is added to this report
  const [result, setResult] = useState<{ message: string } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // the first urgent sign brings the Call 911 box into view at once
  const urgentBox = useRef<HTMLDivElement>(null);
  const hasSigns = signs.length > 0;
  useEffect(() => {
    if (hasSigns) urgentBox.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [hasSigns]);

  useEffect(() => {
    api<StartInfo>("/checkins/start").then(setInfo).catch((e) => setError(errorText(e)));
  }, []);

  const toggle = (list: string[], set: (v: string[]) => void, key: string) =>
    set(list.includes(key) ? list.filter((k) => k !== key) : [...list, key]);
  const addWords = (text: string) => setConcern((c) => (c.trim() ? `${c.trim()} ${text}` : text));

  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  // Step 1 -> 2. Urgent signs go to the care team now, before anything else.
  const fromSafety = () => run(async () => {
    if (signs.length && !emergencyId) {
      const r = await api<{ checkin_id: string }>("/checkins", { body: { emergency_signs: signs } });
      setEmergencyId(r.checkin_id);
    }
    setStep("feel");
  });

  // Step 2 -> 3. Questions are built from the medicine list as it is now.
  const fromMedicines = () => run(async () => {
    const r = await api<{ questions: Question[]; understood: { key: string; label: string }[] }>(
      "/checkins/questions", { body: { picture_keys: pictures, concern } });
    setQuestions(r.questions);
    setUnderstood(r.understood ?? []);
    setCursor({ qi: 0, fi: -1 });
    setTrail([]);
    setStep(r.questions.length ? "questions" : "review");
  });

  const send = () => run(async () => {
    const r = await api<{ message: string }>("/checkins", {
      body: {
        emergency_signs: signs, picture_keys: pictures, concern, helper_name: helper.trim() || null,
        add_to: emergencyId,
        answers: questions.filter((q) => answers[q.key]).map((q) => ({
          key: q.key, answer: answers[q.key], followups: answers[q.key] === "yes" ? followups[q.key] ?? {} : {},
        })),
      },
    });
    setResult(r);
    setStep("done");
  });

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
    else setStep("review");
  };

  const goBack = () => {
    if (step === "questions" && trail.length) {
      setCursor(trail[trail.length - 1]);
      setTrail((tr) => tr.slice(0, -1));
      return;
    }
    if (step === "review" && questions.length) return setStep("questions");
    const prev: Partial<Record<Step, Step>> = { feel: "safety", medicines: "feel", questions: "medicines", review: "medicines" };
    if (prev[step]) setStep(prev[step]!);
    else onHome();
  };

  const steps = <Steps names={t.stepNames} current={STEP_INDEX[step]} />;
  const pictureLabels = useMemo(
    () => Object.fromEntries((info?.pictures ?? []).map((p) => [p.key, p.label])), [info]);
  const signText = useMemo(
    () => Object.fromEntries((info?.emergency_signs ?? []).map((s) => [s.key, s.text])), [info]);

  if (!info) {
    return <Screen title={t.howYouFeel} onBack={onHome}>{error ? <ErrorNote message={error} /> : <p>{t.loading}</p>}</Screen>;
  }

  // ---- 1. safety: urgent signs first ----
  if (step === "safety") {
    const spoken = [t.urgentHeading, t.urgentHint, info.emergency_signs.map((s) => s.text).join(". ")].join(". ");
    return (
      <Screen title={t.urgentHeading} onBack={onHome} steps={steps} speakText={spoken}>
        <section className="feel-section urgent" aria-label={t.urgentHeading}>
          <p className="hint">{t.urgentHint}</p>
          <div className="choice-grid emergency">
            {info.emergency_signs.map((s) => (
              <button key={s.key} type="button" className={`choice-card ${signs.includes(s.key) ? "on" : ""}`}
                      aria-pressed={signs.includes(s.key)} disabled={!!emergencyId && signs.includes(s.key)}
                      onClick={() => toggle(signs, setSigns, s.key)}>
                <SymptomIcon name={s.icon} />
                <span>{s.text}</span>
                {signs.includes(s.key) && <Check aria-hidden className="tick" size={26} />}
              </button>
            ))}
          </div>
          {signs.length > 0 && (
            <div className="urgent-box" role="alert" ref={urgentBox}>
              <p><TriangleAlert aria-hidden size={24} /> <strong>{t.urgentBoxTitle}</strong> {emergencyId ? t.emergencyAfter : t.urgentBoxText}</p>
              <a className="big-button danger call" href={`tel:${info.emergency_number}`}>
                <Phone aria-hidden size={30} />
                <span>{t.callNow}</span>
              </a>
            </div>
          )}
        </section>
        <ErrorNote message={error} />
        <div className="next-row">
          <BigButton disabled={busy} onClick={fromSafety}>
            {busy ? t.loading : signs.length ? t.next : t.noneOfThese}
          </BigButton>
        </div>
      </Screen>
    );
  }

  // ---- 2. how you feel: every picture and their own words, on one page ----
  if (step === "feel") {
    const anything = pictures.length || concern.trim();
    const spoken = [t.feelTitle, t.symptomsHeading, info.pictures.map((p) => p.label).join(". "),
      t.wordsHeading, t.wordsHint].join(". ");
    return (
      <Screen title={t.feelTitle} onBack={goBack} steps={steps} speakText={spoken}>
        {emergencyId && <p className="hint-box urgent-sent" role="status">{t.urgentSent}</p>}
        <section className="feel-section" aria-labelledby="symptoms-h">
          <h2 id="symptoms-h">{t.symptomsHeading}</h2>
          <p className="hint">{t.picturesHint}</p>
          <div className="choice-grid">
            {info.pictures.map((p) => (
              <button key={p.key} type="button" className={`choice-card ${pictures.includes(p.key) ? "on" : ""}`}
                      aria-pressed={pictures.includes(p.key)} onClick={() => toggle(pictures, setPictures, p.key)}>
                <SymptomIcon name={p.icon} />
                <span>{p.label}</span>
                {pictures.includes(p.key) && <Check aria-hidden className="tick" size={26} />}
              </button>
            ))}
          </div>
        </section>

        <section className="feel-section" aria-labelledby="words-h">
          <h2 id="words-h">{t.wordsHeading}</h2>
          <p className="hint">{t.wordsHint}</p>
          <textarea className="concern" rows={4} maxLength={2000} placeholder={t.concernPlaceholder} value={concern}
                    aria-labelledby="words-h" onChange={(e) => setConcern(e.target.value)} />
          <VoiceButton onText={addWords} />
        </section>

        <ErrorNote message={error} />
        <div className="next-row">
          <BigButton onClick={() => setStep("medicines")}>{anything || emergencyId ? t.next : t.iFeelFine}</BigButton>
        </div>
      </Screen>
    );
  }

  // ---- 3. check the medicine list ----
  if (step === "medicines") {
    return (
      <>
        <Medicines onBack={goBack} onNext={fromMedicines} steps={steps} />
        <ErrorNote message={error} />
      </>
    );
  }

  // ---- 4. one question per screen ----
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

  // ---- 5. check and send ----
  if (step === "review") {
    const yes = questions.filter((q) => answers[q.key] === "yes");
    const felt = pictures.map((k) => pictureLabels[k] ?? k);
    const urgent = signs.map((k) => signText[k] ?? k);
    const noted = understood.filter((u) => pictureLabels[u.key] && !pictures.includes(u.key)).map((u) => u.label);
    const nothing = !urgent.length && !yes.length && !felt.length && !concern.trim();
    const spoken = [t.reviewTitle, urgent.length ? `${t.urgentHeading} ${urgent.join(", ")}` : "",
      felt.length ? `${t.youFeel} ${felt.join(", ")}` : "",
      yes.length ? `${t.youAnsweredYes} ${yes.map((q) => q.text).join(" ")}` : "",
      nothing ? t.noProblems : "", t.reviewIntro].join(". ");
    return (
      <Screen title={t.reviewTitle} speakText={spoken} onBack={goBack} steps={steps}>
        <div className="review">
          {urgent.length > 0 && (<><h2>{t.urgentHeading}</h2><ul>{urgent.map((l) => <li key={l}>{l}</li>)}</ul></>)}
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
        <BigButton icon={<Send aria-hidden size={28} />} disabled={busy} onClick={send}>
          {busy ? t.sending : t.send}
        </BigButton>
      </Screen>
    );
  }

  return (
    <Screen title={t.thankYou} speakText={`${t.thankYou}. ${result?.message ?? ""}`}>
      <p className="lead">{result?.message}</p>
      <div className="stack">
        <BigButton kind="secondary" onClick={onMedicines}>{t.myMedicines}</BigButton>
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
