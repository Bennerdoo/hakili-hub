from typing import Any

from ai.gateway import gateway
from ai.super_agents.base import AgentStep, SuperAgentResult
from ai.voice.msingi import msingi_voice


class IntakeVoiceSuperAgent:
    """
    Bounded Super Agent for Moses's Mwananchi Portal.
    Coordinates MsingiAI Sauti ASR + OpenAI/Gemini structured intake extraction
    and missing-field follow-up questions. Never blocks or submits without citizen confirmation.
    """

    name = "intake_voice_super_agent"

    def run(
        self,
        *,
        audio_bytes: bytes | None = None,
        text_input: str = "",
        language: str = "sw",
        ai_enabled: bool = True,
    ) -> SuperAgentResult:
        if not ai_enabled:
            return SuperAgentResult(
                agent_name=self.name,
                provider_used="disabled",
                ai_enabled=False,
                summary="AI is switched off. Citizen can type directly into the intake form.",
                recommendations=["Use manual bilingual intake form."],
                trace=[
                    AgentStep(
                        step="guard_check",
                        tool="ai_enabled_flag",
                        status="skipped",
                        provider="disabled",
                        pii_redacted=0,
                        summary="AI disabled; manual form fallback active.",
                    )
                ],
            )

        trace: list[AgentStep] = []
        transcript = text_input.strip()
        uncertain_spans: list[dict[str, Any]] = []

        if audio_bytes is not None:
            asr = msingi_voice.transcribe_audio(audio_bytes, language=language, ai_enabled=True)
            transcript = asr.transcript
            uncertain_spans = [
                {"text": u.text, "start": u.start, "end": u.end, "reason": u.reason}
                for u in asr.uncertain_spans
            ]
            trace.append(
                AgentStep(
                    step="1_msingiai_sauti_asr",
                    tool="msingi_voice.transcribe_audio",
                    status="completed",
                    provider=asr.provider,
                    pii_redacted=0,
                    summary=f"Transcribed {len(transcript)} chars ({language}); flagged {len(uncertain_spans)} uncertain span(s).",
                )
            )

        llm = gateway.complete(
            f"Extract missing complaint fields (advocate name, admission number, amount, dates) from: {transcript}",
            system_prompt="Ask only for missing intake fields in plain English or Kiswahili.",
            preferred_provider="openai",
            ai_enabled=True,
        )
        trace.append(
            AgentStep(
                step="2_intake_interviewer",
                tool="gateway(openai->gemini)",
                status="completed",
                provider=llm.provider,
                pii_redacted=llm.pii_redacted_count,
                summary="Generated citizen preview & missing-field prompts.",
            )
        )

        return SuperAgentResult(
            agent_name=self.name,
            provider_used=llm.provider,
            ai_enabled=True,
            summary="Prepared editable intake transcript and confirmation preview.",
            recommendations=["Citizen must review highlighted amounts/dates and confirm before submission."],
            artifacts={
                "transcript": transcript,
                "uncertain_spans": uncertain_spans,
                "follow_up_prompt": llm.text,
            },
            trace=trace,
            can_mutate_case_status=False,
        )


intake_super_agent = IntakeVoiceSuperAgent()
