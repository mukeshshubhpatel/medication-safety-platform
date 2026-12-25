import { useEffect, useState, type FormEvent } from "react";
import { ClipboardList, LayoutDashboard, LogOut, ShieldCheck, Users } from "lucide-react";
import { api, getSession, setSession, whenSignedOut, type Session } from "./api";
import { CaseView } from "./CaseView";
import { DashboardView, PatientView, PatientsView, QueueView } from "./Lists";
import { ErrorNote, errorText } from "./ui";

type Me = { id: string; role: string; name: string; clinician_id: string; professional_type: string };

function useHash() {
  const [hash, setHash] = useState(location.hash || "#/dashboard");
  useEffect(() => {
    const on = () => setHash(location.hash || "#/dashboard");
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return hash;
}

export function App() {
  const [session, setS] = useState<Session | null>(getSession());
  const [me, setMe] = useState<Me | null>(null);
  const hash = useHash();

  useEffect(() => whenSignedOut(() => { setS(null); setMe(null); }), []);
  useEffect(() => {
    if (session) api<Me>("/auth/me").then(setMe).catch(() => {});
  }, [session]);

  if (!session) return <Login onDone={setS} />;

  const [path, query = ""] = hash.slice(1).split("?");
  const parts = path.split("/").filter(Boolean);
  const params = new URLSearchParams(query);
  let view;
  if (parts[0] === "cases" && parts[1]) view = me ? <CaseView key={parts[1]} id={parts[1]} me={me} /> : null;
  else if (parts[0] === "cases") view = <QueueView params={params} />;
  else if (parts[0] === "patients" && parts[1]) view = <PatientView key={parts[1]} id={parts[1]} />;
  else if (parts[0] === "patients") view = <PatientsView />;
  else view = <DashboardView />;

  const nav = (href: string, icon: React.ReactNode, text: string) => (
    <a href={href} className={hash.startsWith(href) ? "active" : ""}>{icon}<span>{text}</span></a>
  );

  return (
    <div className="shell">
      <aside className="side-nav">
        <div className="brand"><ShieldCheck aria-hidden /> <span>Medication Safety</span></div>
        <nav>
          {nav("#/dashboard", <LayoutDashboard size={18} aria-hidden />, "Dashboard")}
          {nav("#/cases", <ClipboardList size={18} aria-hidden />, "Case queue")}
          {nav("#/patients", <Users size={18} aria-hidden />, "Patients")}
        </nav>
        <div className="who">
          <strong>{session.name}</strong>
          <span className="muted small">{me?.professional_type ?? session.role}</span>
          <button type="button" className="btn small" onClick={() => { setSession(null); setS(null); setMe(null); }}>
            <LogOut size={14} aria-hidden /> Sign out
          </button>
        </div>
        <p className="disclaimer">Screening and documentation aid. Clinical decisions stay with the clinician. Synthetic demo data.</p>
      </aside>
      <main className="content">{view}</main>
    </div>
  );
}

function Login({ onDone }: { onDone: (s: Session) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [openAccess, setOpenAccess] = useState(false);
  useEffect(() => {
    api<{ clinical_open_access: boolean }>("/public/config").then((c) => setOpenAccess(c.clinical_open_access)).catch(() => {});
  }, []);
  const openWithoutSignIn = async () => {
    setBusy(true);
    setError("");
    try {
      const s = await api<Session>("/auth/guest/clinician", { method: "POST" });
      setSession(s);
      onDone(s);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const s = await api<Session>("/auth/staff/login", { body: { email, password } });
      if (s.role === "patient") throw new Error("This portal is for clinical staff.");
      setSession(s);
      onDone(s);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="login">
      <form onSubmit={submit} className="login-card">
        <div className="brand"><ShieldCheck aria-hidden /> <span>Medication Safety · Clinical Portal</span></div>
        <label className="lbl">Email<input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label className="lbl">Password<input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        <ErrorNote message={error} />
        <button className="btn primary wide" type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        {openAccess && (
          <>
            <div className="or"><span>or</span></div>
            <button className="btn wide" type="button" disabled={busy} onClick={openWithoutSignIn}>Open without signing in</button>
            <p className="muted small">Opens as a shared Guest clinician who can see every patient. For synthetic data only.</p>
          </>
        )}
        <p className="muted small">For pharmacists and physicians. Access is logged.</p>
      </form>
    </div>
  );
}
