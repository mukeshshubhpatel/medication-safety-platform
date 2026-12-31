"""Symptoms in the patient's own words, new picture cards, and "when did it start"."""
from __future__ import annotations

from app.intelligence.symptom_pictures import PICTURE_KEYS, symptoms_in_text

from .conftest import patient_login

API = "/api/v1"


def _labels(text: str, already=frozenset()) -> list[str]:
    return [s["label"] for s in symptoms_in_text(text, already)]


def test_words_become_symptoms():
    assert _labels("my skin is itchy and I cant sleep, no headache, feet tingling") == [
        "Trouble sleeping", "Tingling or numb hands or feet", "Rash or itchy skin"]
    assert _labels("cannot poop") == ["Hard to poop"]


def test_each_phrase_counts_once():
    assert _labels("Shaky before lunch") == ["Shaky, sweaty or weak"]  # not also tremor and parkinsonism
    assert "Confusion memory" in _labels("I feel confused")
    assert _labels("Shaky before lunch", already={"hypoglycemia"}) == []


def test_negation_stops_at_but():
    assert _labels("no rash") == []
    assert _labels("I am not dizzy but tired") == ["Very tired"]
    assert _labels("I do not have a rash, my vision is blurry") == ["Blurry eyesight"]


def test_new_picture_cards():
    assert {"rash_itching", "nerve_damage", "vision_changes", "constipation", "decreased_appetite",
            "insomnia", "mood_changes"} <= PICTURE_KEYS


def test_questions_read_words_and_ask_when_it_started(client):
    p = patient_login(client, 3)
    r = client.post(f"{API}/checkins/questions", headers=p,
                    json={"concern": "my feet are tingling and I feel shaky"}).json()
    assert {u["key"] for u in r["understood"]} >= {"nerve_damage", "hypoglycemia"}
    for q in r["questions"]:
        ids = [f["id"] for f in q["followups"]]
        assert ids[:2] == ["severity", "started"]


def test_words_and_pictures_reach_the_clinician(client, pharmacist):
    p = patient_login(client, 3)  # Glipizide, Metformin, Gabapentin
    qs = client.post(f"{API}/checkins/questions", headers=p, json={"picture_keys": ["rash_itching"]}).json()
    key = qs["questions"][0]["key"]
    r = client.post(f"{API}/checkins", headers=p, json={
        "picture_keys": ["rash_itching"], "concern": "My feet tingle at night",
        "answers": [{"key": key, "answer": "yes", "followups": {"severity": "Bad", "started": "A few days ago"}}],
    }).json()
    case_id = r["case_id"]
    assert case_id
    detail = client.get(f"{API}/clinical/cases/{case_id}", headers=pharmacist).json()
    assert "Tingling or numb hands or feet" in detail["checkin"]["words_symptoms"]
    answer = next(a for a in detail["checkin"]["answers"] if a["key"] == key)
    assert answer["followups"]["started"] == "A few days ago"

    ev = client.post(f"{API}/clinical/cases/{case_id}/evidence", headers=pharmacist, json={}).json()
    how = {s["key"]: s["answer"] for s in ev["symptoms"]}
    assert how[key] == "yes"
    if key != "rash_itching":
        assert how["rash_itching"] == "tapped picture"
    if key != "nerve_damage":
        assert how["nerve_damage"] == "own words"
    gaba = [pr for pr in ev["pairs"] if pr["medicine"] == "Gabapentin" and pr["symptom_key"] == "nerve_damage"]
    assert all(pr["support"] for pr in gaba)


def test_details_after_an_emergency_join_the_same_report(client, pharmacist):
    p = patient_login(client, 5)
    first = client.post(f"{API}/checkins", headers=p, json={"emergency_signs": ["chest_pain"]}).json()
    assert first["priority"] == "urgent" and first["case_id"]
    more = client.post(f"{API}/checkins", headers=p, json={
        "add_to": first["checkin_id"], "picture_keys": ["dizziness"], "concern": "I feel dizzy and tired"}).json()
    assert more["case_id"] == first["case_id"] and more["priority"] == "urgent"
    detail = client.get(f"{API}/clinical/cases/{first['case_id']}", headers=pharmacist).json()
    assert detail["checkin"]["concern"] == "I feel dizzy and tired"
    assert detail["case"]["priority"] == "urgent"
    assert any(r.startswith("Emergency warning sign") for r in detail["case"]["reasons"])
    assert any("added how they feel" in t["text"] for t in detail["timeline"])
    # it can only be done once, and only by the same patient
    again = client.post(f"{API}/checkins", headers=p, json={"add_to": first["checkin_id"], "concern": "x"})
    assert again.status_code == 400
    other = patient_login(client, 6)
    assert client.post(f"{API}/checkins", headers=other,
                       json={"add_to": first["checkin_id"], "concern": "x"}).status_code == 400
