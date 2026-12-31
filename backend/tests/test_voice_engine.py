from fastapi.testclient import TestClient
from app.main import app
from app.services.voice_engine import clean_text_for_voice


def test_clean_text_for_voice_removes_markdown_and_citations():
    raw = "**হ্যাঁ**, আপনি `Napa` খেতে পারেন [S1] [S2]!\n- পর্যাপ্ত পানি খান"
    cleaned = clean_text_for_voice(raw)
    assert "[S1]" not in cleaned
    assert "**" not in cleaned
    assert "`" not in cleaned
    assert "হ্যাঁ" in cleaned
    assert "Napa" in cleaned


def test_app_version_endpoint_reports_v120():
    client = TestClient(app)
    r = client.get("/api/app/version")
    assert r.status_code == 200
    data = r.json()
    assert data["latest_version"] == "1.2.0"
    assert "medtrust-app.apk" in data["download_url"]
