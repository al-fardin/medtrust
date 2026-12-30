from __future__ import annotations

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from app.config import get_admin_token
from app.db import get_conn
from app.schemas import KBTextCreate
from app.services.kb_manager import KBManager

router = APIRouter(prefix="/kb", tags=["knowledge-base"])


def _require_admin(x_admin_token: str | None) -> None:
    expected = get_admin_token()
    if expected and (x_admin_token or "").strip() != expected:
        raise HTTPException(status_code=403, detail="Admin token required for knowledge-base management.")


@router.get("/documents")
def list_kb_documents():
    conn = get_conn()
    try:
        rows = conn.execute(
            """SELECT d.id, d.source_type, d.title, d.source_ref, d.created_at,
                      (SELECT COUNT(*) FROM kb_chunks c WHERE c.document_id = d.id) AS chunk_count
               FROM kb_documents d
               ORDER BY CASE d.source_type
                   WHEN 'user_unstructured_doc' THEN 1
                   WHEN 'user_structured_json' THEN 2
                   WHEN 'patient_prescription' THEN 3
                   WHEN 'patient_lab' THEN 4
                   ELSE 5 END, d.created_at DESC"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.post("/documents/upload")
async def upload_kb_document(
    file: UploadFile = File(...),
    title: str = Form(""),
    source_ref: str = Form("User Clinical Reference"),
    x_admin_token: str | None = Header(default=None),
):
    _require_admin(x_admin_token)
    conn = get_conn()
    try:
        raw_bytes = await file.read()
        if len(raw_bytes) > 15 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="File too large (max 15 MB)")
        fname = file.filename or "reference.txt"
        ext = fname.lower().rsplit(".", 1)[-1] if "." in fname else ""
        if ext not in {"pdf", "md", "txt"}:
            raise HTTPException(status_code=400, detail="Only PDF, Markdown (.md), and TXT files are allowed.")
        doc_title = title.strip() or fname
        try:
            return KBManager().ingest_unstructured_doc(conn, fname, raw_bytes, doc_title, source_ref)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


@router.post("/documents/text")
def upload_kb_text(payload: KBTextCreate, x_admin_token: str | None = Header(default=None)):
    _require_admin(x_admin_token)
    conn = get_conn()
    try:
        return KBManager().ingest_unstructured_doc(
            conn,
            f"{payload.title}.txt",
            payload.content.encode("utf-8"),
            payload.title.strip(),
            payload.source_ref.strip(),
        )
    finally:
        conn.close()


@router.delete("/documents/{doc_id}")
def delete_kb_document(doc_id: str, x_admin_token: str | None = Header(default=None)):
    _require_admin(x_admin_token)
    conn = get_conn()
    try:
        row = conn.execute("SELECT source_type FROM kb_documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        if row["source_type"] == "seed_clinical":
            raise HTTPException(status_code=403, detail="Curated starter clinical reference documents cannot be deleted.")
        KBManager().delete_document(conn, doc_id)
        return {"deleted": True}
    finally:
        conn.close()
