from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from app.config import get_admin_token, get_public_settings, update_runtime_settings
from app.db import get_conn
from app.schemas import SettingsUpdate
from app.services.openai_client import OpenAIService
from app.services.vector_store import BM25AndVectorStore

router = APIRouter(prefix="/settings", tags=["settings"])


def _require_admin(x_admin_token: str | None) -> None:
    expected = get_admin_token()
    if expected and (x_admin_token or "").strip() != expected:
        raise HTTPException(status_code=403, detail="Admin token required for backend configuration.")


@router.get("")
def read_settings(x_admin_token: str | None = Header(default=None)):
    _require_admin(x_admin_token)
    conn = get_conn()
    try:
        return get_public_settings(conn)
    finally:
        conn.close()


@router.put("")
def write_settings(payload: SettingsUpdate, x_admin_token: str | None = Header(default=None)):
    _require_admin(x_admin_token)
    conn = get_conn()
    try:
        return update_runtime_settings(conn, payload.model_dump(exclude_none=True))
    finally:
        conn.close()


@router.post("/test-connection")
def test_openai_connection(x_admin_token: str | None = Header(default=None)):
    _require_admin(x_admin_token)
    conn = get_conn()
    try:
        return OpenAIService(conn).test_connection()
    finally:
        conn.close()


@router.post("/reindex-vectors")
def reindex_vectors(x_admin_token: str | None = Header(default=None)):
    _require_admin(x_admin_token)
    conn = get_conn()
    try:
        return BM25AndVectorStore().reindex_all_chunks(conn, OpenAIService(conn))
    finally:
        conn.close()
