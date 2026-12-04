from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import Actor
from app.core.config import settings
from app.core.models import (
    Allegation,
    AuditEvent,
    Case,
    Event,
    Evidence,
    Party,
    Suggestion,
    SystemSetting,
    utcnow,
)
from app.core.state_machine import CaseStatus, PUBLIC_STATUS_MAP, validate_transition
from app.core.storage import get_storage


GENESIS_HASH = "0" * 64


def _iso_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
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


def is_ai_enabled(db: Session) -> bool:
    row = db.get(SystemSetting, "ai_enabled")
    if row is not None:
        return row.value.lower() == "true"
    return settings.ai_enabled


def set_ai_enabled(db: Session, enabled: bool, actor: Actor) -> bool:
    row = db.get(SystemSetting, "ai_enabled")
    val = "true" if enabled else "false"
    if row is None:
        row = SystemSetting(key="ai_enabled", value=val)
        db.add(row)
    else:
        row.value = val
    db.flush()
    audit(db, actor, "system.ai_toggle", "system_setting", "ai_enabled", {"ai_enabled": enabled})
    return enabled


def audit(
    db: Session,
    actor: Actor | dict[str, Any],
    action: str,
    entity_type: str,
    entity_id: str,
    payload: dict[str, Any] | None = None,
) -> AuditEvent:
    actor_id = actor["id"] if isinstance(actor, dict) else actor.id
    actor_role = actor["role"] if isinstance(actor, dict) else actor.role
    clean_payload = payload or {}

    last = db.scalar(select(AuditEvent).order_by(AuditEvent.seq.desc()).limit(1))
    seq = 1 if last is None else last.seq + 1
    prev_hash = GENESIS_HASH if last is None else last.hash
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
    row = AuditEvent(
        seq=seq,
        prev_hash=prev_hash,
        hash=digest,
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        payload=clean_payload,
        created_at=created_at,
    )
    db.add(row)
    db.flush()
    return row


def verify_audit_chain(db: Session) -> dict[str, Any]:
    rows = db.scalars(select(AuditEvent).order_by(AuditEvent.seq.asc())).all()
    expected_prev = GENESIS_HASH
    for idx, row in enumerate(rows, start=1):
        if row.seq != idx or row.prev_hash != expected_prev:
            return {
                "ok": False,
                "checked_count": len(rows),
                "first_broken_id": row.id,
                "first_broken_seq": row.seq,
                "reason": "Chain linkage mismatch (seq or prev_hash broken).",
            }
        recomputed = _compute_audit_hash(
            seq=row.seq,
            prev_hash=row.prev_hash,
            actor_id=row.actor_id,
            actor_role=row.actor_role,
            action=row.action,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            payload=row.payload or {},
            created_at=row.created_at,
        )
        if recomputed != row.hash:
            return {
                "ok": False,
                "checked_count": len(rows),
                "first_broken_id": row.id,
                "first_broken_seq": row.seq,
                "reason": "Row hash mismatch — content tampered after creation.",
            }
        expected_prev = row.hash

    return {
        "ok": True,
        "checked_count": len(rows),
        "first_broken_id": None,
        "first_broken_seq": None,
        "head_hash": expected_prev if rows else GENESIS_HASH,
    }


def _next_reference_no(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    count = db.scalar(select(func.count(Case.id))) or 0
    candidate = f"HKH-{year}-{count + 1:04d}"
    while db.scalar(select(Case.id).where(Case.reference_no == candidate)) is not None:
        count += 1
        candidate = f"HKH-{year}-{count + 1:04d}"
    return candidate


def create_case(db: Session, data: dict[str, Any], actor: Actor) -> Case:
    now = utcnow()
    initial_status = CaseStatus(data.get("status", CaseStatus.RECEIVED.value))
    ref_no = data.get("reference_no") or _next_reference_no(db)
    case = Case(
        reference_no=ref_no,
        title=data["title"],
        summary=data.get("summary", ""),
        status=initial_status.value,
        public_status=PUBLIC_STATUS_MAP[initial_status],
        category=data.get("category", "withholding_funds"),
        language=data.get("language", "sw"),
        intake_channel=data.get("intake_channel", "pwa_voice"),
        is_unlicensed_track=bool(data.get("is_unlicensed_track", False)),
        out_of_mandate_reason=data.get("out_of_mandate_reason"),
        accommodation_note=data.get("accommodation_note"),
        claimed_amount=Decimal(str(data.get("claimed_amount", "0.00"))),
        currency=data.get("currency", "KES"),
        incident_date=data.get("incident_date"),
        date_precision=data.get("date_precision", "exact"),
        owner_id=data.get("owner_id"),
        created_by_id=actor.id,
        next_action=data.get("next_action", "Registry completeness & LSK verification"),
        blocker=data.get("blocker", "None"),
        file_opening_due_at=now + timedelta(days=7),
        preliminary_inquiry_due_at=now + timedelta(days=30),
        tribunal_forward_due_at=now + timedelta(days=90),
    )
    db.add(case)
    db.flush()

    for party_data in data.get("parties", []):
        db.add(
            Party(
                case_id=case.id,
                role=party_data["role"],
                name=party_data["name"],
                phone=party_data.get("phone"),
                email=party_data.get("email"),
                national_id=party_data.get("national_id"),
                admission_no=party_data.get("admission_no"),
                firm_name=party_data.get("firm_name"),
                is_lsk_verified=party_data.get("is_lsk_verified"),
            )
        )

    for alleg in data.get("allegations", []):
        amt = alleg.get("claimed_amount")
        db.add(
            Allegation(
                case_id=case.id,
                category=alleg.get("category", case.category),
                summary=alleg["summary"],
                claimed_amount=Decimal(str(amt)) if amt is not None else None,
                currency=alleg.get("currency", "KES"),
                source_claim_label="allegation",
            )
        )

    record_event(
        db,
        case.id,
        kind="case_created",
        visibility="public",
        payload={"reference_no": case.reference_no, "status": case.status},
        actor=actor,
        claim_label="allegation",
        summary=f"Complaint {case.reference_no} opened ({case.public_status}).",
    )
    audit(
        db,
        actor,
        "case.created",
        "case",
        case.id,
        {"reference_no": case.reference_no, "status": case.status},
    )
    return case


def transition(
    db: Session,
    case_id: str,
    to_status: str | CaseStatus,
    actor: Actor,
    reason: str = "",
) -> Event:
    case = db.get(Case, case_id)
    if case is None:
        raise ValueError("Case not found.")

    rule = validate_transition(case.status, to_status, actor.role, reason)
    old_status = case.status
    case.status = rule.to_status.value
    case.public_status = PUBLIC_STATUS_MAP[rule.to_status]
    case.updated_at = utcnow()
    db.flush()

    ev = record_event(
        db,
        case.id,
        kind="status_transition",
        visibility="public",
        payload={
            "from_status": old_status,
            "to_status": case.status,
            "public_status": case.public_status,
            "reason": reason,
        },
        actor=actor,
        claim_label="system",
        summary=f"Status changed {old_status} -> {case.status}" + (f": {reason}" if reason else ""),
    )
    audit(
        db,
        actor,
        "case.transition",
        "case",
        case.id,
        {"from": old_status, "to": case.status, "reason": reason},
    )
    return ev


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
    db: Session,
    case_id: str,
    file_bytes: bytes,
    filename: str,
    mime_type: str,
    actor: Actor,
    source: str = "officer_upload",
    provenance: dict[str, Any] | None = None,
) -> Evidence:
    storage = get_storage()
    stored = storage.put_bytes(f"cases/{case_id}", filename, file_bytes, mime_type)
    page_count = _detect_page_count(file_bytes, mime_type, filename)

    ev = Evidence(
        case_id=case_id,
        filename=filename,
        mime_type=mime_type or "application/octet-stream",
        storage_key=stored.storage_key,
        sha256=stored.sha256,
        size_bytes=stored.size_bytes,
        uploaded_by_id=actor.id,
        source=source,
        provenance=provenance or {"uploaded_via": source},
        page_count=page_count,
    )
    db.add(ev)
    db.flush()

    record_event(
        db,
        case_id,
        kind="evidence_uploaded",
        visibility="internal",
        payload={"evidence_id": ev.id, "filename": filename, "sha256": ev.sha256, "source": source},
        actor=actor,
        claim_label="system",
        summary=f"Evidence uploaded: {filename} (SHA-256: {ev.sha256[:12]}...)",
        evidence_id=ev.id,
    )
    audit(
        db,
        actor,
        "evidence.added",
        "evidence",
        ev.id,
        {"case_id": case_id, "filename": filename, "sha256": ev.sha256},
    )
    return ev


def record_event(
    db: Session,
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
) -> Event:
    ev = Event(
        case_id=case_id,
        kind=kind,
        visibility=visibility,
        claim_label=claim_label,
        summary=summary,
        payload=payload,
        actor_id=actor.id,
        actor_role=actor.role,
        evidence_id=evidence_id,
        page=page,
        bbox=bbox,
    )
    db.add(ev)
    db.flush()
    return ev


def create_suggestion(
    db: Session,
    case_id: str,
    kind: str,
    payload: dict[str, Any],
    source: str,
) -> Suggestion:
    suggestion = Suggestion(
        case_id=case_id,
        kind=kind,
        payload=payload,
        source=source,
        status="pending",
    )
    db.add(suggestion)
    db.flush()
    audit(
        db,
        Actor(id=None, role="ai", username=source),
        "suggestion.created",
        "suggestion",
        suggestion.id,
        {"case_id": case_id, "kind": kind, "source": source},
    )
    return suggestion
