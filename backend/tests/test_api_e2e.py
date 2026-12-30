from pathlib import Path
from fastapi.testclient import TestClient


def make_client(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MEDTRUST_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MEDTRUST_ENV_FILE", str(tmp_path / ".env"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    from app.main import create_app

    app = create_app()
    return TestClient(app)


def test_full_api_e2e_flow_without_api_key(tmp_path: Path, monkeypatch):
    with make_client(tmp_path, monkeypatch) as client:
        # 1. Create a real patient via production API
        r = client.post(
            "/api/patients",
            json={
                "name": "Test Patient",
                "age": 60,
                "sex": "male",
                "weight_kg": 70,
                "blood_group": "B+",
                "allergies": ["Penicillin"],
                "chronic_conditions": ["Hypertension", "CKD"],
                "emergency_contact": {"name": "Family Member", "phone": "+8801700000000"},
                "preferred_language": "bn",
            },
        )
        assert r.status_code == 200
        pid = r.json()["id"]

        # Add active prescription with FDC duplicate, DDI, NSAID, Iron + Calcium
        rx_active = client.post(
            "/api/prescriptions/manual",
            json={
                "patient_id": pid,
                "doctor_name": "Dr. Cardiology",
                "specialty": "Cardiology",
                "prescribed_date": "2026-12-01",
                "diagnosis": "Hypertension",
                "record_mode": "active_current",
                "medications": [
                    {"brand_name": "Bizoran", "strength_label": "5/20mg", "frequency_pattern": "1+0+0", "meal_relation": "after_food", "med_course_type": "chronic_ongoing"},
                    {"brand_name": "Amlocard", "strength_label": "5mg", "frequency_pattern": "0+0+1", "meal_relation": "after_food", "med_course_type": "chronic_ongoing"},
                    {"brand_name": "Seclo", "strength_label": "20mg", "frequency_pattern": "1+0+1", "meal_relation": "before_food", "med_course_type": "chronic_ongoing"},
                    {"brand_name": "Clopid", "strength_label": "75mg", "frequency_pattern": "0+1+0", "meal_relation": "after_food", "med_course_type": "chronic_ongoing"},
                    {"brand_name": "Voltalin", "strength_label": "50mg", "frequency_pattern": "1+0+1", "meal_relation": "after_food", "med_course_type": "short_course"},
                    {"brand_name": "Ferix", "strength_label": "150mg", "frequency_pattern": "1+0+0", "meal_relation": "after_food", "med_course_type": "chronic_ongoing"},
                    {"brand_name": "Coralcal-D", "strength_label": "500mg", "frequency_pattern": "0+1+0", "meal_relation": "after_food", "med_course_type": "chronic_ongoing"},
                ],
            },
        )
        assert rx_active.status_code == 200
        rx_active_data = rx_active.json()
        v1 = client.post(
            f"/api/prescriptions/{rx_active_data['id']}/verify",
            json={
                "record_mode": "active_current",
                "medications": [
                    {
                        "id": m["id"],
                        "brand_name": m["brand_name"],
                        "strength_label": m["strength_label"],
                        "frequency_pattern": m["frequency_pattern"],
                        "meal_relation": m["meal_relation"],
                        "med_course_type": m["med_course_type"],
                        "status": "active",
                    }
                    for m in rx_active_data["medications"]
                ],
            },
        )
        assert v1.status_code == 200

        # Add historical prescription that must be excluded from active schedule & audit
        rx_hist = client.post(
            "/api/prescriptions/manual",
            json={
                "patient_id": pid,
                "doctor_name": "Dr. Past",
                "specialty": "Medicine",
                "prescribed_date": "2025-05-01",
                "diagnosis": "URTI",
                "record_mode": "historical_archive",
                "medications": [
                    {"brand_name": "Azith", "strength_label": "500mg", "frequency_pattern": "1+0+0", "meal_relation": "after_food", "med_course_type": "short_course"},
                ],
            },
        )
        assert rx_hist.status_code == 200

        # Add 3 multi-date lab reports with elevated Creatinine
        for dt, cr in [("2026-06-01", 1.3), ("2026-09-01", 1.6), ("2026-12-01", 1.9)]:
            lab = client.post(
                "/api/labs/manual",
                json={
                    "patient_id": pid,
                    "lab_name": "Diagnostic Center",
                    "report_date": dt,
                    "report_type": "RFT",
                    "biomarkers": [
                        {"test_name": "Serum Creatinine", "canonical_code": "CREATININE", "value_numeric": cr, "unit": "mg/dL", "ref_low": 0.7, "ref_high": 1.3},
                    ],
                },
            )
            assert lab.status_code == 200
            lab_data = lab.json()
            vlab = client.post(
                f"/api/labs/{lab_data['id']}/verify",
                json={
                    "biomarkers": [
                        {"test_name": "Serum Creatinine", "canonical_code": "CREATININE", "value_numeric": cr, "unit": "mg/dL", "ref_low": 0.7, "ref_high": 1.3},
                    ]
                },
            )
            assert vlab.status_code == 200

        # 2. Schedule excludes historical Azith, includes active meds, spaces Iron & Calcium
        sched = client.get(f"/api/schedule/{pid}")
        assert sched.status_code == 200
        sdata = sched.json()
        all_brands = [item["brand_name"] for slot in sdata["slots"] for item in slot["items"]]
        assert "Bizoran" in all_brands
        assert "Azith" not in all_brands
        assert len(sdata["spacing_notes"]) >= 1

        # 3. Audit catches FDC hidden duplicate, DDI, Drug-Lab contraindication
        aud = client.post(f"/api/audit/{pid}/run")
        assert aud.status_code == 200
        adata = aud.json()
        assert adata["overall_risk"] == "red"
        assert len(adata["findings"]["duplicate_ingredients"]) >= 1
        assert len(adata["findings"]["drug_drug_interactions"]) >= 1
        assert len(adata["findings"]["drug_lab_contraindications"]) >= 1
        assert len(adata["findings"]["doctor_questions"]) >= 3

        # 4. Lab trends return multi-date history
        trends = client.get(f"/api/labs/{pid}/trends")
        assert trends.status_code == 200
        tdata = trends.json()
        assert "CREATININE" in tdata["series"]
        assert len(tdata["series"]["CREATININE"]["points"]) == 3

        # 5. Symptom log auto-correlates side effects
        sym = client.post(
            "/api/symptoms",
            json={
                "patient_id": pid,
                "symptom_text": "Having ankle swelling and dizziness since yesterday",
                "severity": 2,
                "vitals": {"bp_sys": 124, "bp_dia": 78},
            },
        )
        assert sym.status_code == 200
        assert len(sym.json()["correlated_med_notes"]) >= 1

        # 6. Doctor Brief & SOS Card
        brief = client.get(f"/api/reports/{pid}/doctor-brief")
        assert brief.status_code == 200
        assert brief.json()["patient"]["blood_group"] == "B+"
        assert len(brief.json()["active_medications"]) >= 5

        sos = client.get(f"/api/reports/{pid}/sos-card")
        assert sos.status_code == 200
        assert "Penicillin" in sos.json()["allergies"]

        # 7. Care Chat + RAG X-Ray Trace + Knowledge Graph
        chat = client.post(
            "/api/chat",
            json={
                "patient_id": pid,
                "message": "Seclo ar Clopid eksathe khaoa ki safe?",
                "language": "banglish",
            },
        )
        assert chat.status_code == 200
        cdata = chat.json()
        assert cdata["trace_id"]
        trace = client.get(f"/api/traces/{cdata['trace_id']}")
        assert trace.status_code == 200
        assert "nodes" in trace.json()

        graph = client.get(f"/api/graph/{pid}")
        assert graph.status_code == 200
        assert len(graph.json()["nodes"]) >= 5

        # 8. Dynamic KB upload & delete
        kb_up = client.post(
            "/api/kb/documents/text",
            json={
                "title": "Local Clinic Note",
                "source_ref": "Hospital Guide",
                "content": "Always bring blood sugar logbook to diabetes follow-up visits.",
            },
        )
        assert kb_up.status_code == 200
        doc_id = kb_up.json()["id"]
        kb_del = client.delete(f"/api/kb/documents/{doc_id}")
        assert kb_del.status_code == 200

        # 9. Settings masks API key
        s_put = client.put(
            "/api/settings",
            json={"openai_api_key": "sk-test-secret-99887766", "chat_model": "gpt-4o"},
        )
        assert s_put.status_code == 200
        s_get = client.get("/api/settings").json()
        assert s_get["api_key_configured"] is True
        assert s_get["api_key_masked"] == "sk-...7766"
        assert "sk-test-secret-99887766" not in str(s_get)
