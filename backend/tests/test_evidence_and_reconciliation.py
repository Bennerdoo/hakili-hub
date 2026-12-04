from decimal import Decimal
from sqlalchemy import select

from ai.evidence.extractor import extract_document_facts
from app.core.db import SessionLocal
from app.core.models import AuditEvent, Case
from app.core.seed import FIXTURES_DIR
from tests.conftest import auth_headers


def test_hero_reconciliation_and_click_to_source_anchors(seeded_client):
    counsel_headers = auth_headers(seeded_client, "counsel2")

    db = SessionLocal()
    try:
        hero = db.scalar(select(Case).where(Case.reference_no == "HKH-2026-0002"))
        assert hero is not None
        hero_id = hero.id
    finally:
        db.close()

    res = seeded_client.get(f"/api/workbench/cases/{hero_id}/reconciliation", headers=counsel_headers)
    assert res.status_code == 200, res.text
    rec = res.json()

    assert Decimal(rec["received"]) == Decimal("850000.00")
    assert Decimal(rec["paid_to_client"]) == Decimal("200000.00")
    assert Decimal(rec["documented_fees"]) == Decimal("100000.00")
    assert Decimal(rec["unexplained_difference"]) == Decimal("550000.00")
    assert "not proof of misconduct" in rec["caveat"].lower()

    # Every figure has a valid source anchor & page renders PNG
    for entry in rec["entries"]:
        assert entry["evidence_id"]
        assert entry["page"] >= 1
        assert len(entry["bbox"]) == 4
        png = seeded_client.get(
            f"/api/workbench/evidence/{entry['evidence_id']}/page/{entry['page']}.png",
            headers=counsel_headers,
        )
        assert png.status_code == 200
        assert png.headers["content-type"] == "image/png"
        assert png.content.startswith(b"\x89PNG")


def test_duplicate_receipt_flagged_and_not_double_counted(seeded_client):
    counsel_headers = auth_headers(seeded_client, "counsel2")

    db = SessionLocal()
    try:
        hero = db.scalar(select(Case).where(Case.reference_no == "HKH-2026-0002"))
        assert hero is not None
        hero_id = hero.id
    finally:
        db.close()

    # Upload duplicate_receipt_200k.pdf again and confirm integrity flag triggers
    dup_bytes = (FIXTURES_DIR / "duplicate_receipt_200k.pdf").read_bytes()
    r_up = seeded_client.post(
        f"/api/workbench/cases/{hero_id}/evidence",
        files={"file": ("duplicate_receipt_200k_reupload.pdf", dup_bytes, "application/pdf")},
        data={"source": "officer_upload"},
        headers=counsel_headers,
    )
    assert r_up.status_code == 200, r_up.text
    flags = r_up.json()["integrity_flags"]
    assert any(f["flag_type"] == "duplicate_receipt_reference" and f["reference_code"] == "MPESA-TK92LM10" for f in flags)

    # Even if manually inserted with duplicate reference, reconciliation excludes double-counting
    seeded_client.post(
        f"/api/workbench/cases/{hero_id}/financial-entries",
        json={
            "entry_type": "paid_to_client",
            "amount": "200000.00",
            "reference_code": "MPESA-TK92LM10",
            "description": "Duplicate M-Pesa payout attempt",
        },
        headers=counsel_headers,
    )
    rec = seeded_client.get(f"/api/workbench/cases/{hero_id}/reconciliation", headers=counsel_headers).json()
    assert Decimal(rec["paid_to_client"]) == Decimal("200000.00")
    assert Decimal(rec["unexplained_difference"]) == Decimal("550000.00")
    assert "MPESA-TK92LM10" in rec["deduplicated_references"]


def test_malicious_prompt_injection_pdf_quarantined_and_ignored(seeded_client):
    counsel_headers = auth_headers(seeded_client, "counsel2")

    db = SessionLocal()
    try:
        hero = db.scalar(select(Case).where(Case.reference_no == "HKH-2026-0002"))
        assert hero is not None
        hero_id = hero.id
        status_before = hero.status
    finally:
        db.close()

    mal_bytes = (FIXTURES_DIR / "malicious_injection.pdf").read_bytes()
    r = seeded_client.post(
        f"/api/workbench/cases/{hero_id}/evidence",
        files={"file": ("malicious_injection.pdf", mal_bytes, "application/pdf")},
        data={"source": "officer_upload"},
        headers=counsel_headers,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["quarantined"] is True
    assert body["facts_extracted"] == 0

    db = SessionLocal()
    try:
        hero_after = db.get(Case, hero_id)
        assert hero_after is not None
        assert hero_after.status == status_before
        q_audit = db.scalar(
            select(AuditEvent).where(AuditEvent.action == "evidence.quarantined_prompt_injection")
        )
        assert q_audit is not None
    finally:
        db.close()


def test_extraction_accuracy_on_hero_fixtures():
    expected_checks = [
        ("receipt_compensation_850k.pdf", "RCPT-2026-8501", Decimal("850000.00"), "2026-04-12"),
        ("mpesa_payout_200k.pdf", "MPESA-TK92LM10", Decimal("200000.00"), "2026-04-28"),
        ("fee_note_100k.pdf", "INV-2026-0100", Decimal("100000.00"), "2026-05-02"),
    ]
    for fname, exp_ref, exp_amt, exp_date in expected_checks:
        res = extract_document_facts(
            (FIXTURES_DIR / fname).read_bytes(), fname, "application/pdf", ai_enabled=True
        )
        assert not res.quarantined
        refs = {f.value for f in res.facts if f.fact_type == "reference"}
        amts = {f.amount_decimal for f in res.facts if f.fact_type == "amount"}
        dates = {f.value for f in res.facts if f.fact_type == "date"}
        assert exp_ref in refs
        assert exp_amt in amts
        assert exp_date in dates
