import os
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = Path(__file__).resolve().parents[1]
for p in (str(BACKEND_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_TMP = Path(tempfile.mkdtemp(prefix="hakili_test_"))
# Force isolated in-memory mongomock + GridFS-blob storage for offline deterministic tests
os.environ["MONGODB_URI"] = ""
os.environ["MONGODB_DB_NAME"] = "hakili_hub_test"
os.environ["STORAGE_BACKEND"] = "gridfs"

import pytest
from fastapi.testclient import TestClient

from app.core.db import reset_client
from app.core.seed import reset_and_seed
from app.main import app


@pytest.fixture(scope="function")
def seeded_client():
    reset_client()
    reset_and_seed()
    with TestClient(app) as client:
        yield client


def auth_headers(client: TestClient, username: str) -> dict[str, str]:
    res = client.post("/api/auth/demo-switch", json={"username": username})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
