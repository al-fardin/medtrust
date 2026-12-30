from __future__ import annotations

import json
import uuid
from fastapi import APIRouter, HTTPException
from app.db import get_conn
from app.schemas import ChatRequest
from app.services.knowledge_graph import ClinicalKnowledgeGraph
from app.services.rag_orchestrator import HybridClinicalRAGOrchestrator

router = APIRouter(tags=["chat-xray-graph"])


@router.post("/chat")
async def care_chat(payload: ChatRequest):
    conn = get_conn()
    try:
        if not conn.execute("SELECT id FROM patients WHERE id = ?", (payload.patient_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Patient not found")

        user_msg_id = f"msg-{uuid.uuid4().hex[:10]}"
        conn.execute(
            "INSERT INTO chat_messages (id, patient_id, role, content) VALUES (?, ?, 'user', ?)",
            (user_msg_id, payload.patient_id, payload.message.strip()),
        )
        conn.commit()

        orch = HybridClinicalRAGOrchestrator()
        res = await orch.run(
            conn,
            patient_id=payload.patient_id,
            query=payload.message.strip(),
            mode="chat",
            language=payload.language,
        )

        asst_msg_id = f"msg-{uuid.uuid4().hex[:10]}"
        conn.execute(
            """INSERT INTO chat_messages (id, patient_id, role, content, structured_json, citations_json, emergency_json, trace_id)
               VALUES (?, ?, 'assistant', ?, ?, ?, ?, ?)""",
            (
                asst_msg_id,
                payload.patient_id,
                res["answer"]["plain_summary"],
                json.dumps(res["answer"]),
                json.dumps(res["citations"]),
                json.dumps(res["emergency_alert"]),
                res["trace_id"],
            ),
        )
        conn.commit()
        return {"message_id": asst_msg_id, **res}
    finally:
        conn.close()


@router.get("/chat/{patient_id}/history")
def get_chat_history(patient_id: str):
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM chat_messages WHERE patient_id = ? ORDER BY created_at ASC LIMIT 60",
            (patient_id,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "role": r["role"],
                "content": r["content"],
                "structured_json": json.loads(r["structured_json"]) if r["structured_json"] else None,
                "citations_json": json.loads(r["citations_json"]) if r["citations_json"] else None,
                "emergency_json": json.loads(r["emergency_json"]) if r["emergency_json"] else None,
                "trace_id": r["trace_id"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]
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
def get_patient_graph(patient_id: str):
    conn = get_conn()
    try:
        if not conn.execute("SELECT id FROM patients WHERE id = ?", (patient_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Patient not found")
        return ClinicalKnowledgeGraph().export_subgraph(conn, patient_id)
    finally:
        conn.close()
