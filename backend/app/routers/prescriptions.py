from __future__ import annotations

import json
import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from app.config import get_uploads_dir
from app.db import get_conn
from app.schemas import ManualPrescriptionCreate, PrescriptionVerifyIn
from app.services.auth_service import assert_patient_access, get_optional_user
from app.services.extractors import extract_prescription_from_upload
from app.services.formulary import FormularyResolver
from app.services.kb_manager import KBManager
from app.services.knowledge_graph import ClinicalKnowledgeGraph

router = APIRouter(prefix="/prescriptions", tags=["prescriptions"])


def _load_prescription(conn, rx_id: str) -> dict:
    rx = conn.execute("SELECT * FROM prescriptions WHERE id = ?", (rx_id,)).fetchone()
    if not rx:
        raise HTTPException(status_code=404, detail="Prescription not found")
    meds = conn.execute("SELECT * FROM medications WHERE prescription_id = ?", (rx_id,)).fetchall()
    med_list = []
    for m in meds:
        ings = conn.execute(
            "SELECT generic_name AS generic, drug_class, strength_value, strength_unit FROM medication_ingredients WHERE medication_id = ?",
            (m["id"],),
        ).fetchall()
        med_list.append({**dict(m), "verified": bool(m["verified"]), "ingredients": [dict(i) for i in ings]})
    ext_meta = json.loads(rx["extraction_json"] or "{}")
    file_url = f"/api/files/{Path(rx['raw_file_path']).name}" if rx["raw_file_path"] else None
    return {
        "id": rx["id"],
        "patient_id": rx["patient_id"],
        "doctor_name": rx["doctor_name"],
        "specialty": rx["specialty"],
        "prescribed_date": rx["prescribed_date"],
        "diagnosis": rx["diagnosis"],
        "raw_file_path": rx["raw_file_path"],
        "file_url": file_url,
        "record_mode": rx["record_mode"],
        "verification_status": rx["verification_status"],
        "superseded_by_id": rx["superseded_by_id"],
        "extraction_notes": ext_meta.get("extraction_notes", ""),
        "medications": med_list,
        "created_at": rx["created_at"],
    }


@router.get("")
def list_prescriptions(patient_id: str, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)
        rows = conn.execute(
            "SELECT id FROM prescriptions WHERE patient_id = ? ORDER BY prescribed_date DESC, created_at DESC",
            (patient_id,),
        ).fetchall()
        return [_load_prescription(conn, r["id"]) for r in rows]
    finally:
        conn.close()


@router.post("/extract")
async def extract_prescription(
    patient_id: str = Form(...),
    file: UploadFile = File(...),
    user: dict | None = Depends(get_optional_user),
):
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)

        raw_bytes = await file.read()
        if len(raw_bytes) > 15 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="File too large (max 15 MB)")
        ext = Path(file.filename or "").suffix.lower()
        if ext not in {".jpg", ".jpeg", ".png", ".webp", ".pdf"}:
            raise HTTPException(status_code=400, detail="Only JPG, PNG, WEBP, and PDF files are allowed.")
        safe_name = f"rx_{uuid.uuid4().hex[:12]}{ext}"
        dest = get_uploads_dir() / safe_name
        dest.write_bytes(raw_bytes)

        extracted = extract_prescription_from_upload(conn, file.filename or safe_name, raw_bytes, file.content_type or "image/jpeg")
        rx_id = f"rx-{uuid.uuid4().hex[:10]}"
        conn.execute(
            """INSERT INTO prescriptions (
                   id, patient_id, doctor_name, specialty, prescribed_date, diagnosis,
                   raw_file_path, extraction_json, record_mode, verification_status
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active_current', 'pending_review')""",
            (
                rx_id, patient_id, extracted["doctor_name"], extracted["specialty"],
                extracted["prescribed_date"], extracted["diagnosis"],
                str(dest), json.dumps({"extraction_notes": extracted.get("extraction_notes", "")}),
            ),
        )
        for m in extracted.get("medications", []):
            mid = f"med-{uuid.uuid4().hex[:10]}"
            conn.execute(
                """INSERT INTO medications (
                       id, prescription_id, patient_id, brand_name, strength_label,
                       frequency_pattern, meal_relation, med_course_type, duration_days,
                       start_date, status, confidence, verified, formulary_coverage
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'paused', ?, 0, ?)""",
                (
                    mid, rx_id, patient_id, m["brand_name"], m["strength_label"],
                    m["frequency_pattern"], m["meal_relation"], m["med_course_type"],
                    m.get("duration_days"), extracted["prescribed_date"],
                    m["confidence"], m["formulary_coverage"],
                ),
            )
            for ing in m.get("ingredients", []):
                conn.execute(
                    """INSERT INTO medication_ingredients (id, medication_id, generic_name, drug_class, strength_value, strength_unit)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (f"mi-{uuid.uuid4().hex[:10]}", mid, ing["generic"], ing["drug_class"], ing.get("strength_value", ""), ing.get("strength_unit", "")),
                )
        conn.commit()
        return _load_prescription(conn, rx_id)
    finally:
        conn.close()


@router.post("/manual")
def create_manual_prescription(payload: ManualPrescriptionCreate, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        assert_patient_access(conn, payload.patient_id, user)
        resolver = FormularyResolver()
        rx_id = f"rx-{uuid.uuid4().hex[:10]}"
        conn.execute(
            """INSERT INTO prescriptions (
                   id, patient_id, doctor_name, specialty, prescribed_date, diagnosis,
                   record_mode, verification_status
               ) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending_review')""",
            (rx_id, payload.patient_id, payload.doctor_name, payload.specialty, payload.prescribed_date, payload.diagnosis, payload.record_mode),
        )
        for m in payload.medications:
            mid = f"med-{uuid.uuid4().hex[:10]}"
            fb = [i.model_dump() for i in m.ingredients] if m.ingredients else None
            resolved = resolver.resolve_brand(m.brand_name, fallback_ingredients=fb)
            conn.execute(
                """INSERT INTO medications (
                       id, prescription_id, patient_id, brand_name, strength_label,
                       frequency_pattern, meal_relation, med_course_type, duration_days,
                       start_date, status, confidence, verified, formulary_coverage
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'paused', ?, 0, ?)""",
                (
                    mid, rx_id, payload.patient_id, m.brand_name, m.strength_label,
                    m.frequency_pattern, m.meal_relation, m.med_course_type,
                    m.duration_days, payload.prescribed_date, m.confidence, resolved.formulary_coverage,
                ),
            )
            for ing in resolved.ingredients:
                conn.execute(
                    """INSERT INTO medication_ingredients (id, medication_id, generic_name, drug_class, strength_value, strength_unit)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (f"mi-{uuid.uuid4().hex[:10]}", mid, ing["generic"], ing["drug_class"], ing.get("strength_value", ""), ing.get("strength_unit", "")),
                )
        conn.commit()
        return _load_prescription(conn, rx_id)
    finally:
        conn.close()


@router.post("/{rx_id}/verify")
def verify_prescription(rx_id: str, payload: PrescriptionVerifyIn, user: dict | None = Depends(get_optional_user)):
    """Human-in-the-Loop Verification Gate: confirms medicines, activates or archives, supersedes old Rx, updates KG & Hybrid KB."""
    conn = get_conn()
    try:
        rx = conn.execute("SELECT * FROM prescriptions WHERE id = ?", (rx_id,)).fetchone()
        if not rx:
            raise HTTPException(status_code=404, detail="Prescription not found")
        patient_id = rx["patient_id"]
        assert_patient_access(conn, patient_id, user)
        resolver = FormularyResolver()

        doc_name = payload.doctor_name or rx["doctor_name"]
        spec = payload.specialty if payload.specialty is not None else rx["specialty"]
        p_date = payload.prescribed_date or rx["prescribed_date"]
        diag = payload.diagnosis if payload.diagnosis is not None else rx["diagnosis"]

        conn.execute(
            """UPDATE prescriptions
               SET doctor_name = ?, specialty = ?, prescribed_date = ?, diagnosis = ?,
                   record_mode = ?, verification_status = 'verified'
               WHERE id = ?""",
            (doc_name, spec, p_date, diag, payload.record_mode, rx_id),
        )

        # Optional Supersede of an older prescription (and re-index its KB doc so RAG never cites stale active meds)
        if payload.supersede_prescription_id:
            old_rx = conn.execute(
                "SELECT * FROM prescriptions WHERE id = ? AND patient_id = ?",
                (payload.supersede_prescription_id, patient_id),
            ).fetchone()
            conn.execute(
                "UPDATE prescriptions SET superseded_by_id = ?, record_mode = 'historical_archive' WHERE id = ? AND patient_id = ?",
                (rx_id, payload.supersede_prescription_id, patient_id),
            )
            conn.execute(
                "UPDATE medications SET status = 'superseded' WHERE prescription_id = ? AND patient_id = ?",
                (payload.supersede_prescription_id, patient_id),
            )
            if old_rx:
                old_meds = conn.execute(
                    "SELECT brand_name, strength_label FROM medications WHERE prescription_id = ?",
                    (payload.supersede_prescription_id,),
                ).fetchall()
                sup_lines = [
                    f"SUPERSEDED / HISTORICAL Prescription by {old_rx['doctor_name']} on {old_rx['prescribed_date']} (superseded by {rx_id}). No longer active:"
                ] + [f"- {om['brand_name']} {om['strength_label']} (superseded)" for om in old_meds]
                KBManager().ingest_patient_text(
                    conn,
                    patient_id,
                    "patient_prescription",
                    f"kb-{payload.supersede_prescription_id}",
                    f"Superseded Rx: {old_rx['doctor_name']} ({old_rx['prescribed_date']})",
                    f"Superseded Prescription ({old_rx['prescribed_date']})",
                    "\n".join(sup_lines),
                    effective_date=old_rx["prescribed_date"],
                )

        # Replace medications with verified list
        conn.execute("DELETE FROM medications WHERE prescription_id = ?", (rx_id,))
        is_hist = payload.record_mode == "historical_archive"
        rx_lines = [f"Verified Prescription by {doc_name} ({spec}) on {p_date}. Diagnosis: {diag}. Mode: {payload.record_mode}."]

        for m in payload.medications:
            mid = m.id or f"med-{uuid.uuid4().hex[:10]}"
            fb = [i.model_dump() for i in m.ingredients] if m.ingredients else None
            resolved = resolver.resolve_brand(m.brand_name, fallback_ingredients=fb)
            final_status = "historical" if is_hist else (m.status if m.status in {"active", "completed", "paused"} else "active")
            conn.execute(
                """INSERT INTO medications (
                       id, prescription_id, patient_id, brand_name, strength_label,
                       frequency_pattern, meal_relation, med_course_type, duration_days,
                       start_date, status, confidence, verified, formulary_coverage
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1.0, 1, ?)""",
                (
                    mid, rx_id, patient_id, m.brand_name.strip(), m.strength_label,
                    m.frequency_pattern, m.meal_relation, m.med_course_type,
                    m.duration_days, p_date, final_status, resolved.formulary_coverage,
                ),
            )
            for ing in resolved.ingredients:
                conn.execute(
                    """INSERT INTO medication_ingredients (id, medication_id, generic_name, drug_class, strength_value, strength_unit)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (f"mi-{uuid.uuid4().hex[:10]}", mid, ing["generic"], ing["drug_class"], ing.get("strength_value", ""), ing.get("strength_unit", "")),
                )
            ing_text = ", ".join(i["generic"] for i in resolved.ingredients)
            rx_lines.append(f"- {m.brand_name} ({ing_text}) {m.strength_label} | {m.frequency_pattern} | {m.meal_relation} | {final_status}")

        conn.commit()
        KBManager().ingest_patient_text(
            conn, patient_id, "patient_prescription", f"kb-{rx_id}",
            f"Rx: {doc_name} ({p_date})", f"Verified Prescription ({p_date})",
            "\n".join(rx_lines), effective_date=p_date,
        )
        ClinicalKnowledgeGraph().sync_patient_records(conn, patient_id)
        return _load_prescription(conn, rx_id)
    finally:
        conn.close()


@router.delete("/{rx_id}")
def delete_prescription(rx_id: str, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        rx = conn.execute("SELECT patient_id, raw_file_path FROM prescriptions WHERE id = ?", (rx_id,)).fetchone()
        if not rx:
            raise HTTPException(status_code=404, detail="Prescription not found")
        patient_id = rx["patient_id"]
        assert_patient_access(conn, patient_id, user)
        if rx["raw_file_path"]:
            p = Path(rx["raw_file_path"])
            if p.exists() and p.is_file():
                p.unlink(missing_ok=True)
        conn.execute("DELETE FROM prescriptions WHERE id = ?", (rx_id,))
        conn.execute("DELETE FROM kb_documents WHERE id = ?", (f"kb-{rx_id}",))
        conn.commit()
        ClinicalKnowledgeGraph().sync_patient_records(conn, patient_id)
        return {"deleted": True}
    finally:
        conn.close()
