from __future__ import annotations

from fastapi.testclient import TestClient
from app.main import create_app


def _make_client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("MEDTRUST_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MEDTRUST_ENV_FILE", str(tmp_path / "missing.env"))
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "")
    return TestClient(create_app())


def test_multi_user_auth_and_strict_isolation(tmp_path, monkeypatch):
    with _make_client(tmp_path, monkeypatch) as client:
        # User A registers -> gets token + personal default profile
        r1 = client.post(
            "/api/auth/register",
            json={
                "full_name": "Rafiqul Islam",
                "identifier": "rafiq@example.com",
                "password": "password123",
                "age": 42,
                "sex": "male",
                "preferred_language": "bn",
            },
        )
        assert r1.status_code == 200, r1.text
        d1 = r1.json()
        tok_a = d1["token"]
        pat_a = d1["default_patient"]["id"]
        assert d1["user"]["full_name"] == "Rafiqul Islam"

        # Duplicate identifier blocked (409)
        dup = client.post(
            "/api/auth/register",
            json={"full_name": "Other", "identifier": "RAFIQ@example.com", "password": "password123"},
        )
        assert dup.status_code == 409

        # Wrong password rejected (401)
        bad_login = client.post(
            "/api/auth/login",
            json={"identifier": "rafiq@example.com", "password": "wrongpassword"},
        )
        assert bad_login.status_code == 401

        # Valid login works
        good_login = client.post(
            "/api/auth/login",
            json={"identifier": "rafiq@example.com", "password": "password123"},
        )
        assert good_login.status_code == 200
        assert len(good_login.json()["patients"]) == 1

        # User B registers with phone number
        r2 = client.post(
            "/api/auth/register",
            json={
                "full_name": "Nusrat Jahan",
                "identifier": "+880 1711-000111",
                "password": "secret999",
                "age": 27,
                "sex": "female",
            },
        )
        assert r2.status_code == 200
        tok_b = r2.json()["token"]
        pat_b = r2.json()["default_patient"]["id"]
        assert pat_b != pat_a

        # Each user only sees their own profiles
        list_a = client.get("/api/patients", headers={"Authorization": f"Bearer {tok_a}"}).json()
        list_b = client.get("/api/patients", headers={"Authorization": f"Bearer {tok_b}"}).json()
        assert [p["id"] for p in list_a] == [pat_a]
        assert [p["id"] for p in list_b] == [pat_b]

        # User B CANNOT access User A's prescriptions, documents, or chats (403)
        assert client.get(
            f"/api/prescriptions?patient_id={pat_a}",
            headers={"Authorization": f"Bearer {tok_b}"},
        ).status_code == 403
        assert client.get(
            f"/api/documents?patient_id={pat_a}",
            headers={"Authorization": f"Bearer {tok_b}"},
        ).status_code == 403
        assert client.get(
            f"/api/chat/{pat_a}/sessions",
            headers={"Authorization": f"Bearer {tok_b}"},
        ).status_code == 403

        # Anonymous request CANNOT access User A's private profile (401)
        assert client.get(f"/api/documents?patient_id={pat_a}").status_code == 401


def test_profile_wise_document_gallery_and_isolation(tmp_path, monkeypatch):
    with _make_client(tmp_path, monkeypatch) as client:
        reg = client.post(
            "/api/auth/register",
            json={"full_name": "User One", "identifier": "u1@test.com", "password": "password123"},
        ).json()
        tok = reg["token"]
        hdr = {"Authorization": f"Bearer {tok}"}
        p1 = reg["default_patient"]["id"]

        # Create second family profile (Mom) under same account
        p2 = client.post(
            "/api/patients",
            headers=hdr,
            json={"name": "Mom Profile", "age": 58, "sex": "female"},
        ).json()["id"]

        fake_jpg = b"\xff\xd8\xff\xe0" + b"0" * 512

        # Upload a standalone document to p1 gallery
        up1 = client.post(
            "/api/documents/upload",
            headers=hdr,
            data={"patient_id": p1, "doc_type": "imaging", "title": "Chest X-Ray 2026", "notes": "Normal lungs"},
            files={"file": ("xray.jpg", fake_jpg, "image/jpeg")},
        )
        assert up1.status_code == 200, up1.text
        doc1 = up1.json()
        assert doc1["doc_type"] == "imaging"

        # Upload a scanned prescription photo to p2
        up_rx = client.post(
            "/api/prescriptions/extract",
            headers=hdr,
            data={"patient_id": p2},
            files={"file": ("mom_rx.jpg", fake_jpg, "image/jpeg")},
        )
        assert up_rx.status_code == 200, up_rx.text

        # p1 gallery only shows p1's X-ray; p2 gallery only shows p2's scanned Rx!
        g1 = client.get(f"/api/documents?patient_id={p1}", headers=hdr).json()
        g2 = client.get(f"/api/documents?patient_id={p2}", headers=hdr).json()
        assert len(g1) == 1 and g1[0]["title"] == "Chest X-Ray 2026"
        assert len(g2) == 1 and g2[0]["doc_type"] == "prescription"

        # Authenticated owner can fetch image; unauthenticated cannot
        img_url = g1[0]["file_url"]
        assert client.get(img_url, headers=hdr).status_code == 200
        assert client.get(img_url).status_code == 401

        # Delete gallery doc works
        assert client.delete(f"/api/documents/{doc1['id']}", headers=hdr).status_code == 200
        assert client.get(f"/api/documents?patient_id={p1}", headers=hdr).json() == []


def test_chat_sessions_new_clear_and_history(tmp_path, monkeypatch):
    with _make_client(tmp_path, monkeypatch) as client:
        reg = client.post(
            "/api/auth/register",
            json={"full_name": "Chat Tester", "identifier": "chat@test.com", "password": "password123"},
        ).json()
        tok = reg["token"]
        hdr = {"Authorization": f"Bearer {tok}"}
        pid = reg["default_patient"]["id"]

        # 1. Start first chat without session_id -> auto-creates Session 1 titled from prompt
        c1 = client.post(
            "/api/chat",
            headers=hdr,
            json={"patient_id": pid, "message": "Can I take Napa and Seclo together?", "language": "en"},
        )
        assert c1.status_code == 200, c1.text
        s1 = c1.json()["session_id"]
        assert s1.startswith("ses-")

        # 2. Create a brand-new session (New Chat) and send a second topic
        s2_resp = client.post(f"/api/chat/{pid}/sessions", headers=hdr, json={"title": "New Conversation"})
        assert s2_resp.status_code == 200
        s2 = s2_resp.json()["id"]
        c2 = client.post(
            "/api/chat",
            headers=hdr,
            json={"patient_id": pid, "session_id": s2, "message": "What is my blood pressure routine?", "language": "en"},
        )
        assert c2.status_code == 200
        assert c2.json()["session_id"] == s2

        # 3. Both sessions appear in Previous History with accurate message counts
        sessions = client.get(f"/api/chat/{pid}/sessions", headers=hdr).json()
        assert len(sessions) == 2
        assert {s["id"] for s in sessions} == {s1, s2}
        assert all(s["message_count"] == 2 for s in sessions)

        # 4. Loading messages for Session 1 returns only Session 1's messages
        m1 = client.get(f"/api/chat/{pid}/sessions/{s1}/messages", headers=hdr).json()
        assert len(m1) == 2
        assert "Napa" in m1[0]["content"]

        # 5. Clear Session 2 empties its messages but keeps Session 1 intact
        clr = client.post(f"/api/chat/{pid}/sessions/{s2}/clear", headers=hdr)
        assert clr.status_code == 200
        assert client.get(f"/api/chat/{pid}/sessions/{s2}/messages", headers=hdr).json() == []
        assert len(client.get(f"/api/chat/{pid}/sessions/{s1}/messages", headers=hdr).json()) == 2

        # 6. Delete Session 2 removes it cleanly; Clear All wipes remaining history
        assert client.delete(f"/api/chat/{pid}/sessions/{s2}", headers=hdr).status_code == 200
        assert len(client.get(f"/api/chat/{pid}/sessions", headers=hdr).json()) == 1
        assert client.delete(f"/api/chat/{pid}/history", headers=hdr).status_code == 200
        assert client.get(f"/api/chat/{pid}/sessions", headers=hdr).json() == []
