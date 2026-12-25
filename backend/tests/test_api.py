"""End-to-end API tests on the seeded synthetic patients."""
from __future__ import annotations

from sqlalchemy import select

from app.core.security import hash_secret
from app.models import AuditLog, CareTeam, Clinician, Patient, User

from .conftest import STAFF_PASSWORD, patient_login

API = "/api/v1"


# ---------- sign-in ----------

def test_health(client):
    assert client.get(f"{API}/health").json()["status"] == "ok"


def test_patient_login_any_phone_format(client):
    for phone in ("5550100001", "(555) 010-0001", "+1 555 010 0001"):
        r = client.post(f"{API}/auth/patient/login", json={"phone": phone, "pin": "2580"})
        assert r.status_code == 200, phone
        assert r.json()["role"] == "patient"


def test_wrong_pin_then_lockout(client, db):
    bad = {"phone": "555-010-0020", "pin": "9137"}
    for _ in range(5):
        assert client.post(f"{API}/auth/patient/login", json=bad).status_code == 401
    # Locked now, even with the right PIN.
    r = client.post(f"{API}/auth/patient/login", json={"phone": "555-010-0020", "pin": "2580"})
    assert r.status_code == 429
    user = db.scalar(select(User).where(User.phone == "5550100020"))
    assert db.scalar(select(AuditLog.id).where(AuditLog.user_id == user.id, AuditLog.action == "auth.login_failed"))


def test_unknown_phone_gets_same_answer(client):
    r = client.post(f"{API}/auth/patient/login", json={"phone": "555-999-0000", "pin": "2580"})
    assert r.status_code == 401
    assert r.json()["detail"] == "That did not match. Please try again."


def test_register_needs_consent_and_a_safe_pin(client):
    body = {"name": "Test Person", "phone": "555-020-0001", "pin": "4826", "consent": False}
    assert client.post(f"{API}/auth/patient/register", json=body).status_code == 400
    for pin in ("1111", "1234", "4321", "12"):
        assert client.post(f"{API}/auth/patient/register", json={**body, "consent": True, "pin": pin}).status_code == 422
    r = client.post(f"{API}/auth/patient/register", json={**body, "consent": True, "helper_name": "Daughter"})
    assert r.status_code == 201
    assert client.post(f"{API}/auth/patient/register", json={**body, "consent": True}).status_code == 409


def test_staff_and_patient_portals_are_separate(client, pharmacist):
    p = patient_login(client, 1)
    assert client.get(f"{API}/clinical/dashboard", headers=p).status_code == 403
    assert client.get(f"{API}/patients/me/medications", headers=pharmacist).status_code == 403
    assert client.get(f"{API}/clinical/dashboard").status_code == 401
    assert client.get(f"{API}/clinical/dashboard", headers={"Authorization": "Bearer nonsense"}).status_code == 401


# ---------- medicines ----------

def test_patient_medicine_list_add_change_stop(client):
    p = patient_login(client, 2)
    meds = client.get(f"{API}/patients/me/medications", headers=p).json()["medications"]
    assert {m["name"] for m in meds} == {"Humalog", "Tresiba"}

    r = client.post(f"{API}/patients/me/medications", headers=p, json={"name": "Lisinopril", "dose": "10 mg"})
    assert r.status_code == 201
    pm = r.json()
    assert pm["verified"] is False and pm["source"] == "patient"
    assert client.post(f"{API}/patients/me/medications", headers=p,
                       json={"name": "lisinopril"}).status_code == 409

    assert client.patch(f"{API}/patients/me/medications/{pm['id']}", headers=p,
                        json={"dose": "20 mg"}).json()["dose"] == "20 mg"
    assert client.post(f"{API}/patients/me/medications/{pm['id']}/stop", headers=p).json()["status"] == "stopped"


def test_medicine_search_uses_local_list(client):
    p = patient_login(client, 1)
    names = [m["name"] for m in client.get(f"{API}/medications/search", params={"q": "metf"}, headers=p).json()["results"]]
    assert any(n.lower().startswith("metformin") for n in names)


def test_patient_cannot_touch_another_patients_medicine(client):
    a, b = patient_login(client, 4), patient_login(client, 5)
    pm_id = client.get(f"{API}/patients/me/medications", headers=a).json()["medications"][0]["id"]
    assert client.post(f"{API}/patients/me/medications/{pm_id}/stop", headers=b).status_code == 404


# ---------- check-in ----------

def test_start_screen_lists_emergency_signs_and_pictures(client):
    r = client.get(f"{API}/checkins/start", headers=patient_login(client, 3)).json()
    assert r["emergency_number"] == "911"
    assert {s["key"] for s in r["emergency_signs"]} >= {"trouble_breathing", "chest_pain"}
    assert len(r["pictures"]) == 12 and r["has_medications"] is True


def test_questions_are_personal_and_never_name_a_medicine(client):
    p = patient_login(client, 3)  # Glipizide, Metformin, Gabapentin
    qs = client.post(f"{API}/checkins/questions", headers=p, json={}).json()["questions"]
    assert 1 <= len(qs) <= 6
    keys = {q["key"] for q in qs}
    assert "hypoglycemia" in keys  # sulfonylurea at 67
    for q in qs:
        assert "triggering_medications" not in q
        for med in ("glipizide", "metformin", "gabapentin"):
            assert med not in q["text"].lower()
        assert {f["id"] for f in q["followups"]} >= {"severity", "care_sought"}


def test_tapped_picture_is_asked_first(client):
    p = patient_login(client, 3)
    plain = [q["key"] for q in client.post(f"{API}/checkins/questions", headers=p, json={}).json()["questions"]]
    tapped = [q["key"] for q in client.post(f"{API}/checkins/questions", headers=p,
                                            json={"picture_keys": ["diarrhea"]}).json()["questions"]]
    assert "diarrhea" in tapped
    assert tapped.index("diarrhea") <= (plain.index("diarrhea") if "diarrhea" in plain else len(plain))


def test_all_no_is_routine_and_opens_no_case(client):
    p = patient_login(client, 6)
    qs = client.post(f"{API}/checkins/questions", headers=p, json={}).json()["questions"]
    r = client.post(f"{API}/checkins", headers=p, json={"answers": [{"key": q["key"], "answer": "no"} for q in qs]})
    assert r.status_code == 201
    assert r.json()["priority"] == "routine" and r.json()["case_id"] is None
    reports = client.get(f"{API}/patients/me/reports", headers=p).json()["reports"]
    assert reports[0]["open"] is False


def test_emergency_sign_is_urgent_and_says_call_911(client):
    p = patient_login(client, 7)
    r = client.post(f"{API}/checkins", headers=p, json={"emergency_signs": ["chest_pain", "made_up_sign"]}).json()
    assert r["priority"] == "urgent" and r["emergency"] is True
    assert "911" in r["message"]


def test_very_bad_common_symptom_is_urgent(client):
    p = patient_login(client, 9)  # Metformin, Semaglutide
    qs = client.post(f"{API}/checkins/questions", headers=p, json={"picture_keys": ["nausea_vomiting"]}).json()["questions"]
    key = next(q["key"] for q in qs if q["tier"] != "serious")
    r = client.post(f"{API}/checkins", headers=p,
                    json={"answers": [{"key": key, "answer": "yes", "followups": {"severity": "Very bad"}}]}).json()
    assert r["priority"] == "urgent"


def test_mild_symptom_is_review(client):
    p = patient_login(client, 11)
    qs = client.post(f"{API}/checkins/questions", headers=p, json={}).json()["questions"]
    key = next(q["key"] for q in qs if q["tier"] != "serious")
    r = client.post(f"{API}/checkins", headers=p,
                    json={"answers": [{"key": key, "answer": "yes", "followups": {"severity": "Not too bad"}}]}).json()
    assert r["priority"] == "review" and r["case_id"]


def test_tapped_picture_answered_no_still_reaches_the_team(client):
    p = patient_login(client, 12)
    r = client.post(f"{API}/checkins", headers=p, json={"picture_keys": ["headache"]}).json()
    assert r["priority"] == "review" and r["case_id"]


def test_client_cannot_invent_questions_or_tiers(client):
    p = patient_login(client, 13)
    r = client.post(f"{API}/checkins", headers=p, json={"answers": [{"key": "not_a_question", "answer": "yes"}]})
    assert r.status_code == 400


# ---------- clinical portal ----------

def _report_problem(client, n: int) -> tuple[dict, str]:
    p = patient_login(client, n)
    qs = client.post(f"{API}/checkins/questions", headers=p, json={}).json()["questions"]
    serious = next(q for q in qs if q["tier"] == "serious")
    r = client.post(f"{API}/checkins", headers=p, json={"answers": [{"key": serious["key"], "answer": "yes"}],
                                                        "concern": "I feel shaky"}).json()
    assert r["priority"] == "urgent"
    return p, r["case_id"]


def test_case_review_workflow_and_patient_sees_message(client, pharmacist, db):
    p, case_id = _report_problem(client, 14)  # Glimepiride, Metformin, Aspirin, age 80

    queue = client.get(f"{API}/clinical/cases", headers=pharmacist).json()["cases"]
    assert queue[0]["priority"] == "urgent"
    assert case_id in {c["id"] for c in queue}

    detail = client.get(f"{API}/clinical/cases/{case_id}", headers=pharmacist).json()
    assert detail["patient"]["age"] == 80
    assert detail["linked_medications"]
    assert detail["safety"]["hypoglycemia_risk"]
    assert all("info" in m and m["history"] for m in detail["medications"])

    assert client.post(f"{API}/clinical/cases/{case_id}/assign", headers=pharmacist).json()["status"] == "under_review"
    client.post(f"{API}/clinical/cases/{case_id}/notes", headers=pharmacist, json={"text": "Check glucose log."})
    client.post(f"{API}/clinical/cases/{case_id}/notes", headers=pharmacist,
                json={"text": "Please call us today.", "to_patient": True})
    assert client.post(f"{API}/clinical/cases/{case_id}/assessment", headers=pharmacist,
                       json={"assessment": "suspected_adverse_drug_reaction"}).status_code == 200
    assert client.post(f"{API}/clinical/cases/{case_id}/assessment", headers=pharmacist,
                       json={"assessment": "maybe"}).status_code == 422

    answers = ["yes", "yes", "unknown", "unknown", "no", "unknown", "unknown", "unknown", "unknown", "unknown"]
    r = client.post(f"{API}/clinical/cases/{case_id}/causality", headers=pharmacist,
                    json={"medication_name": "Glimepiride", "answers": answers})
    assert r.status_code == 201 and r.json()["category"] in ("possible", "probable")
    assert client.post(f"{API}/clinical/cases/{case_id}/causality", headers=pharmacist,
                       json={"medication_name": "Glimepiride", "answers": ["yes"]}).status_code == 400

    client.post(f"{API}/clinical/cases/{case_id}/status", headers=pharmacist, json={"status": "resolved"})
    timeline = client.get(f"{API}/clinical/cases/{case_id}", headers=pharmacist).json()["timeline"]
    assert {"status", "assigned", "note", "message", "assessment", "causality"} <= {e["kind"] for e in timeline}
    by_kind = {e["kind"]: e["details"] for e in timeline}
    assert by_kind["status"] == {"from": "under_review", "to": "resolved"}
    assert by_kind["assessment"]["to"] == "suspected_adverse_drug_reaction"
    assert by_kind["causality"]["medication"] == "Glimepiride"

    report = client.get(f"{API}/patients/me/reports", headers=p).json()["reports"][0]
    assert report["messages"] == [{"text": "Please call us today.", "at": report["messages"][0]["at"]}]
    assert "Check glucose log." not in str(report)  # internal notes stay internal
    assert report["open"] is False

    actions = set(db.scalars(select(AuditLog.action).where(AuditLog.resource_id == case_id)))
    assert {"case.view", "case.assign", "case.note", "case.message", "case.assessment", "case.causality",
            "case.status"} <= actions


def test_clinician_only_sees_their_care_team(client, db):
    u = User(role="physician", display_name="Dr. Outside", email="outside@demo.test",
             secret_hash=hash_secret(STAFF_PASSWORD))
    db.add(u)
    db.flush()
    c = Clinician(user_id=u.id, professional_type="physician")
    db.add(c)
    db.flush()
    some_patient = db.scalar(select(Patient).order_by(Patient.record_number))
    db.commit()

    tok = client.post(f"{API}/auth/staff/login", json={"email": "outside@demo.test", "password": STAFF_PASSWORD}).json()
    h = {"Authorization": f"Bearer {tok['token']}"}
    assert client.get(f"{API}/clinical/patients", headers=h).json()["patients"] == []
    assert client.get(f"{API}/clinical/cases", headers=h).json()["cases"] == []
    # Same 404 for a real patient off the team as for a made-up id.
    assert client.get(f"{API}/clinical/patients/{some_patient.id}", headers=h).status_code == 404
    assert client.get(f"{API}/clinical/patients/not-a-real-id", headers=h).status_code == 404

    db.add(CareTeam(patient_id=some_patient.id, clinician_id=c.id))
    db.commit()
    assert client.get(f"{API}/clinical/patients/{some_patient.id}", headers=h).status_code == 200


def test_clinician_adds_and_verifies_medicine(client, physician):
    p = patient_login(client, 15)
    pm = client.post(f"{API}/patients/me/medications", headers=p, json={"name": "Ibuprofen", "dose": "200 mg"}).json()
    me = client.get(f"{API}/auth/me", headers=p).json()
    r = client.post(f"{API}/clinical/patients/{me['patient_id']}/medications/{pm['id']}/verify", headers=physician)
    assert r.json()["verified"] is True
    r = client.post(f"{API}/clinical/patients/{me['patient_id']}/medications", headers=physician,
                    json={"name": "Atorvastatin", "dose": "20 mg"})
    assert r.status_code == 201 and r.json()["source"] == "clinician"
    profile = client.get(f"{API}/clinical/patients/{me['patient_id']}", headers=physician).json()
    ibu = next(m for m in profile["medications"] if m["name"] == "Ibuprofen")
    assert [h["change"] for h in ibu["history"]] == ["added", "verified"]


def test_dashboard_counts(client, physician):
    d = client.get(f"{API}/clinical/dashboard", headers=physician).json()
    assert d["patients"] >= 20 and d["professional_type"] == "physician"


def test_typed_medicine_names_stay_private(client):
    a, b = patient_login(client, 16), patient_login(client, 17)
    client.post(f"{API}/patients/me/medications", headers=a, json={"name": "Zzprivate Herbal Mix"})
    r = client.get(f"{API}/medications/search", params={"q": "zzprivate"}, headers=b).json()["results"]
    assert r == []


# ---------- using the portals without signing in ----------

def test_guest_patient_gets_own_empty_record_and_reaches_the_team(client, pharmacist):
    assert client.post(f"{API}/auth/guest/patient", json={"consent": False}).status_code == 400
    s1 = client.post(f"{API}/auth/guest/patient", json={"consent": True}).json()
    s2 = client.post(f"{API}/auth/guest/patient", json={"consent": True}).json()
    g1, g2 = ({"Authorization": f"Bearer {s['token']}"} for s in (s1, s2))
    assert client.get(f"{API}/patients/me/medications", headers=g1).json()["medications"] == []
    client.post(f"{API}/patients/me/medications", headers=g1, json={"name": "Metformin", "dose": "500 mg"})
    assert client.get(f"{API}/patients/me/medications", headers=g2).json()["medications"] == []
    case = client.post(f"{API}/checkins", headers=g1, json={"emergency_signs": ["chest_pain"]}).json()["case_id"]
    assert client.get(f"{API}/clinical/cases/{case}", headers=pharmacist).status_code == 200
    assert client.get(f"{API}/clinical/dashboard", headers=g1).status_code == 403


def test_registered_patient_joins_the_care_team(client, physician):
    s = client.post(f"{API}/auth/patient/register", json={"name": "New Person", "phone": "555-020-0099",
                                                          "pin": "4826", "consent": True}).json()
    h = {"Authorization": f"Bearer {s['token']}"}
    pid = client.get(f"{API}/auth/me", headers=h).json()["patient_id"]
    assert client.get(f"{API}/clinical/patients/{pid}", headers=physician).status_code == 200


def test_clinical_open_access(client, monkeypatch):
    from app.core.config import get_settings
    r = client.post(f"{API}/auth/guest/clinician")
    assert r.status_code == 200 and r.json()["name"] == "Guest clinician"
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get(f"{API}/clinical/dashboard", headers=h).json()["patients"] >= 20
    assert client.post(f"{API}/auth/guest/clinician").status_code == 200  # same account, no duplicates

    monkeypatch.setattr(get_settings(), "clinical_open_access", False)
    assert client.post(f"{API}/auth/guest/clinician").status_code == 404
    assert client.get(f"{API}/clinical/dashboard", headers=h).status_code == 401


def test_open_access_is_refused_in_production():
    import pytest
    from app.core.config import Settings
    with pytest.raises(RuntimeError):
        Settings(environment="production", jwt_secret="x" * 40, clinical_open_access=True).check()
    Settings(environment="production", jwt_secret="x" * 40, clinical_open_access=False).check()
