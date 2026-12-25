import type { ReactNode } from "react";
import type { Priority } from "./types";

export const words = (s: string) => s.replace(/_/g, " ");
export const cap = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s);
export const label = (s: string) => cap(words(s));

const asDate = (iso: string) => new Date(iso.endsWith("Z") || /[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z");
export const dateTime = (iso: string) =>
  asDate(iso).toLocaleString("en-US", { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" });
export const ago = (iso: string) => {
  const mins = Math.round((Date.now() - asDate(iso).getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const h = Math.round(mins / 60);
  if (h < 24) return `${h} h ago`;
  return `${Math.round(h / 24)} d ago`;
};

export function PriorityPill({ p }: { p: Priority }) {
  return <span className={`pill pri-${p}`}>{cap(p)}</span>;
}

export function StatusPill({ s }: { s: string }) {
  return <span className={`pill st-${s}`}>{label(s)}</span>;
}

export function Level({ level }: { level: string }) {
  return <span className={`pill lvl-${level.toLowerCase()}`}>{cap(level.toLowerCase())}</span>;
}

export function Panel({ title, actions, children, className = "" }: {
  title: string; actions?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      <header className="panel-head">
        <h2>{title}</h2>
        {actions}
      </header>
      {children}
    </section>
  );
}

export function ErrorNote({ message }: { message: string }) {
  return message ? <p className="error" role="alert">{message}</p> : null;
}

export function errorText(e: unknown) {
  const err = e as { status?: number; message?: string };
  if (err?.status === 0) return "Cannot reach the API server.";
  return err?.message || "Something went wrong.";
}
