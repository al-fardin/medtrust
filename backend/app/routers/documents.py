from __future__ import annotations

import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from app.config import get_uploads_dir
from app.db import get_conn
from app.services.auth_service import assert_patient_access, get_optional_user

router = APIRouter(prefix="/documents", tags=["documents"])

ALLOWED_DOC_TYPES = {"prescription", "lab_report", "imaging", "discharge", "vaccine", "other"}
ALLOWED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}


@router.get("")
def list_profile_documents(
    patient_id: str,
    doc_type: str | None = None,
    user: dict | None = Depends(get_optional_user),
):
    """Unified profile-wise Document Gallery:
    Combines scanned Prescription photos, scanned Lab Report photos, and standalone uploaded medical documents.
    Strictly scoped to the requested patient_id (and authenticated account owner).
    """
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)
        items: list[dict] = []

        # 1. Scanned prescriptions that have an attached file
        if not doc_type or doc_type in {"all", "prescription"}:
            rx_rows = conn.execute(
                """SELECT id, doctor_name, specialty, prescribed_date, diagnosis, raw_file_path,
                          verification_status, record_mode, created_at
                   FROM prescriptions
                   WHERE patient_id = ? AND raw_file_path IS NOT NULL AND raw_file_path != ''
                   ORDER BY created_at DESC""",
                (patient_id,),
            ).fetchall()
            for r in rx_rows:
                meds = [
                    m["brand_name"]
                    for m in conn.execute(
                        "SELECT brand_name FROM medications WHERE prescription_id = ?",
                        (r["id"],),
                    ).fetchall()
                ]
                fname = Path(r["raw_file_path"]).name
                items.append(
                    {
                        "id": f"rxdoc-{r['id']}",
                        "source_kind": "prescription",
                        "source_id": r["id"],
                        "patient_id": patient_id,
                        "doc_type": "prescription",
                        "title": r["doctor_name"] or "Scanned Prescription",
                        "subtitle": r["diagnosis"] or (f"{len(meds)} medicine(s)" if meds else "Prescription Photo"),
                        "notes": ", ".join(meds[:6]),
                        "date": r["prescribed_date"],
                        "verification_status": r["verification_status"],
                        "file_url": f"/api/files/{fname}",
                        "filename": fname,
                        "is_pdf": fname.lower().endswith(".pdf"),
                        "created_at": r["created_at"],
                    }
                )

        # 2. Scanned lab reports that have an attached file
        if not doc_type or doc_type in {"all", "lab_report"}:
            lab_rows = conn.execute(
                """SELECT id, lab_name, report_date, report_type, raw_file_path, verification_status, created_at
                   FROM lab_reports
                   WHERE patient_id = ? AND raw_file_path IS NOT NULL AND raw_file_path != ''
                   ORDER BY created_at DESC""",
                (patient_id,),
            ).fetchall()
            for r in lab_rows:
                bms = conn.execute(
                    "SELECT test_name, status FROM lab_biomarkers WHERE report_id = ?",
                    (r["id"],),
                ).fetchall()
                abnormal = sum(1 for b in bms if b["status"] in {"high", "low", "critical"})
                fname = Path(r["raw_file_path"]).name
                items.append(
                    {
                        "id": f"labdoc-{r['id']}",
                        "source_kind": "lab_report",
                        "source_id": r["id"],
                        "patient_id": patient_id,
                        "doc_type": "lab_report",
                        "title": r["lab_name"] or "Lab Report",
                        "subtitle": r["report_type"] or f"{len(bms)} biomarker(s)",
                        "notes": (
                            f"{len(bms)} test(s) · {abnormal} out of range"
                            if abnormal
                            else f"{len(bms)} test(s) · Normal"
                        ),
                        "date": r["report_date"],
                        "verification_status": r["verification_status"],
                        "file_url": f"/api/files/{fname}",
                        "filename": fname,
                        "is_pdf": fname.lower().endswith(".pdf"),
                        "created_at": r["created_at"],
                    }
                )

        # 3. Standalone medical gallery documents (X-ray, USG, Discharge, Vaccine Card, Notes, Photos)
        q = "SELECT * FROM patient_documents WHERE patient_id = ?"
        params: list[str] = [patient_id]
        if doc_type and doc_type != "all":
            q += " AND doc_type = ?"
            params.append(doc_type)
        q += " ORDER BY created_at DESC"
        doc_rows = conn.execute(q, tuple(params)).fetchall()
        for r in doc_rows:
            fname = Path(r["raw_file_path"]).name
            items.append(
                {
                    "id": r["id"],
                    "source_kind": "gallery",
                    "source_id": r["id"],
                    "patient_id": patient_id,
                    "doc_type": r["doc_type"],
                    "title": r["title"],
                    "subtitle": r["doc_type"].replace("_", " ").title(),
                    "notes": r["notes"] or "",
                    "date": (r["created_at"] or "")[:10],
                    "verification_status": "saved",
                    "file_url": f"/api/files/{fname}",
                    "filename": fname,
                    "is_pdf": fname.lower().endswith(".pdf"),
                    "created_at": r["created_at"],
                }
            )

        items.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
        return items
    finally:
        conn.close()


@router.post("/upload")
async def upload_profile_document(
    patient_id: str = Form(...),
    doc_type: str = Form("other"),
    title: str = Form("Medical Document"),
    notes: str = Form(""),
    file: UploadFile = File(...),
    user: dict | None = Depends(get_optional_user),
):
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Empty file.")
        if len(raw_bytes) > 15 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="File too large (max 15 MB).")
        ext = Path(file.filename or "").suffix.lower() or ".jpg"
        if ext not in ALLOWED_EXTS:
            raise HTTPException(status_code=400, detail="Only JPG, PNG, WEBP, and PDF files are allowed.")

        clean_type = doc_type.strip().lower()
        if clean_type not in ALLOWED_DOC_TYPES:
            clean_type = "other"

        safe_name = f"doc_{uuid.uuid4().hex[:12]}{ext}"
        dest = get_uploads_dir() / safe_name
        dest.write_bytes(raw_bytes)

        doc_id = f"doc-{uuid.uuid4().hex[:10]}"
        clean_title = title.strip() or "Medical Document"
        conn.execute(
            """INSERT INTO patient_documents (id, patient_id, doc_type, title, notes, raw_file_path, mime_type)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (doc_id, patient_id, clean_type, clean_title, notes.strip(), str(dest), file.content_type or "image/jpeg"),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM patient_documents WHERE id = ?", (doc_id,)).fetchone()
        return {
            "id": row["id"],
            "source_kind": "gallery",
            "source_id": row["id"],
            "patient_id": patient_id,
            "doc_type": row["doc_type"],
            "title": row["title"],
            "subtitle": row["doc_type"].replace("_", " ").title(),
            "notes": row["notes"],
            "date": (row["created_at"] or "")[:10],
            "verification_status": "saved",
            "file_url": f"/api/files/{safe_name}",
            "filename": safe_name,
            "is_pdf": safe_name.lower().endswith(".pdf"),
            "created_at": row["created_at"],
        }
    finally:
        conn.close()


@router.delete("/{doc_id}")
def delete_profile_document(
    doc_id: str,
    user: dict | None = Depends(get_optional_user),
):
    conn = get_conn()
    try:
        row = conn.execute("SELECT id, patient_id, raw_file_path FROM patient_documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        assert_patient_access(conn, row["patient_id"], user)
        if row["raw_file_path"]:
            p = Path(row["raw_file_path"])
            if p.exists() and p.is_file():
                p.unlink(missing_ok=True)
        conn.execute("DELETE FROM patient_documents WHERE id = ?", (doc_id,))
        conn.commit()
        return {"deleted": True}
    finally:
        conn.close()
