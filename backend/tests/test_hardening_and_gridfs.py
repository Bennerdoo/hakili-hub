import hashlib

from app.core.auth import Actor
from app.core.db import get_database
from app.core.services import correct_status, create_job, update_job
from app.core.state_machine import CaseStatus, TransitionError
from tests.conftest import auth_headers


def test_gridfs_blob_storage_and_raw_download(seeded_client):
    counsel_headers = auth_headers(seeded_client, "counsel2")

    cfg = seeded_client.get("/api/config").json()
    assert cfg["storage_backend"] == "gridfs"

    db = get_database()
    hero = db["cases"].find_one({"reference_no": "HKH-2026-0002"})
    assert hero is not None
    ev = db["evidence"].find_one({"case_id": hero["id"]})
    assert ev is not None

    # Confirm blob exists in MongoDB evidence_blobs (mongomock GridFS fallback)
    blob = db["evidence_blobs"].find_one({"_id": ev["storage_key"]})
    assert blob is not None

    r = seeded_client.get(f"/api/workbench/evidence/{ev['id']}/download", headers=counsel_headers)
    assert r.status_code == 200
    assert r.headers["x-content-sha256"] == ev["sha256"]
    assert hashlib.sha256(r.content).hexdigest() == ev["sha256"]


def test_upload_guardrails_reject_bad_ext_and_oversized(seeded_client):
    counsel_headers = auth_headers(seeded_client, "counsel2")

    db = get_database()
    hero = db["cases"].find_one({"reference_no": "HKH-2026-0002"})
    assert hero is not None

    r_bad_ext = seeded_client.post(
        f"/api/workbench/cases/{hero['id']}/evidence",
        files={"file": ("malware.exe", b"MZ-executable", "application/octet-stream")},
        data={"source": "officer_upload"},
        headers=counsel_headers,
    )
    assert r_bad_ext.status_code == 415

    oversized = b"A" * (15 * 1024 * 1024 + 10)
    r_big = seeded_client.post(
        f"/api/workbench/cases/{hero['id']}/evidence",
        files={"file": ("huge.txt", oversized, "text/plain")},
        data={"source": "officer_upload"},
        headers=counsel_headers,
    )
    assert r_big.status_code == 413


def test_status_error_correction_and_ai_block(seeded_client):
    counsel_headers = auth_headers(seeded_client, "counsel2")

    db = get_database()
    hero = db["cases"].find_one({"reference_no": "HKH-2026-0002"})
    assert hero is not None

    try:
        correct_status(db, hero["id"], CaseStatus.REGISTERED, Actor(id=None, role="ai"), "AI attempt")
        assert False, "AI actor must be forbidden from correcting case status"
    except TransitionError:
        pass

    r_missing_reason = seeded_client.post(
        f"/api/workbench/cases/{hero['id']}/correct-status",
        json={"to_status": "ASSIGNED_INVESTIGATION", "reason": "   "},
        headers=counsel_headers,
    )
    assert r_missing_reason.status_code == 400

    r_ok = seeded_client.post(
        f"/api/workbench/cases/{hero['id']}/correct-status",
        json={"to_status": "ASSIGNED_INVESTIGATION", "reason": "Entered inquiry status prematurely"},
        headers=counsel_headers,
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["status"] == "ASSIGNED_INVESTIGATION"
    assert db["audit_events"].find_one({"action": "case.status_corrected"}) is not None


def test_publish_reconciliation_questions_and_job_tracking(seeded_client):
    counsel_headers = auth_headers(seeded_client, "counsel2")

    db = get_database()
    hero = db["cases"].find_one({"reference_no": "HKH-2026-0002"})
    assert hero is not None

    r_pub = seeded_client.post(
        f"/api/workbench/cases/{hero['id']}/reconciliation/publish-questions",
        headers=counsel_headers,
    )
    assert r_pub.status_code == 200, r_pub.text
    sug_id = r_pub.json()["suggestion_id"]
    sug = db["suggestions"].find_one({"id": sug_id})
    assert sug is not None and sug["kind"] == "reconciliation_questions"
    assert len(sug["payload"]["questions"]) >= 1

    # Job lifecycle check
    job = create_job(db, "ocr_extraction", hero["id"], Actor(id="u1", role="counsel"))
    update_job(db, job["id"], "completed", result={"facts": 6})
    r_job = seeded_client.get(f"/api/jobs/{job['id']}", headers=counsel_headers)
    assert r_job.status_code == 200
    assert r_job.json()["status"] == "completed"
    assert r_job.json()["result"]["facts"] == 6
