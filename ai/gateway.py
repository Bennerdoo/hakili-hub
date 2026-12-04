import hashlib
import json
import os
import re
from dataclasses import dataclass
from typing import Any

import httpx


PHONE_RE = re.compile(r"(?:\+?254|0)\s*[17]\d{2}[\s-]?\d{3}[\s-]?\d{3}")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
NATIONAL_ID_RE = re.compile(r"\b(?:ID|National ID|NID)[:\s#-]*\d{6,10}\b", re.IGNORECASE)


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


def redact_pii(text: str, extra_names: list[str] | None = None) -> tuple[str, dict[str, str]]:
    """Replace PII tokens before any external AI provider call."""
    mapping: dict[str, str] = {}
    redacted = text

    def _sub(pattern: re.Pattern[str], prefix: str, src: str) -> str:
        counter = 0

        def _repl(match: re.Match[str]) -> str:
            nonlocal counter
            counter += 1
            token = f"[{prefix}_{counter}]"
            mapping[token] = match.group(0)
            return token

        return pattern.sub(_repl, src)

    redacted = _sub(PHONE_RE, "PHONE", redacted)
    redacted = _sub(EMAIL_RE, "EMAIL", redacted)
    redacted = _sub(NATIONAL_ID_RE, "ID", redacted)

    if extra_names:
        for idx, name in enumerate(extra_names, start=1):
            clean = (name or "").strip()
            if len(clean) >= 3 and clean in redacted:
                token = f"[PARTY_{idx}]"
                mapping[token] = clean
                redacted = redacted.replace(clean, token)

    return redacted, mapping


@dataclass
class GatewayResponse:
    text: str
    provider: str
    ai_enabled: bool
    pii_redacted_count: int
    model: str = "stub"
    failover_used: bool = False
    structured: dict[str, Any] | None = None


class AIGateway:
    """
    Provider-agnostic LLM gateway supporting OpenAI and Google Gemini
    with mandatory PII redaction, automatic failover, and AI-off fallback.
    """

    def __init__(self, provider: str | None = None, timeout_s: float = 20.0) -> None:
        self.provider_override = provider
        self.timeout_s = timeout_s

    def _provider_order(self, preferred: str | None) -> list[str]:
        mode = (self.provider_override or _get_setting("llm_provider", "LLM_PROVIDER", "auto")).strip().lower()
        primary = (preferred or _get_setting("llm_primary_provider", "LLM_PRIMARY_PROVIDER", "openai")).strip().lower()
        if mode == "stub":
            return ["stub"]
        if mode == "openai":
            return ["openai", "stub"]
        if mode == "gemini":
            return ["gemini", "stub"]
        if primary == "gemini":
            return ["gemini", "openai", "stub"]
        return ["openai", "gemini", "stub"]

    def _call_openai(self, prompt: str, system_prompt: str, json_mode: bool) -> tuple[str, str]:
        api_key = _get_setting("openai_api_key", "OPENAI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY not configured")
        model = _get_setting("openai_model", "OPENAI_MODEL", "gpt-4o-mini").strip()
        base_url = _get_setting("openai_base_url", "OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")

        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": 0.1,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        with httpx.Client(timeout=self.timeout_s) as client:
            resp = client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        text = data["choices"][0]["message"]["content"]
        return text, model

    def _call_gemini(self, prompt: str, system_prompt: str, json_mode: bool) -> tuple[str, str]:
        api_key = _get_setting("gemini_api_key", "GEMINI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY not configured")
        model = _get_setting("gemini_model", "GEMINI_MODEL", "gemini-2.5-flash").strip()
        base_url = _get_setting(
            "gemini_base_url", "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
        ).rstrip("/")

        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.1},
        }
        if system_prompt:
            body["systemInstruction"] = {"parts": [{"text": system_prompt}]}
        if json_mode:
            body["generationConfig"]["responseMimeType"] = "application/json"

        with httpx.Client(timeout=self.timeout_s) as client:
            resp = client.post(
                f"{base_url}/models/{model}:generateContent",
                params={"key": api_key},
                headers={"Content-Type": "application/json"},
                json=body,
            )
            resp.raise_for_status()
            data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return text, model

    def complete(
        self,
        prompt: str,
        *,
        system_prompt: str = "",
        preferred_provider: str | None = None,
        json_mode: bool = False,
        ai_enabled: bool = True,
        extra_names: list[str] | None = None,
        schema: dict[str, Any] | None = None,
    ) -> GatewayResponse:
        redacted, mapping = redact_pii(prompt, extra_names=extra_names)
        if not ai_enabled:
            return GatewayResponse(
                text="AI is currently switched off. Manual workflow remains active.",
                provider="disabled",
                model="none",
                ai_enabled=False,
                pii_redacted_count=len(mapping),
                structured=None,
            )

        order = self._provider_order(preferred_provider)
        errors: list[str] = []
        for idx, prov in enumerate(order):
            if prov == "stub":
                return GatewayResponse(
                    text=f"[Local deterministic completion on redacted prompt ({len(redacted)} chars)]",
                    provider="stub",
                    model="local-stub-v1",
                    ai_enabled=True,
                    pii_redacted_count=len(mapping),
                    failover_used=idx > 0 and bool(errors),
                    structured=schema,
                )
            try:
                if prov == "openai":
                    txt, mdl = self._call_openai(redacted, system_prompt, json_mode)
                elif prov == "gemini":
                    txt, mdl = self._call_gemini(redacted, system_prompt, json_mode)
                else:
                    continue

                parsed = schema
                if json_mode:
                    try:
                        parsed = json.loads(txt)
                    except json.JSONDecodeError:
                        parsed = schema
                return GatewayResponse(
                    text=txt,
                    provider=prov,
                    model=mdl,
                    ai_enabled=True,
                    pii_redacted_count=len(mapping),
                    failover_used=idx > 0 and bool(errors),
                    structured=parsed,
                )
            except Exception as exc:
                errors.append(f"{prov}: {exc}")

        return GatewayResponse(
            text=f"[Fallback completion after provider errors: {'; '.join(errors)}]",
            provider="stub",
            model="local-stub-v1",
            ai_enabled=True,
            pii_redacted_count=len(mapping),
            failover_used=True,
            structured=schema,
        )

    def embed(self, texts: list[str], *, ai_enabled: bool = True) -> list[list[float]]:
        if not ai_enabled:
            return []

        openai_key = _get_setting("openai_api_key", "OPENAI_API_KEY", "").strip()
        if openai_key:
            try:
                base_url = _get_setting("openai_base_url", "OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
                with httpx.Client(timeout=self.timeout_s) as client:
                    resp = client.post(
                        f"{base_url}/embeddings",
                        headers={"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"},
                        json={"model": "text-embedding-3-small", "input": texts},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                return [item["embedding"] for item in data["data"]]
            except Exception:
                pass

        vectors: list[list[float]] = []
        for t in texts:
            digest = hashlib.sha256(t.encode("utf-8")).digest()
            vectors.append([round(b / 255.0, 4) for b in digest[:16]])
        return vectors


gateway = AIGateway()
