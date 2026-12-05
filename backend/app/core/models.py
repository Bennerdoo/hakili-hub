from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import uuid


COLLECTIONS = (
    "system_settings",
    "users",
    "cases",
    "parties",
    "representations",
    "allegations",
    "evidence",
    "extracted_facts",
    "financial_entries",
    "events",
    "tasks",
    "communications",
    "advocate_responses",
    "decisions",
    "referrals",
    "settlements",
    "obligations",
    "payment_verifications",
    "conflict_declarations",
    "suggestions",
    "audit_events",
    "jobs",
    "evidence_blobs",
)


def utcnow() -> datetime:
    """UTC timestamp truncated to millisecond precision for BSON compatibility."""
    now = datetime.now(timezone.utc)
    return now.replace(microsecond=(now.microsecond // 1000) * 1000)


def new_uuid() -> str:
    return str(uuid.uuid4())


def to_decimal(val: Decimal | str | int | float | None, default: str = "0.00") -> Decimal:
    if val is None:
        return Decimal(default)
    try:
        return Decimal(str(val)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return Decimal(default)


def to_money_str(val: Decimal | str | int | float | None, default: str = "0.00") -> str:
    return f"{to_decimal(val, default):.2f}"


@dataclass
class UserAccount:
    id: str
    username: str
    full_name: str
    email: str
    role: str
    firm_affiliation: str | None
    lsk_admission_no: str | None
    password_hash: str
    is_active: bool = True

    @classmethod
    def from_doc(cls, doc: dict) -> "UserAccount":
        return cls(
            id=doc["id"],
            username=doc["username"],
            full_name=doc["full_name"],
            email=doc["email"],
            role=doc["role"],
            firm_affiliation=doc.get("firm_affiliation"),
            lsk_admission_no=doc.get("lsk_admission_no"),
            password_hash=doc["password_hash"],
            is_active=bool(doc.get("is_active", True)),
        )
