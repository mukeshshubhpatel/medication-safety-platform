"""Evidence for clinicians: rule table + SIDER + FDA labels, and the guarded AI summary.

No network: openFDA and OpenAI are replaced with fakes.
"""
from __future__ import annotations

import pytest

from app.core.config import get_settings
from app.intelligence import evidence

from .conftest import patient_login

API = "/api/v1"


def _hypoglycemia_case(client, n: int = 14) -> str:  # P014: Glimepiride, Metformin, Aspirin
    p = patient_login(client, n)
    qs = client.post(f"{API}/checkins/questions", headers=p, json={}).json()["questions"]
    assert any(q["key"] == "hypoglycemia" for q in qs)
    r = client.post(f"{API}/checkins", headers=p, json={"answers": [{"key": "hypoglycemia", "answer": "yes"}],
                                                        "concern": "Shaky before lunch"}).json()
    return r["case_id"]


def test_terms_and_sider_lookup():
    assert evidence.norm("Diarrhoea") == "diarrhea" and evidence.norm("Oedema") == "edema"
    assert "hypoglycemia" in evidence.symptom_terms("hypoglycemia")
    hits = dict(evidence.sider_hits("Metformin 500 mg", evidence.symptom_terms("hypoglycemia")))
    assert "Hypoglycaemia" in hits
    assert evidence.sider_hits("Not a real drug", ["nausea"]) == []
    text = "General advice. Hypoglycemia may occur with sulfonylureas. Take with food."
    assert evidence.snippet(text, ["hypoglycemia"]) == "Hypoglycemia may occur with sulfonylureas."


def test_evidence_without_network_or_ai(client, pharmacist):
    case_id = _hypoglycemia_case(client)
    r = client.post(f"{API}/clinical/cases/{case_id}/evidence", headers=pharmacist, json={})
    assert r.status_code == 201, r.text
    ev = r.json()
    assert ev["ai"] is None and ev["ai_available"] is False
    assert [s["key"] for s in ev["symptoms"]] == ["hypoglycemia"]
    glim = next(p for p in ev["pairs"] if p["medicine"] == "Glimepiride")
    assert "rule" in glim["sources"] and glim["support"] in ("strong", "some")
    assert {e["type"] for e in ev["evidence"]} <= {"rule", "sider"}
    assert all(not lab["found"] for lab in ev["labels"])
    detail = client.get(f"{API}/clinical/cases/{case_id}", headers=pharmacist).json()
    assert detail["evidence"]["id"] == ev["id"]
    assert any(t["kind"] == "evidence" for t in detail["timeline"])


def test_patient_cannot_request_evidence(client):
    case_id = _hypoglycemia_case(client, 15)
    p = patient_login(client, 15)
    assert client.post(f"{API}/clinical/cases/{case_id}/evidence", headers=p, json={}).status_code in (401, 403)


@pytest.fixture()
def fake_services(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "openfda_enabled", True)
    monkeypatch.setattr(s, "openai_api_key", "test-key")

    def fake_label(name):
        return {"set_id": "abc-123", "title": name.title(), "effective_time": "20250101",
                "chunks": [{"id": 0, "section": "Adverse reactions",
                            "text": f"Hypoglycemia was reported with {name}. Headache was common."},
                           {"id": 1, "section": "Warnings", "text": "Store at room temperature."}]}

    monkeypatch.setattr(evidence.openfda, "fetch_label", fake_label)
    monkeypatch.setattr(evidence.openai_client, "embed", lambda texts: [[1.0, 0.0] for _ in texts])
    captured = {}

    def fake_chat(system, user):
        captured["user"] = user
        return {"summary": "Glimepiride is the most likely contributor [E1].",
                "symptoms": [{"symptom": "Hypoglycemia", "possible_medicines": [
                    {"medicine": "Glimepiride", "likelihood": "higher", "explanation": "Known effect.",
                     "evidence_ids": ["E1", "E999"]},
                    {"medicine": "Warfarin", "likelihood": "possible", "explanation": "Invented.",
                     "evidence_ids": ["E2"]}], "other_explanations": "Missed meals."}],
                "checks": ["Glucose log"], "limitations": "Few data."}

    monkeypatch.setattr(evidence.openai_client, "chat_json", fake_chat)
    return captured


def test_labels_and_guarded_ai_summary(client, physician, fake_services):
    case_id = _hypoglycemia_case(client, 14)
    ev = client.post(f"{API}/clinical/cases/{case_id}/evidence", headers=physician, json={"use_ai": True}).json()
    assert any(lab["found"] and "dailymed" in lab["url"] for lab in ev["labels"])
    label_ev = [e for e in ev["evidence"] if e["type"] == "label"]
    assert label_ev and all("Hypoglycemia" in e["snippet"] for e in label_ev)  # not the storage sentence
    ai = ev["ai"]
    meds = [m["medicine"] for s in ai["symptoms"] for m in s["possible_medicines"]]
    assert meds == ["Glimepiride"] and ai["dropped_medicines"] == ["Warfarin"]  # invented medicine removed
    assert ai["symptoms"][0]["possible_medicines"][0]["evidence_ids"] == ["E1"]  # unknown id removed
    # Only clinical facts go to OpenAI: no name, record number or phone.
    sent = fake_services["user"]
    assert "P014" not in sent and "555-010" not in sent and "Shaky before lunch" in sent


def test_unbacked_medicine_is_no_evidence_not_lower(monkeypatch):
    """A medicine with no evidence (e.g. a misspelled name) must never read as "checked and unlikely"."""
    ev = {"medicines": ["Metformin", "metamorfil"], "unrecognised": ["metamorfil"],
          "symptoms": [{"key": "diarrhea", "label": "Diarrhea", "answer": "yes"}],
          "evidence": [{"id": "E1", "type": "sider", "medicine": "Metformin", "symptom": "Diarrhea",
                        "text": "SIDER lists for Metformin: Diarrhoea."}]}
    monkeypatch.setattr(evidence.openai_client, "chat_json", lambda system, user: {
        "summary": "s", "symptoms": [{"symptom": "Diarrhea", "possible_medicines": [
            {"medicine": "Metformin", "likelihood": "higher", "explanation": "Common.", "evidence_ids": ["E1"]},
            {"medicine": "Metformin", "likelihood": "possible", "explanation": "Cites wrong drug.", "evidence_ids": []},
            {"medicine": "metamorfil", "likelihood": "lower", "explanation": "No evidence.", "evidence_ids": ["E1"]}]}],
        "checks": [], "limitations": ""})
    rows = evidence.ai_summary({}, ev)["symptoms"][0]["possible_medicines"]
    assert rows[0]["likelihood"] == "higher" and rows[0]["evidence_ids"] == ["E1"]
    assert rows[1]["likelihood"] == "no_evidence"
    assert rows[2]["likelihood"] == "no_evidence" and rows[2]["evidence_ids"] == []  # E1 is Metformin's, not its
    assert "not found in SIDER or the FDA labels" in rows[2]["explanation"]
    assert "metamorfil" in evidence._prompt({}, ev, "")  # the model is told it is unrecognised


def test_unrecognised_medicine_listed(client, pharmacist, db):
    from app.models import AdverseEventCase, PatientMedication
    from app.models.medications import ACTIVE
    case_id = _hypoglycemia_case(client, 14)
    case = db.get(AdverseEventCase, case_id)
    db.add(PatientMedication(patient_id=case.patient_id, name="metamorfil", status=ACTIVE))
    db.commit()
    ev = client.post(f"{API}/clinical/cases/{case_id}/evidence", headers=pharmacist, json={}).json()
    assert ev["unrecognised"] == ["metamorfil"]  # real medicines (in SIDER) are not flagged
