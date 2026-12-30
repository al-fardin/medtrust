import asyncio
from pathlib import Path
from app.db import init_db
from app.services.kb_manager import KBManager
from app.services.knowledge_graph import ClinicalKnowledgeGraph
from app.services.rag_orchestrator import (
    HybridClinicalRAGOrchestrator,
    weighted_rrf_fuse,
    safety_critic_check,
)


def test_weighted_rrf_fusion_and_deterministic_pinning():
    branches = {
        "bm25": [
            {"id": "c1", "content": "Seclo is Omeprazole", "source_ref": "BNF", "pinned": False},
            {"id": "c2", "content": "General note", "source_ref": "Doc", "pinned": False},
        ],
        "vector": [
            {"id": "c2", "content": "General note", "source_ref": "Doc", "pinned": False},
            {"id": "c1", "content": "Seclo is Omeprazole", "source_ref": "BNF", "pinned": False},
        ],
        "deterministic": [
            {"id": "rule-1", "content": "MAJOR: Omeprazole + Clopidogrel", "source_ref": "FDA", "pinned": True},
        ],
    }
    fused = weighted_rrf_fuse(branches, {"bm25": 1.0, "vector": 1.0, "graph": 1.2, "deterministic": 2.0})
    assert fused[0]["id"] == "rule-1"
    assert fused[0]["pinned"] is True
    assert all("rrf_score" in item for item in fused)


def test_safety_critic_blocks_stop_medicine_directive():
    unsafe_draft = {
        "plain_summary": "You must immediately stop taking Bizoran right now because of potassium.",
        "urgency": "amber",
        "next_steps": ["Stop taking Bizoran today."],
        "doctor_questions": ["Should we adjust my dose?"],
    }
    verdict = safety_critic_check(unsafe_draft, evidence=[{"id": "rule-1", "content": "ARB potassium caution"}])
    assert verdict["passed"] is False
    assert verdict["rewritten"] is True
    assert "do not stop" in verdict["safe_draft"]["plain_summary"].lower() or "বন্ধ করবেন না" in verdict["safe_draft"]["plain_summary"]


def test_emergency_fast_path_and_crag_trace_persistence(tmp_path: Path):
    conn = init_db(tmp_path / "rag.db")
    try:
        kb = KBManager()
        kb.seed_clinical_kb(conn)
        kg = ClinicalKnowledgeGraph()
        kg.sync_from_seed(conn)

        conn.execute(
            """INSERT INTO patients (id, name, age, sex, is_pregnant, is_lactating, allergies, chronic_conditions, emergency_contact, preferred_language)
               VALUES ('p1', 'Abdul Karim', 62, 'male', 0, 0, '["Penicillin"]', '["Hypertension"]', '{}', 'bn')"""
        )
        conn.commit()

        orch = HybridClinicalRAGOrchestrator()

        # 1. Emergency Fast-Path test (offline without API key still works!)
        emg_res = asyncio.run(
            orch.run(conn, patient_id="p1", query="হঠাৎ তীব্র বুকে ব্যথা ও শ্বাসকষ্ট হচ্ছে", mode="chat", language="bn")
        )
        assert emg_res["emergency_alert"]["triggered"] is True
        assert any(n["id"] == "emergency_fast_path" and n["status"] == "triggered" for n in emg_res["trace"]["nodes"])

        # Trace persisted in SQLite
        row = conn.execute("SELECT id FROM rag_traces WHERE id = ?", (emg_res["trace_id"],)).fetchone()
        assert row is not None

        # 2. Normal query with brand -> CRAG bounded loop check
        res2 = asyncio.run(
            orch.run(conn, patient_id="p1", query="Seclo ar Clopid ki eksathe khawa jabe?", mode="chat", language="banglish")
        )
        assert res2["trace"]["crag"]["loop_count"] <= 2
        assert "bm25" in res2["trace"]["branches_activated"]
        assert "graph" in res2["trace"]["branches_activated"]
        assert len(res2["citations"]) >= 1
    finally:
        conn.close()
