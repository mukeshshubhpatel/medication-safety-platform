import { useEffect, useState } from "react";
import { MessageSquareText } from "lucide-react";
import { api, type Report } from "./api";
import { t } from "./strings";
import { ErrorNote, Screen, errorText } from "./ui";

const when = (iso: string) =>
  new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z").toLocaleString("en-US", {
    weekday: "long", month: "long", day: "numeric", hour: "numeric", minute: "2-digit",
  });

const words = (key: string) => key.replace(/_/g, " ");

export function Reports({ onBack }: { onBack: () => void }) {
  const [reports, setReports] = useState<Report[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ reports: Report[] }>("/patients/me/reports").then((r) => setReports(r.reports)).catch((e) => setError(errorText(e)));
  }, []);

  const spoken = reports?.length
    ? reports.slice(0, 3).map((r) => `${t.reportOn(when(r.submitted_at))}. ${r.status_text}. ` +
        r.messages.map((m) => `${t.messageFromTeam}: ${m.text}`).join(". ")).join(". ")
    : t.reportsEmpty;

  return (
    <Screen title={t.reportsTitle} speakText={`${t.reportsTitle}. ${spoken}`} onBack={onBack}>
      <ErrorNote message={error} />
      {reports === null && !error && <p>{t.loading}</p>}
      {reports?.length === 0 && <p className="lead">{t.reportsEmpty}</p>}
      <ul className="report-list">
        {reports?.map((r) => (
          <li key={r.id} className={`report-card ${r.open ? "open" : ""}`}>
            <p className="report-when">{t.reportOn(when(r.submitted_at))}</p>
            <p className="report-what">{r.symptoms.length ? r.symptoms.map(words).join(", ") : t.noSymptoms}</p>
            <p className="report-status">{r.status_text}</p>
            {r.messages.map((m, i) => (
              <div key={i} className="team-message">
                <MessageSquareText aria-hidden size={24} />
                <div>
                  <strong>{t.messageFromTeam}</strong>
                  <p>{m.text}</p>
                </div>
              </div>
            ))}
          </li>
        ))}
      </ul>
    </Screen>
  );
}
