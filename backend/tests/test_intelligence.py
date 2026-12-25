"""Unit tests for the rule engine ported from the T2DM project."""
from __future__ import annotations

import pytest

from app.intelligence import causality, emergency, questions, triage
from app.intelligence.side_effect_rules import match_rule
from app.intelligence.symptom_pictures import PICTURE_KEYS, complaint_from_pictures


def test_rule_matching_keeps_original_substring_semantics():
    assert match_rule("Metformin ER")["match"]
    assert match_rule("Humalog")  # brand names are in the match lists
    assert match_rule("Prenatal Vitamin") is None


def test_every_picture_is_a_known_question_key():
    keys = {m["key"] for m in questions.generate_survey_modules(
        [{"name": n, "dose": ""} for n in ("Metformin", "Glipizide", "Semaglutide", "Empagliflozin",
                                           "Lisinopril", "Pioglitazone", "Insulin Glargine", "Sitagliptin")])}
    missing = [k for k in PICTURE_KEYS if k not in keys and k not in questions.COMPLAINT_TERMS]
    assert not missing


def test_complaint_from_pictures_ignores_unknown_keys():
    assert complaint_from_pictures(["nonsense"]) == ""
    assert complaint_from_pictures(["dizziness"])


def test_select_survey_returns_at_most_k():
    mods = questions.generate_survey_modules([{"name": "Metformin", "dose": ""}, {"name": "Glipizide", "dose": ""}])
    assert len(questions.select_survey(mods, complaint="", conditions=[], age=60, k=6)) <= 6


@pytest.mark.parametrize("answers,priority", [
    ([{"key": "diarrhea", "tier": "routine", "answer": "no"}], "routine"),
    ([{"key": "diarrhea", "tier": "routine", "answer": "not_sure"}], "review"),
    ([{"key": "diarrhea", "tier": "routine", "answer": "yes"}], "review"),
    ([{"key": "diarrhea", "tier": "routine", "answer": "yes", "followups": {"care_sought": "yes"}}], "urgent"),
    ([{"key": "hypoglycemia", "tier": "serious", "answer": "yes"}], "urgent"),
])
def test_triage(answers, priority):
    assert triage.triage(answers)[0] == priority


def test_concern_alone_is_review_and_emergency_is_urgent():
    assert triage.triage([], concern="My feet hurt")[0] == "review"
    assert triage.triage([], emergency_signs=["chest_pain"])[0] == "urgent"


def test_valid_signs_drops_unknown():
    assert emergency.valid_signs(["chest_pain", "x"]) == ["chest_pain"]


@pytest.mark.parametrize("answers,category", [
    (["yes", "yes", "yes", "yes", "no", "no", "yes", "yes", "yes", "yes"], "definite"),
    (["yes", "yes", "yes", "yes", "unknown", "unknown", "unknown", "unknown", "unknown", "unknown"], "probable"),
    (["yes", "yes", "yes", "unknown", "unknown", "unknown", "unknown", "unknown", "unknown", "unknown"], "possible"),
    (["unknown"] * 10, "doubtful"),
])
def test_naranjo(answers, category):
    assert causality.naranjo_score(answers)[1] == category


def test_naranjo_rejects_bad_input():
    with pytest.raises(ValueError):
        causality.naranjo_score(["yes"] * 9)
