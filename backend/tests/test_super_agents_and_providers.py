from decimal import Decimal
import json
from unittest.mock import MagicMock, patch

from sqlalchemy import select

from ai.gateway import AIGateway
from ai.super_agents.intake_agent import intake_super_agent
from ai.super_agents.legal_agent import legal_super_agent
from ai.voice.msingi import MsingiVoiceClient
from app.core.db import SessionLocal
from app.core.models import Case, Suggestion
from tests.conftest import auth_headers


def test_openai_to_gemini_failover_with_pii_redaction(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "auto")
    monkeypatch.setenv("LLM_PRIMARY_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai")
    monkeypatch.setenv("GEMINI_API_KEY", "gm-test-gemini")

    captured_gemini_payload = {}

    def fake_post(url, *args, **kwargs):
        resp = MagicMock()
        if "openai.com" in url:
            resp.raise_for_status.side_effect = RuntimeError("OpenAI 429 rate limit")
            return resp
        if "generativelanguage.googleapis.com" in url:
            captured_gemini_payload.update(kwargs.get("json", {}))
            resp.raise_for_status.return_value = None
            resp.json.return_value = {
                "candidates": [{"content": {"parts": [{"text": "Gemini failover response"}]}}]
            }
            return resp
        raise AssertionError(f"Unexpected URL: {url}")

    gw = AIGateway()
    with patch("ai.gateway.httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value.post.side_effect = fake_post
        out = gw.complete(
            "Amina Hassan (+254712345678, amina@example.ke) reported KES 850,000.",
            ai_enabled=True,
            extra_names=["Amina Hassan"],
        )

    assert out.provider == "gemini"
    assert out.failover_used is True
    assert out.pii_redacted_count >= 3
    sent_text = json.dumps(captured_gemini_payload)
    assert "+254712345678" not in sent_text
    assert "amina@example.ke" not in sent_text
    assert "Amina Hassan" not in sent_text


def test_msingiai_sauti_asr_and_tts(monkeypatch):
    client = MsingiVoiceClient()

    # Offline fallback when MSINGI_API_KEY is unset
    monkeypatch.setenv("MSINGI_API_KEY", "")
    fallback = client.transcribe_audio(b"fake-audio", language="sw", ai_enabled=True)
    assert fallback.simulated_fallback is True
    assert len(fallback.uncertain_spans) > 0

    # Mocked live MsingiAI Sauti ASR + TTS when key is present
    monkeypatch.setenv("MSINGI_API_KEY", "msingi-test-key")

    def fake_post(url, *args, **kwargs):
        resp = MagicMock()
        resp.raise_for_status.return_value = None
        if url.endswith("/audio/transcriptions"):
            resp.json.return_value = {
                "text": "Wakili alipokea shilingi laki nane na nusu (KES 850,000) tarehe 12/04/2026.",
                "language": "sw",
            }
            return resp
        if url.endswith("/audio/speech"):
            resp.content = b"ID3-MP3-AUDIO"
            resp.headers = {"Content-Type": "audio/mpeg"}
            return resp
        raise AssertionError(f"Unexpected URL: {url}")

    with patch("ai.voice.msingi.httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value.post.side_effect = fake_post
        asr = client.transcribe_audio(b"audio-bytes", language="sw", ai_enabled=True)
        tts = client.synthesize_speech("Malalamiko yako yamepokelewa.", language="sw", ai_enabled=True)

    assert asr.provider == "msingiai"
    assert asr.simulated_fallback is False
    assert any("laki" in s.text.lower() or "850,000" in s.text for s in asr.uncertain_spans)
    assert tts.provider == "msingiai"
    assert tts.audio_bytes == b"ID3-MP3-AUDIO"


def test_workbench_super_agent_end_to_end_and_ai_off(seeded_client):
    counsel_headers = auth_headers(seeded_client, "counsel2")

    cfg = seeded_client.get("/api/config").json()
    assert cfg["voice_provider"] == "msingiai-sauti"
    assert cfg["super_agents_enabled"] is True

    db = SessionLocal()
    try:
        hero = db.scalar(select(Case).where(Case.reference_no == "HKH-2026-0002"))
        assert hero is not None
        hero_id = hero.id
        status_before = hero.status
    finally:
        db.close()

    # Run bounded Case Super Agent
    r = seeded_client.post(f"/api/workbench/cases/{hero_id}/super-agent/run", headers=counsel_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ai_enabled"] is True
    assert body["can_mutate_case_status"] is False
    assert len(body["trace"]) == 4
    assert Decimal(body["artifacts"]["reconciliation_snapshot"]["unexplained_difference"]) == Decimal("550000.00")

    db = SessionLocal()
    try:
        hero_after = db.get(Case, hero_id)
        assert hero_after is not None and hero_after.status == status_before
        sug = db.get(Suggestion, body["suggestion_id"])
        assert sug is not None and sug.kind == "super_agent_brief"
    finally:
        db.close()

    # Toggle AI off -> Super Agent returns cleanly without modifying state or adding suggestion
    seeded_client.post("/api/admin/ai-toggle", json={"enabled": False}, headers=counsel_headers)
    r_off = seeded_client.post(f"/api/workbench/cases/{hero_id}/super-agent/run", headers=counsel_headers)
    assert r_off.status_code == 200
    assert r_off.json()["ai_enabled"] is False
    assert r_off.json()["suggestion_id"] is None

    # Smoke-check intake & legal super agent contracts
    intake_res = intake_super_agent.run(audio_bytes=b"abc", language="sw", ai_enabled=True)
    assert intake_res.can_mutate_case_status is False
    legal_abstain = legal_super_agent.run(question="What is Mars law?", retrieved_chunks=[], ai_enabled=True)
    assert legal_abstain.artifacts["abstained"] is True
