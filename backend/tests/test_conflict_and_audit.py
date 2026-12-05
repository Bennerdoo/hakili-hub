from app.core.db import get_database
from tests.conftest import auth_headers


def test_conflict_of_interest_blocks_conflicted_officer(seeded_client):
    reg_headers = auth_headers(seeded_client, "registry1")

    db = get_database()
    c1 = db["cases"].find_one({"reference_no": "HKH-2026-0001"})
    counsel1 = db["users"].find_one({"username": "counsel1"})
    counsel2 = db["users"].find_one({"username": "counsel2"})
    assert c1 and counsel1 and counsel2
    c1_id, counsel1_id, counsel2_id = c1["id"], counsel1["id"], counsel2["id"]

    r_block = seeded_client.post(
        f"/api/workbench/cases/{c1_id}/assign",
        json={"officer_id": counsel1_id},
        headers=reg_headers,
    )
    assert r_block.status_code == 409
    assert "Conflict-of-interest" in r_block.json()["detail"]

    r_clear = seeded_client.post(
        f"/api/workbench/cases/{c1_id}/assign",
        json={"officer_id": counsel2_id},
        headers=reg_headers,
    )
    assert r_clear.status_code == 200
    assert r_clear.json()["owner_id"] == counsel2_id

    decls = list(db["conflict_declarations"].find({"case_id": c1_id}))
    outcomes = {d["outcome"] for d in decls}
    assert outcomes == {"blocked", "cleared"}


def test_hash_chained_audit_detects_tampering(seeded_client):
    auditor_headers = auth_headers(seeded_client, "auditor1")

    r_ok = seeded_client.get("/api/audit/verify", headers=auditor_headers)
    assert r_ok.status_code == 200
    assert r_ok.json()["ok"] is True
    assert r_ok.json()["checked_count"] > 0

    db = get_database()
    row = db["audit_events"].find_one({"seq": 2})
    assert row is not None
    row_id = row["id"]
    db["audit_events"].update_one({"seq": 2}, {"$set": {"payload": {"tampered": True}}})

    r_bad = seeded_client.get("/api/audit/verify", headers=auditor_headers)
    assert r_bad.status_code == 200
    body = r_bad.json()
    assert body["ok"] is False
    assert body["first_broken_id"] == row_id
    assert body["first_broken_seq"] == 2
