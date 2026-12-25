import { useEffect, useState, type ReactNode } from "react";
import {
  Activity, Bone, Brain, CircleAlert, CupSoda, Droplet, Droplets, Footprints, HeartCrack, Moon,
  Pill, Shell, Toilet, Volume2, VolumeX, Waves, Wind, Zap, type LucideIcon,
} from "lucide-react";
import { t } from "./strings";

// ---- read aloud (the browser's own speech; nothing leaves the device) ----

export const canSpeak = typeof window !== "undefined" && "speechSynthesis" in window;

export function speak(text: string) {
  if (!canSpeak) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "en-US";
  u.rate = 0.9;
  window.speechSynthesis.speak(u);
}

export function stopSpeaking() {
  if (canSpeak) window.speechSynthesis.cancel();
}

export function ReadAloud({ text }: { text: string }) {
  const [on, setOn] = useState(false);
  useEffect(() => () => stopSpeaking(), []);
  if (!canSpeak) return null;
  const toggle = () => {
    if (on) {
      stopSpeaking();
      setOn(false);
      return;
    }
    speak(text);
    setOn(true);
    const poll = window.setInterval(() => {
      if (!window.speechSynthesis.speaking) {
        setOn(false);
        window.clearInterval(poll);
      }
    }, 300);
  };
  const Icon = on ? VolumeX : Volume2;
  return (
    <button type="button" className="read-aloud" onClick={toggle} aria-pressed={on}>
      <Icon aria-hidden size={26} />
      <span>{on ? t.stopReading : t.readAloud}</span>
    </button>
  );
}

// ---- icons for picture cards and emergency signs ----

const ICONS: Record<string, LucideIcon> = {
  nausea: Waves, stomach: Shell, toilet: Toilet, shaky: Zap, dizzy: Brain, head: CircleAlert,
  tired: Moon, muscle: Bone, legs: Footprints, cough: Wind, drop: Droplet, glass: CupSoda,
  wind: Wind, swelling: Droplets, heart: HeartCrack, faint: Activity,
};

export function SymptomIcon({ name, size = 44 }: { name: string; size?: number }) {
  const Icon = ICONS[name] ?? Pill;
  return <Icon aria-hidden size={size} strokeWidth={1.8} />;
}

// ---- layout ----

export function Screen({ title, speakText, onBack, children }: {
  title: string; speakText?: string; onBack?: () => void; children: ReactNode;
}) {
  useEffect(() => {
    window.scrollTo(0, 0);
    stopSpeaking();
  }, [title]);
  return (
    <main className="screen">
      <div className="screen-top">
        {onBack ? (
          <button type="button" className="link-button" onClick={onBack}>← {t.back}</button>
        ) : <span />}
        <ReadAloud text={speakText ?? title} />
      </div>
      <h1>{title}</h1>
      {children}
    </main>
  );
}

export function BigButton({ children, onClick, kind = "primary", disabled, type = "button", icon }: {
  children: ReactNode; onClick?: () => void; kind?: "primary" | "secondary" | "danger" | "quiet";
  disabled?: boolean; type?: "button" | "submit"; icon?: ReactNode;
}) {
  return (
    <button type={type} className={`big-button ${kind}`} onClick={onClick} disabled={disabled}>
      {icon}
      <span>{children}</span>
    </button>
  );
}

export function ErrorNote({ message }: { message: string }) {
  if (!message) return null;
  return <p className="error-note" role="alert">{message}</p>;
}

export function errorText(e: unknown): string {
  const err = e as { status?: number; message?: string };
  if (err?.status === 0) return t.offline;
  return err?.message || t.somethingWrong;
}
