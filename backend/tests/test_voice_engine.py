from pathlib import Path
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from app.main import app, create_app
from app.services.voice_engine import clean_text_for_voice


def test_clean_text_for_voice_removes_markdown_and_citations():
    raw = "**হ্যাঁ**, আপনি `Napa` খেতে পারেন [S1] [S2]!\n- পর্যাপ্ত পানি খান"
    cleaned = clean_text_for_voice(raw)
    assert "[S1]" not in cleaned
    assert "**" not in cleaned
    assert "`" not in cleaned
    assert "হ্যাঁ" in cleaned
    assert "Napa" in cleaned


def test_app_version_and_logo_endpoints():
    client = TestClient(app)
    r = client.get("/api/app/version")
    assert r.status_code == 200
    data = r.json()
    parts = [int(x) for x in data["latest_version"].split(".")]
    assert len(parts) == 3 and parts >= [1, 4, 2]
    assert "medtrust-app" in data["download_url"]

    logo = client.get("/medtrust-logo.png")
    assert logo.status_code == 200
    assert logo.headers["content-type"].startswith("image/png")
    assert len(logo.content) > 10_000


def test_voice_converse_registered_patient_returns_200(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MEDTRUST_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MEDTRUST_ENV_FILE", str(tmp_path / "missing.env"))
    test_app = create_app()
    with TestClient(test_app) as client:
        p = client.post("/api/patients", json={"name": "Voice User", "age": 32, "sex": "male", "preferred_language": "bn"}).json()
        pid = p["id"]
        with (
            patch("app.routers.voice.transcribe_audio_bytes", return_value={"transcript": "নাপা আর সেকলো খাওয়া যাবে?", "language_detected": "bn", "provider": "openai:gpt-transcribe"}),
            patch("app.routers.voice.OpenAIService.chat_json", return_value={"reply": "হ্যাঁ, সাধারণত নাপা আর সেকলো একসাথে খাওয়া যায়।", "urgency": "green", "next_steps": []}),
            patch("app.routers.voice.synthesize_neural_speech", new=AsyncMock(return_value={"audio_base64": "SUQz", "mime_type": "audio/mpeg", "voice_used": "gpt-4o-mini-tts:coral"})),
        ):
            r = client.post(
                "/api/voice/converse",
                data={"patient_id": pid, "language": "bn", "voice_preset": "nabanita"},
                files={"file": ("voice.wav", b"RIFF" + b"\x00" * 500, "audio/wav")},
            )
            assert r.status_code == 200
            body = r.json()
            assert body["stt_provider"] == "openai:gpt-transcribe"
            assert "নাপা" in body["reply_text"]
