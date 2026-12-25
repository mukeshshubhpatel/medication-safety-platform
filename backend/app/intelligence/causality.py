"""Naranjo adverse drug reaction probability scale, as a clinician worksheet.

The clinician answers each question; the software only adds up the published
scores. It never answers the questions itself.
Naranjo CA et al. Clin Pharmacol Ther. 1981;30(2):239-245.
"""
from __future__ import annotations

# (question, score if yes, score if no, score if do not know)
NARANJO_QUESTIONS: list[tuple[str, int, int, int]] = [
    ("Are there previous conclusive reports on this reaction?", 1, 0, 0),
    ("Did the adverse event appear after the suspected drug was given?", 2, -1, 0),
    ("Did the adverse reaction improve when the drug was discontinued or a specific antagonist was given?", 1, 0, 0),
    ("Did the adverse reaction reappear when the drug was readministered?", 2, -1, 0),
    ("Are there alternative causes that could on their own have caused the reaction?", -1, 2, 0),
    ("Did the reaction reappear when a placebo was given?", -1, 1, 0),
    ("Was the drug detected in the blood (or other fluids) in concentrations known to be toxic?", 1, 0, 0),
    ("Was the reaction more severe when the dose was increased, or less severe when the dose was decreased?", 1, 0, 0),
    ("Did the patient have a similar reaction to the same or similar drugs in any previous exposure?", 1, 0, 0),
    ("Was the adverse event confirmed by any objective evidence?", 1, 0, 0),
]
ANSWERS = ("yes", "no", "unknown")


def naranjo_score(answers: list[str]) -> tuple[int, str]:
    """answers: one of yes / no / unknown per question, in order. Returns (score, category)."""
    if len(answers) != len(NARANJO_QUESTIONS) or any(a not in ANSWERS for a in answers):
        raise ValueError(f"Expected {len(NARANJO_QUESTIONS)} answers, each one of {ANSWERS}")
    score = sum(q[1 + ANSWERS.index(a)] for q, a in zip(NARANJO_QUESTIONS, answers))
    if score >= 9:
        category = "definite"
    elif score >= 5:
        category = "probable"
    elif score >= 1:
        category = "possible"
    else:
        category = "doubtful"
    return score, category
