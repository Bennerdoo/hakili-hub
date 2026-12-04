from datetime import datetime, timezone
from typing import Any

from ai.gateway import gateway


def build_chronology_draft(
    *,
    reference_no: str,
    title: str,
    events: list[dict[str, Any]],
    ai_enabled: bool = True,
) -> str:
    lines = [
        f"CASE CHRONOLOGY (DRAFT) — {reference_no}",
        f"Matter: {title}",
        "",
    ]
    for idx, ev in enumerate(events, start=1):
        dt = str(ev.get("created_at", ""))[:19].replace("T", " ")
        label = ev.get("claim_label", "system").upper()
        summary = ev.get("summary") or ev.get("kind")
        lines.append(f"{idx}. [{dt} UTC] [{label}] {summary}")

    if ai_enabled:
        gateway.complete("\n".join(lines), ai_enabled=True)
    return "\n".join(lines)


def build_referral_summary_draft(
    *,
    reference_no: str,
    title: str,
    complainant_name: str,
    advocate_name: str,
    admission_no: str,
    reconciliation: dict[str, Any],
    settlement_status: str | None,
    ai_enabled: bool = True,
) -> str:
    body = (
        f"DRAFT REFERRAL SUMMARY TO ADVOCATES DISCIPLINARY TRIBUNAL\n"
        f"Matter Reference: {reference_no}\n"
        f"Title: {title}\n"
        f"Complainant: {complainant_name}\n"
        f"Respondent Advocate: {advocate_name} ({admission_no})\n\n"
        f"1. FINANCIAL RECONCILIATION (DETERMINISTIC LEDGER)\n"
        f"   - Total Received: KES {reconciliation.get('received', '0.00')}\n"
        f"   - Paid to Client: KES {reconciliation.get('paid_to_client', '0.00')}\n"
        f"   - Documented Fees: KES {reconciliation.get('documented_fees', '0.00')}\n"
        f"   - Unexplained Difference: KES {reconciliation.get('unexplained_difference', '0.00')}\n"
        f"   Caveat: {reconciliation.get('caveat', 'A difference is not proof of misconduct.')}\n\n"
        f"2. IHADR / SETTLEMENT STATUS\n"
        f"   - Status: {settlement_status or 'No active settlement / referred directly'}\n\n"
        f"3. OFFICER DETERMINATION REQUIRED\n"
        f"   - This draft is prepared for officer review and statutory approval under Advocates Act s.53 / s.60.\n"
    )
    if ai_enabled:
        gateway.complete(body, ai_enabled=True, extra_names=[complainant_name, advocate_name])
    return body


def build_draft_s106b_certificate(
    *,
    reference_no: str,
    officer_name: str,
    evidence_items: list[dict[str, Any]],
) -> str:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    ev_lines = []
    for idx, item in enumerate(evidence_items, start=1):
        ev_lines.append(
            f"  {idx}. {item['filename']} | MIME: {item['mime_type']} | "
            f"SHA-256: {item['sha256']} | Quarantined: {item['quarantined']}"
        )

    return (
        "====================================================================\n"
        "  WATERMARK: DRAFT — NOT VALID UNTIL SIGNED BY AUTHORISED OFFICER\n"
        "====================================================================\n"
        "REPUBLIC OF KENYA\n"
        "THE EVIDENCE ACT (CAP. 80), SECTION 106B(4)\n"
        "DRAFT CERTIFICATE OF ELECTRONIC RECORDS\n\n"
        f"Case Reference: {reference_no}\n"
        f"Prepared For Review By: {officer_name}\n"
        f"Generated At: {now_iso}\n\n"
        "I hereby certify (subject to final counsel verification and signature) that the\n"
        "electronic records listed below were produced and stored in the ordinary course\n"
        "of operating the Hakili-hub case repository, with cryptographic SHA-256 hashes\n"
        "computed upon ingestion to preserve integrity:\n\n"
        + ("\n".join(ev_lines) if ev_lines else "  (No electronic records attached)")
        + "\n\n"
        "Signature (DRAFT — DO NOT FILE UNSIGNED): __________________________\n"
        "Name / Designation: _______________________________________________\n"
        "====================================================================\n"
    )
