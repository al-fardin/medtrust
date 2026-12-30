from __future__ import annotations

import json
import re
import sqlite3
from typing import Any
import numpy as np


def _normalize_vector(vec: np.ndarray) -> np.ndarray:
    arr = np.asarray(vec, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(arr))
    if norm > 0:
        arr = arr / norm
    return arr


def _sanitize_fts_query(query: str) -> str:
    tokens = re.findall(r"[\w\u0980-\u09FF]+", query or "")
    # Keep informative tokens >= 2 chars, join with OR for forgiving clinical recall
    cleaned = [t for t in tokens if len(t) >= 2][:16]
    if not cleaned:
        return ""
    return " OR ".join(f'"{t}"' for t in cleaned)


class BM25AndVectorStore:
    def index_chunk(
        self,
        conn: sqlite3.Connection,
        chunk_id: str,
        document_id: str,
        source_type: str,
        patient_id: str | None,
        title: str,
        source_ref: str,
        content: str,
        effective_date: str | None = None,
        metadata: dict[str, Any] | None = None,
        embedding: np.ndarray | None = None,
        embedding_model: str = "",
    ) -> None:
        blob = None
        dim = 0
        if embedding is not None and len(embedding) > 0:
            norm_vec = _normalize_vector(embedding)
            blob = norm_vec.tobytes()
            dim = int(norm_vec.shape[0])

        conn.execute(
            """INSERT INTO kb_chunks (
                   id, document_id, source_type, patient_id, title, source_ref,
                   effective_date, content, metadata_json, embedding_model, embedding_dim, embedding_blob
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                   title = excluded.title,
                   source_ref = excluded.source_ref,
                   content = excluded.content,
                   metadata_json = excluded.metadata_json,
                   embedding_model = excluded.embedding_model,
                   embedding_dim = excluded.embedding_dim,
                   embedding_blob = excluded.embedding_blob""",
            (
                chunk_id,
                document_id,
                source_type,
                patient_id,
                title,
                source_ref,
                effective_date,
                content,
                json.dumps(metadata or {}),
                embedding_model,
                dim,
                blob,
            ),
        )

    def search_bm25(
        self,
        conn: sqlite3.Connection,
        query: str,
        patient_id: str | None = None,
        top_k: int = 8,
    ) -> list[dict[str, Any]]:
        fts_q = _sanitize_fts_query(query)
        if not fts_q:
            return []
        try:
            rows = conn.execute(
                """SELECT c.id, c.document_id, c.source_type, c.title, c.source_ref,
                          c.effective_date, c.content, bm25(kb_chunks_fts) AS rank_score
                   FROM kb_chunks_fts
                   JOIN kb_chunks c ON c.rowid = kb_chunks_fts.rowid
                   WHERE kb_chunks_fts MATCH ?
                     AND (c.patient_id IS NULL OR c.patient_id = ?)
                   ORDER BY rank_score ASC
                   LIMIT ?""",
                (fts_q, patient_id or "", top_k),
            ).fetchall()
        except sqlite3.OperationalError:
            return []

        results: list[dict[str, Any]] = []
        for row in rows:
            # SQLite bm25 is lower-is-better (negative); convert to positive display score
            raw_bm25 = float(row["rank_score"])
            score = round(1.0 / (1.0 + max(0.0, raw_bm25 + 10.0) / 10.0), 4) if raw_bm25 < 0 else round(1.0 / (1.0 + raw_bm25), 4)
            results.append(
                {
                    "id": row["id"],
                    "document_id": row["document_id"],
                    "source_type": row["source_type"],
                    "title": row["title"],
                    "source_ref": row["source_ref"],
                    "effective_date": row["effective_date"],
                    "content": row["content"],
                    "score": score,
                    "pinned": False,
                }
            )
        return results

    def search_vector(
        self,
        conn: sqlite3.Connection,
        query_vec: np.ndarray | None,
        model: str,
        patient_id: str | None = None,
        top_k: int = 8,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        if query_vec is None or len(query_vec) == 0:
            return [], {"reindex_required": False, "mismatched_chunks": 0, "matched_chunks": 0}

        q_norm = _normalize_vector(query_vec)
        q_dim = int(q_norm.shape[0])

        rows = conn.execute(
            """SELECT id, document_id, source_type, title, source_ref, effective_date,
                      content, embedding_model, embedding_dim, embedding_blob
               FROM kb_chunks
               WHERE embedding_blob IS NOT NULL
                 AND (patient_id IS NULL OR patient_id = ?)""",
            (patient_id or "",),
        ).fetchall()

        valid_rows: list[sqlite3.Row] = []
        matrix_list: list[np.ndarray] = []
        mismatched = 0
        for r in rows:
            if int(r["embedding_dim"]) != q_dim or (model and r["embedding_model"] and r["embedding_model"] != model):
                mismatched += 1
                continue
            vec = np.frombuffer(r["embedding_blob"], dtype=np.float32)
            if vec.shape[0] != q_dim:
                mismatched += 1
                continue
            valid_rows.append(r)
            matrix_list.append(vec)

        status = {
            "reindex_required": mismatched > 0,
            "mismatched_chunks": mismatched,
            "matched_chunks": len(valid_rows),
        }

        if not matrix_list:
            return [], status

        mat = np.vstack(matrix_list)
        scores = mat @ q_norm
        top_indices = np.argsort(-scores)[:top_k]

        results: list[dict[str, Any]] = []
        for idx in top_indices:
            sim = float(scores[int(idx)])
            if sim <= 0.05:
                continue
            r = valid_rows[int(idx)]
            results.append(
                {
                    "id": r["id"],
                    "document_id": r["document_id"],
                    "source_type": r["source_type"],
                    "title": r["title"],
                    "source_ref": r["source_ref"],
                    "effective_date": r["effective_date"],
                    "content": r["content"],
                    "score": round(sim, 4),
                    "pinned": False,
                }
            )
        return results, status

    def reindex_all_chunks(self, conn: sqlite3.Connection, openai_service: Any) -> dict[str, Any]:
        rows = conn.execute("SELECT id, title, content FROM kb_chunks").fetchall()
        if not rows:
            return {"reindexed": 0, "embedding_model": "", "message": "No chunks to re-index."}
        if not openai_service.is_configured():
            return {"reindexed": 0, "embedding_model": "", "message": "Configure OpenAI API key first."}

        batch_size = 32
        reindexed = 0
        used_model = ""
        failed = False
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            texts = [f"{r['title']}\n{r['content']}" for r in batch]
            vecs, used_model = openai_service.embed_texts(texts)
            if len(vecs) != len(batch):
                failed = True
                break
            for r, vec in zip(batch, vecs):
                norm_v = _normalize_vector(vec)
                conn.execute(
                    "UPDATE kb_chunks SET embedding_model = ?, embedding_dim = ?, embedding_blob = ? WHERE id = ?",
                    (used_model, int(norm_v.shape[0]), norm_v.tobytes(), r["id"]),
                )
                reindexed += 1
        if failed:
            conn.rollback()
            return {
                "ok": False,
                "reindexed": 0,
                "embedding_model": used_model,
                "message": "Embedding API failed mid-batch; rolled back to prevent mixed vector dimensions. Check your OpenAI key/quota and retry.",
            }
        conn.commit()
        return {
            "ok": True,
            "reindexed": reindexed,
            "embedding_model": used_model,
            "message": f"Successfully embedded {reindexed} chunks using {used_model}.",
        }
