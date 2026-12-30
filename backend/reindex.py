"""One-command server helper to embed/re-index all MedTrust clinical knowledge chunks using backend/.env OPENAI_API_KEY."""
from app.db import get_conn
from app.services.kb_manager import KBManager
from app.services.knowledge_graph import ClinicalKnowledgeGraph
from app.services.openai_client import OpenAIService
from app.services.vector_store import BM25AndVectorStore


def main() -> None:
    conn = get_conn()
    try:
        KBManager().seed_clinical_kb(conn)
        ClinicalKnowledgeGraph().sync_from_seed(conn)
        res = BM25AndVectorStore().reindex_all_chunks(conn, OpenAIService(conn))
        print(res["message"])
    finally:
        conn.close()


if __name__ == "__main__":
    main()
