from __future__ import annotations

import sqlite3
from pathlib import Path
from app.config import get_db_path

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    identifier TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    preferred_language TEXT NOT NULL DEFAULT 'bn',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS patients (
    id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    age INTEGER NOT NULL,
    sex TEXT NOT NULL DEFAULT 'other',
    weight_kg REAL,
    is_pregnant INTEGER NOT NULL DEFAULT 0,
    is_lactating INTEGER NOT NULL DEFAULT 0,
    blood_group TEXT,
    allergies TEXT NOT NULL DEFAULT '[]',
    chronic_conditions TEXT NOT NULL DEFAULT '[]',
    emergency_contact TEXT NOT NULL DEFAULT '{}',
    preferred_language TEXT NOT NULL DEFAULT 'bn',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS prescriptions (
    id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    doctor_name TEXT NOT NULL DEFAULT 'Unknown Physician',
    specialty TEXT NOT NULL DEFAULT '',
    prescribed_date TEXT NOT NULL,
    diagnosis TEXT NOT NULL DEFAULT '',
    raw_file_path TEXT,
    extraction_json TEXT NOT NULL DEFAULT '{}',
    record_mode TEXT NOT NULL DEFAULT 'active_current',
    verification_status TEXT NOT NULL DEFAULT 'pending_review',
    superseded_by_id TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS medications (
    id TEXT PRIMARY KEY,
    prescription_id TEXT NOT NULL REFERENCES prescriptions(id) ON DELETE CASCADE,
    patient_id TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    brand_name TEXT NOT NULL,
    strength_label TEXT NOT NULL DEFAULT '',
    frequency_pattern TEXT NOT NULL DEFAULT '1+0+0',
    meal_relation TEXT NOT NULL DEFAULT 'after_meal',
    med_course_type TEXT NOT NULL DEFAULT 'chronic_ongoing',
    duration_days INTEGER,
    start_date TEXT,
    end_date TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    confidence REAL NOT NULL DEFAULT 1.0,
    verified INTEGER NOT NULL DEFAULT 0,
    formulary_coverage TEXT NOT NULL DEFAULT 'unlisted'
);

CREATE TABLE IF NOT EXISTS medication_ingredients (
    id TEXT PRIMARY KEY,
    medication_id TEXT NOT NULL REFERENCES medications(id) ON DELETE CASCADE,
    generic_name TEXT NOT NULL,
    drug_class TEXT NOT NULL DEFAULT 'General',
    strength_value TEXT NOT NULL DEFAULT '',
    strength_unit TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS lab_reports (
    id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    lab_name TEXT NOT NULL DEFAULT 'Diagnostic Lab',
    report_date TEXT NOT NULL,
    report_type TEXT NOT NULL DEFAULT 'General Panel',
    raw_file_path TEXT,
    verification_status TEXT NOT NULL DEFAULT 'pending_review',
    summary_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS lab_biomarkers (
    id TEXT PRIMARY KEY,
    report_id TEXT NOT NULL REFERENCES lab_reports(id) ON DELETE CASCADE,
    patient_id TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    test_name TEXT NOT NULL,
    canonical_code TEXT NOT NULL,
    value_numeric REAL,
    value_text TEXT NOT NULL DEFAULT '',
    unit TEXT NOT NULL DEFAULT '',
    ref_low REAL,
    ref_high REAL,
    status TEXT NOT NULL DEFAULT 'normal',
    measured_date TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS symptom_logs (
    id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    logged_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    symptom_text TEXT NOT NULL,
    severity INTEGER NOT NULL DEFAULT 2,
    vitals_json TEXT NOT NULL DEFAULT '{}',
    correlated_med_notes_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS safety_audits (
    id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    triggered_by TEXT NOT NULL DEFAULT 'manual',
    overall_risk TEXT NOT NULL DEFAULT 'green',
    findings_json TEXT NOT NULL DEFAULT '{}',
    trace_id TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS kb_documents (
    id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL,
    patient_id TEXT,
    title TEXT NOT NULL,
    source_ref TEXT NOT NULL DEFAULT '',
    effective_date TEXT,
    content TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS kb_chunks (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES kb_documents(id) ON DELETE CASCADE,
    source_type TEXT NOT NULL,
    patient_id TEXT,
    title TEXT NOT NULL,
    source_ref TEXT NOT NULL DEFAULT '',
    effective_date TEXT,
    content TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    embedding_model TEXT NOT NULL DEFAULT '',
    embedding_dim INTEGER NOT NULL DEFAULT 0,
    embedding_blob BLOB,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE VIRTUAL TABLE IF NOT EXISTS kb_chunks_fts USING fts5(
    id UNINDEXED,
    title,
    source_ref,
    content,
    tokenize = 'unicode61'
);

CREATE TRIGGER IF NOT EXISTS kb_chunks_ai AFTER INSERT ON kb_chunks BEGIN
    INSERT INTO kb_chunks_fts(rowid, id, title, source_ref, content)
    VALUES (new.rowid, new.id, new.title, new.source_ref, new.content);
END;

CREATE TRIGGER IF NOT EXISTS kb_chunks_ad AFTER DELETE ON kb_chunks BEGIN
    DELETE FROM kb_chunks_fts WHERE rowid = old.rowid;
END;

CREATE TRIGGER IF NOT EXISTS kb_chunks_au AFTER UPDATE OF title, source_ref, content ON kb_chunks BEGIN
    DELETE FROM kb_chunks_fts WHERE rowid = old.rowid;
    INSERT INTO kb_chunks_fts(rowid, id, title, source_ref, content)
    VALUES (new.rowid, new.id, new.title, new.source_ref, new.content);
END;

CREATE TABLE IF NOT EXISTS graph_nodes (
    node_id TEXT PRIMARY KEY,
    node_type TEXT NOT NULL,
    label TEXT NOT NULL,
    trust_level TEXT NOT NULL DEFAULT 'curated',
    patient_id TEXT,
    props_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS graph_edges (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    target_id TEXT NOT NULL,
    relation TEXT NOT NULL,
    trust_level TEXT NOT NULL DEFAULT 'curated',
    patient_id TEXT,
    props_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_graph_edges_src ON graph_edges(source_id);
CREATE INDEX IF NOT EXISTS idx_graph_edges_tgt ON graph_edges(target_id);
CREATE INDEX IF NOT EXISTS idx_meds_patient_status ON medications(patient_id, status);
CREATE INDEX IF NOT EXISTS idx_labs_patient_code ON lab_biomarkers(patient_id, canonical_code, measured_date);

CREATE TABLE IF NOT EXISTS chat_sessions (
    id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    title TEXT NOT NULL DEFAULT 'New Conversation',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    session_id TEXT REFERENCES chat_sessions(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    structured_json TEXT,
    citations_json TEXT,
    emergency_json TEXT,
    trace_id TEXT,
    is_voice INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS patient_documents (
    id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    doc_type TEXT NOT NULL DEFAULT 'other',
    title TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    raw_file_path TEXT NOT NULL,
    mime_type TEXT NOT NULL DEFAULT 'image/jpeg',
    source_record_id TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_chat_sessions_patient ON chat_sessions(patient_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_patient_docs_patient ON patient_documents(patient_id, created_at DESC);

CREATE TABLE IF NOT EXISTS rag_traces (
    id TEXT PRIMARY KEY,
    patient_id TEXT,
    query TEXT NOT NULL,
    trace_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS medex_catalog_cache (
    id TEXT PRIMARY KEY,
    brand_name TEXT NOT NULL,
    brand_lower TEXT NOT NULL,
    dosage_form TEXT NOT NULL DEFAULT '',
    strength TEXT NOT NULL DEFAULT '',
    generic_raw TEXT NOT NULL,
    manufacturer TEXT NOT NULL DEFAULT '',
    unit_price_bdt TEXT NOT NULL DEFAULT '',
    source_url TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_medex_cache_brand ON medex_catalog_cache(brand_lower);
"""


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, col_def: str) -> None:
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")


def init_db(db_path: Path | None = None) -> sqlite3.Connection:
    target = db_path or get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    # Safe idempotent migrations for existing Supabase-restored databases
    _ensure_column(conn, "patients", "user_id", "TEXT")
    _ensure_column(conn, "chat_messages", "session_id", "TEXT")
    _ensure_column(conn, "chat_messages", "is_voice", "INTEGER NOT NULL DEFAULT 0")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_patients_user_id ON patients(user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_chat_messages_session ON chat_messages(session_id, created_at ASC)")
    conn.commit()
    return conn


def get_conn() -> sqlite3.Connection:
    return init_db(get_db_path())
