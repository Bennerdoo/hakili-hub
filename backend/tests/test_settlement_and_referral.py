import io
import json
import zipfile

from app.core.db import get_database
from tests.conftest import auth_headers


def test_settlement_default_and_referral_bundle_export(seeded_client):
    counsel_headers = auth_headers(seeded_client, "counsel2")

    db = get_database()
    c5 = db["cases"].find_one({"reference_no": "HKH-2026-0005"})
    assert c5 is not None
    c5_id = c5["id"]
    ob4 = db["obligations"].find_one({"case_id": c5_id, "sequence_no": 4})
    assert ob4 is not None
    ob4_id = ob4["id"]

    r_miss = seeded_client.post(
        f"/api/workbench/obligations/{ob4_id}/mark-missed",
        headers=counsel_headers,
    )
    assert r_miss.status_code == 200, r_miss.text
    assert r_miss.json()["settlement_status"] == "defaulted"

    r_draft = seeded_client.post(
        f"/api/workbench/cases/{c5_id}/referral/draft",
        headers=counsel_headers,
    )
    assert r_draft.status_code == 200, r_draft.text
    draft = r_draft.json()
    assert "DRAFT" in draft["s106b_draft"]

    r_app = seeded_client.post(
        f"/api/workbench/cases/{c5_id}/referral/approve",
        json={
            "target_body": "ADT",
            "chronology_draft": draft["chronology_draft"],
            "summary_draft": draft["summary_draft"],
            "reason": "Officer approved referral after settlement default",
        },
        headers=counsel_headers,
    )
    assert r_app.status_code == 200, r_app.text
    assert r_app.json()["status"] == "REFERRED_TO_ADT"
    assert r_app.json()["adt_receipt"]["simulated"] is True

    r_zip = seeded_client.get(
        f"/api/workbench/cases/{c5_id}/referral/bundle.zip",
        headers=counsel_headers,
    )
    assert r_zip.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r_zip.content), "r") as zf:
        names = set(zf.namelist())
        assert "00_evidence_index.json" in names
        assert "01_chronology.txt" in names
        assert "02_referral_summary.txt" in names
        assert "03_DRAFT_s106B_certificate.txt" in names
        idx = json.loads(zf.read("00_evidence_index.json"))
        assert len(idx) >= 3
        assert all("sha256" in item and len(item["sha256"]) == 64 for item in idx)
        s106b = zf.read("03_DRAFT_s106B_certificate.txt").decode("utf-8")
        assert "WATERMARK: DRAFT" in s106b
