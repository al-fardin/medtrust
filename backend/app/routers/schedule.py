from __future__ import annotations

from fastapi import APIRouter, HTTPException
from app.db import get_conn
from app.services.scheduler import build_peak_schedule

router = APIRouter(prefix="/schedule", tags=["schedule"])


@router.get("/{patient_id}")
def get_patient_schedule(patient_id: str):
    conn = get_conn()
    try:
        if not conn.execute("SELECT id FROM patients WHERE id = ?", (patient_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Patient not found")
        med_rows = conn.execute("SELECT * FROM medications WHERE patient_id = ?", (patient_id,)).fetchall()
        meds = []
        for m in med_rows:
            ings = conn.execute(
                "SELECT generic_name AS generic, drug_class, strength_value, strength_unit FROM medication_ingredients WHERE medication_id = ?",
                (m["id"],),
            ).fetchall()
            meds.append({**dict(m), "verified": bool(m["verified"]), "ingredients": [dict(i) for i in ings]})
        sched = build_peak_schedule(meds)
        return {"patient_id": patient_id, **sched}
    finally:
        conn.close()
