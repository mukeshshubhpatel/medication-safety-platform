import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Activity, Bed, Bone, Brain, CircleAlert, CupSoda, Droplet, Droplets, Eye, Footprints, Frown, Hand, HeartCrack,
  Hourglass, MessageCircle, Mic, Moon, Pill, ScanFace, Shell, Square, Toilet, Utensils, Volume2, VolumeX, Waves,
  Wind, Zap, type LucideIcon,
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

// ---- speak instead of type (the browser's speech-to-text) ----
// Chrome and Edge send the recording to their own speech service to turn it into text;
// the button is hidden where the browser has no speech-to-text (Firefox).

type Recognizer = {
  lang: string; interimResults: boolean; continuous: boolean; start: () => void; stop: () => void; abort: () => void;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onend: (() => void) | null; onerror: (() => void) | null;
};
const SpeechToText: (new () => Recognizer) | undefined = typeof window === "undefined" ? undefined
  : (window as unknown as Record<string, new () => Recognizer>).SpeechRecognition
    ?? (window as unknown as Record<string, new () => Recognizer>).webkitSpeechRecognition;

export function VoiceButton({ onText }: { onText: (text: string) => void }) {
  const [on, setOn] = useState(false);
  const rec = useRef<Recognizer | null>(null);
  useEffect(() => () => rec.current?.abort(), []);
  if (!SpeechToText) return null;
  const start = () => {
    stopSpeaking();
    const r = new SpeechToText();
    r.lang = "en-US";
    r.interimResults = false;
    r.continuous = false;
    r.onresult = (e) => {
      const text = Array.from(e.results).map((x) => x[0].transcript).join(" ").trim();
      if (text) onText(text);
    };
    r.onend = () => setOn(false);
    r.onerror = () => setOn(false);
    rec.current = r;
    r.start();
    setOn(true);
  };
  return (
    <button type="button" className="voice-button" aria-pressed={on} onClick={on ? () => rec.current?.stop() : start}>
      {on ? <Square aria-hidden size={26} /> : <Mic aria-hidden size={26} />}
      <span>{on ? t.listening : t.speakInstead}</span>
    </button>
  );
}

// ---- icons for picture cards and emergency signs ----

const ICONS: Record<string, LucideIcon> = {
  nausea: Waves, stomach: Shell, toilet: Toilet, shaky: Zap, dizzy: Brain, head: CircleAlert,
  tired: Moon, muscle: Bone, legs: Footprints, cough: Wind, drop: Droplet, glass: CupSoda,
  wind: Wind, swelling: Droplets, heart: HeartCrack, faint: Activity,
  skin: ScanFace, hand: Hand, eye: Eye, hourglass: Hourglass, food: Utensils, bed: Bed, sad: Frown,
  other: MessageCircle,
};

export function SymptomIcon({ name, size = 44 }: { name: string; size?: number }) {
  const Icon = ICONS[name] ?? Pill;
  return <Icon aria-hidden size={size} strokeWidth={1.8} />;
}

// ---- layout ----

export function Screen({ title, speakText, onBack, steps, children }: {
  title: string; speakText?: string; onBack?: () => void; steps?: ReactNode; children: ReactNode;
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
      {steps}
      <h1>{title}</h1>
      {children}
    </main>
  );
}

// ---- where am I: a short step bar for the check-in ----

export function Steps({ names, current }: { names: string[]; current: number }) {
  return (
    <ol className="steps" aria-label={t.stepOf(current + 1, names.length)}>
      {names.map((n, i) => (
        <li key={n} className={i < current ? "done" : i === current ? "now" : ""} aria-current={i === current ? "step" : undefined}>
          <span className="dot" aria-hidden>{i < current ? "✓" : i + 1}</span>
          <span className="name">{n}</span>
        </li>
      ))}
    </ol>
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
