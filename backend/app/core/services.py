from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Any

from pymongo.database import Database

from app.core.adapters import notify_adapter
from app.core.auth import Actor
from app.core.config import settings
from app.core.models import new_uuid, to_money_str, utcnow
from app.core.state_machine import CaseStatus, PUBLIC_STATUS_MAP, TransitionError, validate_transition
from app.core.storage import get_storage


GENESIS_HASH = "0" * 64


def _iso_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    dt = dt.replace(microsecond=(dt.microsecond // 1000) * 1000)
    return dt.isoformat()


def _compute_audit_hash(
    *,
    seq: int,
    prev_hash: str,
    actor_id: str | None,
    actor_role: str,
    action: str,
    entity_type: str,
    entity_id: str,
    payload: dict[str, Any],
    created_at: datetime,
) -> str:
    canonical = json.dumps(
        {
            "seq": seq,
            "prev_hash": prev_hash,
            "actor_id": actor_id,
            "actor_role": actor_role,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "payload": payload,
            "created_at": _iso_utc(created_at),
        },
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def is_ai_enabled(db: Database) -> bool:
    row = db["system_settings"].find_one({"key": "ai_enabled"})
    if row is not None:
        return str(row.get("value", "true")).lower() == "true"
    return settings.ai_enabled


def set_ai_enabled(db: Database, enabled: bool, actor: Actor) -> bool:
    val = "true" if enabled else "false"
    db["system_settings"].update_one(
        {"key": "ai_enabled"},
        {"$set": {"key": "ai_enabled", "value": val, "updated_at": utcnow()}},
        upsert=True,
    )
    audit(db, actor, "system.ai_toggle", "system_setting", "ai_enabled", {"ai_enabled": enabled})
    return enabled


def audit(
    db: Database,
    actor: Actor | dict[str, Any],
    action: str,
    entity_type: str,
    entity_id: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    actor_id = actor["id"] if isinstance(actor, dict) else actor.id
    actor_role = actor["role"] if isinstance(actor, dict) else actor.role
    clean_payload = payload or {}

    last = db["audit_events"].find_one(sort=[("seq", -1)])
    seq = 1 if last is None else int(last["seq"]) + 1
    prev_hash = GENESIS_HASH if last is None else last["hash"]
    created_at = utcnow()
    digest = _compute_audit_hash(
        seq=seq,
        prev_hash=prev_hash,
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        payload=clean_payload,
        created_at=created_at,
    )
    doc_id = new_uuid()
    doc = {
        "_id": doc_id,
        "id": doc_id,
        "seq": seq,
        "prev_hash": prev_hash,
        "hash": digest,
        "actor_id": actor_id,
        "actor_role": actor_role,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "payload": clean_payload,
        "created_at": created_at,
    }
    db["audit_events"].insert_one(doc)
    return doc


def verify_audit_chain(db: Database) -> dict[str, Any]:
    rows = list(db["audit_events"].find().sort("seq", 1))
    expected_prev = GENESIS_HASH
    for idx, row in enumerate(rows, start=1):
        if int(row["seq"]) != idx or row["prev_hash"] != expected_prev:
            return {
                "ok": False,
                "checked_count": len(rows),
                "first_broken_id": row["id"],
                "first_broken_seq": row["seq"],
                "reason": "Chain linkage mismatch (seq or prev_hash broken).",
            }
        recomputed = _compute_audit_hash(
            seq=int(row["seq"]),
            prev_hash=row["prev_hash"],
            actor_id=row.get("actor_id"),
            actor_role=row["actor_role"],
            action=row["action"],
            entity_type=row["entity_type"],
            entity_id=row["entity_id"],
            payload=row.get("payload") or {},
            created_at=row["created_at"],
        )
        if recomputed != row["hash"]:
            return {
                "ok": False,
                "checked_count": len(rows),
                "first_broken_id": row["id"],
                "first_broken_seq": row["seq"],
                "reason": "Row hash mismatch — content tampered after creation.",
            }
        expected_prev = row["hash"]

    return {
        "ok": True,
        "checked_count": len(rows),
        "first_broken_id": None,
        "first_broken_seq": None,
        "head_hash": expected_prev if rows else GENESIS_HASH,
    }


def _next_reference_no(db: Database) -> str:
    year = datetime.now(timezone.utc).year
    count = db["cases"].count_documents({})
    candidate = f"HKH-{year}-{count + 1:04d}"
    while db["cases"].find_one({"reference_no": candidate}, {"_id": 1}) is not None:
        count += 1
        candidate = f"HKH-{year}-{count + 1:04d}"
    return candidate


def create_case(db: Database, data: dict[str, Any], actor: Actor) -> dict[str, Any]:
    now = utcnow()
    initial_status = CaseStatus(data.get("status", CaseStatus.RECEIVED.value))
    ref_no = data.get("reference_no") or _next_reference_no(db)
    case_id = new_uuid()
    case_doc = {
        "_id": case_id,
        "id": case_id,
        "reference_no": ref_no,
        "title": data["title"],
        "summary": data.get("summary", ""),
        "status": initial_status.value,
        "public_status": PUBLIC_STATUS_MAP[initial_status],
        "category": data.get("category", "withholding_funds"),
        "language": data.get("language", "sw"),
        "intake_channel": data.get("intake_channel", "pwa_voice"),
        "is_unlicensed_track": bool(data.get("is_unlicensed_track", False)),
        "out_of_mandate_reason": data.get("out_of_mandate_reason"),
        "accommodation_note": data.get("accommodation_note"),
        "claimed_amount": to_money_str(data.get("claimed_amount", "0.00")),
        "currency": data.get("currency", "KES"),
        "incident_date": data.get("incident_date"),
        "date_precision": data.get("date_precision", "exact"),
        "duplicate_of_id": None,
        "owner_id": data.get("owner_id"),
        "created_by_id": actor.id,
        "next_action": data.get("next_action", "Registry completeness & LSK verification"),
        "blocker": data.get("blocker", "None"),
        "file_opening_due_at": now + timedelta(days=7),
        "preliminary_inquiry_due_at": now + timedelta(days=30),
        "tribunal_forward_due_at": now + timedelta(days=90),
        "created_at": now,
        "updated_at": now,
    }
    db["cases"].insert_one(case_doc)

    for party_data in data.get("parties", []):
        pid = new_uuid()
        db["parties"].insert_one(
            {
                "_id": pid,
                "id": pid,
                "case_id": case_id,
                "role": party_data["role"],
                "name": party_data["name"],
                "phone": party_data.get("phone"),
                "email": party_data.get("email"),
                "national_id": party_data.get("national_id"),
                "admission_no": party_data.get("admission_no"),
                "firm_name": party_data.get("firm_name"),
                "is_lsk_verified": party_data.get("is_lsk_verified"),
                "created_at": utcnow(),
            }
        )

    for alleg in data.get("allegations", []):
        aid = new_uuid()
        amt = alleg.get("claimed_amount")
        db["allegations"].insert_one(
            {
                "_id": aid,
                "id": aid,
                "case_id": case_id,
                "category": alleg.get("category", case_doc["category"]),
                "summary": alleg["summary"],
                "claimed_amount": to_money_str(amt) if amt is not None else None,
                "currency": alleg.get("currency", "KES"),
                "source_claim_label": "allegation",
                "created_at": utcnow(),
            }
        )

    record_event(
        db,
        case_id,
        kind="case_created",
        visibility="public",
        payload={"reference_no": case_doc["reference_no"], "status": case_doc["status"]},
        actor=actor,
        claim_label="allegation",
        summary=f"Complaint {case_doc['reference_no']} opened ({case_doc['public_status']}).",
    )
    audit(
        db,
        actor,
        "case.created",
        "case",
        case_id,
        {"reference_no": case_doc["reference_no"], "status": case_doc["status"]},
    )
    return case_doc


def transition(
    db: Database,
    case_id: str,
    to_status: str | CaseStatus,
    actor: Actor,
    reason: str = "",
) -> dict[str, Any]:
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise ValueError("Case not found.")

    rule = validate_transition(case["status"], to_status, actor.role, reason)
    old_status = case["status"]
    new_status = rule.to_status.value
    new_public = PUBLIC_STATUS_MAP[rule.to_status]
    db["cases"].update_one(
        {"id": case_id},
        {"$set": {"status": new_status, "public_status": new_public, "updated_at": utcnow()}},
    )

    ev = record_event(
        db,
        case_id,
        kind="status_transition",
        visibility="public",
        payload={
            "from_status": old_status,
            "to_status": new_status,
            "public_status": new_public,
            "reason": reason,
        },
        actor=actor,
        claim_label="system",
        summary=f"Status changed {old_status} -> {new_status}" + (f": {reason}" if reason else ""),
    )
    audit(
        db,
        actor,
        "case.transition",
        "case",
        case_id,
        {"from": old_status, "to": new_status, "reason": reason},
    )
    if new_status == CaseStatus.OUT_OF_MANDATE_REDIRECTED.value:
        sim_msg = notify_adapter.send_neutral_update("sms", "", case["reference_no"])
        record_event(
            db,
            case_id,
            kind="out_of_mandate_redirect_notified",
            visibility="public",
            payload=sim_msg,
            actor=actor,
            claim_label="system",
            summary=f"Neutral redirect notification queued (Simulated): {sim_msg['receipt_id']}",
        )
    return ev


def correct_status(
    db: Database,
    case_id: str,
    target_status: str | CaseStatus,
    actor: Actor,
    reason: str,
) -> dict[str, Any]:
    """
    Audited correction when a case status was set in error.
    Strictly forbidden for AI actors and requires an explicit human reason.
    """
    if actor.role.lower() in {"ai", "system_ai", "assistant"}:
        raise TransitionError("AI actors are forbidden from correcting case status.")
    if actor.role not in {"registry", "counsel", "ihadr_officer", "prosecutor", "admin"}:
        raise TransitionError(f"Role '{actor.role}' is not authorized to correct case status.")
    if not (reason or "").strip():
        raise TransitionError("Correcting a status set in error requires a non-empty reason.")

    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise ValueError("Case not found.")

    dst = CaseStatus(target_status)
    old_status = case["status"]
    new_status = dst.value
    new_public = PUBLIC_STATUS_MAP[dst]
    db["cases"].update_one(
        {"id": case_id},
        {"$set": {"status": new_status, "public_status": new_public, "updated_at": utcnow()}},
    )

    sim_msg = notify_adapter.send_neutral_update("sms", "", case["reference_no"])
    ev = record_event(
        db,
        case_id,
        kind="status_corrected",
        visibility="public",
        payload={
            "from_status": old_status,
            "to_status": new_status,
            "public_status": new_public,
            "reason": reason.strip(),
            "notification": sim_msg,
        },
        actor=actor,
        claim_label="finding",
        summary=f"Status corrected {old_status} -> {new_status}: {reason.strip()}",
    )
    audit(
        db,
        actor,
        "case.status_corrected",
        "case",
        case_id,
        {"from": old_status, "to": new_status, "reason": reason.strip()},
    )
    return ev


def create_job(db: Database, kind: str, case_id: str | None, actor: Actor) -> dict[str, Any]:
    job_id = new_uuid()
    doc = {
        "_id": job_id,
        "id": job_id,
        "kind": kind,
        "case_id": case_id,
        "status": "queued",
        "created_by_id": actor.id,
        "result": None,
        "error": None,
        "created_at": utcnow(),
        "updated_at": utcnow(),
    }
    db["jobs"].insert_one(doc)
    return doc


def update_job(
    db: Database,
    job_id: str,
    status: str,
    *,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    db["jobs"].update_one(
        {"id": job_id},
        {"$set": {"status": status, "result": result, "error": error, "updated_at": utcnow()}},
    )


def _detect_page_count(data: bytes, mime_type: str, filename: str) -> int:
    if mime_type == "application/pdf" or filename.lower().endswith(".pdf"):
        try:
            import pymupdf as fitz

            with fitz.open(stream=data, filetype="pdf") as doc:
                return max(1, len(doc))
        except Exception:
            return 1
    return 1


def add_evidence(
    db: Database,
    case_id: str,
    file_bytes: bytes,
    filename: str,
    mime_type: str,
    actor: Actor,
    source: str = "officer_upload",
    provenance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    storage = get_storage()
    stored = storage.put_bytes(f"cases/{case_id}", filename, file_bytes, mime_type)
    page_count = _detect_page_count(file_bytes, mime_type, filename)

    ev_id = new_uuid()
    ev_doc = {
        "_id": ev_id,
        "id": ev_id,
        "case_id": case_id,
        "filename": filename,
        "mime_type": mime_type or "application/octet-stream",
        "storage_key": stored.storage_key,
        "sha256": stored.sha256,
        "size_bytes": stored.size_bytes,
        "uploaded_by_id": actor.id,
        "source": source,
        "provenance": provenance or {"uploaded_via": source},
        "quarantined": False,
        "quarantine_reason": None,
        "page_count": page_count,
        "created_at": utcnow(),
    }
    db["evidence"].insert_one(ev_doc)

    record_event(
        db,
        case_id,
        kind="evidence_uploaded",
        visibility="internal",
        payload={"evidence_id": ev_id, "filename": filename, "sha256": ev_doc["sha256"], "source": source},
        actor=actor,
        claim_label="system",
        summary=f"Evidence uploaded: {filename} (SHA-256: {ev_doc['sha256'][:12]}...)",
        evidence_id=ev_id,
    )
    audit(
        db,
        actor,
        "evidence.added",
        "evidence",
        ev_id,
        {"case_id": case_id, "filename": filename, "sha256": ev_doc["sha256"]},
    )
    return ev_doc


def record_event(
    db: Database,
    case_id: str,
    kind: str,
    visibility: str,
    payload: dict[str, Any],
    actor: Actor,
    claim_label: str = "system",
    summary: str = "",
    evidence_id: str | None = None,
    page: int | None = None,
    bbox: list[float] | None = None,
) -> dict[str, Any]:
    ev_id = new_uuid()
    doc = {
        "_id": ev_id,
        "id": ev_id,
        "case_id": case_id,
        "kind": kind,
        "visibility": visibility,
        "claim_label": claim_label,
        "summary": summary,
        "payload": payload,
        "actor_id": actor.id,
        "actor_role": actor.role,
        "evidence_id": evidence_id,
        "page": page,
        "bbox": bbox,
        "created_at": utcnow(),
    }
    db["events"].insert_one(doc)
    return doc


def create_suggestion(
    db: Database,
    case_id: str,
    kind: str,
    payload: dict[str, Any],
    source: str,
) -> dict[str, Any]:
    sug_id = new_uuid()
    doc = {
        "_id": sug_id,
        "id": sug_id,
        "case_id": case_id,
        "kind": kind,
        "payload": payload,
        "source": source,
        "status": "pending",
        "decided_by_id": None,
        "decision_note": None,
        "decided_at": None,
        "created_at": utcnow(),
    }
    db["suggestions"].insert_one(doc)
    audit(
        db,
        Actor(id=None, role="ai", username=source),
        "suggestion.created",
        "suggestion",
        sug_id,
        {"case_id": case_id, "kind": kind, "source": source},
    )
    return doc
