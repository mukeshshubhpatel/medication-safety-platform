import { useState, type FormEvent } from "react";
import { api, setSession, type Session } from "./api";
import { t } from "./strings";
import { BigButton, ErrorNote, Screen, errorText } from "./ui";

export function SignIn({ onDone }: { onDone: (s: Session) => void }) {
  const [mode, setMode] = useState<"in" | "new">("in");
  const [phone, setPhone] = useState("");
  const [pin, setPin] = useState("");
  const [pin2, setPin2] = useState("");
  const [name, setName] = useState("");
  const [dob, setDob] = useState("");
  const [helper, setHelper] = useState("");
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (mode === "new" && pin !== pin2) {
      setError(t.pinsDifferent);
      return;
    }
    setBusy(true);
    try {
      const s = mode === "in"
        ? await api<Session>("/auth/patient/login", { body: { phone, pin } })
        : await api<Session>("/auth/patient/register", {
            body: { name, phone, pin, consent, date_of_birth: dob || null, helper_name: helper || null },
          });
      setSession(s);
      onDone(s);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const startAsGuest = async () => {
    setError("");
    setBusy(true);
    try {
      const s = await api<Session>("/auth/guest/patient", { body: { consent: true } });
      setSession(s);
      onDone(s);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const switchMode = (m: "in" | "new") => {
    setMode(m);
    setError("");
    setPin("");
    setPin2("");
  };

  const pinField = (value: string, set: (v: string) => void, label: string, id: string) => (
    <label className="field" htmlFor={id}>
      <span>{label}</span>
      <input id={id} type="password" inputMode="numeric" autoComplete={mode === "in" ? "current-password" : "new-password"}
             pattern="[0-9]{4,6}" maxLength={6} required value={value}
             onChange={(e) => set(e.target.value.replace(/\D/g, ""))} />
    </label>
  );

  if (mode === "in") {
    return (
      <Screen title={t.appName} speakText={`${t.startNow}. ${t.startNowNote} ${t.orSignIn}. ${t.signInIntro}`}>
        <BigButton disabled={busy} onClick={startAsGuest}>{t.startNow}</BigButton>
        <p className="hint guest-note">{t.startNowNote}</p>
        <h2 className="divider"><span>{t.orSignIn}</span></h2>
        <p className="lead">{t.signInIntro}</p>
        <form onSubmit={submit} className="form">
          <label className="field" htmlFor="phone">
            <span>{t.phone}</span>
            <input id="phone" type="tel" inputMode="tel" autoComplete="tel" required value={phone}
                   onChange={(e) => setPhone(e.target.value)} />
          </label>
          {pinField(pin, setPin, t.pin, "pin")}
          <ErrorNote message={error} />
          <BigButton type="submit" kind="secondary" disabled={busy}>{busy ? t.loading : t.signIn}</BigButton>
        </form>
        <BigButton kind="quiet" onClick={() => switchMode("new")}>{t.newHere}</BigButton>
        <p className="staff-link"><a href={import.meta.env.VITE_CLINICAL_URL ?? "/clinical/"}>{t.staffLink}</a></p>
      </Screen>
    );
  }

  return (
    <Screen title={t.registerTitle} speakText={`${t.registerTitle}. ${t.consentTitle}. ${t.consentText}`}
            onBack={() => switchMode("in")}>
      <form onSubmit={submit} className="form">
        <label className="field" htmlFor="name">
          <span>{t.yourName}</span>
          <input id="name" autoComplete="name" required value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="field" htmlFor="phone">
          <span>{t.phone}</span>
          <input id="phone" type="tel" inputMode="tel" autoComplete="tel" required value={phone}
                 onChange={(e) => setPhone(e.target.value)} />
        </label>
        {pinField(pin, setPin, t.pin, "pin")}
        {pinField(pin2, setPin2, t.pinAgain, "pin2")}
        <p className="hint">{t.pinTips}</p>
        <label className="field" htmlFor="dob">
          <span>{t.birthDate}</span>
          <input id="dob" type="date" value={dob} onChange={(e) => setDob(e.target.value)} />
        </label>
        <label className="field" htmlFor="helper">
          <span>{t.helperName}</span>
          <input id="helper" value={helper} onChange={(e) => setHelper(e.target.value)} />
        </label>
        <section className="consent">
          <h2>{t.consentTitle}</h2>
          <p>{t.consentText}</p>
          <label className="check">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            <span>{t.consentAgree}</span>
          </label>
        </section>
        <ErrorNote message={error} />
        <BigButton type="submit" disabled={busy || !consent}>{busy ? t.loading : t.createAccount}</BigButton>
      </form>
      <BigButton kind="quiet" onClick={() => switchMode("in")}>{t.haveAccount}</BigButton>
    </Screen>
  );
}
