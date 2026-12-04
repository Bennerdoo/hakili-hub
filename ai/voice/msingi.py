import os
import re
from dataclasses import dataclass, field
from typing import Any

import httpx


UNCERTAIN_SW_NUMBER_RE = re.compile(
    r"\b(?:laki|elfu|milioni|mia|shilingi|kes|ksh)\b|\b\d[\d,]*(?:\.\d+)?\b|\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",
    re.IGNORECASE,
)


def _get_setting(attr: str, env_name: str, default: str) -> str:
    env_val = os.getenv(env_name)
    if env_val is not None:
        return env_val
    try:
        from app.core.config import settings

        val = getattr(settings, attr, None)
        if val is not None:
            return str(val)
    except Exception:
        pass
    return default


@dataclass
class UncertainSpan:
    text: str
    start: int
    end: int
    reason: str


@dataclass
class TranscriptionResult:
    transcript: str
    language: str
    provider: str
    model: str
    ai_enabled: bool
    simulated_fallback: bool = False
    uncertain_spans: list[UncertainSpan] = field(default_factory=list)
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class TTSResult:
    audio_bytes: bytes
    mime_type: str
    provider: str
    model: str
    ai_enabled: bool
    simulated_fallback: bool = False


def flag_uncertain_spans(transcript: str) -> list[UncertainSpan]:
    """
    Highlight amounts, Swahili number phrases (e.g. 'laki nane na nusu'),
    and dates so the citizen confirms them before submitting.
    """
    spans: list[UncertainSpan] = []
    for m in UNCERTAIN_SW_NUMBER_RE.finditer(transcript):
        spans.append(
            UncertainSpan(
                text=m.group(0),
                start=m.start(),
                end=m.end(),
                reason="Verify amount, currency, or date accuracy",
            )
        )
    return spans


class MsingiVoiceClient:
    """
    Voice adapter for MsingiAI Sauti ASR (Kiswahili / English / code-switched)
    and Sauti TTS, with graceful fallback when AI is disabled or unconfigured.
    """

    def __init__(self, timeout_s: float = 30.0) -> None:
        self.timeout_s = timeout_s

    def transcribe_audio(
        self,
        audio_bytes: bytes,
        filename: str = "voice_note.webm",
        *,
        language: str = "sw",
        ai_enabled: bool = True,
    ) -> TranscriptionResult:
        if not ai_enabled:
            return TranscriptionResult(
                transcript="",
                language=language,
                provider="disabled",
                model="none",
                ai_enabled=False,
                simulated_fallback=True,
            )

        api_key = _get_setting("msingi_api_key", "MSINGI_API_KEY", "").strip()
        base_url = _get_setting("msingi_api_base_url", "MSINGI_API_BASE_URL", "https://api.msingiai.com/v1").rstrip("/")
        model = _get_setting("msingi_asr_model", "MSINGI_ASR_MODEL", "sauti-asr").strip()

        if not api_key:
            sample = (
                "Wakili wangu alipokea fidia ya shilingi laki nane na elfu hamsini (KES 850,000), "
                "lakini alinilipa laki mbili tu mnamo 12/04/2026."
                if language == "sw"
                else "My advocate received KES 850,000 compensation and only paid me KES 200,000."
            )
            return TranscriptionResult(
                transcript=sample,
                language=language,
                provider="msingiai-fallback",
                model=model,
                ai_enabled=True,
                simulated_fallback=True,
                uncertain_spans=flag_uncertain_spans(sample),
                raw_metadata={"reason": "MSINGI_API_KEY not configured; local fallback transcript returned."},
            )

        with httpx.Client(timeout=self.timeout_s) as client:
            resp = client.post(
                f"{base_url}/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                files={"file": (filename, audio_bytes, "audio/webm")},
                data={"model": model, "language": language},
            )
            resp.raise_for_status()
            data = resp.json()

        transcript = data.get("text", "")
        return TranscriptionResult(
            transcript=transcript,
            language=data.get("language", language),
            provider="msingiai",
            model=model,
            ai_enabled=True,
            simulated_fallback=False,
            uncertain_spans=flag_uncertain_spans(transcript),
            raw_metadata=data,
        )

    def synthesize_speech(
        self,
        text: str,
        *,
        language: str = "sw",
        ai_enabled: bool = True,
    ) -> TTSResult:
        if not ai_enabled:
            return TTSResult(
                audio_bytes=b"",
                mime_type="audio/mpeg",
                provider="disabled",
                model="none",
                ai_enabled=False,
                simulated_fallback=True,
            )

        api_key = _get_setting("msingi_api_key", "MSINGI_API_KEY", "").strip()
        base_url = _get_setting("msingi_api_base_url", "MSINGI_API_BASE_URL", "https://api.msingiai.com/v1").rstrip("/")
        model = _get_setting("msingi_tts_model", "MSINGI_TTS_MODEL", "sauti-tts").strip()

        if not api_key:
            return TTSResult(
                audio_bytes=b"",
                mime_type="audio/mpeg",
                provider="msingiai-fallback",
                model=model,
                ai_enabled=True,
                simulated_fallback=True,
            )

        with httpx.Client(timeout=self.timeout_s) as client:
            resp = client.post(
                f"{base_url}/audio/speech",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model, "input": text, "language": language},
            )
            resp.raise_for_status()
            return TTSResult(
                audio_bytes=resp.content,
                mime_type=resp.headers.get("Content-Type", "audio/mpeg"),
                provider="msingiai",
                model=model,
                ai_enabled=True,
                simulated_fallback=False,
            )


msingi_voice = MsingiVoiceClient()
