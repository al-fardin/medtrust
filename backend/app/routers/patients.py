from __future__ import annotations

import json
import uuid
from fastapi import APIRouter, Depends, HTTPException
from app.db import get_conn
from app.schemas import PatientCreate
from app.services.auth_service import assert_patient_access, get_optional_user
from app.services.formulary import resolve_biomarker_meta
from app.services.knowledge_graph import ClinicalKnowledgeGraph

router = APIRouter(prefix="/patients", tags=["patients"])


def _row_to_patient(row) -> dict:
    return {
        "id": row["id"],
        "user_id": row["user_id"] if "user_id" in row.keys() else None,
        "name": row["name"],
        "age": row["age"],
        "sex": row["sex"],
        "weight_kg": row["weight_kg"],
        "is_pregnant": bool(row["is_pregnant"]),
        "is_lactating": bool(row["is_lactating"]),
        "blood_group": row["blood_group"],
        "allergies": json.loads(row["allergies"] or "[]"),
        "chronic_conditions": json.loads(row["chronic_conditions"] or "[]"),
        "emergency_contact": json.loads(row["emergency_contact"] or "{}"),
        "preferred_language": row["preferred_language"],
        "created_at": row["created_at"],
    }


@router.get("")
def list_patients(user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        if user is not None:
            rows = conn.execute(
                "SELECT * FROM patients WHERE user_id = ? ORDER BY created_at ASC",
                (user["id"],),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM patients WHERE user_id IS NULL ORDER BY created_at DESC"
            ).fetchall()
        return [_row_to_patient(r) for r in rows]
    finally:
        conn.close()


@router.post("")
def create_patient(payload: PatientCreate, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        pid = f"pat-{uuid.uuid4().hex[:10]}"
        conn.execute(
            """INSERT INTO patients (
                   id, user_id, name, age, sex, weight_kg, is_pregnant, is_lactating, blood_group,
                   allergies, chronic_conditions, emergency_contact, preferred_language
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                pid,
                user["id"] if user is not None else None,
                payload.name.strip(),
                payload.age,
                payload.sex,
                payload.weight_kg,
                1 if payload.is_pregnant else 0,
                1 if payload.is_lactating else 0,
                payload.blood_group,
                json.dumps(payload.allergies),
                json.dumps(payload.chronic_conditions),
                json.dumps(payload.emergency_contact.model_dump()),
                payload.preferred_language,
            ),
        )
        conn.commit()
        ClinicalKnowledgeGraph().sync_patient_records(conn, pid)
        row = conn.execute("SELECT * FROM patients WHERE id = ?", (pid,)).fetchone()
        return _row_to_patient(row)
    finally:
        conn.close()


@router.delete("/{patient_id}")
def delete_patient(patient_id: str, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)
        cur = conn.execute("DELETE FROM patients WHERE id = ?", (patient_id,))
        conn.execute("DELETE FROM kb_documents WHERE patient_id = ?", (patient_id,))
        conn.execute("DELETE FROM graph_edges WHERE patient_id = ?", (patient_id,))
        conn.execute("DELETE FROM graph_nodes WHERE patient_id = ?", (patient_id,))
        conn.execute("DELETE FROM rag_traces WHERE patient_id = ?", (patient_id,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Patient not found")
        return {"deleted": True}
    finally:
        conn.close()


def _classify_biomarker_status(val: float | None, low: float | None, high: float | None, code: str) -> str:
    if val is None:
        return "normal"
    meta = resolve_biomarker_meta(code, code)
    if meta:
        if meta.get("panic_low") is not None and val <= float(meta["panic_low"]):
            return "critical"
        if meta.get("panic_high") is not None and val >= float(meta["panic_high"]):
            return "critical"
    if low is not None and val < low:
        return "low"
    if high is not None and val > high:
        return "high"
    return "normal"
