from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
import uuid
from typing import Any
from fastapi import Depends, HTTPException, Request
from app.config import get_env_setting
from app.db import get_conn

TOKEN_TTL_SECONDS = 90 * 24 * 3600  # 90 days for smooth mobile persistence


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    pad = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + pad)


def normalize_identifier(raw: str) -> str:
    val = (raw or "").strip().lower()
    if "@" in val:
        return val
    # Normalize phone numbers by keeping leading + and digits
    cleaned = re.sub(r"[\s\-()]+", "", val)
    return cleaned


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt_hex, hash_hex = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _get_signing_secret(conn) -> bytes:
    env_secret = get_env_setting("AUTH_SECRET", "").strip()
    if env_secret and len(env_secret) >= 16:
        return env_secret.encode("utf-8")
    row = conn.execute("SELECT value_json FROM app_settings WHERE key = 'auth_signing_secret'").fetchone()
    if row:
        try:
            saved = json.loads(row["value_json"]).get("secret", "")
            if saved:
                return saved.encode("utf-8")
        except Exception:
            pass
    new_secret = secrets.token_hex(32)
    conn.execute(
        """INSERT INTO app_settings (key, value_json, updated_at)
           VALUES ('auth_signing_secret', ?, CURRENT_TIMESTAMP)
           ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = CURRENT_TIMESTAMP""",
        (json.dumps({"secret": new_secret}),),
    )
    conn.commit()
    return new_secret.encode("utf-8")


def issue_access_token(conn, user_id: str, identifier: str) -> str:
    secret = _get_signing_secret(conn)
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    now = int(time.time())
    payload = _b64url_encode(
        json.dumps(
            {
                "sub": user_id,
                "idn": identifier,
                "iat": now,
                "exp": now + TOKEN_TTL_SECONDS,
                "jti": uuid.uuid4().hex[:12],
            },
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = _b64url_encode(hmac.new(secret, signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def decode_access_token(conn, token: str) -> dict[str, Any] | None:
    try:
        parts = token.strip().split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts
        secret = _get_signing_secret(conn)
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = _b64url_encode(hmac.new(secret, signing_input, hashlib.sha256).digest())
        if not hmac.compare_digest(expected_sig, sig_b64):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def extract_bearer_token(request: Request) -> str | None:
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        tok = auth[7:].strip()
        if tok:
            return tok
    q_tok = request.query_params.get("token", "").strip()
    if q_tok:
        return q_tok
    return None


def resolve_user_from_token(conn, token: str | None, *, strict: bool = False) -> dict[str, Any] | None:
    if not token:
        if strict:
            raise HTTPException(status_code=401, detail="Authentication required. Please sign in.")
        return None
    payload = decode_access_token(conn, token)
    if not payload or not payload.get("sub"):
        raise HTTPException(status_code=401, detail="Session expired or invalid. Please sign in again.")
    row = conn.execute(
        "SELECT id, full_name, identifier, preferred_language, created_at FROM users WHERE id = ?",
        (payload["sub"],),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Account not found. Please sign in again.")
    return dict(row)


def get_optional_user(request: Request) -> dict[str, Any] | None:
    token = extract_bearer_token(request)
    if not token:
        return None
    conn = get_conn()
    try:
        return resolve_user_from_token(conn, token, strict=True)
    finally:
        conn.close()


def get_current_user(request: Request) -> dict[str, Any]:
    token = extract_bearer_token(request)
    conn = get_conn()
    try:
        user = resolve_user_from_token(conn, token, strict=True)
        assert user is not None
        return user
    finally:
        conn.close()


def assert_patient_access(conn, patient_id: str, user: dict[str, Any] | None):
    """Strict tenant isolation:
    - Logged-in users can ONLY access patients owned by their user_id.
    - Unauthenticated calls can ONLY access legacy/unowned (user_id IS NULL) patients, never any registered user's data.
    """
    row = conn.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Patient not found")
    owner_id = row["user_id"] if "user_id" in row.keys() else None
    if user is not None:
        if owner_id != user["id"]:
            raise HTTPException(status_code=403, detail="You do not have access to this health profile.")
    else:
        if owner_id is not None:
            raise HTTPException(status_code=401, detail="Please sign in to access this private health profile.")
    return row
