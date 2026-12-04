from decimal import Decimal
from typing import Any


def check_evidence_integrity(
    *,
    case_claimed_amount: Decimal | None,
    new_evidence_id: str,
    new_filename: str,
    new_sha256: str,
    new_facts: list[dict[str, Any]],
    existing_evidence: list[dict[str, Any]],
    existing_facts: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Detect potential integrity anomalies for officer review.
    Produces flags ONLY — never findings of misconduct.
    """
    flags: list[dict[str, Any]] = []

    # 1. Exact duplicate file hash
    for ev in existing_evidence:
        if ev["id"] != new_evidence_id and ev["sha256"] == new_sha256:
            flags.append(
                {
                    "flag_type": "duplicate_file_hash",
                    "severity": "high",
                    "evidence_id": new_evidence_id,
                    "related_evidence_id": ev["id"],
                    "message": (
                        f"Uploaded file '{new_filename}' has identical SHA-256 hash to "
                        f"existing file '{ev['filename']}'. Verify whether submitted twice."
                    ),
                    "caveat": "Integrity flag only — requires human officer review.",
                }
            )

    # 2. Duplicate transaction / receipt reference across distinct evidence files
    existing_refs = {
        f["value"].strip().upper(): f
        for f in existing_facts
        if f.get("fact_type") == "reference" and f.get("evidence_id") != new_evidence_id
    }
    for nf in new_facts:
        if nf.get("fact_type") == "reference":
            ref_code = nf["value"].strip().upper()
            if ref_code in existing_refs:
                other = existing_refs[ref_code]
                flags.append(
                    {
                        "flag_type": "duplicate_receipt_reference",
                        "severity": "high",
                        "reference_code": ref_code,
                        "evidence_id": new_evidence_id,
                        "related_evidence_id": other["evidence_id"],
                        "message": (
                            f"Duplicate receipt/transaction reference '{ref_code}' found in '{new_filename}' "
                            "and an earlier evidence file. Reconciliation will not double-count it."
                        ),
                        "caveat": "Integrity flag only — requires human officer review.",
                    }
                )

    # 3. OCR amount vs complainant's claimed amount discrepancy (for primary payout/compensation docs)
    if case_claimed_amount and case_claimed_amount > Decimal("0.00"):
        received_amounts = [
            Decimal(str(nf["amount_decimal"]))
            for nf in new_facts
            if nf.get("fact_type") == "amount"
            and nf.get("amount_decimal") is not None
            and nf.get("suggested_entry_type") == "received"
        ]
        for amt in received_amounts:
            diff = abs(amt - case_claimed_amount)
            if diff > Decimal("1.00") and amt != case_claimed_amount:
                flags.append(
                    {
                        "flag_type": "amount_mismatch",
                        "severity": "medium",
                        "evidence_id": new_evidence_id,
                        "ocr_amount": str(amt),
                        "claimed_amount": str(case_claimed_amount),
                        "message": (
                            f"OCR extracted received amount KES {amt:,.2f} in '{new_filename}', "
                            f"which differs from case claimed amount KES {case_claimed_amount:,.2f}."
                        ),
                        "caveat": "Integrity flag only — requires human officer review.",
                    }
                )

    return flags
