from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.models import AuditEvent, Case, ConflictDeclaration, User
from tests.conftest import auth_headers


def test_conflict_of_interest_blocks_conflicted_officer(seeded_client):
    reg_headers = auth_headers(seeded_client, "registry1")

    db = SessionLocal()
    try:
        c1 = db.scalar(select(Case).where(Case.reference_no == "HKH-2026-0001"))
        counsel1 = db.scalar(select(User).where(User.username == "counsel1"))
        counsel2 = db.scalar(select(User).where(User.username == "counsel2"))
        assert c1 and counsel1 and counsel2
        c1_id, counsel1_id, counsel2_id = c1.id, counsel1.id, counsel2.id
    finally:
        db.close()

    # counsel1 belongs to "Kamau & Co. Advocates" -> must be blocked with 409
    r_block = seeded_client.post(
        f"/api/workbench/cases/{c1_id}/assign",
        json={"officer_id": counsel1_id},
        headers=reg_headers,
    )
    assert r_block.status_code == 409
    assert "Conflict-of-interest" in r_block.json()["detail"]

    # counsel2 is independent -> cleared and assigned
    r_clear = seeded_client.post(
        f"/api/workbench/cases/{c1_id}/assign",
        json={"officer_id": counsel2_id},
        headers=reg_headers,
    )
    assert r_clear.status_code == 200
    assert r_clear.json()["owner_id"] == counsel2_id

    db = SessionLocal()
    try:
        decls = db.scalars(
            select(ConflictDeclaration).where(ConflictDeclaration.case_id == c1_id)
        ).all()
        outcomes = {d.outcome for d in decls}
        assert outcomes == {"blocked", "cleared"}
    finally:
        db.close()


def test_hash_chained_audit_detects_tampering(seeded_client):
    auditor_headers = auth_headers(seeded_client, "auditor1")

    r_ok = seeded_client.get("/api/audit/verify", headers=auditor_headers)
    assert r_ok.status_code == 200
    assert r_ok.json()["ok"] is True
    assert r_ok.json()["checked_count"] > 0

    # Tamper with row seq=2 directly in DB
    db = SessionLocal()
    try:
        row = db.scalar(select(AuditEvent).where(AuditEvent.seq == 2))
        assert row is not None
        row_id = row.id
        row.payload = {"tampered": True}
        db.commit()
    finally:
        db.close()

    r_bad = seeded_client.get("/api/audit/verify", headers=auditor_headers)
    assert r_bad.status_code == 200
    body = r_bad.json()
    assert body["ok"] is False
    assert body["first_broken_id"] == row_id
    assert body["first_broken_seq"] == 2
