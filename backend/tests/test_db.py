from pathlib import Path
from app.db import init_db
from app.config import save_api_key, get_masked_api_key, get_public_settings


def test_init_db_creates_tables_and_fts5_triggers(tmp_path: Path):
    db_path = tmp_path / "test_medtrust.db"
    conn = init_db(db_path)
    try:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            ).fetchall()
        }
        expected = {
            "patients",
            "prescriptions",
            "medications",
            "medication_ingredients",
            "lab_reports",
            "lab_biomarkers",
            "symptom_logs",
            "safety_audits",
            "kb_documents",
            "kb_chunks",
            "kb_chunks_fts",
            "graph_nodes",
            "graph_edges",
            "chat_messages",
            "rag_traces",
            "app_settings",
        }
        assert expected.issubset(tables)

        # Verify FTS5 insert trigger + BM25 query
        conn.execute(
            """INSERT INTO kb_documents (id, source_type, title, source_ref, content)
               VALUES ('doc1', 'seed_clinical', 'PPI Timing', 'BNF', 'Omeprazole timing guide')"""
        )
        conn.execute(
            """INSERT INTO kb_chunks (id, document_id, source_type, title, source_ref, content, embedding_model, embedding_dim)
               VALUES ('ch1', 'doc1', 'seed_clinical', 'PPI Timing', 'BNF', 'Take Omeprazole 30 minutes before breakfast on empty stomach.', 'text-embedding-3-small', 1536)"""
        )
        conn.commit()

        hits = conn.execute(
            "SELECT id, bm25(kb_chunks_fts) FROM kb_chunks_fts WHERE kb_chunks_fts MATCH 'Omeprazole'"
        ).fetchall()
        assert len(hits) == 1
        assert hits[0][0] == "ch1"

        # Verify delete trigger removes from FTS5
        conn.execute("DELETE FROM kb_chunks WHERE id = 'ch1'")
        conn.commit()
        hits_after = conn.execute(
            "SELECT id FROM kb_chunks_fts WHERE kb_chunks_fts MATCH 'Omeprazole'"
        ).fetchall()
        assert hits_after == []
    finally:
        conn.close()


def test_api_key_masking_never_leaks_secret(tmp_path: Path, monkeypatch):
    env_file = tmp_path / ".env"
    monkeypatch.setenv("MEDTRUST_ENV_FILE", str(env_file))
    db_path = tmp_path / "settings.db"
    conn = init_db(db_path)
    try:
        secret = "sk-proj-1234567890abcdef"
        save_api_key(secret)
        masked = get_masked_api_key()
        assert masked == "sk-...cdef"
        assert secret not in masked

        public = get_public_settings(conn)
        assert public["api_key_configured"] is True
        assert public["api_key_masked"] == "sk-...cdef"
        assert secret not in str(public)
    finally:
        conn.close()
