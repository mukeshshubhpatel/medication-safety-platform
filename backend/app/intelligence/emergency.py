"""Emergency warning signs asked before any other check-in question.

If the patient has any of these right now, the app tells them to call 911
immediately. The report is still saved and marked urgent, but the patient is
never left waiting for a clinician to read the queue.
"""
from __future__ import annotations

EMERGENCY_SIGNS: list[dict] = [
    {"key": "trouble_breathing", "text": "Trouble breathing", "icon": "wind"},
    {"key": "face_throat_swelling", "text": "Swelling of your face, lips, tongue or throat", "icon": "swelling"},
    {"key": "chest_pain", "text": "Chest pain or pressure", "icon": "heart"},
    {"key": "fainting_confusion", "text": "Fainting, or very confused", "icon": "faint"},
    {"key": "low_sugar_not_better", "text": "Low blood sugar that does not get better after eating sugar", "icon": "drop"},
]
EMERGENCY_KEYS = {s["key"] for s in EMERGENCY_SIGNS}

EMERGENCY_MESSAGE = "Call 911 now, or have someone take you to the emergency room."


def valid_signs(keys: list[str]) -> list[str]:
    return [k for k in keys if k in EMERGENCY_KEYS]
