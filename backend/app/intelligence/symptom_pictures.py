"""Picture cards the patient can tap to say what is bothering them.

Each card is a question-bank key. Tapping cards becomes the patient's
"complaint", so Algorithm 1 asks about those symptoms first. Labels are short,
everyday words; the app reads each one aloud.
"""
from __future__ import annotations

from .questions import COMPLAINT_TERMS
from .triage import label as key_label

SYMPTOM_PICTURES: list[dict] = [
    {"key": "nausea_vomiting", "label": "Feel sick or throwing up", "icon": "nausea"},
    {"key": "stomach_discomfort", "label": "Stomach pain", "icon": "stomach"},
    {"key": "diarrhea", "label": "Loose or watery poop", "icon": "toilet"},
    {"key": "hypoglycemia", "label": "Shaky, sweaty or weak", "icon": "shaky"},
    {"key": "dizziness", "label": "Dizzy", "icon": "dizzy"},
    {"key": "headache", "label": "Headache", "icon": "head"},
    {"key": "fatigue", "label": "Very tired", "icon": "tired"},
    {"key": "muscle_joint_pain", "label": "Muscle or joint pain", "icon": "muscle"},
    {"key": "swelling", "label": "Swollen feet or legs", "icon": "legs"},
    {"key": "dry_cough", "label": "Dry cough", "icon": "cough"},
    {"key": "increased_urination", "label": "Peeing a lot", "icon": "drop"},
    {"key": "thirst", "label": "Very thirsty", "icon": "glass"},
    {"key": "rash_itching", "label": "Rash or itchy skin", "icon": "skin"},
    {"key": "nerve_damage", "label": "Tingling or numb hands or feet", "icon": "hand"},
    {"key": "vision_changes", "label": "Blurry eyesight", "icon": "eye"},
    {"key": "constipation", "label": "Hard to poop", "icon": "hourglass"},
    {"key": "decreased_appetite", "label": "Not hungry", "icon": "food"},
    {"key": "insomnia", "label": "Trouble sleeping", "icon": "bed"},
    {"key": "mood_changes", "label": "Feeling low or worried", "icon": "sad"},
]
PICTURE_KEYS = {p["key"] for p in SYMPTOM_PICTURES}


def complaint_from_pictures(keys: list[str]) -> str:
    """Words Algorithm 1's complaint matcher recognises for each tapped card."""
    return " ".join(COMPLAINT_TERMS[k][0] for k in keys if k in PICTURE_KEYS and COMPLAINT_TERMS.get(k))


MAX_TEXT_SYMPTOMS = 6
_NEGATIONS = ("no ", "not ", "denies ", "without ", "never ", "don't have ", "dont have ")


def _negated(low: str, i: int) -> bool:
    """A "no"/"not" shortly before the term, with no "but", "and", comma or full stop between."""
    before = low[max(0, i - 16):i]
    for n in _NEGATIONS:
        j = before.rfind(n)
        if j >= 0 and not any(b in before[j:] for b in (" but ", " and ", ",", ".", ";")):
            return True
    return False


def _matches(text: str) -> list[tuple[str, int, int]]:
    """(key, start, end) for every catalog term found, skipping negated mentions."""
    low = " " + (text or "").lower() + " "
    out = []
    for key, terms in COMPLAINT_TERMS.items():
        for term in terms:
            i = low.find(term)
            while i >= 0:
                if not _negated(low, i):
                    out.append((key, i, i + len(term)))
                    break
                i = low.find(term, i + 1)
    return out


def symptoms_in_text(text: str, already: set[str] | frozenset = frozenset()) -> list[dict]:
    """Symptoms found in the patient's own words (typed or spoken), using the question
    bank's vocabulary. Each phrase counts once: a symptom's own main word, then plain-word
    picture symptoms, then longer phrases win ("shaky" is low blood sugar, not also tremor and parkinsonism), and a
    phrase that names a symptom in `already` is not counted again.
    Returns [{key, label}] with the plain picture label when there is one."""
    plain = {p["key"]: p["label"] for p in SYMPTOM_PICTURES}
    hits = _matches(text)
    taken = [(a, b) for k, a, b in hits if k in already]
    low = " " + (text or "").lower() + " "
    # a symptom's own main word first ("confused" is confusion), then plain-word symptoms, then longer phrases
    hits.sort(key=lambda h: (low[h[1]:h[2]] != COMPLAINT_TERMS[h[0]][0], low[h[1]:h[2]].strip() not in h[0],
                             h[0] not in plain, -(h[2] - h[1]), h[1]))
    keys: list[str] = []
    for key, a, b in hits:
        if key in already or key in keys or any(a < y and x < b for x, y in taken):
            continue
        keys.append(key)
        taken.append((a, b))
    keys.sort(key=lambda k: (k not in plain, k))
    return [{"key": k, "label": plain.get(k, key_label(k))} for k in keys[:MAX_TEXT_SYMPTOMS]]
