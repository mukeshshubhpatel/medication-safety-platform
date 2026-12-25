import { useEffect, useState } from "react";
import { ClipboardList, HeartPulse, LogOut, Phone, Pill } from "lucide-react";
import { api, getSession, setSession, whenSignedOut, type Session } from "./api";
import { CheckIn } from "./CheckIn";
import { Medicines } from "./Medicines";
import { Reports } from "./Reports";
import { SignIn } from "./SignIn";
import { t } from "./strings";
import { Screen } from "./ui";

type Page = "home" | "medicines" | "checkin" | "reports";

export function App() {
  const [session, setS] = useState<Session | null>(getSession());
  const [page, setPage] = useState<Page>("home");
  const [phones, setPhones] = useState({ care: "", emergency: "911" });

  useEffect(() => {
    whenSignedOut(() => setS(null));
    api<{ care_team_phone: string; emergency_number: string }>("/public/config")
      .then((c) => setPhones({ care: c.care_team_phone, emergency: c.emergency_number }))
      .catch(() => {});
  }, []);

  const signOut = () => {
    setSession(null);
    setS(null);
    setPage("home");
  };

  return (
    <>
      <a className="emergency-bar" href={`tel:${phones.emergency}`}>
        <Phone aria-hidden size={20} /> {t.emergencyBar}
      </a>
      {!session ? <SignIn onDone={(s) => { setS(s); setPage("home"); }} /> : (
        <>
          {page === "medicines" && <Medicines onBack={() => setPage("home")} />}
          {page === "reports" && <Reports onBack={() => setPage("home")} />}
          {page === "checkin" && <CheckIn onHome={() => setPage("home")} onMedicines={() => setPage("medicines")} />}
          {page === "home" && (
            <Screen title={t.hello(session.name.split(" ")[0])} speakText={`${t.hello(session.name.split(" ")[0])}. ${t.homeIntro}
                ${t.howYouFeel}. ${t.myMedicines}. ${t.myReports}. ${t.callTeam}.`}>
              <p className="lead">{t.homeIntro}</p>
              <nav className="home-grid">
                <button type="button" className="home-tile main" onClick={() => setPage("checkin")}>
                  <HeartPulse aria-hidden size={56} />
                  <span>{t.howYouFeel}</span>
                </button>
                <button type="button" className="home-tile" onClick={() => setPage("medicines")}>
                  <Pill aria-hidden size={48} />
                  <span>{t.myMedicines}</span>
                </button>
                <button type="button" className="home-tile" onClick={() => setPage("reports")}>
                  <ClipboardList aria-hidden size={48} />
                  <span>{t.myReports}</span>
                </button>
                {phones.care && (
                  <a className="home-tile" href={`tel:${phones.care}`}>
                    <Phone aria-hidden size={48} />
                    <span>{t.callTeam}</span>
                  </a>
                )}
              </nav>
              <button type="button" className="link-button sign-out" onClick={signOut}>
                <LogOut aria-hidden size={20} /> {t.signOut}
              </button>
            </Screen>
          )}
        </>
      )}
    </>
  );
}
