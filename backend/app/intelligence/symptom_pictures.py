"""Picture cards the patient can tap to say what is bothering them.

Each card is a question-bank key. Tapping cards becomes the patient's
"complaint", so Algorithm 1 asks about those symptoms first. Labels are short,
everyday words; the app reads each one aloud.
"""
from __future__ import annotations

from .questions import COMPLAINT_TERMS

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
]
PICTURE_KEYS = {p["key"] for p in SYMPTOM_PICTURES}


def complaint_from_pictures(keys: list[str]) -> str:
    """Words Algorithm 1's complaint matcher recognises for each tapped card."""
    return " ".join(COMPLAINT_TERMS[k][0] for k in keys if k in PICTURE_KEYS and COMPLAINT_TERMS.get(k))
