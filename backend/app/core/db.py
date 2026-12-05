import os
from collections.abc import Generator
from typing import Any

import certifi
import mongomock
import pymongo
from pymongo.database import Database
from pymongo.server_api import ServerApi

from app.core.config import settings


_client: Any = None
_client_uri: str | None = None


def _active_uri() -> str:
    env_uri = os.getenv("MONGODB_URI")
    if env_uri is not None:
        return env_uri.strip()
    return (settings.mongodb_uri or "").strip()


def get_mongo_mode() -> str:
    uri = _active_uri()
    if not uri:
        return "mongomock_local"
    if uri.startswith("mongodb+srv://"):
        return "atlas"
    return "mongodb_server"


def get_client() -> Any:
    global _client, _client_uri
    uri = _active_uri()
    if _client is None or _client_uri != uri:
        if uri:
            kwargs: dict[str, Any] = {
                "tz_aware": True,
                "serverSelectionTimeoutMS": 8000,
            }
            if uri.startswith("mongodb+srv://"):
                kwargs["server_api"] = ServerApi("1")
                kwargs["tlsCAFile"] = certifi.where()
            _client = pymongo.MongoClient(uri, **kwargs)
        else:
            _client = mongomock.MongoClient(tz_aware=True)
        _client_uri = uri
    return _client


def get_database() -> Database:
    db_name = (os.getenv("MONGODB_DB_NAME") or settings.mongodb_db_name or "hakili_hub").strip()
    return get_client()[db_name]


def ping_database() -> bool:
    try:
        get_client().admin.command("ping")
        return True
    except Exception:
        return False


def reset_client() -> None:
    global _client, _client_uri
    if _client is not None:
        try:
            _client.close()
        except Exception:
            pass
    _client = None
    _client_uri = None


def ensure_indexes(db: Database) -> None:
    db["system_settings"].create_index("key", unique=True)
    db["users"].create_index("username", unique=True)
    db["users"].create_index("email", unique=True)
    db["users"].create_index("role")
    db["cases"].create_index("reference_no", unique=True)
    db["cases"].create_index("status")
    db["cases"].create_index("owner_id")
    db["parties"].create_index("case_id")
    db["parties"].create_index("admission_no")
    db["allegations"].create_index("case_id")
    db["evidence"].create_index("case_id")
    db["evidence"].create_index("sha256")
    db["extracted_facts"].create_index("case_id")
    db["extracted_facts"].create_index("evidence_id")
    db["financial_entries"].create_index("case_id")
    db["financial_entries"].create_index("reference_code")
    db["events"].create_index("case_id")
    db["tasks"].create_index("case_id")
    db["communications"].create_index("case_id")
    db["communications"].create_index("recipient_user_id")
    db["advocate_responses"].create_index("case_id")
    db["decisions"].create_index("case_id")
    db["referrals"].create_index("case_id")
    db["settlements"].create_index("case_id")
    db["obligations"].create_index("case_id")
    db["obligations"].create_index("settlement_id")
    db["payment_verifications"].create_index("case_id")
    db["conflict_declarations"].create_index("case_id")
    db["suggestions"].create_index("case_id")
    db["audit_events"].create_index("seq", unique=True)
    db["jobs"].create_index("id", unique=True)
    db["jobs"].create_index("case_id")


def get_db() -> Generator[Database, None, None]:
    yield get_database()
