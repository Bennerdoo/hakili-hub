from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
import zipfile
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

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
from app.core.models import (
    AdvocateResponse,
    Allegation,
    Case,
    ConflictDeclaration,
    Decision,
    Event,
    Evidence,
    ExtractedFact,
    FinancialEntry,
    Obligation,
    Party,
    PaymentVerification,
    Referral,
    Settlement,
    Suggestion,
    User,
    utcnow,
)
from app.core.services import (
    add_evidence,
    audit,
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


def _compute_clocks(case: Case) -> list[dict[str, Any]]:
    now = datetime.now(timezone.utc)

    def _clock(label: str, target_days: int, due: datetime) -> dict[str, Any]:
        due_utc = due.replace(tzinfo=timezone.utc) if due.tzinfo is None else due.astimezone(timezone.utc)
        remaining_days = (due_utc - now).days
        return {
            "label": label,
            "target_days": target_days,
            "clock_type": "service_charter_target",
            "disclaimer": "Service-charter target (not a statutory limit)",
            "due_at": due_utc.isoformat(),
            "days_remaining": remaining_days,
            "overdue": remaining_days < 0 and case.status not in {CaseStatus.CLOSED_RESOLVED.value, CaseStatus.REFERRED_TO_ADT.value},
        }

    return [
        _clock("File Opening", 7, case.file_opening_due_at),
        _clock("Preliminary Inquiry", 30, case.preliminary_inquiry_due_at),
        _clock("Forward to Tribunal", 90, case.tribunal_forward_due_at),
    ]


def _case_summary_dict(case: Case, db: Session) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    created = case.created_at.replace(tzinfo=timezone.utc) if case.created_at.tzinfo is None else case.created_at.astimezone(timezone.utc)
    parties = db.scalars(select(Party).where(Party.case_id == case.id)).all()
    owner = db.get(User, case.owner_id) if case.owner_id else None
    return {
        "id": case.id,
        "reference_no": case.reference_no,
        "title": case.title,
        "summary": case.summary,
        "status": case.status,
        "public_status": case.public_status,
        "category": case.category,
        "language": case.language,
        "is_unlicensed_track": case.is_unlicensed_track,
        "out_of_mandate_reason": case.out_of_mandate_reason,
        "accommodation_note": case.accommodation_note,
        "claimed_amount": f"{Decimal(case.claimed_amount):.2f}",
        "currency": case.currency,
        "duplicate_of_id": case.duplicate_of_id,
        "owner_id": case.owner_id,
        "owner_name": owner.full_name if owner else None,
        "next_action": case.next_action,
        "blocker": case.blocker,
        "age_days": max(0, (now - created).days),
        "clocks": _compute_clocks(case),
        "parties": [
            {
                "id": p.id,
                "role": p.role,
                "name": p.name,
                "admission_no": p.admission_no,
                "firm_name": p.firm_name,
                "is_lsk_verified": p.is_lsk_verified,
            }
            for p in parties
        ],
        "created_at": created.isoformat(),
    }


@router.get("/officers")
def list_assignable_officers(
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    officers = db.scalars(
        select(User)
        .where(User.role.in_(["counsel", "ihadr_officer", "prosecutor"]), User.is_active.is_(True))
        .order_by(User.full_name.asc())
    ).all()
    return [
        {
            "id": o.id,
            "username": o.username,
            "full_name": o.full_name,
            "role": o.role,
            "firm_affiliation": o.firm_affiliation,
        }
        for o in officers
    ]


@router.get("/queue")
def list_workbench_queue(
    status_filter: str | None = None,
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    stmt = select(Case).order_by(Case.reference_no.asc())
    if user.role in {"counsel", "ihadr_officer", "prosecutor"}:
        stmt = stmt.where(Case.owner_id == user.id)
    if status_filter:
        stmt = stmt.where(Case.status == status_filter)
    cases = db.scalars(stmt).all()
    return [_case_summary_dict(c, db) for c in cases]


@router.get("/cases/{case_id}")
def get_case_portrait(
    case_id: str,
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db)

    allegations = db.scalars(select(Allegation).where(Allegation.case_id == case.id)).all()
    evidences = db.scalars(select(Evidence).where(Evidence.case_id == case.id).order_by(Evidence.created_at.asc())).all()
    facts = db.scalars(select(ExtractedFact).where(ExtractedFact.case_id == case.id).order_by(ExtractedFact.created_at.asc())).all()
    events = db.scalars(select(Event).where(Event.case_id == case.id).order_by(Event.created_at.asc())).all()
    suggestions = db.scalars(select(Suggestion).where(Suggestion.case_id == case.id).order_by(Suggestion.created_at.asc())).all()
    conflicts = db.scalars(select(ConflictDeclaration).where(ConflictDeclaration.case_id == case.id).order_by(ConflictDeclaration.declared_at.desc())).all()
    adv_responses = db.scalars(select(AdvocateResponse).where(AdvocateResponse.case_id == case.id)).all()
    settlement = db.scalar(select(Settlement).where(Settlement.case_id == case.id).order_by(Settlement.created_at.desc()))
    obligations = (
        db.scalars(select(Obligation).where(Obligation.settlement_id == settlement.id).order_by(Obligation.sequence_no.asc())).all()
        if settlement
        else []
    )
    verifications = db.scalars(select(PaymentVerification).where(PaymentVerification.case_id == case.id)).all()
    referrals = db.scalars(select(Referral).where(Referral.case_id == case.id).order_by(Referral.created_at.desc())).all()

    non_quarantined_names = [e.filename for e in evidences if not e.quarantined]
    evidence_matrix = [
        {
            "allegation": a.summary,
            "category": a.category,
            "claimed_amount": f"{Decimal(a.claimed_amount):.2f}" if a.claimed_amount is not None else None,
            "evidence_available": non_quarantined_names,
            "evidence_missing": [] if non_quarantined_names else ["Supporting financial documentation"],
        }
        for a in allegations
    ]
    if not evidence_matrix:
        evidence_matrix.append(
            {
                "allegation": case.summary or case.title,
                "category": case.category,
                "claimed_amount": f"{Decimal(case.claimed_amount):.2f}",
                "evidence_available": non_quarantined_names,
                "evidence_missing": [] if non_quarantined_names else ["Supporting financial documentation"],
            }
        )

    return {
        "case": _case_summary_dict(case, db),
        "allowed_next_statuses": get_allowed_next_statuses(case.status, user.role),
        "evidence_matrix": evidence_matrix,
        "evidence": [
            {
                "id": e.id,
                "filename": e.filename,
                "mime_type": e.mime_type,
                "sha256": e.sha256,
                "size_bytes": e.size_bytes,
                "source": e.source,
                "quarantined": e.quarantined,
                "quarantine_reason": e.quarantine_reason,
                "page_count": e.page_count,
                "created_at": e.created_at.isoformat(),
            }
            for e in evidences
        ],
        "extracted_facts": [
            {
                "id": f.id,
                "evidence_id": f.evidence_id,
                "fact_type": f.fact_type,
                "label": f.label,
                "value": f.value,
                "amount_decimal": f"{Decimal(f.amount_decimal):.2f}" if f.amount_decimal is not None else None,
                "currency": f.currency,
                "page": f.page,
                "bbox": f.bbox,
                "confidence": f.confidence,
                "model_version": f.model_version,
                "review_status": f.review_status,
            }
            for f in facts
        ],
        "reconciliation": compute_reconciliation(db, case.id),
        "events": [
            {
                "id": ev.id,
                "kind": ev.kind,
                "visibility": ev.visibility,
                "claim_label": ev.claim_label,
                "summary": ev.summary,
                "payload": ev.payload,
                "actor_role": ev.actor_role,
                "evidence_id": ev.evidence_id,
                "page": ev.page,
                "bbox": ev.bbox,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in events
        ],
        "suggestions": [
            {
                "id": s.id,
                "kind": s.kind,
                "payload": s.payload,
                "source": s.source,
                "status": s.status,
                "decision_note": s.decision_note,
                "created_at": s.created_at.isoformat(),
            }
            for s in suggestions
        ],
        "conflicts": [
            {
                "id": c.id,
                "officer_id": c.officer_id,
                "conflict_detected": c.conflict_detected,
                "reason": c.reason,
                "outcome": c.outcome,
                "declared_at": c.declared_at.isoformat(),
            }
            for c in conflicts
        ],
        "advocate_responses": [
            {
                "id": ar.id,
                "summary": ar.summary,
                "claimed_deductions": f"{Decimal(ar.claimed_deductions):.2f}",
                "currency": ar.currency,
                "submission_receipt": ar.submission_receipt,
                "submitted_at": ar.submitted_at.isoformat(),
            }
            for ar in adv_responses
        ],
        "settlement": (
            {
                "id": settlement.id,
                "total_agreed": f"{Decimal(settlement.total_agreed):.2f}",
                "currency": settlement.currency,
                "terms_summary": settlement.terms_summary,
                "non_financial_terms": settlement.non_financial_terms,
                "status": settlement.status,
                "obligations": [
                    {
                        "id": o.id,
                        "sequence_no": o.sequence_no,
                        "obligation_type": o.obligation_type,
                        "amount_due": f"{Decimal(o.amount_due):.2f}" if o.amount_due is not None else None,
                        "currency": o.currency,
                        "description": o.description,
                        "due_at": o.due_at.isoformat(),
                        "status": o.status,
                    }
                    for o in obligations
                ],
                "verifications": [
                    {
                        "id": v.id,
                        "obligation_id": v.obligation_id,
                        "amount_verified": f"{Decimal(v.amount_verified):.2f}",
                        "reference_code": v.reference_code,
                        "verified_at": v.verified_at.isoformat(),
                        "notes": v.notes,
                    }
                    for v in verifications
                ],
            }
            if settlement
            else None
        ),
        "referrals": [
            {
                "id": r.id,
                "target_body": r.target_body,
                "chronology_draft": r.chronology_draft,
                "summary_draft": r.summary_draft,
                "s106b_draft": r.s106b_draft,
                "bundle_sha256": r.bundle_sha256,
                "has_bundle": bool(r.bundle_storage_key),
                "adt_receipt": r.adt_receipt,
                "approved_at": r.approved_at.isoformat() if r.approved_at else None,
            }
            for r in referrals
        ],
    }


@router.post("/cases/{case_id}/lsk-lookup")
def run_lsk_lookup(
    case_id: str,
    body: LskLookupRequest,
    user: User = Depends(require_roles("registry", "counsel", "admin")),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    result = lsk_adapter.lookup(body.admission_no, body.name).to_dict()
    adv_party = db.scalar(
        select(Party).where(Party.case_id == case.id, Party.role.in_(["respondent_advocate", "unlicensed_practitioner"]))
    )
    if adv_party:
        adv_party.is_lsk_verified = bool(result["found"])
        if result["found"]:
            adv_party.name = result["name"] or adv_party.name
            adv_party.firm_name = result["firm_name"]
    if not result["found"]:
        case.is_unlicensed_track = True

    actor = Actor(id=user.id, role=user.role, username=user.username)
    record_event(
        db,
        case.id,
        kind="lsk_lookup",
        visibility="internal",
        payload=result,
        actor=actor,
        claim_label="system",
        summary=f"Simulated LSK lookup for '{result['admission_no']}': found={result['found']}",
    )
    audit(db, actor, "case.lsk_lookup", "case", case.id, result)
    db.commit()
    return result


@router.post("/cases/{case_id}/link-duplicate")
def link_duplicate(
    case_id: str,
    body: LinkDuplicateRequest,
    user: User = Depends(require_roles("registry", "counsel", "admin")),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    target = db.get(Case, body.duplicate_of_id)
    if case is None or target is None or case.id == target.id:
        raise HTTPException(status_code=400, detail="Invalid duplicate target case.")
    assert_case_access(user, case, db, write=True)

    case.duplicate_of_id = target.id
    actor = Actor(id=user.id, role=user.role, username=user.username)
    record_event(
        db,
        case.id,
        kind="duplicate_linked",
        visibility="internal",
        payload={"duplicate_of_id": target.id, "duplicate_of_ref": target.reference_no},
        actor=actor,
        claim_label="system",
        summary=f"Non-destructive duplicate link recorded -> {target.reference_no}",
    )
    audit(db, actor, "case.link_duplicate", "case", case.id, {"duplicate_of_id": target.id})
    db.commit()
    return {"case_id": case.id, "duplicate_of_id": target.id, "duplicate_of_ref": target.reference_no}


@router.post("/cases/{case_id}/assign")
def assign_officer(
    case_id: str,
    body: AssignOfficerRequest,
    user: User = Depends(require_roles("registry", "admin")),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    officer = db.get(User, body.officer_id)
    if case is None or officer is None:
        raise HTTPException(status_code=404, detail="Case or officer not found.")
    if officer.role not in {"counsel", "ihadr_officer", "prosecutor"}:
        raise HTTPException(status_code=400, detail="Assignee must be an investigating/prosecuting officer.")

    actor = Actor(id=user.id, role=user.role, username=user.username)
    respondent_firms = {
        (p.firm_name or "").strip().lower()
        for p in db.scalars(select(Party).where(Party.case_id == case.id)).all()
        if p.firm_name
    }
    officer_firm = (officer.firm_affiliation or "").strip().lower()
    conflict = bool(officer_firm and officer_firm in respondent_firms)

    if conflict:
        reason = (
            f"Conflict-of-interest firewall blocked assignment to {officer.full_name}: "
            f"officer affiliation '{officer.firm_affiliation}' matches respondent advocate's firm."
        )
        db.add(
            ConflictDeclaration(
                case_id=case.id,
                officer_id=officer.id,
                conflict_detected=True,
                reason=reason,
                outcome="blocked",
            )
        )
        record_event(
            db,
            case.id,
            kind="conflict_blocked",
            visibility="internal",
            payload={"officer_id": officer.id, "officer_name": officer.full_name},
            actor=actor,
            claim_label="system",
            summary=reason,
        )
        audit(db, actor, "case.assignment_blocked_conflict", "case", case.id, {"officer_id": officer.id})
        db.commit()
        raise HTTPException(status_code=409, detail=reason)

    db.add(
        ConflictDeclaration(
            case_id=case.id,
            officer_id=officer.id,
            conflict_detected=False,
            reason=f"No conflict detected for {officer.full_name} ({officer.firm_affiliation or 'Independent'}).",
            outcome="cleared",
        )
    )
    case.owner_id = officer.id
    case.next_action = "Conduct preliminary inquiry & review evidence"
    if case.status == CaseStatus.RECEIVED.value:
        transition(db, case.id, CaseStatus.REGISTERED, actor, "Registry completeness verified")
        transition(db, case.id, CaseStatus.ASSIGNED_INVESTIGATION, actor, f"Assigned to {officer.full_name}")
    elif case.status in {CaseStatus.REGISTERED.value, CaseStatus.INCOMPLETE_INFO.value}:
        transition(db, case.id, CaseStatus.ASSIGNED_INVESTIGATION, actor, f"Assigned to {officer.full_name}")
    else:
        audit(db, actor, "case.assigned", "case", case.id, {"officer_id": officer.id})

    db.commit()
    return {"case_id": case.id, "owner_id": officer.id, "owner_name": officer.full_name, "status": case.status}


@router.get("/cases/{case_id}/related-matters")
def get_related_matters(
    case_id: str,
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db)

    adv_parties = db.scalars(
        select(Party).where(Party.case_id == case.id, Party.role == "respondent_advocate")
    ).all()
    adm_nos = {p.admission_no for p in adv_parties if p.admission_no}
    firms = {p.firm_name for p in adv_parties if p.firm_name}

    pending_matters: list[dict[str, Any]] = []
    determined_matters: list[dict[str, Any]] = []

    if adm_nos or firms:
        other_parties = db.scalars(
            select(Party).where(
                Party.case_id != case.id,
                (Party.admission_no.in_(adm_nos) if adm_nos else False)
                | (Party.firm_name.in_(firms) if firms else False),
            )
        ).all()
        seen_case_ids: set[str] = set()
        for op in other_parties:
            if op.case_id in seen_case_ids:
                continue
            seen_case_ids.add(op.case_id)
            other_case = db.get(Case, op.case_id)
            if other_case is None:
                continue
            item = {
                "case_id": other_case.id,
                "reference_no": other_case.reference_no,
                "title": other_case.title,
                "status": other_case.status,
                "category": other_case.category,
            }
            if other_case.status in {CaseStatus.CLOSED_RESOLVED.value, CaseStatus.OUT_OF_MANDATE_REDIRECTED.value}:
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
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)
    if not body.next_action.strip():
        raise HTTPException(status_code=400, detail="Every open case must have a non-empty next_action.")

    if body.owner_id is not None:
        case.owner_id = body.owner_id
    case.next_action = body.next_action.strip()
    case.blocker = body.blocker.strip() or "None"
    actor = Actor(id=user.id, role=user.role, username=user.username)
    audit(
        db,
        actor,
        "case.accountability_updated",
        "case",
        case.id,
        {"owner_id": case.owner_id, "next_action": case.next_action, "blocker": case.blocker},
    )
    db.commit()
    return _case_summary_dict(case, db)


@router.post("/cases/{case_id}/transition")
def transition_case_endpoint(
    case_id: str,
    body: TransitionRequest,
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)
    actor = Actor(id=user.id, role=user.role, username=user.username)
    try:
        transition(db, case.id, body.to_status, actor, body.reason)
    except (TransitionError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    db.refresh(case)
    return _case_summary_dict(case, db)


@router.post("/cases/{case_id}/triage/run")
def run_triage_endpoint(
    case_id: str,
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    ai_on = is_ai_enabled(db)
    ev_count = len(db.scalars(select(Evidence).where(Evidence.case_id == case.id)).all())
    has_adm = bool(
        db.scalar(
            select(Party).where(Party.case_id == case.id, Party.admission_no.is_not(None))
        )
    )
    proposal = propose_triage(
        title=case.title,
        summary=case.summary,
        evidence_count=ev_count,
        has_admission_no=has_adm,
        ai_enabled=ai_on,
    )
    if not ai_on:
        return {"suggestion": None, "proposal": proposal}

    sug = create_suggestion(db, case.id, "triage", proposal, "triage_assistant")
    db.commit()
    return {"suggestion_id": sug.id, "proposal": proposal}


@router.post("/cases/{case_id}/super-agent/run")
def run_workbench_super_agent(
    case_id: str,
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    ai_on = is_ai_enabled(db)
    parties = db.scalars(select(Party).where(Party.case_id == case.id)).all()
    evidences = db.scalars(select(Evidence).where(Evidence.case_id == case.id)).all()
    facts = db.scalars(select(ExtractedFact).where(ExtractedFact.case_id == case.id)).all()
    flags = db.scalars(
        select(Suggestion).where(Suggestion.case_id == case.id, Suggestion.kind == "integrity_flag")
    ).all()
    settlement = db.scalar(select(Settlement).where(Settlement.case_id == case.id))
    obligations = (
        db.scalars(select(Obligation).where(Obligation.settlement_id == settlement.id)).all()
        if settlement
        else []
    )
    reconcil = compute_reconciliation(db, case.id)

    result = workbench_super_agent.run(
        case={
            "id": case.id,
            "reference_no": case.reference_no,
            "title": case.title,
            "summary": case.summary,
            "has_admission_no": any(p.admission_no for p in parties),
        },
        evidence=[{"id": e.id, "filename": e.filename, "quarantined": e.quarantined} for e in evidences],
        extracted_facts=[{"id": f.id, "review_status": f.review_status} for f in facts],
        integrity_flags=[f.payload for f in flags],
        reconciliation=reconcil,
        settlement=(
            {"status": settlement.status, "obligations": [{"sequence_no": o.sequence_no, "status": o.status} for o in obligations]}
            if settlement
            else None
        ),
        clocks=_compute_clocks(case),
        party_names=[p.name for p in parties],
        ai_enabled=ai_on,
    )
    payload = result.to_dict()
    if not ai_on:
        return {"suggestion_id": None, **payload}

    sug = create_suggestion(db, case.id, "super_agent_brief", payload, workbench_super_agent.name)
    actor = Actor(id=user.id, role=user.role, username=user.username)
    record_event(
        db,
        case.id,
        kind="super_agent_brief_generated",
        visibility="internal",
        payload={"suggestion_id": sug.id, "provider_used": result.provider_used},
        actor=actor,
        claim_label="system",
        summary=f"Case Super Agent brief generated via {result.provider_used} (proposal only).",
    )
    db.commit()
    return {"suggestion_id": sug.id, **payload}


@router.post("/suggestions/{suggestion_id}/decide")
def decide_suggestion(
    suggestion_id: str,
    body: SuggestionDecisionRequest,
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    sug = db.get(Suggestion, suggestion_id)
    if sug is None:
        raise HTTPException(status_code=404, detail="Suggestion not found.")
    case = db.get(Case, sug.case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    if body.status not in {"accepted", "overridden", "rejected"}:
        raise HTTPException(status_code=400, detail="Decision status must be accepted, overridden, or rejected.")

    sug.status = body.status
    sug.decision_note = body.decision_note
    sug.decided_by_id = user.id
    sug.decided_at = utcnow()

    if sug.kind == "triage":
        if body.status == "accepted":
            cats = sug.payload.get("proposed_categories") or []
            if cats:
                case.category = cats[0]
        elif body.status == "overridden" and body.override_category:
            case.category = body.override_category

    actor = Actor(id=user.id, role=user.role, username=user.username)
    record_event(
        db,
        case.id,
        kind="suggestion_decided",
        visibility="internal",
        payload={"suggestion_id": sug.id, "kind": sug.kind, "status": body.status, "note": body.decision_note},
        actor=actor,
        claim_label="finding" if body.status == "accepted" else "system",
        summary=f"Officer {body.status} AI {sug.kind} suggestion" + (f" ({body.decision_note})" if body.decision_note else ""),
    )
    audit(db, actor, "suggestion.decided", "suggestion", sug.id, {"status": body.status, "note": body.decision_note})
    db.commit()
    return {"id": sug.id, "status": sug.status, "decision_note": sug.decision_note}


@router.post("/cases/{case_id}/evidence")
async def upload_evidence(
    case_id: str,
    file: UploadFile = File(...),
    source: str = Form("officer_upload"),
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    file_bytes = await file.read()
    filename = file.filename or "upload.bin"
    mime_type = file.content_type or "application/octet-stream"
    actor = Actor(id=user.id, role=user.role, username=user.username)

    existing_evs = [
        {"id": e.id, "filename": e.filename, "sha256": e.sha256}
        for e in db.scalars(select(Evidence).where(Evidence.case_id == case.id)).all()
    ]
    existing_facts = [
        {"id": f.id, "evidence_id": f.evidence_id, "fact_type": f.fact_type, "value": f.value}
        for f in db.scalars(select(ExtractedFact).where(ExtractedFact.case_id == case.id)).all()
    ]

    ev = add_evidence(db, case.id, file_bytes, filename, mime_type, actor, source=source)

    ai_on = is_ai_enabled(db)
    extraction = extract_document_facts(file_bytes, filename, mime_type, ai_enabled=ai_on)
    ev.page_count = extraction.page_count

    if extraction.quarantined:
        ev.quarantined = True
        ev.quarantine_reason = extraction.quarantine_reason
        record_event(
            db,
            case.id,
            kind="evidence_quarantined",
            visibility="internal",
            payload={"evidence_id": ev.id, "filename": filename, "reason": extraction.quarantine_reason},
            actor=actor,
            claim_label="system",
            summary=f"QUARANTINED {filename}: {extraction.quarantine_reason}",
            evidence_id=ev.id,
        )
        audit(
            db,
            actor,
            "evidence.quarantined_prompt_injection",
            "evidence",
            ev.id,
            {"case_id": case.id, "filename": filename, "reason": extraction.quarantine_reason},
        )
        db.commit()
        return {
            "evidence_id": ev.id,
            "filename": ev.filename,
            "sha256": ev.sha256,
            "quarantined": True,
            "quarantine_reason": ev.quarantine_reason,
            "facts_extracted": 0,
            "integrity_flags": [],
        }

    created_facts_dicts: list[dict[str, Any]] = []
    for cand in extraction.facts:
        ef = ExtractedFact(
            case_id=case.id,
            evidence_id=ev.id,
            fact_type=cand.fact_type,
            label=cand.label,
            value=cand.value,
            amount_decimal=cand.amount_decimal,
            currency=cand.currency,
            date_precision=cand.date_precision,
            page=cand.page,
            bbox=cand.bbox,
            confidence=cand.confidence,
            model_version=extraction.model_version,
            review_status="pending",
        )
        db.add(ef)
        db.flush()
        created_facts_dicts.append(
            {
                "id": ef.id,
                "evidence_id": ev.id,
                "fact_type": ef.fact_type,
                "value": ef.value,
                "amount_decimal": ef.amount_decimal,
                "suggested_entry_type": cand.suggested_entry_type,
            }
        )

    flags = check_evidence_integrity(
        case_claimed_amount=case.claimed_amount,
        new_evidence_id=ev.id,
        new_filename=ev.filename,
        new_sha256=ev.sha256,
        new_facts=created_facts_dicts,
        existing_evidence=existing_evs,
        existing_facts=existing_facts,
    )
    for flag in flags:
        create_suggestion(db, case.id, "integrity_flag", flag, "integrity_checker")

    db.commit()
    return {
        "evidence_id": ev.id,
        "filename": ev.filename,
        "sha256": ev.sha256,
        "quarantined": False,
        "ai_skipped": extraction.ai_skipped,
        "facts_extracted": len(created_facts_dicts),
        "integrity_flags": flags,
    }


@router.get("/evidence/{evidence_id}/page/{page_num}.png")
def render_evidence_page(
    evidence_id: str,
    page_num: int,
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    ev = db.get(Evidence, evidence_id)
    if ev is None:
        raise HTTPException(status_code=404, detail="Evidence not found.")
    case = db.get(Case, ev.case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db)

    data = get_storage().get_bytes(ev.storage_key)
    if ev.mime_type == "application/pdf" or ev.filename.lower().endswith(".pdf"):
        import pymupdf as fitz

        with fitz.open(stream=data, filetype="pdf") as doc:
            idx = max(0, min(len(doc) - 1, page_num - 1))
            pix = doc[idx].get_pixmap(dpi=144)
            png_bytes = pix.tobytes("png")
        return Response(content=png_bytes, media_type="image/png")

    if ev.mime_type.startswith("image/"):
        return Response(content=data, media_type=ev.mime_type)

    raise HTTPException(status_code=415, detail="Preview rendering supported for PDF and image files only.")


@router.post("/extracted-facts/{fact_id}/review")
def review_extracted_fact(
    fact_id: str,
    body: FactReviewRequest,
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    ef = db.get(ExtractedFact, fact_id)
    if ef is None:
        raise HTTPException(status_code=404, detail="Extracted fact not found.")
    case = db.get(Case, ef.case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    if body.decision not in {"accepted", "corrected", "rejected"}:
        raise HTTPException(status_code=400, detail="Decision must be accepted, corrected, or rejected.")

    ef.review_status = body.decision
    ef.reviewer_id = user.id
    ef.reviewed_at = utcnow()
    if body.corrected_value is not None:
        ef.value = body.corrected_value
    if body.corrected_amount is not None:
        try:
            ef.amount_decimal = Decimal(body.corrected_amount).quantize(Decimal("0.01"))
        except InvalidOperation as exc:
            raise HTTPException(status_code=400, detail="Invalid decimal amount.") from exc

    financial_entry_id = None
    if body.decision in {"accepted", "corrected"} and ef.fact_type == "amount" and ef.amount_decimal is not None:
        inferred = body.entry_type
        if not inferred:
            lbl = ef.label.lower()
            if "fee" in lbl:
                inferred = "documented_fee"
            elif "paid" in lbl:
                inferred = "paid_to_client"
            else:
                inferred = "received"

        ref_fact = db.scalar(
            select(ExtractedFact).where(
                ExtractedFact.evidence_id == ef.evidence_id,
                ExtractedFact.fact_type == "reference",
            )
        )
        ev_row = db.get(Evidence, ef.evidence_id)
        fe = FinancialEntry(
            case_id=case.id,
            evidence_id=ef.evidence_id,
            extracted_fact_id=ef.id,
            entry_type=inferred,
            amount=ef.amount_decimal,
            currency=ef.currency,
            reference_code=ref_fact.value if ref_fact else None,
            description=f"{ef.label} ({ev_row.filename if ev_row else 'evidence'})",
            page=ef.page,
            bbox=ef.bbox,
            approved_by_id=user.id,
        )
        db.add(fe)
        db.flush()
        financial_entry_id = fe.id

    actor = Actor(id=user.id, role=user.role, username=user.username)
    audit(db, actor, "extracted_fact.reviewed", "extracted_fact", ef.id, {"decision": body.decision})
    db.commit()
    return {"id": ef.id, "review_status": ef.review_status, "financial_entry_id": financial_entry_id}


@router.get("/cases/{case_id}/reconciliation")
def get_reconciliation(
    case_id: str,
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db)
    return compute_reconciliation(db, case.id)


@router.post("/cases/{case_id}/financial-entries")
def add_manual_financial_entry(
    case_id: str,
    body: ManualFinancialEntryRequest,
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)
    if body.entry_type not in {"received", "paid_to_client", "documented_fee"}:
        raise HTTPException(status_code=400, detail="entry_type must be received, paid_to_client, or documented_fee.")
    try:
        amt = Decimal(body.amount).quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise HTTPException(status_code=400, detail="Invalid amount.") from exc

    fe = FinancialEntry(
        case_id=case.id,
        evidence_id=body.evidence_id,
        entry_type=body.entry_type,
        amount=amt,
        currency="KES",
        reference_code=body.reference_code,
        description=body.description,
        page=body.page,
        bbox=[0.05, 0.1, 0.95, 0.2],
        approved_by_id=user.id,
    )
    db.add(fe)
    db.flush()
    actor = Actor(id=user.id, role=user.role, username=user.username)
    audit(db, actor, "financial_entry.added_manual", "financial_entry", fe.id, {"amount": str(amt), "type": body.entry_type})
    db.commit()
    return compute_reconciliation(db, case.id)


@router.post("/cases/{case_id}/settlement")
def create_settlement(
    case_id: str,
    body: CreateSettlementRequest,
    user: User = Depends(require_roles("counsel", "ihadr_officer", "admin")),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    settlement = Settlement(
        case_id=case.id,
        total_agreed=Decimal(body.total_agreed).quantize(Decimal("0.01")),
        terms_summary=body.terms_summary,
        non_financial_terms=body.non_financial_terms,
        status="active",
        created_by_id=user.id,
    )
    db.add(settlement)
    db.flush()

    for ob in body.obligations:
        db.add(
            Obligation(
                settlement_id=settlement.id,
                case_id=case.id,
                sequence_no=ob.sequence_no,
                amount_due=Decimal(ob.amount_due).quantize(Decimal("0.01")),
                description=ob.description,
                due_at=ob.due_at,
                status="pending",
            )
        )

    actor = Actor(id=user.id, role=user.role, username=user.username)
    if case.status in {CaseStatus.UNDER_PRELIMINARY_INQUIRY.value, CaseStatus.ADVOCATE_RESPONSE_RECEIVED.value}:
        transition(db, case.id, CaseStatus.IHADR_SCHEDULED, actor, "IHADR settlement terms recorded")
    if case.status == CaseStatus.IHADR_SCHEDULED.value:
        transition(db, case.id, CaseStatus.SETTLEMENT_MONITORING, actor, "Settlement monitoring initiated")

    audit(db, actor, "settlement.created", "settlement", settlement.id, {"total_agreed": str(settlement.total_agreed)})
    db.commit()
    return {"settlement_id": settlement.id}


@router.post("/obligations/{obligation_id}/verify-payment")
def verify_payment(
    obligation_id: str,
    body: VerifyPaymentRequest,
    user: User = Depends(require_roles("counsel", "ihadr_officer", "admin")),
    db: Session = Depends(get_db),
):
    ob = db.get(Obligation, obligation_id)
    if ob is None:
        raise HTTPException(status_code=404, detail="Obligation not found.")
    case = db.get(Case, ob.case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    amt = Decimal(body.amount_verified).quantize(Decimal("0.01"))
    pv = PaymentVerification(
        obligation_id=ob.id,
        case_id=case.id,
        evidence_id=body.evidence_id,
        amount_verified=amt,
        reference_code=body.reference_code,
        verified_by_id=user.id,
        notes=body.notes,
    )
    ob.status = "paid_verified"
    db.add(pv)

    actor = Actor(id=user.id, role=user.role, username=user.username)
    record_event(
        db,
        case.id,
        kind="settlement_payment_verified",
        visibility="public",
        payload={"obligation_id": ob.id, "amount": str(amt), "ref": body.reference_code},
        actor=actor,
        claim_label="finding",
        summary=f"Instalment #{ob.sequence_no} verified: KES {amt:,.2f} (Ref: {body.reference_code})",
    )
    audit(db, actor, "settlement.payment_verified", "obligation", ob.id, {"amount": str(amt)})
    db.commit()
    return {"obligation_id": ob.id, "status": ob.status, "verification_id": pv.id}


@router.post("/obligations/{obligation_id}/mark-missed")
def mark_obligation_missed(
    obligation_id: str,
    user: User = Depends(require_roles("counsel", "ihadr_officer", "admin")),
    db: Session = Depends(get_db),
):
    ob = db.get(Obligation, obligation_id)
    if ob is None:
        raise HTTPException(status_code=404, detail="Obligation not found.")
    case = db.get(Case, ob.case_id)
    settlement = db.get(Settlement, ob.settlement_id)
    if case is None or settlement is None:
        raise HTTPException(status_code=404, detail="Case or settlement not found.")
    assert_case_access(user, case, db, write=True)

    ob.status = "missed_default"
    settlement.status = "defaulted"
    case.blocker = f"Settlement instalment #{ob.sequence_no} defaulted"
    actor = Actor(id=user.id, role=user.role, username=user.username)

    if case.status == CaseStatus.SETTLEMENT_MONITORING.value:
        transition(db, case.id, CaseStatus.SETTLEMENT_DEFAULTED, actor, f"Instalment #{ob.sequence_no} missed")

    record_event(
        db,
        case.id,
        kind="settlement_default_flagged",
        visibility="internal",
        payload={"obligation_id": ob.id, "sequence_no": ob.sequence_no},
        actor=actor,
        claim_label="finding",
        summary=f"Default flag raised on instalment #{ob.sequence_no}. Awaiting officer decision on referral.",
    )
    audit(db, actor, "settlement.default_flagged", "obligation", ob.id, {"case_id": case.id})
    db.commit()
    return {"obligation_id": ob.id, "status": ob.status, "settlement_status": settlement.status}


@router.post("/cases/{case_id}/referral/draft")
def generate_referral_draft(
    case_id: str,
    user: User = Depends(require_roles("counsel", "ihadr_officer", "prosecutor", "admin")),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    ai_on = is_ai_enabled(db)
    parties = db.scalars(select(Party).where(Party.case_id == case.id)).all()
    comp = next((p.name for p in parties if p.role == "complainant"), "Complainant")
    adv = next((p for p in parties if p.role in {"respondent_advocate", "unlicensed_practitioner"}), None)
    evidences = db.scalars(select(Evidence).where(Evidence.case_id == case.id)).all()
    events = db.scalars(select(Event).where(Event.case_id == case.id).order_by(Event.created_at.asc())).all()
    settlement = db.scalar(select(Settlement).where(Settlement.case_id == case.id))
    reconcil = compute_reconciliation(db, case.id)

    chronology = build_chronology_draft(
        reference_no=case.reference_no,
        title=case.title,
        events=[{"created_at": e.created_at.isoformat(), "claim_label": e.claim_label, "summary": e.summary, "kind": e.kind} for e in events],
        ai_enabled=ai_on,
    )
    summary_draft = build_referral_summary_draft(
        reference_no=case.reference_no,
        title=case.title,
        complainant_name=comp,
        advocate_name=adv.name if adv else "Unknown",
        admission_no=adv.admission_no or "N/A" if adv else "N/A",
        reconciliation=reconcil,
        settlement_status=settlement.status if settlement else None,
        ai_enabled=ai_on,
    )
    s106b_draft = build_draft_s106b_certificate(
        reference_no=case.reference_no,
        officer_name=user.full_name,
        evidence_items=[
            {"filename": e.filename, "mime_type": e.mime_type, "sha256": e.sha256, "quarantined": e.quarantined}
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
    user: User = Depends(require_roles("counsel", "ihadr_officer", "prosecutor", "admin")),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db, write=True)

    evidences = db.scalars(select(Evidence).where(Evidence.case_id == case.id).order_by(Evidence.created_at.asc())).all()
    s106b_draft = build_draft_s106b_certificate(
        reference_no=case.reference_no,
        officer_name=user.full_name,
        evidence_items=[
            {"filename": e.filename, "mime_type": e.mime_type, "sha256": e.sha256, "quarantined": e.quarantined}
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
                    "id": ev.id,
                    "filename": ev.filename,
                    "mime_type": ev.mime_type,
                    "sha256": ev.sha256,
                    "size_bytes": ev.size_bytes,
                    "quarantined": ev.quarantined,
                }
            )
            if not ev.quarantined:
                try:
                    raw = storage.get_bytes(ev.storage_key)
                    zf.writestr(f"evidence/{ev.filename}", raw)
                except FileNotFoundError:
                    pass

        zf.writestr("00_evidence_index.json", json.dumps(evidence_index, indent=2))
        zf.writestr("01_chronology.txt", body.chronology_draft)
        zf.writestr("02_referral_summary.txt", body.summary_draft)
        zf.writestr("03_DRAFT_s106B_certificate.txt", s106b_draft)

    bundle_bytes = zip_buf.getvalue()
    stored = storage.put_bytes(f"referrals/{case.id}", f"{case.reference_no}_referral_bundle.zip", bundle_bytes, "application/zip")
    adt_receipt = adt_adapter.submit_referral(case.reference_no, stored.sha256)

    referral = Referral(
        case_id=case.id,
        target_body=body.target_body,
        chronology_draft=body.chronology_draft,
        summary_draft=body.summary_draft,
        s106b_draft=s106b_draft,
        bundle_storage_key=stored.storage_key,
        bundle_sha256=stored.sha256,
        adt_receipt=adt_receipt,
        approved_by_id=user.id,
        approved_at=utcnow(),
    )
    db.add(referral)
    db.add(
        Decision(
            case_id=case.id,
            decision_type="tribunal_referral",
            outcome=f"Referred to {body.target_body}",
            reason=body.reason,
            authority="Advocates Act s.53 & s.60",
            decided_by_id=user.id,
        )
    )

    actor = Actor(id=user.id, role=user.role, username=user.username)
    if case.status in {
        CaseStatus.UNDER_PRELIMINARY_INQUIRY.value,
        CaseStatus.AWAITING_ADVOCATE_RESPONSE.value,
        CaseStatus.ADVOCATE_RESPONSE_RECEIVED.value,
        CaseStatus.IHADR_SCHEDULED.value,
        CaseStatus.SETTLEMENT_DEFAULTED.value,
    }:
        transition(db, case.id, CaseStatus.REFERRAL_DRAFTED, actor, body.reason)
    elif case.status == CaseStatus.SETTLEMENT_MONITORING.value:
        transition(db, case.id, CaseStatus.SETTLEMENT_DEFAULTED, actor, body.reason)
        transition(db, case.id, CaseStatus.REFERRAL_DRAFTED, actor, body.reason)

    if case.status == CaseStatus.REFERRAL_DRAFTED.value:
        transition(db, case.id, CaseStatus.REFERRED_TO_ADT, actor, body.reason)

    audit(
        db,
        actor,
        "referral.approved",
        "referral",
        referral.id,
        {"case_id": case.id, "bundle_sha256": stored.sha256, "adt_docket": adt_receipt.get("docket_ref")},
    )
    db.commit()
    return {
        "referral_id": referral.id,
        "bundle_sha256": stored.sha256,
        "adt_receipt": adt_receipt,
        "status": case.status,
    }


@router.get("/cases/{case_id}/referral/bundle.zip")
def download_referral_bundle(
    case_id: str,
    user: User = Depends(require_roles(*WORKBENCH_ROLES)),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    assert_case_access(user, case, db)

    referral = db.scalar(
        select(Referral).where(Referral.case_id == case.id, Referral.bundle_storage_key.is_not(None)).order_by(Referral.created_at.desc())
    )
    if referral is None or not referral.bundle_storage_key:
        raise HTTPException(status_code=404, detail="No approved referral bundle exists for this case yet.")

    data = get_storage().get_bytes(referral.bundle_storage_key)
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{case.reference_no}_referral_bundle.zip"'},
    )
