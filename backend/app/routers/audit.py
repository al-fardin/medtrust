from __future__ import annotations

import json
import uuid
from fastapi import APIRouter, Depends, HTTPException
from app.db import get_conn
from app.services.auth_service import assert_patient_access, get_optional_user
from app.services.clinical_rules import run_deterministic_audit
from app.services.rag_orchestrator import HybridClinicalRAGOrchestrator

router = APIRouter(prefix="/audit", tags=["audit"])


@router.post("/{patient_id}/run")
async def run_safety_audit(patient_id: str, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        p_row = assert_patient_access(conn, patient_id, user)
        patient = {
            **dict(p_row),
            "is_pregnant": bool(p_row["is_pregnant"]),
            "is_lactating": bool(p_row["is_lactating"]),
            "allergies": json.loads(p_row["allergies"] or "[]"),
            "chronic_conditions": json.loads(p_row["chronic_conditions"] or "[]"),
        }
        med_rows = conn.execute("SELECT * FROM medications WHERE patient_id = ?", (patient_id,)).fetchall()
        meds = []
        for m in med_rows:
            ings = conn.execute(
                "SELECT generic_name AS generic, drug_class, strength_value, strength_unit FROM medication_ingredients WHERE medication_id = ?",
                (m["id"],),
            ).fetchall()
            meds.append({**dict(m), "verified": bool(m["verified"]), "ingredients": [dict(i) for i in ings]})

        labs = [
            dict(r)
            for r in conn.execute(
                """SELECT b.* FROM lab_biomarkers b
                   JOIN lab_reports r ON r.id = b.report_id
                   WHERE b.patient_id = ? AND r.verification_status = 'verified'""",
                (patient_id,),
            ).fetchall()
        ]
        rxs = [dict(r) for r in conn.execute("SELECT * FROM prescriptions WHERE patient_id = ?", (patient_id,)).fetchall()]

        findings = run_deterministic_audit(patient, meds, labs, rxs)
        overall_risk = findings.pop("overall_risk")

        # Also record a non-linear RAG X-Ray trace for full audit inspectability
        orch = HybridClinicalRAGOrchestrator()
        rag_res = await orch.run(
            conn,
            patient_id=patient_id,
            query="Full second-opinion clinical safety audit across active prescriptions, FDC ingredients, and latest lab reports",
            mode="audit",
            language=patient.get("preferred_language") or "en",
        )

        audit_id = f"aud-{uuid.uuid4().hex[:10]}"
        conn.execute(
            """INSERT INTO safety_audits (id, patient_id, triggered_by, overall_risk, findings_json, trace_id)
               VALUES (?, ?, 'manual', ?, ?, ?)""",
            (audit_id, patient_id, overall_risk, json.dumps(findings), rag_res["trace_id"]),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM safety_audits WHERE id = ?", (audit_id,)).fetchone()
        return {
            "id": row["id"],
            "patient_id": row["patient_id"],
            "overall_risk": row["overall_risk"],
            "trace_id": row["trace_id"],
            "created_at": row["created_at"],
            "findings": findings,
        }
    finally:
        conn.close()


@router.get("/{patient_id}/history")
def get_audit_history(patient_id: str, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)
        rows = conn.execute(
            "SELECT * FROM safety_audits WHERE patient_id = ? ORDER BY created_at DESC LIMIT 10",
            (patient_id,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "patient_id": r["patient_id"],
                "overall_risk": r["overall_risk"],
                "trace_id": r["trace_id"],
                "created_at": r["created_at"],
                "findings": json.loads(r["findings_json"] or "{}"),
            }
            for r in rows
        ]
    finally:
        conn.close()
