import asyncio
from pathlib import Path
from fastapi.testclient import TestClient
from app.db import init_db
from app.services.formulary import FormularyResolver, resolve_biomarker_meta
from app.services.clinical_rules import run_deterministic_audit
from app.services.scheduler import build_peak_schedule
from app.services.openai_client import scrub_pii_from_text
from app.services.knowledge_graph import ClinicalKnowledgeGraph
from app.services.kb_manager import KBManager
from app.services.rag_orchestrator import HybridClinicalRAGOrchestrator, safety_critic_check


def test_critical_1_safety_critic_rewrites_all_patterns_in_next_steps():
    unsafe = {
        "plain_summary": "Review potassium with your doctor.",
        "urgency": "amber",
        "next_steps": [
            "Discontinue your medication immediately.",
            "ওষুধ বন্ধ করে দিন আজই।",
        ],
        "doctor_questions": ["Should we check potassium?"],
    }
    verdict = safety_critic_check(unsafe, evidence=[{"id": "r1", "content": "ARB potassium"}])
    assert verdict["passed"] is False
    assert verdict["rewritten"] is True
    joined = " ".join(verdict["safe_draft"]["next_steps"]).lower()
    assert "discontinue your medication" not in joined
    assert "ওষুধ বন্ধ করে দিন" not in joined


def test_critical_2_fdc_longest_ngram_preserves_second_ingredient():
    r = FormularyResolver()
    cases = {
        "Napa Extra 500": {"paracetamol", "caffeine"},
        "Osartil Plus 50/12.5mg": {"losartan", "hydrochlorothiazide"},
        "Telma AM 40/5": {"telmisartan", "amlodipine"},
        "Clopid AS 75/75": {"clopidogrel", "aspirin"},
        "Naprox Plus 500/20": {"naproxen", "esomeprazole"},
        "Amdocal Plus 5/50": {"amlodipine", "atenolol"},
    }
    for brand, expected_generics in cases.items():
        res = r.resolve_brand(brand)
        got = {i["generic"].lower() for i in res.ingredients}
        assert got == expected_generics, f"{brand} resolved to {got}, expected {expected_generics}"


def test_critical_3_biomarker_word_boundary_no_false_creatinine():
    assert resolve_biomarker_meta("Creatine Kinase") is None
    assert resolve_biomarker_meta("Microalbumin") is None
    meta = resolve_biomarker_meta("S. Creatinine")
    assert meta is not None and meta["code"] == "CREATININE"
    meta2 = resolve_biomarker_meta("Cr")
    assert meta2 is not None and meta2["code"] == "CREATININE"


def test_important_2_pii_scrubber_preserves_iso_dates():
    patient = {"name": "Abdul Karim", "emergency_contact": {"phone": "+880-1700-000000"}}
    raw = "Lab on 2026-12-22 vs 2026-03-18 for Abdul Karim, call +880-1700-000000."
    cleaned = scrub_pii_from_text(raw, patient)
    assert "2026-12-22" in cleaned
    assert "2026-03-18" in cleaned
    assert "Abdul Karim" not in cleaned
    assert "+880-1700-000000" not in cleaned


def test_important_5_scheduler_preserves_bid_doses_and_4h_thyrox_gap():
    r = FormularyResolver()
    # Scenario A: BID Ferix (1+0+1) + BID Coralcal-D (1+0+1) preserves all 4 doses without collapsing BID to 1
    bid_meds = [
        {"id": "m1", "brand_name": "Ferix", "strength_label": "150mg", "frequency_pattern": "1+0+1", "meal_relation": "after_meal", "status": "active", "verified": True, "ingredients": r.resolve_brand("Ferix").ingredients},
        {"id": "m2", "brand_name": "Coralcal-D", "strength_label": "500mg", "frequency_pattern": "1+0+1", "meal_relation": "after_meal", "status": "active", "verified": True, "ingredients": r.resolve_brand("Coralcal-D").ingredients},
    ]
    sched_bid = build_peak_schedule(bid_meds)
    ferix_bid = [s["id"] for s in sched_bid["slots"] for it in s["items"] if it["brand_name"] == "Ferix"]
    coral_bid = [s["id"] for s in sched_bid["slots"] for it in s["items"] if it["brand_name"] == "Coralcal-D"]
    assert len(ferix_bid) == 2
    assert len(coral_bid) == 2
    assert set(ferix_bid).isdisjoint(set(coral_bid))

    # Scenario B: Thyrox (06:00) + Coralcal-D (1+0+0) + Ferix (1+0+0) enforces >=4h gap from Thyrox AND >=2h between Calcium & Iron
    thy_meds = [
        {"id": "m3", "brand_name": "Thyrox", "strength_label": "50mcg", "frequency_pattern": "1+0+0", "meal_relation": "empty_stomach", "status": "active", "verified": True, "ingredients": r.resolve_brand("Thyrox").ingredients},
        {"id": "m4", "brand_name": "Coralcal-D", "strength_label": "500mg", "frequency_pattern": "1+0+0", "meal_relation": "after_meal", "status": "active", "verified": True, "ingredients": r.resolve_brand("Coralcal-D").ingredients},
        {"id": "m5", "brand_name": "Ferix", "strength_label": "150mg", "frequency_pattern": "1+0+0", "meal_relation": "after_meal", "status": "active", "verified": True, "ingredients": r.resolve_brand("Ferix").ingredients},
    ]
    sched_thy = build_peak_schedule(thy_meds)
    thyrox_slots = [s["id"] for s in sched_thy["slots"] for it in s["items"] if it["brand_name"] == "Thyrox"]
    coral_slots = [s["id"] for s in sched_thy["slots"] for it in s["items"] if it["brand_name"] == "Coralcal-D"]
    ferix_slots = [s["id"] for s in sched_thy["slots"] for it in s["items"] if it["brand_name"] == "Ferix"]
    assert thyrox_slots == ["early_morning_empty"]
    assert "with_breakfast" not in coral_slots
    assert "with_breakfast" not in ferix_slots
    assert set(coral_slots).isdisjoint(set(ferix_slots))


def test_important_8_parent_class_overlap_and_warfarin_aspirin():
    r = FormularyResolver()
    patient = {"id": "p1", "age": 55, "sex": "male", "is_pregnant": False, "is_lactating": False, "allergies": [], "chronic_conditions": []}
    meds = [
        {"id": "m1", "brand_name": "Voltalin", "status": "active", "verified": True, "ingredients": r.resolve_brand("Voltalin").ingredients},
        {"id": "m2", "brand_name": "Tory", "status": "active", "verified": True, "ingredients": r.resolve_brand("Tory").ingredients},
        {"id": "m3", "brand_name": "Bisocor", "status": "active", "verified": True, "ingredients": r.resolve_brand("Bisocor").ingredients},
        {"id": "m4", "brand_name": "Propranol", "status": "active", "verified": True, "ingredients": r.resolve_brand("Propranol").ingredients},
        {"id": "m5", "brand_name": "Warf", "status": "active", "verified": True, "ingredients": r.resolve_brand("Warf").ingredients},
        {"id": "m6", "brand_name": "Ecosprin", "status": "active", "verified": True, "ingredients": r.resolve_brand("Ecosprin").ingredients},
    ]
    audit = run_deterministic_audit(patient, meds, [], [])
    dup_text = " ".join(f["title"] for f in audit["duplicate_ingredients"]).lower()
    assert "nsaid" in dup_text
    assert "beta blocker" in dup_text
    ddi_text = " ".join(f["title"] for f in audit["drug_drug_interactions"]).lower()
    assert "bleeding" in ddi_text


def test_important_9_cross_patient_kg_condition_node_survives_delete(tmp_path: Path):
    conn = init_db(tmp_path / "kg2.db")
    try:
        kg = ClinicalKnowledgeGraph()
        for pid in ("pA", "pB"):
            conn.execute(
                "INSERT INTO patients (id, name, age, sex, chronic_conditions) VALUES (?, ?, 50, 'male', '[\"Hypertension\"]')",
                (pid, pid),
            )
        conn.commit()
        kg.sync_patient_records(conn, "pA")
        kg.sync_patient_records(conn, "pB")

        # Delete pA's patient-scoped rows
        conn.execute("DELETE FROM graph_edges WHERE patient_id = 'pA'")
        conn.execute("DELETE FROM graph_nodes WHERE patient_id = 'pA'")
        conn.commit()

        # Shared condition:hypertension node must STILL exist for pB
        node = conn.execute("SELECT * FROM graph_nodes WHERE node_id = 'condition:hypertension'").fetchone()
        assert node is not None
        assert node["patient_id"] is None
    finally:
        conn.close()


def test_important_6_emergency_ignores_stale_or_unverified_labs_and_short_circuits(tmp_path: Path):
    conn = init_db(tmp_path / "emg.db")
    try:
        KBManager().seed_clinical_kb(conn)
        ClinicalKnowledgeGraph().sync_from_seed(conn)
        conn.execute("INSERT INTO patients (id, name, age, sex) VALUES ('p1', 'Test', 50, 'male')")
        # Old panic lab (resolved later) + unverified panic lab
        conn.execute("INSERT INTO lab_reports (id, patient_id, lab_name, report_date, verification_status) VALUES ('r_old', 'p1', 'Lab', '2025-01-01', 'verified')")
        conn.execute("INSERT INTO lab_biomarkers (id, report_id, patient_id, test_name, canonical_code, value_numeric, unit, status, measured_date) VALUES ('b1', 'r_old', 'p1', 'FBS', 'FBS', 45, 'mg/dL', 'critical', '2025-01-01')")
        conn.execute("INSERT INTO lab_reports (id, patient_id, lab_name, report_date, verification_status) VALUES ('r_new', 'p1', 'Lab', '2026-12-20', 'verified')")
        conn.execute("INSERT INTO lab_biomarkers (id, report_id, patient_id, test_name, canonical_code, value_numeric, unit, status, measured_date) VALUES ('b2', 'r_new', 'p1', 'FBS', 'FBS', 95, 'mg/dL', 'normal', '2026-12-20')")
        conn.execute("INSERT INTO lab_reports (id, patient_id, lab_name, report_date, verification_status) VALUES ('r_unv', 'p1', 'Lab', '2026-12-28', 'pending_review')")
        conn.execute("INSERT INTO lab_biomarkers (id, report_id, patient_id, test_name, canonical_code, value_numeric, unit, status, measured_date) VALUES ('b3', 'r_unv', 'p1', 'FBS', 'FBS', 40, 'mg/dL', 'critical', '2026-12-28')")
        conn.commit()

        orch = HybridClinicalRAGOrchestrator()
        # Normal query should NOT trigger emergency from old/unverified panic labs
        res_ok = asyncio.run(orch.run(conn, "p1", "When should I take Seclo?", mode="chat", language="en"))
        assert res_ok["emergency_alert"]["triggered"] is False

        # True emergency query short-circuits CRAG loops immediately
        res_emg = asyncio.run(orch.run(conn, "p1", "Severe chest pain right now", mode="chat", language="en"))
        assert res_emg["emergency_alert"]["triggered"] is True
        assert res_emg["trace"]["crag"]["loop_count"] == 0
    finally:
        conn.close()


def test_important_1_and_10_api_security_supersede_and_seed_guard(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MEDTRUST_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MEDTRUST_ENV_FILE", str(tmp_path / ".env"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    from app.main import create_app

    with TestClient(create_app()) as client:
        # 1. File drive-letter escape blocked (400, not 200/500)
        bad_file = client.get("/api/files/C:test.txt")
        assert bad_file.status_code == 400

        # 2. Disallowed upload extension (.html) rejected with 400
        p = client.post("/api/patients", json={"name": "SecTest", "age": 40, "sex": "male"}).json()
        bad_up = client.post(
            "/api/prescriptions/extract",
            data={"patient_id": p["id"]},
            files={"file": ("evil.html", b"<script>alert(1)</script>", "text/html")},
        )
        assert bad_up.status_code == 400

        # 3. Seed clinical doc cannot be deleted via API (403)
        docs = client.get("/api/kb/documents").json()
        seed_doc = next(d for d in docs if d["source_type"] == "seed_clinical")
        del_seed = client.delete(f"/api/kb/documents/{seed_doc['id']}")
        assert del_seed.status_code == 403

        # 4. Superseding older Rx updates old Rx's KB chunk to SUPERSEDED
        rx1 = client.post(
            "/api/prescriptions/manual",
            json={
                "patient_id": p["id"],
                "doctor_name": "Dr Old",
                "prescribed_date": "2026-01-01",
                "medications": [{"brand_name": "Seclo", "strength_label": "20mg"}],
            },
        ).json()
        client.post(
            f"/api/prescriptions/{rx1['id']}/verify",
            json={"record_mode": "active_current", "medications": [{"brand_name": "Seclo", "strength_label": "20mg"}]},
        )
        rx2 = client.post(
            "/api/prescriptions/manual",
            json={
                "patient_id": p["id"],
                "doctor_name": "Dr New",
                "prescribed_date": "2026-12-01",
                "medications": [{"brand_name": "Pantonix", "strength_label": "20mg"}],
            },
        ).json()
        client.post(
            f"/api/prescriptions/{rx2['id']}/verify",
            json={
                "record_mode": "active_current",
                "supersede_prescription_id": rx1["id"],
                "medications": [{"brand_name": "Pantonix", "strength_label": "20mg"}],
            },
        )
        from app.db import get_conn
        conn = get_conn()
        try:
            row = conn.execute("SELECT content FROM kb_documents WHERE id = ?", (f"kb-{rx1['id']}",)).fetchone()
            assert row is not None
            assert "superseded" in row["content"].lower()
            assert "active_current" not in row["content"].lower()
        finally:
            conn.close()


def test_polish_sulfa_allergy_does_not_flag_ferrous_sulfate_and_formulary_120_plus():
    r = FormularyResolver()
    assert len(r.get_all_brands()) >= 120
    patient = {
        "id": "p1",
        "age": 45,
        "sex": "female",
        "is_pregnant": False,
        "is_lactating": False,
        "allergies": ["Sulfa"],
        "chronic_conditions": [],
    }
    meds = [
        {"id": "m1", "brand_name": "Ferix", "status": "active", "verified": True, "ingredients": r.resolve_brand("Ferix").ingredients},
    ]
    audit = run_deterministic_audit(patient, meds, [], [])
    assert audit["allergy_alerts"] == []

