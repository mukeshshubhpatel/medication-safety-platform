"""Triage of a submitted check-in (from the T2DM project's survey_review.py).

URGENT  - an emergency warning sign, a serious item answered Yes, or any Yes that
          needed care or was rated the worst severity.
REVIEW  - any Yes or Not sure, or the patient described a concern in their own words.
ROUTINE - everything answered No.
"""
from __future__ import annotations

PRIORITY_ORDER = {"urgent": 0, "review": 1, "routine": 2}
WORST_SEVERITY = {"Very bad", "A lot"}


def label(key: str) -> str:
    return key.replace("_", " ").capitalize()


def triage(answers: list[dict], concern: str = "", emergency_signs: list[str] | None = None) -> tuple[str, list[str]]:
    """answers: [{key, tier, answer, followups: {...}}]. Returns (priority, reasons)."""
    urgent, review = [], []
    for sign in emergency_signs or []:
        urgent.append(f"Emergency warning sign: {label(sign)}")
    for a in answers:
        ans = a.get("answer")
        fu = a.get("followups") or {}
        name = label(a.get("key", ""))
        if ans == "yes":
            if a.get("tier") == "serious":
                urgent.append(f"Serious: {name}")
            elif fu.get("care_sought") == "yes" or fu.get("severity") in WORST_SEVERITY:
                urgent.append(f"Severe or needed care: {name}")
            else:
                review.append(f"Reported: {name}")
        elif ans == "not_sure":
            review.append(f"Not sure: {name}")
    if concern.strip():
        review.append("Patient described a concern")
    if urgent:
        return "urgent", urgent + review
    if review:
        return "review", review
    return "routine", ["No symptoms reported"]


def possible_culprits(answers: list[dict]) -> dict[str, list[str]]:
    """Medicine -> symptoms answered Yes that it is linked to (most first)."""
    out: dict[str, list[str]] = {}
    for a in answers:
        if a.get("answer") == "yes":
            for med in a.get("triggering_medications", []):
                out.setdefault(med, []).append(a.get("key", ""))
    return dict(sorted(out.items(), key=lambda kv: -len(kv[1])))
