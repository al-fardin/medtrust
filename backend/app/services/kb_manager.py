from __future__ import annotations

import io
import json
import sqlite3
import uuid
from typing import Any
from pypdf import PdfReader
from app.services.formulary import load_json_data
from app.services.openai_client import OpenAIService
from app.services.vector_store import BM25AndVectorStore


def chunk_text(text: str, chunk_size: int = 750, overlap: int = 120) -> list[str]:
    clean = " ".join((text or "").split())
    if not clean:
        return []
    if len(clean) <= chunk_size:
        return [clean]
    chunks: list[str] = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + chunk_size)
        chunks.append(clean[start:end].strip())
        if end >= len(clean):
            break
        start = max(0, end - overlap)
    return chunks


class KBManager:
    def __init__(self) -> None:
        self.store = BM25AndVectorStore()

    def seed_clinical_kb(self, conn: sqlite3.Connection) -> int:
        existing = conn.execute(
            "SELECT COUNT(*) FROM kb_documents WHERE source_type = 'seed_clinical'"
        ).fetchone()[0]
        if existing > 0:
            return 0

        brands = load_json_data("brands_fdc.json")
        interactions = load_json_data("interactions.json")
        contra = load_json_data("contraindications.json")
        timing = load_json_data("timing_rules.json")
        labs = load_json_data("lab_ranges.json")

        docs_to_seed: list[tuple[str, str, str, str]] = []

        # 1. Formulary brand-to-generic chunks
        for b in brands["brands"]:
            ings_str = ", ".join(
                f"{i['generic']} ({i['drug_class']}, {i.get('default_strength', '')})"
                for i in b["ingredients"]
            )
            aliases = ", ".join(b.get("aliases", []))
            effects = ", ".join(b.get("common_side_effects", []))
            body = f"Brand: {b['brand']} (Aliases: {aliases}). Active Ingredients: {ings_str}. Common side effects: {effects}."
            docs_to_seed.append((f"seed-brand-{b['brand'].lower()}", f"Formulary: {b['brand']}", brands["metadata"]["source"], body))

        # 2. Interactions
        for ddi in interactions["drug_drug"]:
            body = f"{ddi['title']} ({ddi['severity'].upper()}). Drugs: {ddi['a_value']} + {ddi['b_value']}. Mechanism: {ddi['mechanism']} Guidance: {ddi['recommendation']}"
            docs_to_seed.append((f"seed-{ddi['id']}", ddi["title"], ddi["citation"], body))

        for df in interactions["drug_food"]:
            body = f"Drug-Food Guidance: {df['target_value']} with {df['food_factor']} ({df['severity']}). {df['guidance']}"
            docs_to_seed.append((f"seed-{df['id']}", f"Food Rule: {df['target_value']}", df["citation"], body))

        # 3. Contraindications
        for dl in contra["drug_lab"]:
            body = f"Drug-Lab Rule: {dl['title']}. {dl['drug_value']} when {dl['biomarker_code']} {dl['operator']} {dl['threshold']}. {dl['explanation']}"
            docs_to_seed.append((f"seed-{dl['id']}", dl["title"], dl["citation"], body))

        # 4. Timing rules
        for tr in timing["drug_rules"]:
            body = f"Medication Timing: {tr['match_value']} -> {tr['preferred_slot']} ({tr['meal_note']}). Rationale: {tr['rationale']}"
            docs_to_seed.append((f"seed-timing-{tr['match_value'].lower()}", f"Timing: {tr['match_value']}", tr["citation"], body))

        # 5. Lab ranges
        for bm in labs["biomarkers"]:
            body = f"Lab Biomarker: {bm['name']} ({bm['code']}), normal adult range {bm['ref_low']}-{bm['ref_high']} {bm['unit']}. Plain English: {bm['plain_en']} Bangla: {bm['plain_bn']}"
            docs_to_seed.append((f"seed-lab-{bm['code'].lower()}", f"Lab Guide: {bm['name']}", labs["metadata"]["source"], body))

        for doc_id, title, source_ref, body in docs_to_seed:
            conn.execute(
                """INSERT OR IGNORE INTO kb_documents (id, source_type, patient_id, title, source_ref, content)
                   VALUES (?, 'seed_clinical', NULL, ?, ?, ?)""",
                (doc_id, title, source_ref, body),
            )
            self.store.index_chunk(
                conn=conn,
                chunk_id=f"chk-{doc_id}",
                document_id=doc_id,
                source_type="seed_clinical",
                patient_id=None,
                title=title,
                source_ref=source_ref,
                content=body,
            )

        conn.commit()
        return len(docs_to_seed)

    def ingest_patient_text(
        self,
        conn: sqlite3.Connection,
        patient_id: str,
        source_type: str,
        doc_id: str,
        title: str,
        source_ref: str,
        content: str,
        effective_date: str | None = None,
    ) -> None:
        conn.execute("DELETE FROM kb_documents WHERE id = ?", (doc_id,))
        conn.execute(
            """INSERT INTO kb_documents (id, source_type, patient_id, title, source_ref, effective_date, content)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (doc_id, source_type, patient_id, title, source_ref, effective_date, content),
        )
        chunks = chunk_text(content)
        openai_svc = OpenAIService(conn)
        vecs, model = openai_svc.embed_texts(chunks) if openai_svc.is_configured() else ([], "")
        for idx, ch in enumerate(chunks):
            vec = vecs[idx] if idx < len(vecs) else None
            self.store.index_chunk(
                conn=conn,
                chunk_id=f"{doc_id}-c{idx}",
                document_id=doc_id,
                source_type=source_type,
                patient_id=patient_id,
                title=title,
                source_ref=source_ref,
                effective_date=effective_date,
                content=ch,
                embedding=vec,
                embedding_model=model,
            )
        conn.commit()

    def ingest_unstructured_doc(
        self,
        conn: sqlite3.Connection,
        filename: str,
        content_bytes: bytes,
        title: str,
        source_ref: str = "User Reference",
    ) -> dict[str, Any]:
        """Retrieval-only ingestion for unstructured PDF/MD/TXT. Never mutates deterministic safety rules."""
        ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else "txt"
        if ext == "pdf":
            reader = PdfReader(io.BytesIO(content_bytes))
            extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
        else:
            extracted = content_bytes.decode("utf-8", errors="replace")

        extracted = extracted.strip()
        if not extracted:
            raise ValueError("Uploaded document contained no extractable text.")

        doc_id = f"udoc-{uuid.uuid4().hex[:10]}"
        conn.execute(
            """INSERT INTO kb_documents (id, source_type, patient_id, title, source_ref, content, metadata_json)
               VALUES (?, 'user_unstructured_doc', NULL, ?, ?, ?, ?)""",
            (doc_id, title, source_ref, extracted, json.dumps({"filename": filename})),
        )
        # Provenance node ONLY (trust_level = 'advisory'), zero curated clinical edges
        conn.execute(
            """INSERT OR REPLACE INTO graph_nodes (node_id, node_type, label, trust_level, patient_id, props_json)
               VALUES (?, 'GuidelineDoc', ?, 'advisory', NULL, ?)""",
            (f"doc:{doc_id}", title, json.dumps({"source_ref": source_ref, "filename": filename})),
        )

        chunks = chunk_text(extracted)
        openai_svc = OpenAIService(conn)
        vecs, model = openai_svc.embed_texts(chunks) if openai_svc.is_configured() else ([], "")
        for idx, ch in enumerate(chunks):
            vec = vecs[idx] if idx < len(vecs) else None
            self.store.index_chunk(
                conn=conn,
                chunk_id=f"{doc_id}-c{idx}",
                document_id=doc_id,
                source_type="user_unstructured_doc",
                patient_id=None,
                title=title,
                source_ref=source_ref,
                content=ch,
                embedding=vec,
                embedding_model=model,
            )
        conn.commit()
        return {"id": doc_id, "title": title, "source_type": "user_unstructured_doc", "chunk_count": len(chunks)}

    def delete_document(self, conn: sqlite3.Connection, doc_id: str) -> bool:
        cur = conn.execute("DELETE FROM kb_documents WHERE id = ?", (doc_id,))
        conn.execute("DELETE FROM graph_nodes WHERE node_id = ?", (f"doc:{doc_id}",))
        conn.commit()
        return cur.rowcount > 0
