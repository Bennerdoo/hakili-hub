from typing import Any

from ai.gateway import gateway
from ai.super_agents.base import AgentStep, SuperAgentResult
from ai.triage.classifier import propose_triage


class CaseIntelligenceSuperAgent:
    """
    Bounded multi-step Super Agent for Benard's Officer Workbench.
    Orchestrates triage, evidence/integrity review, deterministic reconciliation
    commentary, and charter/referral readiness. Proposal-only: never writes case status.
    """

    name = "case_intelligence_super_agent"

    def run(
        self,
        *,
        case: dict[str, Any],
        evidence: list[dict[str, Any]],
        extracted_facts: list[dict[str, Any]],
        integrity_flags: list[dict[str, Any]],
        reconciliation: dict[str, Any],
        settlement: dict[str, Any] | None,
        clocks: list[dict[str, Any]],
        party_names: list[str],
        ai_enabled: bool = True,
    ) -> SuperAgentResult:
        if not ai_enabled:
            return SuperAgentResult(
                agent_name=self.name,
                provider_used="disabled",
                ai_enabled=False,
                summary="AI is switched off. Super Agent did not run; manual officer workflow remains active.",
                recommendations=["Review evidence, reconciliation ledger, and charter clocks manually."],
                trace=[
                    AgentStep(
                        step="guard_check",
                        tool="ai_enabled_flag",
                        status="skipped",
                        provider="disabled",
                        pii_redacted=0,
                        summary="AI_ENABLED is false; bypassed all LLM steps.",
                    )
                ],
            )

        trace: list[AgentStep] = []
        recommendations: list[str] = []

        # Step 1: Deterministic + LLM Triage Proposal
        triage = propose_triage(
            title=case["title"],
            summary=case.get("summary", ""),
            evidence_count=len(evidence),
            has_admission_no=bool(case.get("has_admission_no", True)),
            ai_enabled=True,
        )
        triage_prompt = (
            f"Classify ACC complaint focus and missing records for: {case['title']}. "
            f"Details: {case.get('summary', '')}"
        )
        triage_llm = gateway.complete(
            triage_prompt,
            system_prompt="You assist Kenyan ACC legal counsel. Return concise factual triage notes only.",
            preferred_provider="openai",
            ai_enabled=True,
            extra_names=party_names,
        )
        trace.append(
            AgentStep(
                step="1_triage_and_mandate",
                tool="propose_triage + gateway(openai->gemini)",
                status="completed",
                provider=triage_llm.provider,
                pii_redacted=triage_llm.pii_redacted_count,
                summary=f"Proposed categories={triage['proposed_categories']}, out_of_mandate={triage['out_of_mandate_suggested']}",
            )
        )
        if triage["out_of_mandate_suggested"]:
            recommendations.append(
                f"Potential out-of-mandate matter -> Officer should review redirect to {triage['recommended_body']}."
            )

        # Step 2: Evidence & Integrity Audit
        quarantined_cnt = sum(1 for e in evidence if e.get("quarantined"))
        pending_facts_cnt = sum(1 for f in extracted_facts if f.get("review_status") == "pending")
        trace.append(
            AgentStep(
                step="2_evidence_integrity",
                tool="evidence_audit + integrity_checker",
                status="completed",
                provider="deterministic",
                pii_redacted=0,
                summary=(
                    f"{len(evidence)} evidence file(s) ({quarantined_cnt} quarantined), "
                    f"{pending_facts_cnt} fact(s) awaiting officer review, {len(integrity_flags)} integrity flag(s)."
                ),
            )
        )
        if quarantined_cnt > 0:
            recommendations.append(f"Inspect {quarantined_cnt} quarantined document(s) flagged for prompt injection.")
        if pending_facts_cnt > 0:
            recommendations.append(f"Review {pending_facts_cnt} pending extracted fact(s) before closing inquiry.")
        if integrity_flags:
            recommendations.append(f"Review {len(integrity_flags)} integrity flag(s) (e.g. duplicate receipt references).")

        # Step 3: Deterministic Reconciliation Commentary (LLM never computes sums)
        unexplained = reconciliation.get("unexplained_difference", "0.00")
        rec_prompt = (
            f"Given deterministic KES ledger: received={reconciliation.get('received')}, "
            f"paid_to_client={reconciliation.get('paid_to_client')}, "
            f"documented_fees={reconciliation.get('documented_fees')}, "
            f"unexplained_difference={unexplained}. "
            "Draft a 2-sentence neutral officer brief noting that an unexplained difference is not proof of misconduct."
        )
        rec_llm = gateway.complete(
            rec_prompt,
            system_prompt="Do not recalculate numbers. Summarize strictly from the provided deterministic totals.",
            preferred_provider="gemini",
            ai_enabled=True,
            extra_names=party_names,
        )
        trace.append(
            AgentStep(
                step="3_reconciliation_brief",
                tool="compute_reconciliation(Decimal) + gateway(gemini->openai)",
                status="completed",
                provider=rec_llm.provider,
                pii_redacted=rec_llm.pii_redacted_count,
                summary=f"Deterministic unexplained difference: KES {unexplained} (LLM did zero arithmetic).",
            )
        )
        if float(unexplained) > 0:
            recommendations.append(
                f"Issue / follow up itemised-account notice for KES {unexplained} unexplained balance."
            )

        # Step 4: Charter Clocks & Settlement/Referral Readiness
        overdue_clocks = [c["label"] for c in clocks if c.get("overdue")]
        missed_obs = (
            [o["sequence_no"] for o in settlement.get("obligations", []) if o.get("status") == "missed_default"]
            if settlement
            else []
        )
        trace.append(
            AgentStep(
                step="4_accountability_and_referral",
                tool="charter_clocks + settlement_check",
                status="completed",
                provider="deterministic",
                pii_redacted=0,
                summary=f"Overdue clocks={overdue_clocks or 'None'}; Missed settlement instalments={missed_obs or 'None'}.",
            )
        )
        if missed_obs:
            recommendations.append(
                f"Settlement instalment(s) {missed_obs} defaulted — prepare draft ADT referral bundle for officer approval."
            )
        if overdue_clocks:
            recommendations.append(f"Service-charter target overdue for: {', '.join(overdue_clocks)}.")

        if not recommendations:
            recommendations.append("All checks clear; proceed with standard counsel review.")

        summary = (
            f"Case {case['reference_no']}: Unexplained difference KES {unexplained} "
            f"({reconciliation.get('caveat', 'A difference is not proof of misconduct.')}). "
            f"{len(recommendations)} officer action recommendation(s) generated."
        )

        return SuperAgentResult(
            agent_name=self.name,
            provider_used=rec_llm.provider if rec_llm.provider != "stub" else triage_llm.provider,
            ai_enabled=True,
            summary=summary,
            recommendations=recommendations,
            artifacts={
                "triage": triage,
                "reconciliation_snapshot": {
                    "received": reconciliation.get("received"),
                    "paid_to_client": reconciliation.get("paid_to_client"),
                    "documented_fees": reconciliation.get("documented_fees"),
                    "unexplained_difference": unexplained,
                },
                "llm_brief": rec_llm.text,
            },
            trace=trace,
            can_mutate_case_status=False,
        )


workbench_super_agent = CaseIntelligenceSuperAgent()
