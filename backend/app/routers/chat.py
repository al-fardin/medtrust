from __future__ import annotations

import json
import uuid
from fastapi import APIRouter, Depends, HTTPException
from app.db import get_conn
from app.schemas import ChatRequest, ChatSessionCreate
from app.services.auth_service import assert_patient_access, get_optional_user
from app.services.knowledge_graph import ClinicalKnowledgeGraph
from app.services.rag_orchestrator import HybridClinicalRAGOrchestrator

router = APIRouter(tags=["chat-xray-graph"])


def _derive_title(text: str) -> str:
    cleaned = " ".join((text or "").strip().split())
    if not cleaned:
        return "New Conversation"
    return cleaned[:54] + ("…" if len(cleaned) > 54 else "")


def ensure_chat_session(conn, patient_id: str, session_id: str | None, first_prompt: str = "") -> tuple[str, str]:
    """Return a valid (session_id, title) belonging to patient_id, creating one if needed."""
    if session_id:
        row = conn.execute(
            "SELECT id, title FROM chat_sessions WHERE id = ? AND patient_id = ?",
            (session_id, patient_id),
        ).fetchone()
        if row:
            title = row["title"]
            if title in {"New Conversation", "নতুন চ্যাট", ""} and first_prompt:
                title = _derive_title(first_prompt)
                conn.execute(
                    "UPDATE chat_sessions SET title = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (title, row["id"]),
                )
            else:
                conn.execute(
                    "UPDATE chat_sessions SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (row["id"],),
                )
            return row["id"], title

    new_id = f"ses-{uuid.uuid4().hex[:10]}"
    title = _derive_title(first_prompt)
    conn.execute(
        "INSERT INTO chat_sessions (id, patient_id, title) VALUES (?, ?, ?)",
        (new_id, patient_id, title),
    )
    return new_id, title


def _migrate_orphan_messages_to_session(conn, patient_id: str) -> None:
    """Attach any legacy chat_messages (session_id IS NULL) into a single 'Previous Chat' session."""
    orphan = conn.execute(
        "SELECT id, content, created_at FROM chat_messages WHERE patient_id = ? AND session_id IS NULL ORDER BY created_at ASC LIMIT 1",
        (patient_id,),
    ).fetchone()
    if not orphan:
        return
    ses_id = f"ses-{uuid.uuid4().hex[:10]}"
    title = _derive_title(orphan["content"] or "Previous Chat")
    conn.execute(
        "INSERT INTO chat_sessions (id, patient_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)",
        (ses_id, patient_id, title, orphan["created_at"]),
    )
    conn.execute(
        "UPDATE chat_messages SET session_id = ? WHERE patient_id = ? AND session_id IS NULL",
        (ses_id, patient_id),
    )
    conn.commit()


def _serialize_message(r) -> dict:
    return {
        "id": r["id"],
        "session_id": r["session_id"] if "session_id" in r.keys() else None,
        "role": r["role"],
        "content": r["content"],
        "structured_json": json.loads(r["structured_json"]) if r["structured_json"] else None,
        "citations_json": json.loads(r["citations_json"]) if r["citations_json"] else None,
        "emergency_json": json.loads(r["emergency_json"]) if r["emergency_json"] else None,
        "trace_id": r["trace_id"],
        "is_voice": bool(r["is_voice"]) if "is_voice" in r.keys() else False,
        "created_at": r["created_at"],
    }


@router.get("/chat/{patient_id}/sessions")
def list_chat_sessions(patient_id: str, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)
        _migrate_orphan_messages_to_session(conn, patient_id)
        rows = conn.execute(
            """SELECT s.id, s.patient_id, s.title, s.created_at, s.updated_at,
                      COUNT(m.id) AS message_count,
                      (SELECT content FROM chat_messages WHERE session_id = s.id ORDER BY created_at DESC LIMIT 1) AS last_message
               FROM chat_sessions s
               LEFT JOIN chat_messages m ON m.session_id = s.id
               WHERE s.patient_id = ?
               GROUP BY s.id
               ORDER BY s.updated_at DESC, s.created_at DESC
               LIMIT 50""",
            (patient_id,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "patient_id": r["patient_id"],
                "title": r["title"],
                "message_count": r["message_count"],
                "preview": (r["last_message"] or "")[:90],
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]
    finally:
        conn.close()


@router.post("/chat/{patient_id}/sessions")
def create_chat_session(
    patient_id: str,
    payload: ChatSessionCreate | None = None,
    user: dict | None = Depends(get_optional_user),
):
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)
        ses_id = f"ses-{uuid.uuid4().hex[:10]}"
        title = (payload.title.strip() if payload and payload.title else "") or "New Conversation"
        conn.execute(
            "INSERT INTO chat_sessions (id, patient_id, title) VALUES (?, ?, ?)",
            (ses_id, patient_id, title),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM chat_sessions WHERE id = ?", (ses_id,)).fetchone()
        return {
            "id": row["id"],
            "patient_id": row["patient_id"],
            "title": row["title"],
            "message_count": 0,
            "preview": "",
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
    finally:
        conn.close()


@router.get("/chat/{patient_id}/sessions/{session_id}/messages")
def get_session_messages(
    patient_id: str,
    session_id: str,
    user: dict | None = Depends(get_optional_user),
):
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)
        ses = conn.execute(
            "SELECT id FROM chat_sessions WHERE id = ? AND patient_id = ?",
            (session_id, patient_id),
        ).fetchone()
        if not ses:
            raise HTTPException(status_code=404, detail="Chat session not found")
        rows = conn.execute(
            "SELECT * FROM chat_messages WHERE patient_id = ? AND session_id = ? ORDER BY created_at ASC, rowid ASC LIMIT 120",
            (patient_id, session_id),
        ).fetchall()
        return [_serialize_message(r) for r in rows]
    finally:
        conn.close()


@router.post("/chat/{patient_id}/sessions/{session_id}/clear")
def clear_chat_session(
    patient_id: str,
    session_id: str,
    user: dict | None = Depends(get_optional_user),
):
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)
        ses = conn.execute(
            "SELECT id FROM chat_sessions WHERE id = ? AND patient_id = ?",
            (session_id, patient_id),
        ).fetchone()
        if not ses:
            raise HTTPException(status_code=404, detail="Chat session not found")
        conn.execute("DELETE FROM chat_messages WHERE patient_id = ? AND session_id = ?", (patient_id, session_id))
        conn.execute(
            "UPDATE chat_sessions SET title = 'New Conversation', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (session_id,),
        )
        conn.commit()
        return {"cleared": True, "session_id": session_id}
    finally:
        conn.close()


@router.delete("/chat/{patient_id}/sessions/{session_id}")
def delete_chat_session(
    patient_id: str,
    session_id: str,
    user: dict | None = Depends(get_optional_user),
):
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)
        cur = conn.execute(
            "DELETE FROM chat_sessions WHERE id = ? AND patient_id = ?",
            (session_id, patient_id),
        )
        conn.execute("DELETE FROM chat_messages WHERE session_id = ? AND patient_id = ?", (session_id, patient_id))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Chat session not found")
        return {"deleted": True}
    finally:
        conn.close()


@router.delete("/chat/{patient_id}/history")
def clear_all_chat_history(patient_id: str, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)
        conn.execute("DELETE FROM chat_messages WHERE patient_id = ?", (patient_id,))
        conn.execute("DELETE FROM chat_sessions WHERE patient_id = ?", (patient_id,))
        conn.commit()
        return {"cleared_all": True}
    finally:
        conn.close()


@router.post("/chat")
async def care_chat(payload: ChatRequest, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        assert_patient_access(conn, payload.patient_id, user)
        clean_msg = payload.message.strip()
        session_id, session_title = ensure_chat_session(conn, payload.patient_id, payload.session_id, clean_msg)

        user_msg_id = f"msg-{uuid.uuid4().hex[:10]}"
        conn.execute(
            "INSERT INTO chat_messages (id, patient_id, session_id, role, content, is_voice) VALUES (?, ?, ?, 'user', ?, 0)",
            (user_msg_id, payload.patient_id, session_id, clean_msg),
        )
        conn.commit()

        orch = HybridClinicalRAGOrchestrator()
        res = await orch.run(
            conn,
            patient_id=payload.patient_id,
            query=clean_msg,
            mode="chat",
            language=payload.language,
        )

        asst_msg_id = f"msg-{uuid.uuid4().hex[:10]}"
        conn.execute(
            """INSERT INTO chat_messages (id, patient_id, session_id, role, content, structured_json, citations_json, emergency_json, trace_id, is_voice)
               VALUES (?, ?, ?, 'assistant', ?, ?, ?, ?, ?, 0)""",
            (
                asst_msg_id,
                payload.patient_id,
                session_id,
                res["answer"]["plain_summary"],
                json.dumps(res["answer"]),
                json.dumps(res["citations"]),
                json.dumps(res["emergency_alert"]),
                res["trace_id"],
            ),
        )
        conn.execute("UPDATE chat_sessions SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (session_id,))
        conn.commit()
        return {"message_id": asst_msg_id, "session_id": session_id, "session_title": session_title, **res}
    finally:
        conn.close()


@router.get("/chat/{patient_id}/history")
def get_chat_history(
    patient_id: str,
    session_id: str | None = None,
    user: dict | None = Depends(get_optional_user),
):
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)
        if session_id:
            rows = conn.execute(
                "SELECT * FROM chat_messages WHERE patient_id = ? AND session_id = ? ORDER BY created_at ASC, rowid ASC LIMIT 100",
                (patient_id, session_id),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM chat_messages WHERE patient_id = ? ORDER BY created_at ASC, rowid ASC LIMIT 60",
                (patient_id,),
            ).fetchall()
        return [_serialize_message(r) for r in rows]
    finally:
        conn.close()


@router.get("/traces/{trace_id}")
def get_rag_trace(trace_id: str):
    conn = get_conn()
    try:
        row = conn.execute("SELECT trace_json FROM rag_traces WHERE id = ?", (trace_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="RAG trace not found")
        return json.loads(row["trace_json"])
    finally:
        conn.close()


@router.get("/graph/{patient_id}")
def get_patient_graph(patient_id: str, user: dict | None = Depends(get_optional_user)):
    conn = get_conn()
    try:
        assert_patient_access(conn, patient_id, user)
        return ClinicalKnowledgeGraph().export_subgraph(conn, patient_id)
    finally:
        conn.close()
