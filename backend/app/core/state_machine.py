from dataclasses import dataclass
from enum import Enum


class CaseStatus(str, Enum):
    RECEIVED = "RECEIVED"
    REGISTERED = "REGISTERED"
    INCOMPLETE_INFO = "INCOMPLETE_INFO"
    OUT_OF_MANDATE_PROPOSED = "OUT_OF_MANDATE_PROPOSED"
    OUT_OF_MANDATE_REDIRECTED = "OUT_OF_MANDATE_REDIRECTED"
    UNLICENSED_PRACTICE_TRACK = "UNLICENSED_PRACTICE_TRACK"
    ASSIGNED_INVESTIGATION = "ASSIGNED_INVESTIGATION"
    UNDER_PRELIMINARY_INQUIRY = "UNDER_PRELIMINARY_INQUIRY"
    AWAITING_ADVOCATE_RESPONSE = "AWAITING_ADVOCATE_RESPONSE"
    ADVOCATE_RESPONSE_RECEIVED = "ADVOCATE_RESPONSE_RECEIVED"
    IHADR_SCHEDULED = "IHADR_SCHEDULED"
    SETTLEMENT_MONITORING = "SETTLEMENT_MONITORING"
    SETTLEMENT_DEFAULTED = "SETTLEMENT_DEFAULTED"
    REFERRAL_DRAFTED = "REFERRAL_DRAFTED"
    REFERRED_TO_ADT = "REFERRED_TO_ADT"
    CLOSED_RESOLVED = "CLOSED_RESOLVED"


PUBLIC_STATUS_MAP: dict[CaseStatus, str] = {
    CaseStatus.RECEIVED: "Received",
    CaseStatus.REGISTERED: "Under review",
    CaseStatus.INCOMPLETE_INFO: "More information needed",
    CaseStatus.OUT_OF_MANDATE_PROPOSED: "Under review",
    CaseStatus.OUT_OF_MANDATE_REDIRECTED: "Outcome communicated",
    CaseStatus.UNLICENSED_PRACTICE_TRACK: "Referred for disciplinary proceedings",
    CaseStatus.ASSIGNED_INVESTIGATION: "Under review",
    CaseStatus.UNDER_PRELIMINARY_INQUIRY: "Under review",
    CaseStatus.AWAITING_ADVOCATE_RESPONSE: "Awaiting response",
    CaseStatus.ADVOCATE_RESPONSE_RECEIVED: "Under review",
    CaseStatus.IHADR_SCHEDULED: "Resolution meeting",
    CaseStatus.SETTLEMENT_MONITORING: "Resolution meeting",
    CaseStatus.SETTLEMENT_DEFAULTED: "Under review",
    CaseStatus.REFERRAL_DRAFTED: "Under review",
    CaseStatus.REFERRED_TO_ADT: "Referred for disciplinary proceedings",
    CaseStatus.CLOSED_RESOLVED: "Outcome communicated",
}


HUMAN_STAFF_ROLES = frozenset({"registry", "counsel", "ihadr_officer", "prosecutor", "admin"})


@dataclass(frozen=True)
class TransitionRule:
    from_status: CaseStatus
    to_status: CaseStatus
    allowed_roles: frozenset[str]
    requires_reason: bool = True


TRANSITIONS: list[TransitionRule] = [
    TransitionRule(CaseStatus.RECEIVED, CaseStatus.REGISTERED, frozenset({"registry", "admin"}), False),
    TransitionRule(CaseStatus.RECEIVED, CaseStatus.INCOMPLETE_INFO, frozenset({"registry", "counsel", "admin"}), True),
    TransitionRule(CaseStatus.RECEIVED, CaseStatus.OUT_OF_MANDATE_PROPOSED, frozenset({"registry", "counsel", "admin"}), True),
    TransitionRule(CaseStatus.RECEIVED, CaseStatus.UNLICENSED_PRACTICE_TRACK, frozenset({"registry", "counsel", "admin"}), True),
    TransitionRule(CaseStatus.REGISTERED, CaseStatus.INCOMPLETE_INFO, frozenset({"registry", "counsel", "admin"}), True),
    TransitionRule(CaseStatus.REGISTERED, CaseStatus.OUT_OF_MANDATE_PROPOSED, frozenset({"registry", "counsel", "admin"}), True),
    TransitionRule(CaseStatus.REGISTERED, CaseStatus.UNLICENSED_PRACTICE_TRACK, frozenset({"registry", "counsel", "admin"}), True),
    TransitionRule(CaseStatus.REGISTERED, CaseStatus.ASSIGNED_INVESTIGATION, frozenset({"registry", "admin"}), False),
    TransitionRule(CaseStatus.INCOMPLETE_INFO, CaseStatus.REGISTERED, frozenset({"registry", "counsel", "admin"}), False),
    TransitionRule(CaseStatus.INCOMPLETE_INFO, CaseStatus.ASSIGNED_INVESTIGATION, frozenset({"registry", "admin"}), False),
    TransitionRule(CaseStatus.OUT_OF_MANDATE_PROPOSED, CaseStatus.OUT_OF_MANDATE_REDIRECTED, frozenset({"registry", "counsel", "admin"}), True),
    TransitionRule(CaseStatus.OUT_OF_MANDATE_PROPOSED, CaseStatus.REGISTERED, frozenset({"registry", "counsel", "admin"}), True),
    TransitionRule(CaseStatus.UNLICENSED_PRACTICE_TRACK, CaseStatus.CLOSED_RESOLVED, frozenset({"registry", "counsel", "prosecutor", "admin"}), True),
    TransitionRule(CaseStatus.ASSIGNED_INVESTIGATION, CaseStatus.UNDER_PRELIMINARY_INQUIRY, frozenset({"counsel", "admin"}), False),
    TransitionRule(CaseStatus.ASSIGNED_INVESTIGATION, CaseStatus.OUT_OF_MANDATE_PROPOSED, frozenset({"counsel", "admin"}), True),
    TransitionRule(CaseStatus.UNDER_PRELIMINARY_INQUIRY, CaseStatus.AWAITING_ADVOCATE_RESPONSE, frozenset({"counsel", "admin"}), False),
    TransitionRule(CaseStatus.UNDER_PRELIMINARY_INQUIRY, CaseStatus.IHADR_SCHEDULED, frozenset({"counsel", "ihadr_officer", "admin"}), False),
    TransitionRule(CaseStatus.UNDER_PRELIMINARY_INQUIRY, CaseStatus.REFERRAL_DRAFTED, frozenset({"counsel", "prosecutor", "admin"}), True),
    TransitionRule(CaseStatus.UNDER_PRELIMINARY_INQUIRY, CaseStatus.CLOSED_RESOLVED, frozenset({"counsel", "admin"}), True),
    TransitionRule(CaseStatus.AWAITING_ADVOCATE_RESPONSE, CaseStatus.ADVOCATE_RESPONSE_RECEIVED, frozenset({"advocate", "counsel", "registry", "admin"}), False),
    TransitionRule(CaseStatus.AWAITING_ADVOCATE_RESPONSE, CaseStatus.REFERRAL_DRAFTED, frozenset({"counsel", "prosecutor", "admin"}), True),
    TransitionRule(CaseStatus.ADVOCATE_RESPONSE_RECEIVED, CaseStatus.IHADR_SCHEDULED, frozenset({"counsel", "ihadr_officer", "admin"}), False),
    TransitionRule(CaseStatus.ADVOCATE_RESPONSE_RECEIVED, CaseStatus.REFERRAL_DRAFTED, frozenset({"counsel", "prosecutor", "admin"}), True),
    TransitionRule(CaseStatus.ADVOCATE_RESPONSE_RECEIVED, CaseStatus.CLOSED_RESOLVED, frozenset({"counsel", "admin"}), True),
    TransitionRule(CaseStatus.IHADR_SCHEDULED, CaseStatus.SETTLEMENT_MONITORING, frozenset({"counsel", "ihadr_officer", "admin"}), False),
    TransitionRule(CaseStatus.IHADR_SCHEDULED, CaseStatus.REFERRAL_DRAFTED, frozenset({"counsel", "ihadr_officer", "prosecutor", "admin"}), True),
    TransitionRule(CaseStatus.SETTLEMENT_MONITORING, CaseStatus.SETTLEMENT_DEFAULTED, frozenset({"counsel", "ihadr_officer", "admin"}), True),
    TransitionRule(CaseStatus.SETTLEMENT_MONITORING, CaseStatus.CLOSED_RESOLVED, frozenset({"counsel", "ihadr_officer", "admin"}), True),
    TransitionRule(CaseStatus.SETTLEMENT_DEFAULTED, CaseStatus.REFERRAL_DRAFTED, frozenset({"counsel", "ihadr_officer", "prosecutor", "admin"}), True),
    TransitionRule(CaseStatus.SETTLEMENT_DEFAULTED, CaseStatus.SETTLEMENT_MONITORING, frozenset({"counsel", "ihadr_officer", "admin"}), True),
    TransitionRule(CaseStatus.REFERRAL_DRAFTED, CaseStatus.REFERRED_TO_ADT, frozenset({"counsel", "prosecutor", "admin"}), True),
    TransitionRule(CaseStatus.REFERRED_TO_ADT, CaseStatus.CLOSED_RESOLVED, frozenset({"prosecutor", "admin"}), True),
]

TRANSITION_INDEX: dict[tuple[CaseStatus, CaseStatus], TransitionRule] = {
    (rule.from_status, rule.to_status): rule for rule in TRANSITIONS
}


class TransitionError(ValueError):
    pass


def validate_transition(
    from_status: str | CaseStatus,
    to_status: str | CaseStatus,
    actor_role: str,
    reason: str = "",
) -> TransitionRule:
    # Hard architectural invariant: AI can never change case status.
    if actor_role.lower() in {"ai", "system_ai", "assistant"}:
        raise TransitionError("AI actors are forbidden from changing case status; a human must decide.")

    src = CaseStatus(from_status)
    dst = CaseStatus(to_status)
    rule = TRANSITION_INDEX.get((src, dst))
    if rule is None:
        raise TransitionError(f"Transition from {src.value} to {dst.value} is not permitted by the ACC workflow.")
    if actor_role not in rule.allowed_roles:
        raise TransitionError(
            f"Role '{actor_role}' is not authorized to transition {src.value} -> {dst.value}."
        )
    if rule.requires_reason and not (reason or "").strip():
        raise TransitionError(f"Transition {src.value} -> {dst.value} requires a non-empty reason.")
    return rule


def get_allowed_next_statuses(current_status: str | CaseStatus, actor_role: str) -> list[dict[str, object]]:
    if actor_role.lower() in {"ai", "system_ai", "assistant"}:
        return []
    src = CaseStatus(current_status)
    out: list[dict[str, object]] = []
    for rule in TRANSITIONS:
        if rule.from_status == src and actor_role in rule.allowed_roles:
            out.append(
                {
                    "to_status": rule.to_status.value,
                    "public_status": PUBLIC_STATUS_MAP[rule.to_status],
                    "requires_reason": rule.requires_reason,
                }
            )
    return out
