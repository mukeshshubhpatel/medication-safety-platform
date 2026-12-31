"""Evidence for a case: which of the patient's medicines could explain each reported symptom.

Three sources, each shown with where it came from:
  1. The curated drug-class rule table (the same one that chose the check-in questions).
  2. SIDER 4.1 side effects and label frequencies (CC BY-NC-SA 4.0; non-commercial use).
  3. FDA label sections from openFDA, ranked against the symptom (keyword match, plus
     OpenAI embeddings when a key is set).

Then, if an OpenAI key is set, a RAG summary: the model sees only this evidence, must cite
it by id, may only name medicines the patient takes, and never advises medicine changes.
This is for clinicians only; the patient portal never shows a suspected cause.
"""
from __future__ import annotations

import gzip
import json
import logging
import math
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.db import utcnow
from ..integrations import openai_client, openfda
from ..models import DrugLabel
from .emergency import EMERGENCY_SIGNS
from .questions import CANONICAL_ADE
from .side_effect_rules import match_rule
from .symptom_pictures import symptoms_in_text
from .triage import label as key_label

log = logging.getLogger(__name__)

SIDER_FILE = Path(__file__).resolve().parents[1] / "data" / "sider.json.gz"
LABEL_MAX_AGE = timedelta(days=30)
NOT_FOUND_RETRY = timedelta(days=7)
SOURCES = {
    "rule": "Curated drug-class side-effect table (T2DM medication-safety project, IEEE Healthcon 2026)",
    "sider": "SIDER 4.1, sideeffects.embl.de (Kuhn et al., Nucleic Acids Res 2016), CC BY-NC-SA 4.0",
    "label": "FDA drug labels via openFDA (api.fda.gov), public domain; links open DailyMed",
}

# Clinical and MedDRA words for symptoms whose question key alone would miss them.
EXTRA_TERMS: dict[str, list[str]] = {
    "trouble_breathing": ["dyspnea", "shortness of breath", "bronchospasm", "respiratory distress", "wheez"],
    "face_throat_swelling": ["angioedema", "face edema", "swelling of the face", "lip swelling", "throat tightness"],
    "chest_pain": ["chest pain", "angina", "chest discomfort", "myocardial infarction"],
    "fainting_confusion": ["syncope", "loss of consciousness", "confusion", "confusional state"],
    "low_sugar_not_better": ["hypoglycemia"],
    "stomach_discomfort": ["abdominal pain", "abdominal discomfort", "dyspepsia", "bloating"],
    "fatigue": ["fatigue", "asthenia", "tiredness"],
    "muscle_joint_pain": ["myalgia", "arthralgia", "muscle pain", "joint pain"],
    "swelling": ["edema peripheral", "peripheral edema", "edema"],
    "dry_cough": ["cough"],
    "increased_urination": ["pollakiuria", "polyuria", "increased urination"],
    "thirst": ["thirst", "polydipsia", "dry mouth"],
    "dizziness": ["dizziness", "vertigo", "lightheaded"],
    "hypoglycemia": ["hypoglycemia", "low blood sugar", "blood glucose decreased"],
    "nausea_vomiting": ["nausea", "vomiting"],
    "diarrhea": ["diarrhea"],
    "headache": ["headache"],
    "rash_itching": ["rash", "pruritus", "urticaria", "dermatitis", "erythema", "itch"],
    "nerve_damage": ["neuropathy peripheral", "peripheral neuropathy", "paraesthesia", "hypoaesthesia"],
    "vision_changes": ["vision blurred", "visual impairment", "blurred vision"],
    "constipation": ["constipation"],
    "decreased_appetite": ["decreased appetite", "anorexia"],
    "insomnia": ["insomnia", "sleep disorder"],
    "mood_changes": ["depression", "depressed mood", "anxiety"],
}
SIGN_TEXT = {s["key"]: s["text"] for s in EMERGENCY_SIGNS}


def norm(text: str) -> str:
    """Lower case, British to American spelling (diarrhoea, oedema, haemorrhage)."""
    return text.lower().replace("ae", "e").replace("oe", "e")


def symptom_terms(key: str) -> list[str]:
    terms = list(CANONICAL_ADE.get(key, {}).get("match", [])) + EXTRA_TERMS.get(key, [])
    if not terms:
        terms = [key.replace("_", " ")]
    return list(dict.fromkeys(norm(t) for t in terms if len(t) >= 4))


@lru_cache
def _sider() -> dict[str, dict[str, str]]:
    try:
        with gzip.open(SIDER_FILE, "rt", encoding="utf-8") as f:
            return json.load(f)["drugs"]
    except FileNotFoundError:
        log.warning("SIDER extract missing: %s", SIDER_FILE)
        return {}


def sider_effects(medicine: str) -> dict[str, str]:
    data = _sider()
    key = openfda.normalise(medicine)
    for cand in (key, key.split()[0] if key else ""):
        if cand in data:
            return data[cand]
    return {}


def sider_hits(medicine: str, terms: list[str]) -> list[tuple[str, str]]:
    out = []
    for pt, freq in sider_effects(medicine).items():
        n = norm(pt)
        if any(t in n or (len(n) >= 6 and n in t) for t in terms):
            out.append((pt, freq))
    return out


def _rate(freq: str) -> float:
    try:
        return float(freq.split("%")[0])
    except ValueError:
        return 0.0


# ── FDA labels, cached in the database ────────────────────────────────────────
def _labels(db: Session, medicines: list[str]) -> dict[str, DrugLabel]:
    keys = {m: openfda.normalise(m) for m in medicines}
    rows = {k: db.get(DrugLabel, k) for k in set(keys.values())}
    now = utcnow()

    def stale(row: DrugLabel | None) -> bool:
        if row is None:
            return True
        at = row.retrieved_at if row.retrieved_at.tzinfo else row.retrieved_at.replace(tzinfo=now.tzinfo)
        return now - at > (LABEL_MAX_AGE if row.found else NOT_FOUND_RETRY)

    todo = [k for k, row in rows.items() if stale(row)]
    if todo and get_settings().openfda_enabled:
        with ThreadPoolExecutor(max_workers=6) as pool:
            fetched = dict(zip(todo, pool.map(openfda.fetch_label, todo)))
        for k, lab in fetched.items():
            row = rows[k] or DrugLabel(key=k)
            row.found = bool(lab)
            row.set_id, row.title, row.effective_time = ((lab["set_id"], lab["title"], lab["effective_time"])
                                                         if lab else ("", "", ""))
            row.chunks = lab["chunks"] if lab else []
            row.embeddings, row.embed_model = [], ""
            row.retrieved_at = now
            rows[k] = db.merge(row)
        db.flush()

    if openai_client.enabled():
        model = get_settings().openai_embed_model
        for row in rows.values():
            if row and row.found and row.chunks and (row.embed_model != model or len(row.embeddings) != len(row.chunks)):
                try:
                    row.embeddings = openai_client.embed([f"{c['section']}: {c['text']}" for c in row.chunks])
                    row.embed_model = model
                except Exception as exc:
                    log.warning("Embedding label %s failed: %s", row.key, exc)
        db.flush()
    return {m: rows[k] for m, k in keys.items() if rows.get(k) is not None}


def _cos(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def snippet(text: str, terms: list[str], limit: int = 420) -> str:
    """The sentences of a label chunk that mention the symptom (what a clinician wants to read)."""
    sentences = re.split(r"(?<=[.;])\s+", text)
    picked = [x for x in sentences if any(t in norm(x) for t in terms)]
    out = " ".join(picked[:2]) if picked else text
    return out if len(out) <= limit else out[:limit].rsplit(" ", 1)[0] + " ..."


def _label_hits(row: DrugLabel, terms: list[str], qvec: list[float] | None, k: int = 2) -> list[dict]:
    if not row or not row.found:
        return []
    vecs = row.embeddings if qvec and len(row.embeddings) == len(row.chunks) else None
    scored = []
    for i, c in enumerate(row.chunks):
        text = norm(c["text"])
        hits = sum(text.count(t) for t in terms)
        sim = _cos(qvec, vecs[i]) if vecs else 0.0
        if hits or sim >= 0.5:
            scored.append((min(hits, 3) * 0.2 + sim, c, hits, sim))
    scored.sort(key=lambda x: -x[0])
    if any(h for _, _, h, _ in scored):  # a chunk names the symptom: meaning-only matches are noise
        scored = [x for x in scored if x[2]]
    else:  # nothing names it: allow one close meaning match (e.g. "low blood sugar" wording)
        scored = [x for x in scored if x[3] >= 0.55][:1]
    return [{"section": c["section"], "text": c["text"], "snippet": snippet(c["text"], terms), "keyword": bool(h),
             "similarity": round(s, 3)}
            for _, c, h, s in scored[:k]]


# ── Building the evidence ───────────────────────────────────────────────────
def case_symptoms(answers: list[dict], emergency_signs: list[str], picture_keys: list[str] = (),
                  concern: str = "") -> list[dict]:
    """Every symptom the patient raised: emergency signs, Yes / Not sure answers, tapped
    pictures that no answer covers, and symptoms found in their own words."""
    out = [{"key": k, "label": SIGN_TEXT.get(k, key_label(k)), "answer": "emergency sign"} for k in emergency_signs]
    for a in answers:
        if a.get("answer") in ("yes", "not_sure"):
            out.append({"key": a["key"], "label": key_label(a["key"]),
                        "answer": "yes" if a["answer"] == "yes" else "not sure",
                        "followups": a.get("followups") or {},
                        "rule_medicines": a.get("triggering_medications") or []})
    answered_no = {a["key"] for a in answers if a.get("answer") == "no"}
    seen = {s["key"] for s in out} | answered_no
    for k in picture_keys or []:
        if k not in seen:
            out.append({"key": k, "label": key_label(k), "answer": "tapped picture"})
            seen.add(k)
    for t in symptoms_in_text(concern, already=seen):
        if t["key"] not in seen:
            out.append({"key": t["key"], "label": key_label(t["key"]), "answer": "own words"})
            seen.add(t["key"])
    return out


def gather(db: Session, symptoms: list[dict], medicines: list[str]) -> dict:
    labels = _labels(db, medicines)
    qvecs: dict[str, list[float]] = {}
    if openai_client.enabled() and symptoms:
        try:
            queries = [f"{s['label']}: {', '.join(symptom_terms(s['key']))}" for s in symptoms]
            qvecs = dict(zip([s["key"] for s in symptoms], openai_client.embed(queries)))
        except Exception as exc:
            log.warning("Embedding symptoms failed: %s", exc)

    evidence, pairs = [], []

    def add(kind: str, med: str, sym: dict, text: str, **extra) -> str:
        eid = f"E{len(evidence) + 1}"
        evidence.append({"id": eid, "type": kind, "medicine": med, "symptom_key": sym["key"],
                         "symptom": sym["label"], "text": text, **extra})
        return eid

    for sym in symptoms:
        terms = symptom_terms(sym["key"])
        for med in medicines:
            ids, sources, strength = [], [], 0.0
            rule = match_rule(med)
            in_rule = med in sym.get("rule_medicines", []) or (rule and any(
                any(t in norm(x) for t in terms) for x in rule.get("common", []) + rule.get("important", [])))
            if in_rule:
                ids.append(add("rule", med, sym, f"The reviewed rule table lists {sym['label'].lower()} for "
                                                 f"{rule['label'] if rule else med}.", source=SOURCES["rule"]))
                sources.append("rule")
                strength += 1.5
            hits = sider_hits(med, terms)
            if hits:
                desc = "; ".join(f"{pt}{f' ({f})' if f else ''}" for pt, f in hits[:4])
                ids.append(add("sider", med, sym, f"SIDER lists for {med}: {desc}.", source=SOURCES["sider"],
                               url="http://sideeffects.embl.de/"))
                sources.append("sider")
                strength += 1 + (0.5 if max(_rate(f) for _, f in hits) >= 5 else 0)
            row = labels.get(med)
            for h in _label_hits(row, terms, qvecs.get(sym["key"])):
                ids.append(add("label", med, sym, h["text"], snippet=h["snippet"], section=h["section"], label_title=row.title,
                               url=openfda.label_url(row.set_id), keyword=h["keyword"], similarity=h["similarity"],
                               source=SOURCES["label"]))
                if "label" not in sources:
                    sources.append("label")
                    strength += 1.5 if h["keyword"] else 0.75
            if ids:
                pairs.append({"symptom_key": sym["key"], "symptom": sym["label"], "medicine": med,
                              "sources": sources, "evidence_ids": ids,
                              "support": "strong" if strength >= 3 else "some" if strength >= 1.5 else "weak",
                              "score": round(strength, 2)})
    pairs.sort(key=lambda p: (p["symptom"], -p["score"]))
    return {
        "symptoms": [{k: v for k, v in s.items() if k != "rule_medicines"} for s in symptoms],
        "medicines": medicines,
        "pairs": pairs,
        "evidence": evidence,
        "labels": [{"medicine": m, "found": bool(r and r.found), "title": r.title if r else "",
                    "url": openfda.label_url(r.set_id) if r else "", "effective_time": r.effective_time if r else ""}
                   for m, r in ((m, labels.get(m)) for m in medicines)],
        "sources": SOURCES,
    }


# ── RAG summary ──────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You help a pharmacist or physician review a patient's possible medication side effects.
Use ONLY the numbered evidence given (rule table, SIDER, FDA label excerpts). Cite evidence ids like E3.
Rules:
- Name only medicines from the patient's medicine list. Never invent medicines, rates or facts.
- These are possible contributors, not diagnoses. Say when the evidence is weak or missing.
- If no evidence id links a medicine to a symptom, use likelihood "no_evidence" (not "lower").
- Mention non-medication explanations only in general terms (e.g. illness, diet, other conditions).
- Do NOT recommend starting, stopping or changing any medicine or dose. You may list things the
  clinician could check (e.g. glucose log, kidney function, timing of the symptom versus doses).
- Plain clinical English, short sentences.
Return JSON: {"summary": "2-4 sentences",
 "symptoms": [{"symptom": "...", "possible_medicines": [{"medicine": "...", "likelihood": "higher|possible|lower|no_evidence",
   "explanation": "one or two sentences", "evidence_ids": ["E1"]}], "other_explanations": "..."}],
 "checks": ["..."], "limitations": "..."}"""


def _prompt(patient: dict, ev: dict, concern: str) -> str:
    lines = [f"Patient: age {patient.get('age') or 'unknown'}, sex {patient.get('sex') or 'unknown'}, "
             f"conditions: {', '.join(patient.get('conditions') or []) or 'none recorded'}.",
             f"Medicines: {', '.join(ev['medicines']) or 'none'}.", "Reported symptoms:"]
    for s in ev["symptoms"]:
        fu = ", ".join(f"{k}: {v}" for k, v in (s.get("followups") or {}).items() if v not in (None, ""))
        lines.append(f"- {s['label']} ({s['answer']}){f'; {fu}' if fu else ''}")
    if concern.strip():
        lines.append(f'Patient\'s own words: "{concern.strip()[:600]}"')
    lines.append("Evidence:")
    for e in ev["evidence"]:
        where = e.get("section") or e["type"]
        lines.append(f"[{e['id']}] ({e['type']}, {e['medicine']} / {e['symptom']}, {where}) {e['text'][:700]}")
    if not ev["evidence"]:
        lines.append("(no evidence found linking these symptoms to these medicines)")
    if ev.get("unrecognised"):
        lines.append("Not found in SIDER or the FDA labels (possibly misspelled): " + ", ".join(ev["unrecognised"]))
    return "\n".join(lines)


LIKELIHOODS = ("higher", "possible", "lower", "no_evidence")


def ai_summary(patient: dict, ev: dict, concern: str = "") -> dict:
    raw = openai_client.chat_json(SYSTEM_PROMPT, _prompt(patient, ev, concern))
    meds = {m.lower(): m for m in ev["medicines"]}
    ids = {e["id"]: e["medicine"] for e in ev["evidence"]}
    unrecognised = set(ev.get("unrecognised") or [])
    dropped = []
    symptoms = []
    for s in raw.get("symptoms") or []:
        keep = []
        for pm in s.get("possible_medicines") or []:
            name = str(pm.get("medicine", "")).strip()
            match = meds.get(name.lower()) or next((m for k, m in meds.items() if k in name.lower() or name.lower() in k), None)
            if not match:  # the model named a medicine the patient does not take: drop it
                dropped.append(name)
                continue
            # keep only citations that exist and are about this medicine
            cited = [i for i in pm.get("evidence_ids") or [] if ids.get(i) == match]
            likelihood = str(pm.get("likelihood", "possible")).lower()
            explanation = str(pm.get("explanation", ""))[:600]
            if likelihood not in LIKELIHOODS:
                likelihood = "possible"
            if not cited:  # nothing backs it: never let "lower" read as "checked and unlikely"
                likelihood = "no_evidence"
                if match in unrecognised:
                    explanation = (f"{match} was not found in SIDER or the FDA labels, so it could not be checked. "
                                   "Check the spelling in the medicine list.")
            keep.append({"medicine": match, "likelihood": likelihood, "explanation": explanation,
                         "evidence_ids": cited})
        symptoms.append({"symptom": str(s.get("symptom", ""))[:120], "possible_medicines": keep,
                         "other_explanations": str(s.get("other_explanations", ""))[:600]})
    return {"model": get_settings().openai_chat_model, "summary": str(raw.get("summary", ""))[:1500],
            "symptoms": symptoms, "checks": [str(c)[:300] for c in (raw.get("checks") or [])][:8],
            "limitations": str(raw.get("limitations", ""))[:600], "dropped_medicines": dropped}


def build(db: Session, patient: dict, symptoms: list[dict], medicines: list[str], concern: str = "",
          use_ai: bool = True) -> dict:
    ev = gather(db, symptoms, medicines)
    found = {lab["medicine"] for lab in ev["labels"] if lab["found"]}
    # a medicine neither SIDER nor openFDA knows is most often a misspelling
    ev["unrecognised"] = [m for m in medicines if m not in found and not sider_effects(m)]
    ev["generated_at"] = utcnow().isoformat()
    ev["ai"] = None
    if use_ai and openai_client.enabled() and symptoms:
        try:
            ev["ai"] = ai_summary(patient, ev, concern)
        except Exception as exc:
            log.warning("AI summary failed: %s", exc)
            ev["ai"] = {"error": "The AI summary could not be made just now. The evidence below is complete."}
    ev["ai_available"] = openai_client.enabled()
    return ev
