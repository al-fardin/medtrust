from pathlib import Path
import numpy as np
from app.db import init_db
from app.services.openai_client import scrub_pii_from_text
from app.services.vector_store import BM25AndVectorStore
from app.services.knowledge_graph import ClinicalKnowledgeGraph
from app.services.kb_manager import KBManager


def test_pii_scrubber_removes_name_phone_address():
    patient = {
        "name": "Abdul Karim",
        "age": 62,
        "sex": "male",
        "emergency_contact": {"name": "Al Fardin", "phone": "+880-1700-000000"},
    }
    raw = "Patient Abdul Karim (phone +880-1700-000000, email karim@example.com) is 62yo male on Bizoran 5/20mg."
    cleaned = scrub_pii_from_text(raw, patient)
    assert "Abdul Karim" not in cleaned
    assert "+880-1700-000000" not in cleaned
    assert "karim@example.com" not in cleaned
    assert "Bizoran 5/20mg" in cleaned
    assert "62yo" in cleaned


def test_vector_store_handles_dimension_mismatch_gracefully(tmp_path: Path):
    conn = init_db(tmp_path / "vec.db")
    try:
        store = BM25AndVectorStore()
        conn.execute(
            "INSERT INTO kb_documents (id, source_type, title, source_ref, content) VALUES ('d1', 'seed_clinical', 'Doc1', 'BNF', 'Omeprazole info')"
        )
        vec8 = np.ones(8, dtype=np.float32)
        store.index_chunk(
            conn=conn,
            chunk_id="c1",
            document_id="d1",
            source_type="seed_clinical",
            patient_id=None,
            title="Doc1",
            source_ref="BNF",
            content="Omeprazole inhibits CYP2C19",
            embedding=vec8,
            embedding_model="old-model",
        )
        conn.commit()

        # Query with 16-dim vector -> must NOT crash, must flag reindex_required
        vec16 = np.ones(16, dtype=np.float32)
        hits, status = store.search_vector(conn, vec16, model="text-embedding-3-small", patient_id=None, top_k=5)
        assert hits == []
        assert status["reindex_required"] is True
        assert status["mismatched_chunks"] == 1
    finally:
        conn.close()


def test_knowledge_graph_3_hop_traversal(tmp_path: Path):
    conn = init_db(tmp_path / "kg.db")
    try:
        kg = ClinicalKnowledgeGraph()
        kg.sync_from_seed(conn)
        conn.execute(
            """INSERT INTO patients (id, name, age, sex, is_pregnant, is_lactating, allergies, chronic_conditions, emergency_contact, preferred_language)
               VALUES ('p1', 'Demo', 30, 'female', 1, 0, '[]', '["Hypertension"]', '{}', 'en')"""
        )
        conn.execute(
            """INSERT INTO prescriptions (id, patient_id, doctor_name, prescribed_date, record_mode, verification_status)
               VALUES ('rx1', 'p1', 'Dr X', '2026-12-01', 'active_current', 'verified')"""
        )
        conn.execute(
            """INSERT INTO medications (id, prescription_id, patient_id, brand_name, strength_label, frequency_pattern, meal_relation, med_course_type, status, confidence, verified, formulary_coverage)
               VALUES ('m1', 'rx1', 'p1', 'Bizoran', '5/20mg', '1+0+0', 'after_meal', 'chronic_ongoing', 'active', 0.95, 1, 'curated_verified')"""
        )
        conn.execute(
            """INSERT INTO medication_ingredients (id, medication_id, generic_name, drug_class, strength_value, strength_unit)
               VALUES ('mi1', 'm1', 'Olmesartan', 'ARB', '20', 'mg')"""
        )
        conn.commit()
        kg.sync_patient_records(conn, "p1")

        res = kg.multi_hop_query(conn, seed_entities=["Bizoran", "Olmesartan"], patient_id="p1", max_hops=3)
        paths_text = " ".join(p["summary"] for p in res["paths"]).lower()
        assert "olmesartan" in paths_text
        assert "arb" in paths_text
        assert len(res["paths"]) >= 1
    finally:
        conn.close()


def test_unstructured_kb_upload_isolated_from_deterministic_rules(tmp_path: Path):
    conn = init_db(tmp_path / "kb.db")
    try:
        kb = KBManager()
        kb.seed_clinical_kb(conn)
        doc = kb.ingest_unstructured_doc(
            conn=conn,
            filename="notes.txt",
            content_bytes=b"Experimental blog note claiming Paracetamol interacts with water.",
            title="Blog Note",
            source_ref="User Upload",
        )
        assert doc["source_type"] == "user_unstructured_doc"

        store = BM25AndVectorStore()
        bm25_hits = store.search_bm25(conn, "Paracetamol interacts water", patient_id=None, top_k=5)
        assert any(h["document_id"] == doc["id"] for h in bm25_hits)

        # Must NOT create curated INTERACTS_WITH edges
        bad_edges = conn.execute(
            "SELECT * FROM graph_edges WHERE trust_level = 'curated' AND target_id LIKE '%water%'"
        ).fetchall()
        assert bad_edges == []
    finally:
        conn.close()
