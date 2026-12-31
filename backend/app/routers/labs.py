from __future__ import annotations

import uuid
from collections import defaultdict
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from app.config import get_uploads_dir
from app.db import get_conn
from app.schemas import LabVerifyIn, ManualLabCreate
from app.services.auth_service import assert_patient_access, get_optional_user
from app.services.extractors import extract_lab_from_upload
from app.services.formulary import resolve_biomarker_meta
from app.services.kb_manager import KBManager
from app.services.knowledge_graph import ClinicalKnowledgeGraph

router = APIRouter(prefix="/labs", tags=["labs"])


def _classify_status(val: float | None, low: float | None, high: float | None, code: str) -> str:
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


def _enrich_biomarker(row: dict) -> dict:
    meta = resolve_biomarker_meta(row["test_name"], row["canonical_code"])
    st = row["status"]
    urgency = "red" if st == "critical" else ("amber" if st in {"high", "low"} else "green")
    next_step = (
        "Critical threshold — contact a physician or Emergency Department promptly."
        if st == "critical"
        else ("Discuss this out-of-range value with your doctor at your next visit; compare against past trends." if st in {"high", "low"} else "Within standard adult reference range; keep routine follow-up.")
    )
    return {
        **row,
        "plain_en": meta["plain_en"] if meta else "Diagnostic biomarker tracked in your clinical timeline.",
        "plain_bn": meta["plain_bn"] if meta else "আপনার ল্যাব রিপোর্টের একটি ডায়াগনস্টিক প্যারামিটার।",
        "urgency": urgency,
        "next_step": next_step,
    }


def _load_report(conn, rep_id: str) -> dict:
    rep = conn.execute("SELECT * FROM lab_reports WHERE id = ?", (rep_id,)).fetchone()
    if not rep:
        raise HTTPException(status_code=404, detail="Lab report not found")
    bms = conn.execute("SELECT * FROM lab_biomarkers WHERE report_id = ?", (rep_id,)).fetchall()
    file_url = f"/api/files/{Path(rep['raw_file_path']).name}" if rep["raw_file_path"] else None
    return {
        "id": rep["id"],
        "patient_id": rep["patient_id"],
        "lab_name": rep["lab_name"],
        "report_date": rep["report_date"],
        "report_type": rep["report_type"],
        "file_url": file_url,
        "verification_status": rep["verification_status"],
        "biomarkers": [_enrich_biomarker(dict(b)) for b in bms],
    }


@router.get("")
def list_lab_reports(patient_id: str, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)
        rows = conn.execute(
            "SELECT id FROM lab_reports WHERE patient_id = ? ORDER BY report_date DESC, created_at DESC",
            (patient_id,),
        ).fetchall()
        return [_load_report(conn, r["id"]) for r in rows]
    finally:
        conn.close()


@router.post("/extract")
async def extract_lab_report(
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
        safe_name = f"lab_{uuid.uuid4().hex[:12]}{ext}"
        dest = get_uploads_dir() / safe_name
        dest.write_bytes(raw_bytes)

        extracted = extract_lab_from_upload(conn, file.filename or safe_name, raw_bytes, file.content_type or "application/pdf")
        rep_id = f"lab-{uuid.uuid4().hex[:10]}"
        conn.execute(
            """INSERT INTO lab_reports (id, patient_id, lab_name, report_date, report_type, raw_file_path, verification_status)
               VALUES (?, ?, ?, ?, ?, ?, 'pending_review')""",
            (rep_id, patient_id, extracted["lab_name"], extracted["report_date"], extracted["report_type"], str(dest)),
        )
        for bm in extracted.get("biomarkers", []):
            st = _classify_status(bm.get("value_numeric"), bm.get("ref_low"), bm.get("ref_high"), bm["canonical_code"])
            conn.execute(
                """INSERT INTO lab_biomarkers (
                       id, report_id, patient_id, test_name, canonical_code, value_numeric,
                       value_text, unit, ref_low, ref_high, status, measured_date
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    f"bm-{uuid.uuid4().hex[:10]}", rep_id, patient_id, bm["test_name"], bm["canonical_code"],
                    bm.get("value_numeric"), bm.get("value_text", ""), bm.get("unit", ""),
                    bm.get("ref_low"), bm.get("ref_high"), st, extracted["report_date"],
                ),
            )
        conn.commit()
        return _load_report(conn, rep_id)
    finally:
        conn.close()


@router.post("/manual")
def create_manual_lab(payload: ManualLabCreate, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        assert_patient_access(conn, payload.patient_id, user)
        rep_id = f"lab-{uuid.uuid4().hex[:10]}"
        conn.execute(
            """INSERT INTO lab_reports (id, patient_id, lab_name, report_date, report_type, verification_status)
               VALUES (?, ?, ?, ?, ?, 'pending_review')""",
            (rep_id, payload.patient_id, payload.lab_name, payload.report_date, payload.report_type),
        )
        for bm in payload.biomarkers:
            meta = resolve_biomarker_meta(bm.test_name, bm.canonical_code)
            code = meta["code"] if meta else (bm.canonical_code or bm.test_name.upper().replace(" ", "_")[:24])
            low = bm.ref_low if bm.ref_low is not None else (meta["ref_low"] if meta else None)
            high = bm.ref_high if bm.ref_high is not None else (meta["ref_high"] if meta else None)
            st = _classify_status(bm.value_numeric, low, high, code)
            conn.execute(
                """INSERT INTO lab_biomarkers (
                       id, report_id, patient_id, test_name, canonical_code, value_numeric,
                       value_text, unit, ref_low, ref_high, status, measured_date
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    f"bm-{uuid.uuid4().hex[:10]}", rep_id, payload.patient_id, bm.test_name, code,
                    bm.value_numeric, bm.value_text or str(bm.value_numeric or ""),
                    bm.unit or (meta["unit"] if meta else ""), low, high, st, payload.report_date,
                ),
            )
        conn.commit()
        return _load_report(conn, rep_id)
    finally:
        conn.close()


@router.post("/{rep_id}/verify")
def verify_lab_report(rep_id: str, payload: LabVerifyIn, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        rep = conn.execute("SELECT * FROM lab_reports WHERE id = ?", (rep_id,)).fetchone()
        if not rep:
            raise HTTPException(status_code=404, detail="Lab report not found")
        patient_id = rep["patient_id"]
        assert_patient_access(conn, patient_id, user)
        lab_name = payload.lab_name or rep["lab_name"]
        rep_date = payload.report_date or rep["report_date"]
        rep_type = payload.report_type or rep["report_type"]

        conn.execute(
            "UPDATE lab_reports SET lab_name = ?, report_date = ?, report_type = ?, verification_status = 'verified' WHERE id = ?",
            (lab_name, rep_date, rep_type, rep_id),
        )
        conn.execute("DELETE FROM lab_biomarkers WHERE report_id = ?", (rep_id,))
        lines = [f"Verified Lab Report from {lab_name} on {rep_date} ({rep_type}):"]
        for bm in payload.biomarkers:
            meta = resolve_biomarker_meta(bm.test_name, bm.canonical_code)
            code = meta["code"] if meta else (bm.canonical_code or bm.test_name.upper().replace(" ", "_")[:24])
            low = bm.ref_low if bm.ref_low is not None else (meta["ref_low"] if meta else None)
            high = bm.ref_high if bm.ref_high is not None else (meta["ref_high"] if meta else None)
            unit = bm.unit or (meta["unit"] if meta else "")
            st = _classify_status(bm.value_numeric, low, high, code)
            conn.execute(
                """INSERT INTO lab_biomarkers (
                       id, report_id, patient_id, test_name, canonical_code, value_numeric,
                       value_text, unit, ref_low, ref_high, status, measured_date
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    f"bm-{uuid.uuid4().hex[:10]}", rep_id, patient_id, bm.test_name, code,
                    bm.value_numeric, bm.value_text or str(bm.value_numeric or ""),
                    unit, low, high, st, rep_date,
                ),
            )
            lines.append(f"- {bm.test_name} ({code}): {bm.value_numeric} {unit} (Ref {low}-{high}, status: {st})")
        conn.commit()
        KBManager().ingest_patient_text(
            conn, patient_id, "patient_lab", f"kb-{rep_id}",
            f"Lab: {lab_name} ({rep_date})", f"Diagnostic Report ({rep_date})",
            "\n".join(lines), effective_date=rep_date,
        )
        ClinicalKnowledgeGraph().sync_patient_records(conn, patient_id)
        return _load_report(conn, rep_id)
    finally:
        conn.close()


@router.get("/{patient_id}/trends")
def get_lab_trends(patient_id: str, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        p = assert_patient_access(conn, patient_id, user)
        pop_notice = None
        if p["age"] < 18:
            pop_notice = "Pediatric profile (<18y): Standard adult lab reference bands shown below do not replace pediatric age-adjusted ranges."
        elif p["is_pregnant"] or p["is_lactating"]:
            pop_notice = "Pregnancy/Lactation profile: Physiological lab ranges shift during pregnancy/lactation—always interpret with your OB/GYN."

        rows = conn.execute(
            """SELECT b.* FROM lab_biomarkers b
               JOIN lab_reports r ON r.id = b.report_id
               WHERE b.patient_id = ? AND b.value_numeric IS NOT NULL AND r.verification_status = 'verified'
               ORDER BY b.measured_date ASC, r.created_at ASC, b.id ASC""",
            (patient_id,),
        ).fetchall()

        grouped: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            grouped[r["canonical_code"].upper()].append(dict(r))

        series: dict[str, dict] = {}
        for code, pts in grouped.items():
            latest = pts[-1]
            meta = resolve_biomarker_meta(latest["test_name"], code)
            direction = "single_point"
            if len(pts) >= 2:
                first_v = float(pts[0]["value_numeric"])
                last_v = float(pts[-1]["value_numeric"])
                ref_h = latest["ref_high"]
                ref_l = latest["ref_low"]
                if abs(last_v - first_v) < 0.05 * max(1.0, abs(first_v)):
                    direction = "stable"
                elif ref_h is not None and last_v > ref_h:
                    direction = "worsening" if last_v > first_v else "improving"
                elif ref_l is not None and last_v < ref_l:
                    direction = "worsening" if last_v < first_v else "improving"
                else:
                    direction = "improving" if pts[0]["status"] != "normal" and latest["status"] == "normal" else "stable"

            series[code] = {
                "test_name": latest["test_name"],
                "unit": latest["unit"],
                "ref_low": latest["ref_low"],
                "ref_high": latest["ref_high"],
                "plain_en": meta["plain_en"] if meta else "Tracked diagnostic biomarker.",
                "plain_bn": meta["plain_bn"] if meta else "ল্যাব রিপোর্টের ট্রেন্ড প্যারামিটার।",
                "trend_direction": direction,
                "points": [
                    {"date": pt["measured_date"], "value": float(pt["value_numeric"]), "status": pt["status"]}
                    for pt in pts
                ],
            }

        return {"patient_id": patient_id, "population_notice": pop_notice, "series": series}
    finally:
        conn.close()


@router.delete("/{rep_id}")
def delete_lab_report(rep_id: str, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        rep = conn.execute("SELECT patient_id, raw_file_path FROM lab_reports WHERE id = ?", (rep_id,)).fetchone()
        if not rep:
            raise HTTPException(status_code=404, detail="Lab report not found")
        patient_id = rep["patient_id"]
        assert_patient_access(conn, patient_id, user)
        if rep["raw_file_path"]:
            p = Path(rep["raw_file_path"])
            if p.exists() and p.is_file():
                p.unlink(missing_ok=True)
        conn.execute("DELETE FROM lab_reports WHERE id = ?", (rep_id,))
        conn.execute("DELETE FROM kb_documents WHERE id = ?", (f"kb-{rep_id}",))
        conn.commit()
        ClinicalKnowledgeGraph().sync_patient_records(conn, patient_id)
        return {"deleted": True}
    finally:
        conn.close()
