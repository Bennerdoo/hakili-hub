from sqlalchemy import select

from app.core.auth import Actor
from app.core.db import SessionLocal
from app.core.models import Case, User
from app.core.services import create_case, transition
from app.core.state_machine import CaseStatus, TransitionError, validate_transition
from tests.conftest import auth_headers


def test_ai_cannot_transition_case():
    try:
        validate_transition(CaseStatus.RECEIVED, CaseStatus.REGISTERED, "ai", "auto")
        assert False, "AI actor must never be allowed to transition case status"
    except TransitionError as exc:
        assert "AI actors are forbidden" in str(exc)


def test_manual_lifecycle_with_ai_off(seeded_client):
    reg_headers = auth_headers(seeded_client, "registry1")
    counsel_headers = auth_headers(seeded_client, "counsel2")

    # Switch AI off globally
    toggle = seeded_client.post("/api/admin/ai-toggle", json={"enabled": False}, headers=reg_headers)
    assert toggle.status_code == 200
    assert toggle.json()["ai_enabled"] is False

    # Move HKH-2026-0001 manually from RECEIVED -> ASSIGNED -> PRELIMINARY -> AWAITING -> RESPONSE -> IHADR -> MONITORING -> CLOSED
    db = SessionLocal()
    try:
        case = db.scalar(select(Case).where(Case.reference_no == "HKH-2026-0001"))
        counsel2 = db.scalar(select(User).where(User.username == "counsel2"))
        assert case is not None and counsel2 is not None
        case_id = case.id
        counsel2_id = counsel2.id
    finally:
        db.close()

    # Registry assigns to non-conflicted counsel2
    res = seeded_client.post(
        f"/api/workbench/cases/{case_id}/assign",
        json={"officer_id": counsel2_id},
        headers=reg_headers,
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "ASSIGNED_INVESTIGATION"

    # Counsel progresses manually with AI off
    steps = [
        ("UNDER_PRELIMINARY_INQUIRY", ""),
        ("AWAITING_ADVOCATE_RESPONSE", ""),
        ("ADVOCATE_RESPONSE_RECEIVED", ""),
        ("IHADR_SCHEDULED", ""),
        ("SETTLEMENT_MONITORING", ""),
        ("CLOSED_RESOLVED", "Full compensation repaid and verified"),
    ]
    for next_st, reason in steps:
        r = seeded_client.post(
            f"/api/workbench/cases/{case_id}/transition",
            json={"to_status": next_st, "reason": reason},
            headers=counsel_headers,
        )
        assert r.status_code == 200, r.text
        assert r.json()["status"] == next_st


def test_unauthorized_transitions_and_cross_case_reads_blocked(seeded_client):
    db = SessionLocal()
    try:
        c2 = db.scalar(select(Case).where(Case.reference_no == "HKH-2026-0002"))
        c3 = db.scalar(select(Case).where(Case.reference_no == "HKH-2026-0003"))
        assert c2 is not None and c3 is not None
        c2_id, c3_id = c2.id, c3.id
    finally:
        db.close()

    # Cross-case read by unassigned counsel1 must fail with 403
    c1_headers = auth_headers(seeded_client, "counsel1")
    r_cross = seeded_client.get(f"/api/workbench/cases/{c2_id}", headers=c1_headers)
    assert r_cross.status_code == 403

    # Complainant cannot access workbench
    amina_headers = auth_headers(seeded_client, "amina")
    r_comp = seeded_client.get(f"/api/workbench/cases/{c2_id}", headers=amina_headers)
    assert r_comp.status_code == 403

    # Registry cannot refer a case straight to ADT
    reg_headers = auth_headers(seeded_client, "registry1")
    r_bad_trans = seeded_client.post(
        f"/api/workbench/cases/{c2_id}/transition",
        json={"to_status": "REFERRED_TO_ADT", "reason": "Unauthorized jump"},
        headers=reg_headers,
    )
    assert r_bad_trans.status_code == 400

    # Advocate access check: advocate_kamau has approved notice on c3, NOT on c2
    adv_headers = auth_headers(seeded_client, "advocate_kamau")
    r_adv_workbench = seeded_client.get(f"/api/workbench/cases/{c3_id}", headers=adv_headers)
    assert r_adv_workbench.status_code == 403
