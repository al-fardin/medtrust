from pathlib import Path
from unittest.mock import MagicMock, patch
from app.db import get_conn
from app.services.supabase_sync import SupabaseSyncService


def test_supabase_sync_not_configured_returns_false(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MEDTRUST_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MEDTRUST_ENV_FILE", str(tmp_path / "missing.env"))
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)

    svc = SupabaseSyncService()
    assert svc.is_configured() is False
    assert svc.restore_from_supabase() is False
    assert svc.sync_now() is False


def test_supabase_sync_uploads_sqlite_and_mirrors_tables(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MEDTRUST_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MEDTRUST_ENV_FILE", str(tmp_path / "missing.env"))
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-token")
    monkeypatch.setenv("SUPABASE_BUCKET", "medtrust-vault")

    conn = get_conn()
    conn.execute(
        "INSERT INTO patients (id, name, age, sex, allergies, chronic_conditions, emergency_contact, preferred_language) VALUES (?, ?, ?, ?, '[]', '[]', '{}', 'en')",
        ("pat-sync-1", "Sync Test", 40, "male"),
    )
    conn.commit()
    conn.close()

    posted_urls: list[str] = []

    def fake_post(url, headers=None, content=None, json=None):
        posted_urls.append(url)
        resp = MagicMock()
        resp.status_code = 200
        return resp

    with patch("httpx.Client.post", side_effect=fake_post):
        svc = SupabaseSyncService()
        assert svc.is_configured() is True
        assert svc.sync_now() is True

    assert any("/storage/v1/object/medtrust-vault/medtrust.db" in u for u in posted_urls)
    assert any("/rest/v1/medtrust_patients?on_conflict=id" in u for u in posted_urls)
