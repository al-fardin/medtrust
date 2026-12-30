from __future__ import annotations

import json
from datetime import date
from fastapi import APIRouter, HTTPException
from app.db import get_conn
from app.services.clinical_rules import run_deterministic_audit

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/{patient_id}/doctor-brief")
def get_doctor_visit_brief(patient_id: str):
    conn = get_conn()
    try:
        p_row = conn.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
        if not p_row:
            raise HTTPException(status_code=404, detail="Patient not found")
        patient = {
            **dict(p_row),
            "is_pregnant": bool(p_row["is_pregnant"]),
            "is_lactating": bool(p_row["is_lactating"]),
            "allergies": json.loads(p_row["allergies"] or "[]"),
            "chronic_conditions": json.loads(p_row["chronic_conditions"] or "[]"),
            "emergency_contact": json.loads(p_row["emergency_contact"] or "{}"),
        }

        med_rows = conn.execute(
            "SELECT * FROM medications WHERE patient_id = ? AND verified = 1", (patient_id,)
        ).fetchall()
        all_meds = []
        active_meds = []
        for m in med_rows:
            ings = conn.execute(
                "SELECT generic_name AS generic, drug_class, strength_value, strength_unit FROM medication_ingredients WHERE medication_id = ?",
                (m["id"],),
            ).fetchall()
            item = {**dict(m), "verified": True, "ingredients": [dict(i) for i in ings]}
            all_meds.append(item)
            if m["status"] == "active":
                active_meds.append(item)

        labs = [
            dict(r)
            for r in conn.execute(
                """SELECT b.* FROM lab_biomarkers b
                   JOIN lab_reports r ON r.id = b.report_id
                   WHERE b.patient_id = ? AND r.verification_status = 'verified'
                   ORDER BY b.measured_date DESC""",
                (patient_id,),
            ).fetchall()
        ]
        # Latest value per biomarker
        latest_labs_map: dict[str, dict] = {}
        for lab in labs:
            code = lab["canonical_code"].upper()
            if code not in latest_labs_map:
                latest_labs_map[code] = lab

        rxs = [dict(r) for r in conn.execute("SELECT * FROM prescriptions WHERE patient_id = ?", (patient_id,)).fetchall()]
        audit = run_deterministic_audit(patient, all_meds, list(latest_labs_map.values()), rxs)

        symptoms = [
            {
                "logged_at": r["logged_at"],
                "symptom_text": r["symptom_text"],
                "severity": r["severity"],
                "vitals": json.loads(r["vitals_json"] or "{}"),
            }
            for r in conn.execute(
                "SELECT * FROM symptom_logs WHERE patient_id = ? ORDER BY logged_at DESC LIMIT 5",
                (patient_id,),
            ).fetchall()
        ]

        priority_flags = (
            audit["allergy_alerts"]
            + audit["population_gates"]
            + audit["duplicate_ingredients"]
            + audit["drug_drug_interactions"]
            + audit["drug_lab_contraindications"]
            + audit["drug_condition_conflicts"]
        )

        return {
            "generated_date": date.today().isoformat(),
            "patient": patient,
            "overall_risk": audit["overall_risk"],
            "active_medications": active_meds,
            "latest_biomarkers": list(latest_labs_map.values()),
            "recent_symptoms": symptoms,
            "priority_safety_flags": priority_flags[:10],
            "doctor_questions": audit["doctor_questions"],
            "clinical_notice": "Prepared by MedTrust from patient-verified records to support physician consultation. Not a diagnosis or prescription.",
        }
    finally:
        conn.close()


@router.get("/{patient_id}/sos-card")
def get_sos_medical_card(patient_id: str):
    conn = get_conn()
    try:
        p_row = conn.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
        if not p_row:
            raise HTTPException(status_code=404, detail="Patient not found")
        meds = conn.execute(
            "SELECT id, brand_name, strength_label, frequency_pattern FROM medications WHERE patient_id = ? AND status = 'active' AND verified = 1",
            (patient_id,),
        ).fetchall()
        critical_meds = []
        for m in meds:
            ings = [
                r["generic_name"]
                for r in conn.execute("SELECT generic_name FROM medication_ingredients WHERE medication_id = ?", (m["id"],)).fetchall()
            ]
            critical_meds.append(
                {
                    "brand_name": m["brand_name"],
                    "generics": ings,
                    "strength": m["strength_label"],
                    "schedule": m["frequency_pattern"],
                }
            )
        return {
            "patient_name": p_row["name"],
            "age": p_row["age"],
            "sex": p_row["sex"],
            "blood_group": p_row["blood_group"] or "Unknown",
            "is_pregnant": bool(p_row["is_pregnant"]),
            "allergies": json.loads(p_row["allergies"] or "[]"),
            "chronic_conditions": json.loads(p_row["chronic_conditions"] or "[]"),
            "active_medications": critical_meds,
            "emergency_contact": json.loads(p_row["emergency_contact"] or "{}"),
            "updated_date": date.today().isoformat(),
        }
    finally:
        conn.close()
