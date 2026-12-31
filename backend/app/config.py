from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any
from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_SETTINGS: dict[str, Any] = {
    "openai_base_url": "https://api.openai.com/v1",
    "chat_model": "gpt-5.6-terra",
    "router_model": "gpt-5.6-terra",
    "vision_model": "gpt-5.6-terra",
    "embedding_model": "text-embedding-3-small",
    "confidence_threshold": 0.85,
    "max_crag_loops": 2,
    "rrf_weights": {
        "bm25": 1.0,
        "vector": 1.0,
        "graph": 1.3,
        "deterministic": 2.0,
    },
}


def get_data_dir() -> Path:
    override = os.environ.get("MEDTRUST_DATA_DIR")
    path = Path(override) if override else PROJECT_ROOT / "data"
    path.mkdir(parents=True, exist_ok=True)
    (path / "uploads").mkdir(parents=True, exist_ok=True)
    return path


def get_uploads_dir() -> Path:
    d = get_data_dir() / "uploads"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_db_path() -> Path:
    return get_data_dir() / "medtrust.db"


def get_env_file() -> Path:
    override = os.environ.get("MEDTRUST_ENV_FILE")
    if override:
        return Path(override)
    return PROJECT_ROOT / "backend" / ".env"


def _is_real_key(val: str) -> bool:
    v = (val or "").strip()
    if not v:
        return False
    low = v.lower()
    if "your-" in low or low.endswith("-here") or low in {"changeme", "placeholder"}:
        return False
    return True


def get_raw_api_key() -> str:
    val = get_env_setting("OPENAI_API_KEY", "")
    return val if _is_real_key(val) else ""


def get_provider_chain(settings: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Ordered LLM failover chain: OpenAI -> Google Gemini (Free) -> Groq (Free) -> xAI Grok."""
    cfg = settings or DEFAULT_SETTINGS
    chain: list[dict[str, str]] = []

    openai_key = get_raw_api_key()
    if openai_key:
        chain.append({
            "name": "openai",
            "api_key": openai_key,
            "base_url": cfg.get("openai_base_url") or "https://api.openai.com/v1",
            "chat_model": cfg.get("chat_model") or "gpt-4o",
            "router_model": cfg.get("router_model") or "gpt-4o-mini",
            "vision_model": cfg.get("vision_model") or "gpt-4o",
            "embedding_model": cfg.get("embedding_model") or "text-embedding-3-small",
        })

    gemini_key = get_env_setting("GEMINI_API_KEY", "")
    if _is_real_key(gemini_key):
        chain.append({
            "name": "gemini",
            "api_key": gemini_key,
            "base_url": get_env_setting("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/"),
            "chat_model": get_env_setting("GEMINI_CHAT_MODEL", "gemini-2.5-flash"),
            "router_model": get_env_setting("GEMINI_ROUTER_MODEL", "gemini-2.5-flash"),
            "vision_model": get_env_setting("GEMINI_VISION_MODEL", "gemini-2.5-flash"),
            "embedding_model": get_env_setting("GEMINI_EMBEDDING_MODEL", "text-embedding-004"),
        })

    groq_key = get_env_setting("GROQ_API_KEY", "")
    if _is_real_key(groq_key):
        chain.append({
            "name": "groq",
            "api_key": groq_key,
            "base_url": get_env_setting("GROQ_BASE_URL", "https://api.groq.com/openai/v1"),
            "chat_model": get_env_setting("GROQ_CHAT_MODEL", "llama-3.3-70b-versatile"),
            "router_model": get_env_setting("GROQ_ROUTER_MODEL", "llama-3.1-8b-instant"),
            "vision_model": get_env_setting("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct"),
            "embedding_model": "",
        })

    grok_key = get_env_setting("XAI_API_KEY", "") or get_env_setting("GROK_API_KEY", "")
    if _is_real_key(grok_key):
        chain.append({
            "name": "grok",
            "api_key": grok_key,
            "base_url": get_env_setting("XAI_BASE_URL", "https://api.x.ai/v1"),
            "chat_model": get_env_setting("GROK_CHAT_MODEL", "grok-2-latest"),
            "router_model": get_env_setting("GROK_ROUTER_MODEL", "grok-2-latest"),
            "vision_model": get_env_setting("GROK_VISION_MODEL", "grok-2-vision-1212"),
            "embedding_model": "",
        })

    return chain


def save_api_key(key: str) -> None:
    cleaned = key.strip()
    if "\n" in cleaned or "\r" in cleaned:
        raise ValueError("API key must not contain newline characters.")
    env_file = get_env_file()
    env_file.parent.mkdir(parents=True, exist_ok=True)
    existing_lines: list[str] = []
    if env_file.exists():
        existing_lines = [
            line
            for line in env_file.read_text(encoding="utf-8").splitlines()
            if not line.startswith("OPENAI_API_KEY=")
        ]
    if cleaned:
        existing_lines.append(f"OPENAI_API_KEY={cleaned}")
        os.environ["OPENAI_API_KEY"] = cleaned
    else:
        os.environ.pop("OPENAI_API_KEY", None)
    env_file.write_text("\n".join(existing_lines) + ("\n" if existing_lines else ""), encoding="utf-8")


def get_masked_api_key() -> str:
    raw = get_raw_api_key()
    if not raw:
        return ""
    if len(raw) <= 7:
        return "***"
    prefix = raw[:3] if raw.startswith("sk-") else raw[:2]
    return f"{prefix}...{raw[-4:]}"


def get_env_setting(name: str, default: str = "") -> str:
    env_file = get_env_file()
    if env_file.exists():
        vals = dotenv_values(env_file)
        v = (vals.get(name) or "").strip()
        if v:
            return v
    return (os.environ.get(name) or default).strip()


def get_cors_origins() -> list[str]:
    raw = get_env_setting("CORS_ORIGINS", "http://127.0.0.1:3000,http://localhost:3000")
    return [o.strip() for o in raw.split(",") if o.strip()]


def get_admin_token() -> str:
    return get_env_setting("MEDTRUST_ADMIN_TOKEN", "")


def get_runtime_settings(conn: sqlite3.Connection) -> dict[str, Any]:
    merged = json.loads(json.dumps(DEFAULT_SETTINGS))
    # Backend .env overrides defaults first
    env_overrides = {
        "openai_base_url": get_env_setting("OPENAI_BASE_URL"),
        "chat_model": get_env_setting("OPENAI_CHAT_MODEL"),
        "router_model": get_env_setting("OPENAI_ROUTER_MODEL"),
        "vision_model": get_env_setting("OPENAI_VISION_MODEL"),
        "embedding_model": get_env_setting("OPENAI_EMBEDDING_MODEL"),
    }
    for ek, ev in env_overrides.items():
        if ev:
            merged[ek] = ev
    if get_env_setting("MEDTRUST_MAX_CRAG_LOOPS"):
        try:
            merged["max_crag_loops"] = max(0, min(2, int(get_env_setting("MEDTRUST_MAX_CRAG_LOOPS"))))
        except ValueError:
            pass
    rows = conn.execute("SELECT key, value_json FROM app_settings").fetchall()
    for key, value_json in rows:
        try:
            merged[key] = json.loads(value_json)
        except json.JSONDecodeError:
            merged[key] = value_json
    return merged


def update_runtime_settings(conn: sqlite3.Connection, updates: dict[str, Any]) -> dict[str, Any]:
    allowed = set(DEFAULT_SETTINGS.keys())
    for k, v in updates.items():
        if k == "openai_api_key" and v is not None:
            save_api_key(str(v))
        elif k in allowed and v is not None:
            if k == "max_crag_loops":
                v = max(0, min(2, int(v)))
            if k == "confidence_threshold":
                v = max(0.5, min(0.99, float(v)))
            if k == "rrf_weights" and isinstance(v, dict):
                v = {wk: max(0.1, min(5.0, float(wv))) for wk, wv in v.items() if wk in {"bm25", "vector", "graph", "deterministic"}}
            conn.execute(
                """INSERT INTO app_settings (key, value_json, updated_at)
                   VALUES (?, ?, CURRENT_TIMESTAMP)
                   ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = CURRENT_TIMESTAMP""",
                (k, json.dumps(v)),
            )
    conn.commit()
    return get_public_settings(conn)


def get_public_settings(conn: sqlite3.Connection) -> dict[str, Any]:
    settings = get_runtime_settings(conn)
    raw_key = get_raw_api_key()
    embed_model = settings["embedding_model"]

    total_chunks = conn.execute("SELECT COUNT(*) FROM kb_chunks").fetchone()[0]
    embedded_chunks = conn.execute(
        "SELECT COUNT(*) FROM kb_chunks WHERE embedding_blob IS NOT NULL"
    ).fetchone()[0]
    mismatched_chunks = conn.execute(
        """SELECT COUNT(*) FROM kb_chunks
           WHERE embedding_blob IS NOT NULL
             AND (embedding_model != ? OR embedding_dim <= 0)""",
        (embed_model,),
    ).fetchone()[0]
    distinct_dims = conn.execute(
        """SELECT COUNT(DISTINCT embedding_dim) FROM kb_chunks
           WHERE embedding_blob IS NOT NULL AND embedding_model = ?""",
        (embed_model,),
    ).fetchone()[0]
    if distinct_dims > 1:
        mismatched_chunks = max(mismatched_chunks, embedded_chunks)

    chain = get_provider_chain(settings)
    any_key_configured = bool(chain)
    return {
        **settings,
        "api_key_configured": any_key_configured,
        "api_key_masked": get_masked_api_key(),
        "configured_providers": [p["name"] for p in chain],
        "vector_status": {
            "total_chunks": total_chunks,
            "embedded_chunks": embedded_chunks,
            "mismatched_chunks": mismatched_chunks,
            "reindex_required": bool(mismatched_chunks > 0 or (any_key_configured and total_chunks > embedded_chunks)),
        },
    }
