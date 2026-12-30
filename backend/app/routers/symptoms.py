from __future__ import annotations

import json
import uuid
from datetime import datetime
from fastapi import APIRouter, HTTPException
from app.db import get_conn
from app.schemas import SymptomCreate
from app.services.clinical_rules import correlate_symptom_with_meds, scan_emergency_red_flags

router = APIRouter(prefix="/symptoms", tags=["symptoms"])


@router.get("")
def list_symptoms(patient_id: str):
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM symptom_logs WHERE patient_id = ? ORDER BY logged_at DESC",
            (patient_id,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "patient_id": r["patient_id"],
                "logged_at": r["logged_at"],
                "symptom_text": r["symptom_text"],
                "severity": r["severity"],
                "vitals": json.loads(r["vitals_json"] or "{}"),
                "correlated_med_notes": json.loads(r["correlated_med_notes_json"] or "[]"),
            }
            for r in rows
        ]
    finally:
        conn.close()


@router.post("")
def create_symptom(payload: SymptomCreate):
    conn = get_conn()
    try:
        if not conn.execute("SELECT id FROM patients WHERE id = ?", (payload.patient_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Patient not found")
        meds = [
            dict(m)
            for m in conn.execute(
                "SELECT * FROM medications WHERE patient_id = ? AND status = 'active' AND verified = 1",
                (payload.patient_id,),
            ).fetchall()
        ]
        corr = correlate_symptom_with_meds(payload.symptom_text, meds)
        emergency = scan_emergency_red_flags(payload.symptom_text, payload.vitals, None)
        sid = f"sym-{uuid.uuid4().hex[:10]}"
        ts = payload.logged_at or datetime.now().isoformat(timespec="seconds")
        conn.execute(
            """INSERT INTO symptom_logs (id, patient_id, logged_at, symptom_text, severity, vitals_json, correlated_med_notes_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (sid, payload.patient_id, ts, payload.symptom_text.strip(), payload.severity, json.dumps(payload.vitals), json.dumps(corr)),
        )
        conn.commit()
        return {
            "id": sid,
            "patient_id": payload.patient_id,
            "logged_at": ts,
            "symptom_text": payload.symptom_text.strip(),
            "severity": payload.severity,
            "vitals": payload.vitals,
            "correlated_med_notes": corr,
            "emergency_alert": emergency,
        }
    finally:
        conn.close()


@router.delete("/{symptom_id}")
def delete_symptom(symptom_id: str):
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM symptom_logs WHERE id = ?", (symptom_id,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Symptom log not found")
        return {"deleted": True}
    finally:
        conn.close()
