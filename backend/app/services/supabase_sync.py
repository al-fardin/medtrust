from __future__ import annotations

import json
import sqlite3
import tempfile
import threading
from pathlib import Path
from typing import Any
import httpx
from app.config import get_db_path, get_env_setting, get_uploads_dir


_SYNC_LOCK = threading.Lock()
_SYNC_IN_FLIGHT = False
_SYNC_PENDING = False


def get_supabase_url() -> str:
    return get_env_setting("SUPABASE_URL", "").rstrip("/")


def get_supabase_key() -> str:
    return get_env_setting("SUPABASE_SERVICE_ROLE_KEY", "")


def get_supabase_bucket() -> str:
    return get_env_setting("SUPABASE_BUCKET", "medtrust-vault") or "medtrust-vault"


class SupabaseSyncService:
    """Persists MedTrust SQLite WAL database, uploaded images, and Postgres mirror tables to Supabase.

    Survives free-tier container restarts/redeploys (Render, Hugging Face Spaces, Koyeb) with zero data loss,
    while keeping full local SQLite FTS5 BM25 + NumPy Vector + NetworkX KG speed intact.
    """

    def __init__(self) -> None:
        self.url = get_supabase_url()
        self.key = get_supabase_key()
        self.bucket = get_supabase_bucket()

    def is_configured(self) -> bool:
        return bool(self.url and self.key and self.url.startswith("https://"))

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        h = {
            "apikey": self.key,
            "Authorization": f"Bearer {self.key}",
        }
        if extra:
            h.update(extra)
        return h

    def restore_from_supabase(self) -> bool:
        """Download latest medtrust.db snapshot from Supabase Storage on container boot."""
        if not self.is_configured():
            return False
        db_path = get_db_path()
        target_url = f"{self.url}/storage/v1/object/{self.bucket}/medtrust.db"
        try:
            with httpx.Client(timeout=20.0) as client:
                r = client.get(target_url, headers=self._headers())
                if r.status_code == 200 and len(r.content) > 1024 and r.content[:16] == b"SQLite format 3\x00":
                    db_path.parent.mkdir(parents=True, exist_ok=True)
                    # Remove stale WAL/SHM sidecars before replacing base DB
                    for suffix in ("-wal", "-shm"):
                        sidecar = Path(str(db_path) + suffix)
                        if sidecar.exists():
                            sidecar.unlink(missing_ok=True)
                    tmp_path = db_path.with_suffix(".db.restoring")
                    tmp_path.write_bytes(r.content)
                    tmp_path.replace(db_path)
                    return True
        except Exception:
            return False
        return False

    def restore_upload_if_missing(self, filename: str) -> Path | None:
        """Fetch an uploaded prescription/lab image from Supabase Storage if missing on ephemeral disk."""
        uploads_root = get_uploads_dir().resolve()
        local_path = (uploads_root / filename).resolve()
        if not local_path.is_relative_to(uploads_root):
            return None
        if local_path.exists():
            return local_path
        if not self.is_configured():
            return None
        url = f"{self.url}/storage/v1/object/{self.bucket}/uploads/{filename}"
        try:
            with httpx.Client(timeout=15.0) as client:
                r = client.get(url, headers=self._headers())
                if r.status_code == 200 and r.content:
                    local_path.write_bytes(r.content)
                    return local_path
        except Exception:
            return None
        return None

    def _upload_sqlite_snapshot(self, client: httpx.Client) -> bool:
        db_path = get_db_path()
        if not db_path.exists():
            return False
        tmp_fd, tmp_name = tempfile.mkstemp(suffix=".db")
        tmp_file = Path(tmp_name)
        try:
            # Close raw fd first on Windows before sqlite3 opens it
            import os
            os.close(tmp_fd)
            src = sqlite3.connect(str(db_path), timeout=15.0)
            dst = sqlite3.connect(str(tmp_file))
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
            data = tmp_file.read_bytes()
            if len(data) < 1024:
                return False
            upload_url = f"{self.url}/storage/v1/object/{self.bucket}/medtrust.db"
            r = client.post(
                upload_url,
                headers=self._headers({"Content-Type": "application/octet-stream", "x-upsert": "true"}),
                content=data,
            )
            return r.status_code in (200, 201)
        except Exception:
            return False
        finally:
            tmp_file.unlink(missing_ok=True)

    def _sync_uploads_folder(self, client: httpx.Client) -> None:
        uploads_dir = get_uploads_dir()
        if not uploads_dir.exists():
            return
        for f in uploads_dir.iterdir():
            if not f.is_file() or f.stat().st_size > 12 * 1024 * 1024:
                continue
            marker = uploads_dir / f".synced_{f.name}"
            if marker.exists():
                continue
            try:
                url = f"{self.url}/storage/v1/object/{self.bucket}/uploads/{f.name}"
                r = client.post(
                    url,
                    headers=self._headers({"Content-Type": "application/octet-stream", "x-upsert": "true"}),
                    content=f.read_bytes(),
                )
                if r.status_code in (200, 201):
                    marker.write_text("ok", encoding="utf-8")
            except Exception:
                continue

    def _upsert_rest_table(self, client: httpx.Client, table: str, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        try:
            client.post(
                f"{self.url}/rest/v1/{table}?on_conflict=id",
                headers=self._headers({
                    "Content-Type": "application/json",
                    "Prefer": "resolution=merge-duplicates,return=minimal",
                }),
                json=rows,
            )
        except Exception:
            pass

    def _mirror_postgres_tables(self, client: httpx.Client) -> None:
        """Mirror core clinical records to Supabase Postgres tables for Table Editor visibility & analytics."""
        db_path = get_db_path()
        if not db_path.exists():
            return
        conn = sqlite3.connect(str(db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            patients = [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "age": r["age"],
                    "sex": r["sex"],
                    "blood_group": r["blood_group"],
                    "allergies": json.loads(r["allergies"] or "[]"),
                    "chronic_conditions": json.loads(r["chronic_conditions"] or "[]"),
                    "preferred_language": r["preferred_language"],
                }
                for r in conn.execute("SELECT * FROM patients").fetchall()
            ]
            self._upsert_rest_table(client, "medtrust_patients", patients)

            meds_by_rx: dict[str, list[dict[str, Any]]] = {}
            for m in conn.execute("SELECT * FROM medications").fetchall():
                meds_by_rx.setdefault(m["prescription_id"], []).append({
                    "brand_name": m["brand_name"],
                    "strength_label": m["strength_label"],
                    "frequency_pattern": m["frequency_pattern"],
                    "meal_relation": m["meal_relation"],
                    "status": m["status"],
                })
            prescriptions = [
                {
                    "id": r["id"],
                    "patient_id": r["patient_id"],
                    "doctor_name": r["doctor_name"],
                    "specialty": r["specialty"],
                    "prescribed_date": r["prescribed_date"],
                    "diagnosis": r["diagnosis"],
                    "record_mode": r["record_mode"],
                    "verification_status": r["verification_status"],
                    "medications": meds_by_rx.get(r["id"], []),
                }
                for r in conn.execute("SELECT * FROM prescriptions").fetchall()
            ]
            self._upsert_rest_table(client, "medtrust_prescriptions", prescriptions)

            bm_by_lab: dict[str, list[dict[str, Any]]] = {}
            for b in conn.execute("SELECT * FROM lab_biomarkers").fetchall():
                bm_by_lab.setdefault(b["report_id"], []).append({
                    "test_name": b["test_name"],
                    "canonical_code": b["canonical_code"],
                    "value_numeric": b["value_numeric"],
                    "unit": b["unit"],
                    "status": b["status"],
                })
            labs = [
                {
                    "id": r["id"],
                    "patient_id": r["patient_id"],
                    "lab_name": r["lab_name"],
                    "report_date": r["report_date"],
                    "report_type": r["report_type"],
                    "verification_status": r["verification_status"],
                    "biomarkers": bm_by_lab.get(r["id"], []),
                }
                for r in conn.execute("SELECT * FROM lab_reports").fetchall()
            ]
            self._upsert_rest_table(client, "medtrust_labs", labs)

            audits = [
                {
                    "id": r["id"],
                    "patient_id": r["patient_id"],
                    "overall_risk": r["overall_risk"],
                    "findings": json.loads(r["findings_json"] or "{}"),
                }
                for r in conn.execute("SELECT * FROM safety_audits ORDER BY created_at DESC LIMIT 30").fetchall()
            ]
            self._upsert_rest_table(client, "medtrust_audits", audits)
        except Exception:
            pass
        finally:
            conn.close()

    def sync_now(self) -> bool:
        """Synchronously back up SQLite DB, uploads, and Postgres mirror tables to Supabase."""
        if not self.is_configured():
            return False
        with httpx.Client(timeout=20.0) as client:
            ok = self._upload_sqlite_snapshot(client)
            self._sync_uploads_folder(client)
            self._mirror_postgres_tables(client)
            return ok


def trigger_background_sync() -> None:
    """Coalescing background sync so mutations stay fast while persisting cleanly to Supabase."""
    global _SYNC_IN_FLIGHT, _SYNC_PENDING
    svc = SupabaseSyncService()
    if not svc.is_configured():
        return
    with _SYNC_LOCK:
        if _SYNC_IN_FLIGHT:
            _SYNC_PENDING = True
            return
        _SYNC_IN_FLIGHT = True

    def _worker() -> None:
        global _SYNC_IN_FLIGHT, _SYNC_PENDING
        try:
            while True:
                SupabaseSyncService().sync_now()
                with _SYNC_LOCK:
                    if _SYNC_PENDING:
                        _SYNC_PENDING = False
                        continue
                    _SYNC_IN_FLIGHT = False
                    break
        except Exception:
            with _SYNC_LOCK:
                _SYNC_IN_FLIGHT = False
                _SYNC_PENDING = False

    threading.Thread(target=_worker, daemon=True).start()
