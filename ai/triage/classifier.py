from typing import Any


ACC_CATEGORIES = [
    "withholding_funds",
    "failure_to_account",
    "failure_to_render_services",
    "failure_to_inform",
    "integrity",
    "overcharging",
    "withholding_documents",
]

CATEGORY_KEYWORDS = {
    "withholding_funds": ["withheld", "compensation", "received", "kes", "paid", "client money", "fedha", "fidia"],
    "failure_to_account": ["account", "statement", "breakdown", "itemised", "hesabu", "unexplained"],
    "failure_to_render_services": ["never filed", "missed court", "no service", "abandoned", "hakufanya"],
    "failure_to_inform": ["never updated", "refused calls", "ignored", "no communication", "hawajibu"],
    "integrity": ["forged", "altered", "dishonest", "conflict", "mislead"],
    "overcharging": ["overcharged", "excessive fee", "remuneration", "double fee"],
    "withholding_documents": ["title deed", "original file", "documents withheld", "hatimiliki"],
}

OUT_OF_MANDATE_HINTS = [
    ("judge", "Judiciary / Judicial Service Commission (JSC)", "Complaints against judicial officers fall under the JSC, not the ACC."),
    ("magistrate", "Judiciary / Judicial Service Commission (JSC)", "Complaints against magistrates fall under the JSC, not the ACC."),
    ("police", "Independent Policing Oversight Authority (IPOA) / National Police Service", "Police misconduct falls under IPOA / NPS."),
    ("criminal", "Directorate of Criminal Investigations (DCI) / ODPP", "Pure criminal investigations are handled by DCI / ODPP."),
]


def propose_triage(
    *,
    title: str,
    summary: str,
    evidence_count: int,
    has_admission_no: bool,
    ai_enabled: bool = True,
) -> dict[str, Any]:
    """Propose ACC categories, mandate check, and missing items (proposal only)."""
    if not ai_enabled:
        return {
            "ai_enabled": False,
            "proposed_categories": [],
            "out_of_mandate_suggested": False,
            "recommended_body": None,
            "rationale": "AI is switched off. Officer should classify manually.",
            "missing_items": [],
        }

    text = f"{title} {summary}".lower()
    scores: list[tuple[str, int]] = []
    for cat, kws in CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in kws if kw in text)
        if hits > 0:
            scores.append((cat, hits))
    scores.sort(key=lambda x: x[1], reverse=True)
    proposed = [c for c, _ in scores[:3]] or ["withholding_funds"]

    out_of_mandate = False
    rec_body = None
    rationale = "Facts allege advocate conduct within ACC mandate under Advocates Act s.53."
    for kw, body, reason in OUT_OF_MANDATE_HINTS:
        if kw in text and "advocate" not in text:
            out_of_mandate = True
            rec_body = body
            rationale = reason
            break

    missing: list[str] = []
    if not has_admission_no:
        missing.append("Advocate LSK admission number or roll verification")
    if evidence_count == 0:
        missing.append("Supporting receipts, M-Pesa statements, or correspondence")
    if "fee" not in text and "withholding_funds" in proposed:
        missing.append("Fee agreement / itemised fee note from respondent advocate")

    return {
        "ai_enabled": True,
        "proposed_categories": proposed,
        "out_of_mandate_suggested": out_of_mandate,
        "recommended_body": rec_body,
        "rationale": rationale,
        "missing_items": missing,
    }
