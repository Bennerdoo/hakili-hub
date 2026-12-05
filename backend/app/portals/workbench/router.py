from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import io
import json
from pathlib import Path
import zipfile
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel
from pymongo.database import Database

from ai.evidence.extractor import extract_document_facts
from ai.evidence.integrity import check_evidence_integrity
from ai.super_agents.workbench_agent import workbench_super_agent
from ai.triage.classifier import propose_triage
from ai.workbench_drafting.drafter import (
    build_chronology_draft,
    build_draft_s106b_certificate,
    build_referral_summary_draft,
)
from app.core.adapters import adt_adapter, lsk_adapter
from app.core.auth import Actor, assert_case_access, require_roles
from app.core.db import get_db
from app.core.models import UserAccount, new_uuid, to_decimal, to_money_str, utcnow
from app.core.services import (
    add_evidence,
    audit,
    correct_status,
    create_suggestion,
    is_ai_enabled,
    record_event,
    transition,
)
from app.core.state_machine import CaseStatus, TransitionError, get_allowed_next_statuses
from app.core.storage import get_storage
from app.portals.workbench.reconciliation import compute_reconciliation


router = APIRouter(prefix="/api/workbench", tags=["workbench"])

WORKBENCH_ROLES = ("registry", "counsel", "ihadr_officer", "prosecutor", "admin")
MAX_EVIDENCE_BYTES = 15 * 1024 * 1024  # 15 MB
ALLOWED_EVIDENCE_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".webm", ".mp3", ".wav", ".ogg", ".txt"}
ALLOWED_EVIDENCE_MIMES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "audio/webm",
    "audio/mpeg",
    "audio/wav",
    "audio/ogg",
    "text/plain",
    "application/octet-stream",
}


class LskLookupRequest(BaseModel):
    admission_no: str | None = None
    name: str | None = None


class LinkDuplicateRequest(BaseModel):
    duplicate_of_id: str


class AssignOfficerRequest(BaseModel):
    officer_id: str


class AccountabilityUpdateRequest(BaseModel):
    owner_id: str | None = None
    next_action: str
    blocker: str = "None"


class TransitionRequest(BaseModel):
    to_status: str
    reason: str = ""


class SuggestionDecisionRequest(BaseModel):
    status: str  # accepted | overridden | rejected
    decision_note: str = ""
    override_category: str | None = None


class FactReviewRequest(BaseModel):
    decision: str  # accepted | corrected | rejected
    corrected_value: str | None = None
    corrected_amount: str | None = None
    entry_type: str | None = None  # received | paid_to_client | documented_fee


class ManualFinancialEntryRequest(BaseModel):
    entry_type: str
    amount: str
    description: str
    reference_code: str | None = None
    evidence_id: str | None = None
    page: int = 1


class ObligationInput(BaseModel):
    sequence_no: int
    amount_due: str
    description: str
    due_at: datetime


class CreateSettlementRequest(BaseModel):
    total_agreed: str
    terms_summary: str
    non_financial_terms: str | None = None
    obligations: list[ObligationInput]


class VerifyPaymentRequest(BaseModel):
    amount_verified: str
    reference_code: str
    evidence_id: str | None = None
    notes: str = ""


class ApproveReferralRequest(BaseModel):
    target_body: str = "ADT"
    chronology_draft: str
    summary_draft: str
    reason: str = "Officer approved referral to Advocates Disciplinary Tribunal"


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _compute_clocks(case: dict[str, Any]) -> list[dict[str, Any]]:
    now = datetime.now(timezone.utc)

    def _clock(label: str, target_days: int, due: datetime) -> dict[str, Any]:
        due_utc = _ensure_utc(due)
        remaining_days = (due_utc - now).days
        return {
            "label": label,
            "target_days": target_days,
            "clock_type": "service_charter_target",
            "disclaimer": "Service-charter target (not a statutory limit)",
            "due_at": due_utc.isoformat(),
            "days_remaining": remaining_days,
            "overdue": remaining_days < 0 and case["status"] not in {CaseStatus.CLOSED_RESOLVED.value, CaseStatus.REFERRED_TO_ADT.value},
        }

    return [
        _clock("File Opening", 7, case["file_opening_due_at"]),
        _clock("Preliminary Inquiry", 30, case["preliminary_inquiry_due_at"]),
        _clock("Forward to Tribunal", 90, case["tribunal_forward_due_at"]),
    ]


def _case_summary_dict(case: dict[str, Any], db: Database) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    created = _ensure_utc(case["created_at"])
    parties = list(db["parties"].find({"case_id": case["id"]}))
    owner = db["users"].find_one({"id": case.get("owner_id")}) if case.get("owner_id") else None
    return {
        "id": case["id"],
        "reference_no": case["reference_no"],
        "title": case["title"],
        "summary": case.get("summary", ""),
        "status": case["status"],
        "public_status": case["public_status"],
        "category": case["category"],
        "language": case["language"],
        "is_unlicensed_track": bool(case.get("is_unlicensed_track", False)),
        "out_of_mandate_reason": case.get("out_of_mandate_reason"),
        "accommodation_note": case.get("accommodation_note"),
        "claimed_amount": to_money_str(case.get("claimed_amount")),
        "currency": case.get("currency", "KES"),
        "duplicate_of_id": case.get("duplicate_of_id"),
        "owner_id": case.get("owner_id"),
        "owner_name": owner["full_name"] if owner else None,
        "next_action": case["next_action"],
        "blocker": case["blocker"],
        "age_days": max(0, (now - created).days),
        "clocks": _compute_clocks(case),
        "parties": [
            {
                "id": p["id"],
                "role": p["role"],
                "name": p["name"],
                "admission_no": p.get("admission_no"),
                "firm_name": p.get("firm_name"),
                "is_lsk_verified": p.get("is_lsk_verified"),
            }
            for p in parties
        ],
        "created_at": created.isoformat(),
    }


@router.get("/officers")
def list_assignable_officers(
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    officers = list(
        db["users"]
        .find({"role": {"$in": ["counsel", "ihadr_officer", "prosecutor"]}, "is_active": True})
        .sort("full_name", 1)
    )
    return [
        {
            "id": o["id"],
            "username": o["username"],
            "full_name": o["full_name"],
            "role": o["role"],
            "firm_affiliation": o.get("firm_affiliation"),
        }
        for o in officers
    ]


@router.get("/queue")
def list_workbench_queue(
    status_filter: str | None = None,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    query: dict[str, Any] = {}
    if user.role in {"counsel", "ihadr_officer", "prosecutor"}:
        query["owner_id"] = user.id
    if status_filter:
        query["status"] = status_filter
    cases = list(db["cases"].find(query).sort("reference_no", 1))
    return [_case_summary_dict(c, db) for c in cases]


@router.get("/cases/{case_id}")
def get_case_portrait(
    case_id: str,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db)

    allegations = list(db["allegations"].find({"case_id": case["id"]}))
    evidences = list(db["evidence"].find({"case_id": case["id"]}).sort("created_at", 1))
    facts = list(db["extracted_facts"].find({"case_id": case["id"]}).sort("created_at", 1))
    events = list(db["events"].find({"case_id": case["id"]}).sort("created_at", 1))
    suggestions = list(db["suggestions"].find({"case_id": case["id"]}).sort("created_at", 1))
    conflicts = list(db["conflict_declarations"].find({"case_id": case["id"]}).sort("declared_at", -1))
    adv_responses = list(db["advocate_responses"].find({"case_id": case["id"]}))
    settlement = db["settlements"].find_one({"case_id": case["id"]}, sort=[("created_at", -1)])
    obligations = (
        list(db["obligations"].find({"settlement_id": settlement["id"]}).sort("sequence_no", 1))
        if settlement
        else []
    )
    verifications = list(db["payment_verifications"].find({"case_id": case["id"]}))
    referrals = list(db["referrals"].find({"case_id": case["id"]}).sort("created_at", -1))

    non_quarantined_names = [e["filename"] for e in evidences if not e.get("quarantined")]
    evidence_matrix = [
        {
            "allegation": a["summary"],
            "category": a["category"],
            "claimed_amount": to_money_str(a["claimed_amount"]) if a.get("claimed_amount") is not None else None,
            "evidence_available": non_quarantined_names,
            "evidence_missing": [] if non_quarantined_names else ["Supporting financial documentation"],
        }
        for a in allegations
    ]
    if not evidence_matrix:
        evidence_matrix.append(
            {
                "allegation": case.get("summary") or case["title"],
                "category": case["category"],
                "claimed_amount": to_money_str(case.get("claimed_amount")),
                "evidence_available": non_quarantined_names,
                "evidence_missing": [] if non_quarantined_names else ["Supporting financial documentation"],
            }
        )

    return {
        "case": _case_summary_dict(case, db),
        "allowed_next_statuses": get_allowed_next_statuses(case["status"], user.role),
        "evidence_matrix": evidence_matrix,
        "evidence": [
            {
                "id": e["id"],
                "filename": e["filename"],
                "mime_type": e["mime_type"],
                "sha256": e["sha256"],
                "size_bytes": e["size_bytes"],
                "source": e["source"],
                "quarantined": bool(e.get("quarantined", False)),
                "quarantine_reason": e.get("quarantine_reason"),
                "page_count": e.get("page_count", 1),
                "created_at": _ensure_utc(e["created_at"]).isoformat(),
            }
            for e in evidences
        ],
        "extracted_facts": [
            {
                "id": f["id"],
                "evidence_id": f["evidence_id"],
                "fact_type": f["fact_type"],
                "label": f["label"],
                "value": f["value"],
                "amount_decimal": to_money_str(f["amount_decimal"]) if f.get("amount_decimal") is not None else None,
                "currency": f.get("currency", "KES"),
                "page": f.get("page", 1),
                "bbox": f.get("bbox", [0.0, 0.0, 1.0, 0.1]),
                "confidence": f.get("confidence", 0.95),
                "model_version": f.get("model_version", "pymupdf-rules-v1"),
                "review_status": f.get("review_status", "pending"),
            }
            for f in facts
        ],
        "reconciliation": compute_reconciliation(db, case["id"]),
        "events": [
            {
                "id": ev["id"],
                "kind": ev["kind"],
                "visibility": ev["visibility"],
                "claim_label": ev["claim_label"],
                "summary": ev.get("summary", ""),
                "payload": ev.get("payload", {}),
                "actor_role": ev.get("actor_role", "system"),
                "evidence_id": ev.get("evidence_id"),
                "page": ev.get("page"),
                "bbox": ev.get("bbox"),
                "created_at": _ensure_utc(ev["created_at"]).isoformat(),
            }
            for ev in events
        ],
        "suggestions": [
            {
                "id": s["id"],
                "kind": s["kind"],
                "payload": s.get("payload", {}),
                "source": s["source"],
                "status": s["status"],
                "decision_note": s.get("decision_note"),
                "created_at": _ensure_utc(s["created_at"]).isoformat(),
            }
            for s in suggestions
        ],
        "conflicts": [
            {
                "id": c["id"],
                "officer_id": c["officer_id"],
                "conflict_detected": c["conflict_detected"],
                "reason": c["reason"],
                "outcome": c["outcome"],
                "declared_at": _ensure_utc(c["declared_at"]).isoformat(),
            }
            for c in conflicts
        ],
        "advocate_responses": [
            {
                "id": ar["id"],
                "summary": ar["summary"],
                "claimed_deductions": to_money_str(ar.get("claimed_deductions")),
                "currency": ar.get("currency", "KES"),
                "submission_receipt": ar["submission_receipt"],
                "submitted_at": _ensure_utc(ar["submitted_at"]).isoformat(),
            }
            for ar in adv_responses
        ],
        "settlement": (
            {
                "id": settlement["id"],
                "total_agreed": to_money_str(settlement["total_agreed"]),
                "currency": settlement.get("currency", "KES"),
                "terms_summary": settlement["terms_summary"],
                "non_financial_terms": settlement.get("non_financial_terms"),
                "status": settlement["status"],
                "obligations": [
                    {
                        "id": o["id"],
                        "sequence_no": o["sequence_no"],
                        "obligation_type": o.get("obligation_type", "instalment"),
                        "amount_due": to_money_str(o["amount_due"]) if o.get("amount_due") is not None else None,
                        "currency": o.get("currency", "KES"),
                        "description": o["description"],
                        "due_at": _ensure_utc(o["due_at"]).isoformat(),
                        "status": o["status"],
                    }
                    for o in obligations
                ],
                "verifications": [
                    {
                        "id": v["id"],
                        "obligation_id": v["obligation_id"],
                        "amount_verified": to_money_str(v["amount_verified"]),
                        "reference_code": v["reference_code"],
                        "verified_at": _ensure_utc(v["verified_at"]).isoformat(),
                        "notes": v.get("notes"),
                    }
                    for v in verifications
                ],
            }
            if settlement
            else None
        ),
        "referrals": [
            {
                "id": r["id"],
                "target_body": r["target_body"],
                "chronology_draft": r.get("chronology_draft", ""),
                "summary_draft": r.get("summary_draft", ""),
                "s106b_draft": r.get("s106b_draft", ""),
                "bundle_sha256": r.get("bundle_sha256"),
                "has_bundle": bool(r.get("bundle_storage_key")),
                "adt_receipt": r.get("adt_receipt", {}),
                "approved_at": _ensure_utc(r["approved_at"]).isoformat() if r.get("approved_at") else None,
            }
            for r in referrals
        ],
    }


@router.post("/cases/{case_id}/lsk-lookup")
def run_lsk_lookup(
    case_id: str,
    body: LskLookupRequest,
    user: UserAccount = Depends(require_roles("registry", "counsel", "admin")),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    result = lsk_adapter.lookup(body.admission_no, body.name).to_dict()
    adv_party = db["parties"].find_one(
        {"case_id": case["id"], "role": {"$in": ["respondent_advocate", "unlicensed_practitioner"]}}
    )
    if adv_party:
        updates: dict[str, Any] = {"is_lsk_verified": bool(result["found"])}
        if result["found"]:
            updates["name"] = result["name"] or adv_party["name"]
            updates["firm_name"] = result["firm_name"]
        db["parties"].update_one({"id": adv_party["id"]}, {"$set": updates})
    if not result["found"]:
        db["cases"].update_one({"id": case["id"]}, {"$set": {"is_unlicensed_track": True}})

    actor = Actor(id=user.id, role=user.role, username=user.username)
    record_event(
        db,
        case["id"],
        kind="lsk_lookup",
        visibility="internal",
        payload=result,
        actor=actor,
        claim_label="system",
        summary=f"Simulated LSK lookup for '{result['admission_no']}': found={result['found']}",
    )
    audit(db, actor, "case.lsk_lookup", "case", case["id"], result)
    return result


@router.post("/cases/{case_id}/link-duplicate")
def link_duplicate(
    case_id: str,
    body: LinkDuplicateRequest,
    user: UserAccount = Depends(require_roles("registry", "counsel", "admin")),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    target = db["cases"].find_one({"id": body.duplicate_of_id})
    if case is None or target is None or case["id"] == target["id"]:
        raise HTTPException(status_code=400, detail="Invalid duplicate target case.")
    assert_case_access(user, case, db, write=True)

    db["cases"].update_one({"id": case["id"]}, {"$set": {"duplicate_of_id": target["id"]}})
    actor = Actor(id=user.id, role=user.role, username=user.username)
    record_event(
        db,
        case["id"],
        kind="duplicate_linked",
        visibility="internal",
        payload={"duplicate_of_id": target["id"], "duplicate_of_ref": target["reference_no"]},
        actor=actor,
        claim_label="system",
        summary=f"Non-destructive duplicate link recorded -> {target['reference_no']}",
    )
    audit(db, actor, "case.link_duplicate", "case", case["id"], {"duplicate_of_id": target["id"]})
    return {"case_id": case["id"], "duplicate_of_id": target["id"], "duplicate_of_ref": target["reference_no"]}


@router.post("/cases/{case_id}/assign")
def assign_officer(
    case_id: str,
    body: AssignOfficerRequest,
    user: UserAccount = Depends(require_roles("registry", "admin")),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    officer = db["users"].find_one({"id": body.officer_id})
    if case is None or officer is None:
        raise HTTPException(status_code=404, detail="Case or officer not found.")
    if officer["role"] not in {"counsel", "ihadr_officer", "prosecutor"}:
        raise HTTPException(status_code=400, detail="Assignee must be an investigating/prosecuting officer.")

    actor = Actor(id=user.id, role=user.role, username=user.username)
    parties = list(db["parties"].find({"case_id": case["id"]}))
    respondent_firms = {
        (p.get("firm_name") or "").strip().lower()
        for p in parties
        if p.get("firm_name")
    }
    officer_firm = (officer.get("firm_affiliation") or "").strip().lower()
    conflict = bool(officer_firm and officer_firm in respondent_firms)

    if conflict:
        reason = (
            f"Conflict-of-interest firewall blocked assignment to {officer['full_name']}: "
            f"officer affiliation '{officer.get('firm_affiliation')}' matches respondent advocate's firm."
        )
        cd_id = new_uuid()
        db["conflict_declarations"].insert_one(
            {
                "_id": cd_id,
                "id": cd_id,
                "case_id": case["id"],
                "officer_id": officer["id"],
                "conflict_detected": True,
                "reason": reason,
                "outcome": "blocked",
                "declared_at": utcnow(),
            }
        )
        record_event(
            db,
            case["id"],
            kind="conflict_blocked",
            visibility="internal",
            payload={"officer_id": officer["id"], "officer_name": officer["full_name"]},
            actor=actor,
            claim_label="system",
            summary=reason,
        )
        audit(db, actor, "case.assignment_blocked_conflict", "case", case["id"], {"officer_id": officer["id"]})
        raise HTTPException(status_code=409, detail=reason)

    cd_id = new_uuid()
    db["conflict_declarations"].insert_one(
        {
            "_id": cd_id,
            "id": cd_id,
            "case_id": case["id"],
            "officer_id": officer["id"],
            "conflict_detected": False,
            "reason": f"No conflict detected for {officer['full_name']} ({officer.get('firm_affiliation') or 'Independent'}).",
            "outcome": "cleared",
            "declared_at": utcnow(),
        }
    )
    db["cases"].update_one(
        {"id": case["id"]},
        {"$set": {"owner_id": officer["id"], "next_action": "Conduct preliminary inquiry & review evidence"}},
    )
    if case["status"] == CaseStatus.RECEIVED.value:
        transition(db, case["id"], CaseStatus.REGISTERED, actor, "Registry completeness verified")
        transition(db, case["id"], CaseStatus.ASSIGNED_INVESTIGATION, actor, f"Assigned to {officer['full_name']}")
    elif case["status"] in {CaseStatus.REGISTERED.value, CaseStatus.INCOMPLETE_INFO.value}:
        transition(db, case["id"], CaseStatus.ASSIGNED_INVESTIGATION, actor, f"Assigned to {officer['full_name']}")
    else:
        audit(db, actor, "case.assigned", "case", case["id"], {"officer_id": officer["id"]})

    updated = db["cases"].find_one({"id": case["id"]})
    return {
        "case_id": case["id"],
        "owner_id": officer["id"],
        "owner_name": officer["full_name"],
        "status": updated["status"] if updated else case["status"],
    }


@router.get("/cases/{case_id}/related-matters")
def get_related_matters(
    case_id: str,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db)

    adv_parties = list(db["parties"].find({"case_id": case["id"], "role": "respondent_advocate"}))
    adm_nos = [p["admission_no"] for p in adv_parties if p.get("admission_no")]
    firms = [p["firm_name"] for p in adv_parties if p.get("firm_name")]

    pending_matters: list[dict[str, Any]] = []
    determined_matters: list[dict[str, Any]] = []

    or_clauses: list[dict[str, Any]] = []
    if adm_nos:
        or_clauses.append({"admission_no": {"$in": adm_nos}})
    if firms:
        or_clauses.append({"firm_name": {"$in": firms}})

    if or_clauses:
        other_parties = list(db["parties"].find({"case_id": {"$ne": case["id"]}, "$or": or_clauses}))
        seen_case_ids: set[str] = set()
        for op in other_parties:
            cid = op["case_id"]
            if cid in seen_case_ids:
                continue
            seen_case_ids.add(cid)
            other_case = db["cases"].find_one({"id": cid})
            if other_case is None:
                continue
            item = {
                "case_id": other_case["id"],
                "reference_no": other_case["reference_no"],
                "title": other_case["title"],
                "status": other_case["status"],
                "category": other_case["category"],
            }
            if other_case["status"] in {CaseStatus.CLOSED_RESOLVED.value, CaseStatus.OUT_OF_MANDATE_REDIRECTED.value}:
                item["matter_label"] = "Determined matter"
                determined_matters.append(item)
            else:
                item["matter_label"] = "Pending allegation (not a finding)"
                pending_matters.append(item)

    return {
        "officer_only_notice": "Visible to assigned staff only. Pending allegations must never be treated as findings.",
        "pending_matters": pending_matters,
        "determined_matters": determined_matters,
    }


@router.patch("/cases/{case_id}/accountability")
def update_accountability(
    case_id: str,
    body: AccountabilityUpdateRequest,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)
    if not body.next_action.strip():
        raise HTTPException(status_code=400, detail="Every open case must have a non-empty next_action.")

    updates: dict[str, Any] = {
        "next_action": body.next_action.strip(),
        "blocker": body.blocker.strip() or "None",
        "updated_at": utcnow(),
    }
    if body.owner_id is not None:
        updates["owner_id"] = body.owner_id
    db["cases"].update_one({"id": case["id"]}, {"$set": updates})
    updated = db["cases"].find_one({"id": case["id"]})
    actor = Actor(id=user.id, role=user.role, username=user.username)
    audit(
        db,
        actor,
        "case.accountability_updated",
        "case",
        case["id"],
        {"owner_id": updated.get("owner_id"), "next_action": updated["next_action"], "blocker": updated["blocker"]},
    )
    return _case_summary_dict(updated, db)


@router.post("/cases/{case_id}/transition")
def transition_case_endpoint(
    case_id: str,
    body: TransitionRequest,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)
    actor = Actor(id=user.id, role=user.role, username=user.username)
    try:
        transition(db, case["id"], body.to_status, actor, body.reason)
    except (TransitionError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    updated = db["cases"].find_one({"id": case["id"]})
    return _case_summary_dict(updated, db)


@router.post("/cases/{case_id}/correct-status")
def correct_case_status_endpoint(
    case_id: str,
    body: TransitionRequest,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)
    actor = Actor(id=user.id, role=user.role, username=user.username)
    try:
        correct_status(db, case["id"], body.to_status, actor, body.reason)
    except (TransitionError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    updated = db["cases"].find_one({"id": case["id"]})
    return _case_summary_dict(updated, db)


@router.post("/cases/{case_id}/triage/run")
def run_triage_endpoint(
    case_id: str,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    ai_on = is_ai_enabled(db)
    ev_count = db["evidence"].count_documents({"case_id": case["id"]})
    has_adm = db["parties"].find_one({"case_id": case["id"], "admission_no": {"$ne": None}}) is not None
    proposal = propose_triage(
        title=case["title"],
        summary=case.get("summary", ""),
        evidence_count=ev_count,
        has_admission_no=has_adm,
        ai_enabled=ai_on,
    )
    if not ai_on:
        return {"suggestion": None, "proposal": proposal}

    sug = create_suggestion(db, case["id"], "triage", proposal, "triage_assistant")
    return {"suggestion_id": sug["id"], "proposal": proposal}


@router.post("/cases/{case_id}/super-agent/run")
def run_workbench_super_agent(
    case_id: str,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    ai_on = is_ai_enabled(db)
    parties = list(db["parties"].find({"case_id": case["id"]}))
    evidences = list(db["evidence"].find({"case_id": case["id"]}))
    facts = list(db["extracted_facts"].find({"case_id": case["id"]}))
    flags = list(db["suggestions"].find({"case_id": case["id"], "kind": "integrity_flag"}))
    settlement = db["settlements"].find_one({"case_id": case["id"]})
    obligations = list(db["obligations"].find({"settlement_id": settlement["id"]})) if settlement else []
    reconcil = compute_reconciliation(db, case["id"])

    result = workbench_super_agent.run(
        case={
            "id": case["id"],
            "reference_no": case["reference_no"],
            "title": case["title"],
            "summary": case.get("summary", ""),
            "has_admission_no": any(p.get("admission_no") for p in parties),
        },
        evidence=[{"id": e["id"], "filename": e["filename"], "quarantined": bool(e.get("quarantined"))} for e in evidences],
        extracted_facts=[{"id": f["id"], "review_status": f["review_status"]} for f in facts],
        integrity_flags=[f.get("payload", {}) for f in flags],
        reconciliation=reconcil,
        settlement=(
            {"status": settlement["status"], "obligations": [{"sequence_no": o["sequence_no"], "status": o["status"]} for o in obligations]}
            if settlement
            else None
        ),
        clocks=_compute_clocks(case),
        party_names=[p["name"] for p in parties],
        ai_enabled=ai_on,
    )
    payload = result.to_dict()
    if not ai_on:
        return {"suggestion_id": None, **payload}

    sug = create_suggestion(db, case["id"], "super_agent_brief", payload, workbench_super_agent.name)
    actor = Actor(id=user.id, role=user.role, username=user.username)
    record_event(
        db,
        case["id"],
        kind="super_agent_brief_generated",
        visibility="internal",
        payload={"suggestion_id": sug["id"], "provider_used": result.provider_used},
        actor=actor,
        claim_label="system",
        summary=f"Case Super Agent brief generated via {result.provider_used} (proposal only).",
    )
    return {"suggestion_id": sug["id"], **payload}


@router.post("/suggestions/{suggestion_id}/decide")
def decide_suggestion(
    suggestion_id: str,
    body: SuggestionDecisionRequest,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    sug = db["suggestions"].find_one({"id": suggestion_id})
    if sug is None:
        raise HTTPException(status_code=404, detail="Suggestion not found.")
    case = db["cases"].find_one({"id": sug["case_id"]})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    if body.status not in {"accepted", "overridden", "rejected"}:
        raise HTTPException(status_code=400, detail="Decision status must be accepted, overridden, or rejected.")

    db["suggestions"].update_one(
        {"id": sug["id"]},
        {
            "$set": {
                "status": body.status,
                "decision_note": body.decision_note,
                "decided_by_id": user.id,
                "decided_at": utcnow(),
            }
        },
    )

    if sug["kind"] == "triage":
        if body.status == "accepted":
            cats = (sug.get("payload") or {}).get("proposed_categories") or []
            if cats:
                db["cases"].update_one({"id": case["id"]}, {"$set": {"category": cats[0]}})
        elif body.status == "overridden" and body.override_category:
            db["cases"].update_one({"id": case["id"]}, {"$set": {"category": body.override_category}})

    actor = Actor(id=user.id, role=user.role, username=user.username)
    record_event(
        db,
        case["id"],
        kind="suggestion_decided",
        visibility="internal",
        payload={"suggestion_id": sug["id"], "kind": sug["kind"], "status": body.status, "note": body.decision_note},
        actor=actor,
        claim_label="finding" if body.status == "accepted" else "system",
        summary=f"Officer {body.status} AI {sug['kind']} suggestion" + (f" ({body.decision_note})" if body.decision_note else ""),
    )
    audit(db, actor, "suggestion.decided", "suggestion", sug["id"], {"status": body.status, "note": body.decision_note})
    return {"id": sug["id"], "status": body.status, "decision_note": body.decision_note}


@router.post("/cases/{case_id}/evidence")
async def upload_evidence(
    case_id: str,
    file: UploadFile = File(...),
    source: str = Form("officer_upload"),
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    file_bytes = await file.read()
    if len(file_bytes) > MAX_EVIDENCE_BYTES:
        raise HTTPException(status_code=413, detail="Evidence file exceeds 15 MB limit.")
    filename = file.filename or "upload.bin"
    ext = Path(filename).suffix.lower()
    mime_type = (file.content_type or "application/octet-stream").split(";")[0].strip().lower()
    if ext not in ALLOWED_EVIDENCE_EXTS and mime_type not in ALLOWED_EVIDENCE_MIMES:
        raise HTTPException(status_code=415, detail=f"Unsupported evidence file type: {ext or mime_type}")
    if ext and ext not in ALLOWED_EVIDENCE_EXTS:
        raise HTTPException(status_code=415, detail=f"Unsupported evidence extension: {ext}")
    actor = Actor(id=user.id, role=user.role, username=user.username)

    existing_evs = [
        {"id": e["id"], "filename": e["filename"], "sha256": e["sha256"]}
        for e in db["evidence"].find({"case_id": case["id"]})
    ]
    existing_facts = [
        {"id": f["id"], "evidence_id": f["evidence_id"], "fact_type": f["fact_type"], "value": f["value"]}
        for f in db["extracted_facts"].find({"case_id": case["id"]})
    ]

    ev = add_evidence(db, case["id"], file_bytes, filename, mime_type, actor, source=source)

    ai_on = is_ai_enabled(db)
    extraction = extract_document_facts(file_bytes, filename, mime_type, ai_enabled=ai_on)
    db["evidence"].update_one({"id": ev["id"]}, {"$set": {"page_count": extraction.page_count}})

    if extraction.quarantined:
        db["evidence"].update_one(
            {"id": ev["id"]},
            {"$set": {"quarantined": True, "quarantine_reason": extraction.quarantine_reason}},
        )
        record_event(
            db,
            case["id"],
            kind="evidence_quarantined",
            visibility="internal",
            payload={"evidence_id": ev["id"], "filename": filename, "reason": extraction.quarantine_reason},
            actor=actor,
            claim_label="system",
            summary=f"QUARANTINED {filename}: {extraction.quarantine_reason}",
            evidence_id=ev["id"],
        )
        audit(
            db,
            actor,
            "evidence.quarantined_prompt_injection",
            "evidence",
            ev["id"],
            {"case_id": case["id"], "filename": filename, "reason": extraction.quarantine_reason},
        )
        return {
            "evidence_id": ev["id"],
            "filename": ev["filename"],
            "sha256": ev["sha256"],
            "quarantined": True,
            "quarantine_reason": extraction.quarantine_reason,
            "facts_extracted": 0,
            "integrity_flags": [],
        }

    created_facts_dicts: list[dict[str, Any]] = []
    for cand in extraction.facts:
        ef_id = new_uuid()
        ef_doc = {
            "_id": ef_id,
            "id": ef_id,
            "case_id": case["id"],
            "evidence_id": ev["id"],
            "fact_type": cand.fact_type,
            "label": cand.label,
            "value": cand.value,
            "amount_decimal": to_money_str(cand.amount_decimal) if cand.amount_decimal is not None else None,
            "currency": cand.currency,
            "date_precision": cand.date_precision,
            "page": cand.page,
            "bbox": cand.bbox,
            "confidence": cand.confidence,
            "model_version": extraction.model_version,
            "review_status": "pending",
            "reviewer_id": None,
            "reviewed_at": None,
            "created_at": utcnow(),
        }
        db["extracted_facts"].insert_one(ef_doc)
        created_facts_dicts.append(
            {
                "id": ef_id,
                "evidence_id": ev["id"],
                "fact_type": cand.fact_type,
                "value": cand.value,
                "amount_decimal": cand.amount_decimal,
                "suggested_entry_type": cand.suggested_entry_type,
            }
        )

    flags = check_evidence_integrity(
        case_claimed_amount=to_decimal(case.get("claimed_amount")),
        new_evidence_id=ev["id"],
        new_filename=ev["filename"],
        new_sha256=ev["sha256"],
        new_facts=created_facts_dicts,
        existing_evidence=existing_evs,
        existing_facts=existing_facts,
    )
    for flag in flags:
        create_suggestion(db, case["id"], "integrity_flag", flag, "integrity_checker")

    return {
        "evidence_id": ev["id"],
        "filename": ev["filename"],
        "sha256": ev["sha256"],
        "quarantined": False,
        "ai_skipped": extraction.ai_skipped,
        "facts_extracted": len(created_facts_dicts),
        "integrity_flags": flags,
    }


@router.get("/evidence/{evidence_id}/page/{page_num}.png")
def render_evidence_page(
    evidence_id: str,
    page_num: int,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    ev = db["evidence"].find_one({"id": evidence_id})
    if ev is None:
        raise HTTPException(status_code=404, detail="Evidence not found.")
    case = db["cases"].find_one({"id": ev["case_id"]})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db)

    data = get_storage().get_bytes(ev["storage_key"])
    if ev["mime_type"] == "application/pdf" or ev["filename"].lower().endswith(".pdf"):
        import pymupdf as fitz

        with fitz.open(stream=data, filetype="pdf") as doc:
            idx = max(0, min(len(doc) - 1, page_num - 1))
            pix = doc[idx].get_pixmap(dpi=144)
            png_bytes = pix.tobytes("png")
        return Response(content=png_bytes, media_type="image/png")

    if ev["mime_type"].startswith("image/"):
        return Response(content=data, media_type=ev["mime_type"])

    raise HTTPException(status_code=415, detail="Preview rendering supported for PDF and image files only.")


@router.get("/evidence/{evidence_id}/download")
def download_raw_evidence(
    evidence_id: str,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    ev = db["evidence"].find_one({"id": evidence_id})
    if ev is None:
        raise HTTPException(status_code=404, detail="Evidence not found.")
    case = db["cases"].find_one({"id": ev["case_id"]})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db)

    data = get_storage().get_bytes(ev["storage_key"])
    return Response(
        content=data,
        media_type=ev.get("mime_type") or "application/octet-stream",
        headers={
            "Content-Disposition": f'inline; filename="{ev["filename"]}"',
            "X-Content-SHA256": ev["sha256"],
        },
    )


@router.post("/extracted-facts/{fact_id}/review")
def review_extracted_fact(
    fact_id: str,
    body: FactReviewRequest,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    ef = db["extracted_facts"].find_one({"id": fact_id})
    if ef is None:
        raise HTTPException(status_code=404, detail="Extracted fact not found.")
    case = db["cases"].find_one({"id": ef["case_id"]})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    if body.decision not in {"accepted", "corrected", "rejected"}:
        raise HTTPException(status_code=400, detail="Decision must be accepted, corrected, or rejected.")

    updates: dict[str, Any] = {
        "review_status": body.decision,
        "reviewer_id": user.id,
        "reviewed_at": utcnow(),
    }
    if body.corrected_value is not None:
        updates["value"] = body.corrected_value
    amt_str = ef.get("amount_decimal")
    if body.corrected_amount is not None:
        try:
            amt_str = f"{Decimal(body.corrected_amount).quantize(Decimal('0.01')):.2f}"
            updates["amount_decimal"] = amt_str
        except InvalidOperation as exc:
            raise HTTPException(status_code=400, detail="Invalid decimal amount.") from exc
    db["extracted_facts"].update_one({"id": ef["id"]}, {"$set": updates})

    financial_entry_id = None
    if body.decision in {"accepted", "corrected"} and ef["fact_type"] == "amount" and amt_str is not None:
        inferred = body.entry_type
        if not inferred:
            lbl = ef["label"].lower()
            if "fee" in lbl:
                inferred = "documented_fee"
            elif "paid" in lbl:
                inferred = "paid_to_client"
            else:
                inferred = "received"

        ref_fact = db["extracted_facts"].find_one({"evidence_id": ef["evidence_id"], "fact_type": "reference"})
        ev_row = db["evidence"].find_one({"id": ef["evidence_id"]})
        fe_id = new_uuid()
        db["financial_entries"].insert_one(
            {
                "_id": fe_id,
                "id": fe_id,
                "case_id": case["id"],
                "evidence_id": ef["evidence_id"],
                "extracted_fact_id": ef["id"],
                "entry_type": inferred,
                "amount": amt_str,
                "currency": ef.get("currency", "KES"),
                "reference_code": ref_fact["value"] if ref_fact else None,
                "description": f"{ef['label']} ({ev_row['filename'] if ev_row else 'evidence'})",
                "entry_date": None,
                "date_precision": "exact",
                "page": ef.get("page", 1),
                "bbox": ef.get("bbox", [0.0, 0.0, 1.0, 0.1]),
                "approved_by_id": user.id,
                "created_at": utcnow(),
            }
        )
        financial_entry_id = fe_id

    actor = Actor(id=user.id, role=user.role, username=user.username)
    audit(db, actor, "extracted_fact.reviewed", "extracted_fact", ef["id"], {"decision": body.decision})
    return {"id": ef["id"], "review_status": body.decision, "financial_entry_id": financial_entry_id}


@router.get("/cases/{case_id}/reconciliation")
def get_reconciliation(
    case_id: str,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db)
    return compute_reconciliation(db, case["id"])


@router.post("/cases/{case_id}/reconciliation/publish-questions")
def publish_reconciliation_questions(
    case_id: str,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    rec = compute_reconciliation(db, case["id"])
    questions = rec.get("suggested_questions") or []
    if not questions:
        raise HTTPException(status_code=400, detail="No unexplained balance requiring advocate questions.")

    sug = create_suggestion(
        db,
        case["id"],
        "reconciliation_questions",
        {
            "unexplained_difference": rec["unexplained_difference"],
            "currency": rec["currency"],
            "questions": questions,
            "caveat": rec["caveat"],
        },
        "deterministic_reconciler",
    )
    return {"suggestion_id": sug["id"], "questions": questions}


@router.post("/cases/{case_id}/financial-entries")
def add_manual_financial_entry(
    case_id: str,
    body: ManualFinancialEntryRequest,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)
    if body.entry_type not in {"received", "paid_to_client", "documented_fee"}:
        raise HTTPException(status_code=400, detail="entry_type must be received, paid_to_client, or documented_fee.")
    try:
        amt = Decimal(body.amount).quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise HTTPException(status_code=400, detail="Invalid amount.") from exc

    fe_id = new_uuid()
    db["financial_entries"].insert_one(
        {
            "_id": fe_id,
            "id": fe_id,
            "case_id": case["id"],
            "evidence_id": body.evidence_id,
            "extracted_fact_id": None,
            "entry_type": body.entry_type,
            "amount": f"{amt:.2f}",
            "currency": "KES",
            "reference_code": body.reference_code,
            "description": body.description,
            "entry_date": None,
            "date_precision": "exact",
            "page": body.page,
            "bbox": [0.05, 0.1, 0.95, 0.2],
            "approved_by_id": user.id,
            "created_at": utcnow(),
        }
    )
    actor = Actor(id=user.id, role=user.role, username=user.username)
    audit(db, actor, "financial_entry.added_manual", "financial_entry", fe_id, {"amount": str(amt), "type": body.entry_type})
    return compute_reconciliation(db, case["id"])


@router.post("/cases/{case_id}/settlement")
def create_settlement(
    case_id: str,
    body: CreateSettlementRequest,
    user: UserAccount = Depends(require_roles("counsel", "ihadr_officer", "admin")),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    s_id = new_uuid()
    total_str = to_money_str(body.total_agreed)
    db["settlements"].insert_one(
        {
            "_id": s_id,
            "id": s_id,
            "case_id": case["id"],
            "total_agreed": total_str,
            "currency": "KES",
            "terms_summary": body.terms_summary,
            "non_financial_terms": body.non_financial_terms,
            "status": "active",
            "created_by_id": user.id,
            "created_at": utcnow(),
        }
    )

    for ob in body.obligations:
        ob_id = new_uuid()
        db["obligations"].insert_one(
            {
                "_id": ob_id,
                "id": ob_id,
                "settlement_id": s_id,
                "case_id": case["id"],
                "sequence_no": ob.sequence_no,
                "obligation_type": "instalment",
                "amount_due": to_money_str(ob.amount_due),
                "currency": "KES",
                "description": ob.description,
                "due_at": ob.due_at,
                "status": "pending",
                "created_at": utcnow(),
            }
        )

    actor = Actor(id=user.id, role=user.role, username=user.username)
    cur = db["cases"].find_one({"id": case["id"]})
    if cur and cur["status"] in {CaseStatus.UNDER_PRELIMINARY_INQUIRY.value, CaseStatus.ADVOCATE_RESPONSE_RECEIVED.value}:
        transition(db, case["id"], CaseStatus.IHADR_SCHEDULED, actor, "IHADR settlement terms recorded")
    cur = db["cases"].find_one({"id": case["id"]})
    if cur and cur["status"] == CaseStatus.IHADR_SCHEDULED.value:
        transition(db, case["id"], CaseStatus.SETTLEMENT_MONITORING, actor, "Settlement monitoring initiated")

    audit(db, actor, "settlement.created", "settlement", s_id, {"total_agreed": total_str})
    return {"settlement_id": s_id}


@router.post("/obligations/{obligation_id}/verify-payment")
def verify_payment(
    obligation_id: str,
    body: VerifyPaymentRequest,
    user: UserAccount = Depends(require_roles("counsel", "ihadr_officer", "admin")),
    db: Database = Depends(get_db),
):
    ob = db["obligations"].find_one({"id": obligation_id})
    if ob is None:
        raise HTTPException(status_code=404, detail="Obligation not found.")
    case = db["cases"].find_one({"id": ob["case_id"]})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    amt = Decimal(body.amount_verified).quantize(Decimal("0.01"))
    pv_id = new_uuid()
    db["payment_verifications"].insert_one(
        {
            "_id": pv_id,
            "id": pv_id,
            "obligation_id": ob["id"],
            "case_id": case["id"],
            "evidence_id": body.evidence_id,
            "amount_verified": f"{amt:.2f}",
            "currency": "KES",
            "reference_code": body.reference_code,
            "verified_by_id": user.id,
            "verified_at": utcnow(),
            "notes": body.notes,
        }
    )
    db["obligations"].update_one({"id": ob["id"]}, {"$set": {"status": "paid_verified"}})

    actor = Actor(id=user.id, role=user.role, username=user.username)
    record_event(
        db,
        case["id"],
        kind="settlement_payment_verified",
        visibility="public",
        payload={"obligation_id": ob["id"], "amount": str(amt), "ref": body.reference_code},
        actor=actor,
        claim_label="finding",
        summary=f"Instalment #{ob['sequence_no']} verified: KES {amt:,.2f} (Ref: {body.reference_code})",
    )
    audit(db, actor, "settlement.payment_verified", "obligation", ob["id"], {"amount": str(amt)})
    return {"obligation_id": ob["id"], "status": "paid_verified", "verification_id": pv_id}


@router.post("/obligations/{obligation_id}/mark-missed")
def mark_obligation_missed(
    obligation_id: str,
    user: UserAccount = Depends(require_roles("counsel", "ihadr_officer", "admin")),
    db: Database = Depends(get_db),
):
    ob = db["obligations"].find_one({"id": obligation_id})
    if ob is None:
        raise HTTPException(status_code=404, detail="Obligation not found.")
    case = db["cases"].find_one({"id": ob["case_id"]})
    settlement = db["settlements"].find_one({"id": ob["settlement_id"]})
    if case is None or settlement is None:
        raise HTTPException(status_code=404, detail="Case or settlement not found.")
    assert_case_access(user, case, db, write=True)

    db["obligations"].update_one({"id": ob["id"]}, {"$set": {"status": "missed_default"}})
    db["settlements"].update_one({"id": settlement["id"]}, {"$set": {"status": "defaulted"}})
    db["cases"].update_one(
        {"id": case["id"]},
        {"$set": {"blocker": f"Settlement instalment #{ob['sequence_no']} defaulted"}},
    )
    actor = Actor(id=user.id, role=user.role, username=user.username)

    if case["status"] == CaseStatus.SETTLEMENT_MONITORING.value:
        transition(db, case["id"], CaseStatus.SETTLEMENT_DEFAULTED, actor, f"Instalment #{ob['sequence_no']} missed")

    record_event(
        db,
        case["id"],
        kind="settlement_default_flagged",
        visibility="internal",
        payload={"obligation_id": ob["id"], "sequence_no": ob["sequence_no"]},
        actor=actor,
        claim_label="finding",
        summary=f"Default flag raised on instalment #{ob['sequence_no']}. Awaiting officer decision on referral.",
    )
    audit(db, actor, "settlement.default_flagged", "obligation", ob["id"], {"case_id": case["id"]})
    return {"obligation_id": ob["id"], "status": "missed_default", "settlement_status": "defaulted"}


@router.post("/cases/{case_id}/referral/draft")
def generate_referral_draft(
    case_id: str,
    user: UserAccount = Depends(require_roles("counsel", "ihadr_officer", "prosecutor", "admin")),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    ai_on = is_ai_enabled(db)
    parties = list(db["parties"].find({"case_id": case["id"]}))
    comp = next((p["name"] for p in parties if p["role"] == "complainant"), "Complainant")
    adv = next((p for p in parties if p["role"] in {"respondent_advocate", "unlicensed_practitioner"}), None)
    evidences = list(db["evidence"].find({"case_id": case["id"]}))
    events = list(db["events"].find({"case_id": case["id"]}).sort("created_at", 1))
    settlement = db["settlements"].find_one({"case_id": case["id"]})
    reconcil = compute_reconciliation(db, case["id"])

    chronology = build_chronology_draft(
        reference_no=case["reference_no"],
        title=case["title"],
        events=[{"created_at": _ensure_utc(e["created_at"]).isoformat(), "claim_label": e["claim_label"], "summary": e.get("summary", ""), "kind": e["kind"]} for e in events],
        ai_enabled=ai_on,
    )
    summary_draft = build_referral_summary_draft(
        reference_no=case["reference_no"],
        title=case["title"],
        complainant_name=comp,
        advocate_name=adv["name"] if adv else "Unknown",
        admission_no=(adv.get("admission_no") or "N/A") if adv else "N/A",
        reconciliation=reconcil,
        settlement_status=settlement["status"] if settlement else None,
        ai_enabled=ai_on,
    )
    s106b_draft = build_draft_s106b_certificate(
        reference_no=case["reference_no"],
        officer_name=user.full_name,
        evidence_items=[
            {"filename": e["filename"], "mime_type": e["mime_type"], "sha256": e["sha256"], "quarantined": bool(e.get("quarantined"))}
            for e in evidences
        ],
    )
    return {
        "chronology_draft": chronology,
        "summary_draft": summary_draft,
        "s106b_draft": s106b_draft,
        "ai_enabled": ai_on,
    }


@router.post("/cases/{case_id}/referral/approve")
def approve_and_export_referral(
    case_id: str,
    body: ApproveReferralRequest,
    user: UserAccount = Depends(require_roles("counsel", "ihadr_officer", "prosecutor", "admin")),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    evidences = list(db["evidence"].find({"case_id": case["id"]}).sort("created_at", 1))
    s106b_draft = build_draft_s106b_certificate(
        reference_no=case["reference_no"],
        officer_name=user.full_name,
        evidence_items=[
            {"filename": e["filename"], "mime_type": e["mime_type"], "sha256": e["sha256"], "quarantined": bool(e.get("quarantined"))}
            for e in evidences
        ],
    )

    storage = get_storage()
    zip_buf = io.BytesIO()
    evidence_index = []
    with zipfile.ZipFile(zip_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for ev in evidences:
            evidence_index.append(
                {
                    "id": ev["id"],
                    "filename": ev["filename"],
                    "mime_type": ev["mime_type"],
                    "sha256": ev["sha256"],
                    "size_bytes": ev["size_bytes"],
                    "quarantined": bool(ev.get("quarantined")),
                }
            )
            if not ev.get("quarantined"):
                try:
                    raw = storage.get_bytes(ev["storage_key"])
                    zf.writestr(f"evidence/{ev['filename']}", raw)
                except FileNotFoundError:
                    pass

        zf.writestr("00_evidence_index.json", json.dumps(evidence_index, indent=2))
        zf.writestr("01_chronology.txt", body.chronology_draft)
        zf.writestr("02_referral_summary.txt", body.summary_draft)
        zf.writestr("03_DRAFT_s106B_certificate.txt", s106b_draft)

    bundle_bytes = zip_buf.getvalue()
    stored = storage.put_bytes(f"referrals/{case['id']}", f"{case['reference_no']}_referral_bundle.zip", bundle_bytes, "application/zip")
    adt_receipt = adt_adapter.submit_referral(case["reference_no"], stored.sha256)

    ref_id = new_uuid()
    db["referrals"].insert_one(
        {
            "_id": ref_id,
            "id": ref_id,
            "case_id": case["id"],
            "target_body": body.target_body,
            "chronology_draft": body.chronology_draft,
            "summary_draft": body.summary_draft,
            "s106b_draft": s106b_draft,
            "bundle_storage_key": stored.storage_key,
            "bundle_sha256": stored.sha256,
            "adt_receipt": adt_receipt,
            "approved_by_id": user.id,
            "approved_at": utcnow(),
            "created_at": utcnow(),
        }
    )
    dec_id = new_uuid()
    db["decisions"].insert_one(
        {
            "_id": dec_id,
            "id": dec_id,
            "case_id": case["id"],
            "decision_type": "tribunal_referral",
            "outcome": f"Referred to {body.target_body}",
            "reason": body.reason,
            "authority": "Advocates Act s.53 & s.60",
            "decided_by_id": user.id,
            "decided_at": utcnow(),
        }
    )

    actor = Actor(id=user.id, role=user.role, username=user.username)
    cur = db["cases"].find_one({"id": case["id"]})
    if cur and cur["status"] in {
        CaseStatus.UNDER_PRELIMINARY_INQUIRY.value,
        CaseStatus.AWAITING_ADVOCATE_RESPONSE.value,
        CaseStatus.ADVOCATE_RESPONSE_RECEIVED.value,
        CaseStatus.IHADR_SCHEDULED.value,
        CaseStatus.SETTLEMENT_DEFAULTED.value,
    }:
        transition(db, case["id"], CaseStatus.REFERRAL_DRAFTED, actor, body.reason)
    elif cur and cur["status"] == CaseStatus.SETTLEMENT_MONITORING.value:
        transition(db, case["id"], CaseStatus.SETTLEMENT_DEFAULTED, actor, body.reason)
        transition(db, case["id"], CaseStatus.REFERRAL_DRAFTED, actor, body.reason)

    cur = db["cases"].find_one({"id": case["id"]})
    if cur and cur["status"] == CaseStatus.REFERRAL_DRAFTED.value:
        transition(db, case["id"], CaseStatus.REFERRED_TO_ADT, actor, body.reason)

    audit(
        db,
        actor,
        "referral.approved",
        "referral",
        ref_id,
        {"case_id": case["id"], "bundle_sha256": stored.sha256, "adt_docket": adt_receipt.get("docket_ref")},
    )
    final_case = db["cases"].find_one({"id": case["id"]})
    return {
        "referral_id": ref_id,
        "bundle_sha256": stored.sha256,
        "adt_receipt": adt_receipt,
        "status": final_case["status"] if final_case else case["status"],
    }


@router.get("/cases/{case_id}/referral/bundle.zip")
def download_referral_bundle(
    case_id: str,
    user: UserAccount = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Database = Depends(get_db),
):
    case = db["cases"].find_one({"id": case_id})
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db)

    referral = db["referrals"].find_one(
        {"case_id": case["id"], "bundle_storage_key": {"$ne": None}},
        sort=[("created_at", -1)],
    )
    if referral is None or not referral.get("bundle_storage_key"):
        raise HTTPException(status_code=404, detail="No approved referral bundle exists for this case yet.")

    data = get_storage().get_bytes(referral["bundle_storage_key"])
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{case["reference_no"]}_referral_bundle.zip"'},
    )
