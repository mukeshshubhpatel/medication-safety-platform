// Small fetch wrapper. The session token is kept in sessionStorage, so it is gone
// when the browser tab closes (phones and tablets are often shared).

const BASE = "/api/v1";
const KEY = "msp.patient.session";

export type Session = { token: string; role: string; name: string };

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export function getSession(): Session | null {
  const raw = sessionStorage.getItem(KEY);
  return raw ? (JSON.parse(raw) as Session) : null;
}

export function setSession(s: Session | null) {
  if (s) sessionStorage.setItem(KEY, JSON.stringify(s));
  else sessionStorage.removeItem(KEY);
}

let onSignedOut: () => void = () => {};
export function whenSignedOut(fn: () => void) {
  onSignedOut = fn;
}

export async function api<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
  const s = getSession();
  let res: Response;
  try {
    res = await fetch(BASE + path, {
      method: init.method ?? (init.body === undefined ? "GET" : "POST"),
      headers: {
        ...(init.body === undefined ? {} : { "Content-Type": "application/json" }),
        ...(s ? { Authorization: `Bearer ${s.token}` } : {}),
      },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
    });
  } catch {
    throw new ApiError(0, "offline");
  }
  if (res.status === 401 && s) {
    setSession(null);
    onSignedOut();
  }
  if (!res.ok) {
    let detail = "";
    try {
      const j = await res.json();
      if (typeof j.detail === "string") detail = j.detail;
      else if (Array.isArray(j.detail) && typeof j.detail[0]?.msg === "string")
        detail = j.detail[0].msg.replace(/^Value error, /, ""); // validation messages are written in plain words
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

// ---- shapes returned by the API ----

export type Medicine = {
  id: string;
  name: string;
  dose: string;
  status: "active" | "stopped";
  verified: boolean;
  source: string;
};

export type Followup = { id: string; text: string; type: "choice" | "yes_no" | "numeric"; options?: string[] };
export type Question = { key: string; tier: string; text: string; followups: Followup[] };
export type Sign = { key: string; text: string; icon: string };
export type Picture = { key: string; label: string; icon: string };

export type StartInfo = {
  emergency_signs: Sign[];
  emergency_message: string;
  emergency_number: string;
  care_team_phone: string;
  pictures: Picture[];
  has_medications: boolean;
};

export type Report = {
  id: string;
  submitted_at: string;
  symptoms: string[];
  status_text: string;
  open: boolean;
  messages: { text: string; at: string }[];
};
