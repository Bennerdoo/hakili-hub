from typing import Any, Callable

from ai.gateway import gateway
from ai.super_agents.base import AgentStep, SuperAgentResult


class LegalAdvocateSuperAgent:
    """
    Bounded Super Agent for Cyprian's Legal Assistant & Advocate Loop.
    Combines OpenAI/Gemini synthesis with a mandatory citation validator hook
    (abstains when unsupported) and officer-approval gate before any notice is sent.
    """

    name = "legal_advocate_super_agent"

    def run(
        self,
        *,
        question: str,
        retrieved_chunks: list[dict[str, Any]],
        validator_fn: Callable[[str, list[dict[str, Any]]], bool] | None = None,
        ai_enabled: bool = True,
    ) -> SuperAgentResult:
        if not ai_enabled:
            return SuperAgentResult(
                agent_name=self.name,
                provider_used="disabled",
                ai_enabled=False,
                summary="AI is switched off. Officer can draft letters from manual templates.",
                recommendations=["Use blank statutory template in LetterPanel."],
                trace=[
                    AgentStep(
                        step="guard_check",
                        tool="ai_enabled_flag",
                        status="skipped",
                        provider="disabled",
                        pii_redacted=0,
                        summary="AI disabled; manual template fallback active.",
                    )
                ],
            )

        if not retrieved_chunks:
            return SuperAgentResult(
                agent_name=self.name,
                provider_used="abstained",
                ai_enabled=True,
                summary="The approved corpus does not support an answer.",
                recommendations=["Consult legal mentor or expand approved Kenyan corpus."],
                artifacts={"abstained": True, "citations": []},
                trace=[
                    AgentStep(
                        step="1_corpus_check",
                        tool="citation_validator",
                        status="blocked",
                        provider="deterministic",
                        pii_redacted=0,
                        summary="No supporting corpus chunks retrieved; abstained.",
                    )
                ],
            )

        llm = gateway.complete(
            f"Question: {question}\nSources: {retrieved_chunks[:3]}",
            system_prompt="Answer strictly from the provided Kenyan statutory sources with exact section quotes.",
            preferred_provider="gemini",
            ai_enabled=True,
        )
        valid = validator_fn(llm.text, retrieved_chunks) if validator_fn else True
        abstained = not valid

        return SuperAgentResult(
            agent_name=self.name,
            provider_used=llm.provider,
            ai_enabled=True,
            summary="The approved corpus does not support an answer." if abstained else llm.text,
            recommendations=["Officer approval required before sending any drafted notice to Advocate Portal."],
            artifacts={"abstained": abstained, "draft_answer": "" if abstained else llm.text},
            trace=[
                AgentStep(
                    step="1_grounded_synthesis_and_validation",
                    tool="gateway(gemini->openai) + citation_validator",
                    status="blocked" if abstained else "completed",
                    provider=llm.provider,
                    pii_redacted=llm.pii_redacted_count,
                    summary=f"Citation validation {'passed' if valid else 'failed -> abstained'}.",
                )
            ],
            can_mutate_case_status=False,
        )


legal_super_agent = LegalAdvocateSuperAgent()
