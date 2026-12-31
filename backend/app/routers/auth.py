from __future__ import annotations

import json
import uuid
from fastapi import APIRouter, Depends, HTTPException
from app.db import get_conn
from app.schemas import LoginRequest, RegisterRequest
from app.services.auth_service import (
    get_current_user,
    hash_password,
    issue_access_token,
    normalize_identifier,
    verify_password,
)
from app.services.knowledge_graph import ClinicalKnowledgeGraph

router = APIRouter(prefix="/auth", tags=["auth"])


def _row_to_patient_dict(row) -> dict:
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "name": row["name"],
        "age": row["age"],
        "sex": row["sex"],
        "weight_kg": row["weight_kg"],
        "is_pregnant": bool(row["is_pregnant"]),
        "is_lactating": bool(row["is_lactating"]),
        "blood_group": row["blood_group"],
        "allergies": json.loads(row["allergies"] or "[]"),
        "chronic_conditions": json.loads(row["chronic_conditions"] or "[]"),
        "emergency_contact": json.loads(row["emergency_contact"] or "{}"),
        "preferred_language": row["preferred_language"],
        "created_at": row["created_at"],
    }


def _list_user_patients(conn, user_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM patients WHERE user_id = ? ORDER BY created_at ASC",
        (user_id,),
    ).fetchall()
    return [_row_to_patient_dict(r) for r in rows]


@router.post("/register")
def register_account(payload: RegisterRequest):
    ident = normalize_identifier(payload.identifier)
    if len(ident) < 4:
        raise HTTPException(status_code=400, detail="Please enter a valid email or phone number.")
    full_name = payload.full_name.strip()
    if len(full_name) < 2:
        raise HTTPException(status_code=400, detail="Please enter your full name.")

    conn = get_conn()
    try:
        existing = conn.execute("SELECT id FROM users WHERE identifier = ?", (ident,)).fetchone()
        if existing:
            raise HTTPException(
                status_code=409,
                detail="An account with this email or phone number already exists. Please sign in instead.",
            )

        uid = f"usr-{uuid.uuid4().hex[:12]}"
        pw_hash = hash_password(payload.password)
        conn.execute(
            """INSERT INTO users (id, full_name, identifier, password_hash, preferred_language)
               VALUES (?, ?, ?, ?, ?)""",
            (uid, full_name, ident, pw_hash, payload.preferred_language),
        )

        # Automatically create the user's own personal Health Profile so they start ready immediately
        pid = f"pat-{uuid.uuid4().hex[:10]}"
        conn.execute(
            """INSERT INTO patients (
                   id, user_id, name, age, sex, preferred_language
               ) VALUES (?, ?, ?, ?, ?, ?)""",
            (pid, uid, full_name, payload.age, payload.sex, payload.preferred_language),
        )
        conn.commit()
        ClinicalKnowledgeGraph().sync_patient_records(conn, pid)

        token = issue_access_token(conn, uid, ident)
        user_row = conn.execute(
            "SELECT id, full_name, identifier, preferred_language, created_at FROM users WHERE id = ?",
            (uid,),
        ).fetchone()
        patients = _list_user_patients(conn, uid)
        return {
            "token": token,
            "user": dict(user_row),
            "patients": patients,
            "default_patient": patients[0] if patients else None,
        }
    finally:
        conn.close()


@router.post("/login")
def login_account(payload: LoginRequest):
    ident = normalize_identifier(payload.identifier)
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE identifier = ?", (ident,)).fetchone()
        if not row or not verify_password(payload.password, row["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid email/phone or password.")

        token = issue_access_token(conn, row["id"], row["identifier"])
        patients = _list_user_patients(conn, row["id"])
        return {
            "token": token,
            "user": {
                "id": row["id"],
                "full_name": row["full_name"],
                "identifier": row["identifier"],
                "preferred_language": row["preferred_language"],
                "created_at": row["created_at"],
            },
            "patients": patients,
        }
    finally:
        conn.close()


@router.get("/me")
def get_me(user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        patients = _list_user_patients(conn, user["id"])
        return {"user": user, "patients": patients}
    finally:
        conn.close()
