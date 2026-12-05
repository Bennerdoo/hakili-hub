from decimal import Decimal
from typing import Any

from pymongo.database import Database

from app.core.models import to_decimal


PERMANENT_CAVEAT = "A difference is not proof of misconduct."


def compute_reconciliation(db: Database, case_id: str) -> dict[str, Any]:
    """
    Deterministic Decimal reconciliation over officer-approved FinancialEntry documents.
    Duplicate receipt references for the same entry type are excluded from double-counting.
    """
    entries = list(db["financial_entries"].find({"case_id": case_id}).sort("created_at", 1))

    seen_refs: set[tuple[str, str]] = set()
    deduplicated_refs: list[str] = []
    accepted_items: list[dict[str, Any]] = []

    received = Decimal("0.00")
    paid_to_client = Decimal("0.00")
    documented_fees = Decimal("0.00")

    for row in entries:
        ref = (row.get("reference_code") or "").strip().upper()
        if ref:
            key = (row["entry_type"], ref)
            if key in seen_refs:
                deduplicated_refs.append(ref)
                continue
            seen_refs.add(key)

        amt = to_decimal(row.get("amount"))
        if row["entry_type"] == "received":
            received += amt
        elif row["entry_type"] == "paid_to_client":
            paid_to_client += amt
        elif row["entry_type"] == "documented_fee":
            documented_fees += amt

        accepted_items.append(
            {
                "id": row["id"],
                "entry_type": row["entry_type"],
                "amount": f"{amt:.2f}",
                "currency": row.get("currency", "KES"),
                "reference_code": row.get("reference_code"),
                "description": row["description"],
                "evidence_id": row.get("evidence_id"),
                "page": row.get("page", 1),
                "bbox": row.get("bbox", [0.0, 0.0, 1.0, 0.1]),
                "approved_by_id": row.get("approved_by_id"),
            }
        )

    unexplained = (received - paid_to_client - documented_fees).quantize(Decimal("0.01"))

    suggested_questions: list[str] = []
    if unexplained > Decimal("0.00"):
        suggested_questions = [
            f"Please provide bank/client-account statements accounting for the remaining KES {unexplained:,.2f}.",
            "Please furnish signed client fee agreements or taxed bills of costs for any additional deductions claimed.",
            "Please confirm dates and transaction references for all disbursements made to or on behalf of the complainant.",
        ]

    return {
        "case_id": case_id,
        "currency": "KES",
        "received": f"{received:.2f}",
        "paid_to_client": f"{paid_to_client:.2f}",
        "documented_fees": f"{documented_fees:.2f}",
        "unexplained_difference": f"{unexplained:.2f}",
        "deduplicated_references": deduplicated_refs,
        "entries": accepted_items,
        "suggested_questions": suggested_questions,
        "caveat": PERMANENT_CAVEAT,
    }
