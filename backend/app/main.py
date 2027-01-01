from __future__ import annotations

from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from app.config import get_cors_origins, get_provider_chain, get_uploads_dir
from app.db import get_conn
from app.routers import audit, auth, chat, compare, documents, kb, labs, patients, prescriptions, reports, schedule, settings, symptoms, voice
from app.services.auth_service import assert_patient_access, get_optional_user
from app.services.kb_manager import KBManager
from app.services.knowledge_graph import ClinicalKnowledgeGraph
from app.services.medex_catalog import get_medex_catalog
from app.services.supabase_sync import SupabaseSyncService, trigger_background_sync


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Restore persistent SQLite snapshot from Supabase Storage (if configured) before opening DB
    SupabaseSyncService().restore_from_supabase()
    conn = get_conn()
    try:
        KBManager().seed_clinical_kb(conn)
        ClinicalKnowledgeGraph().sync_from_seed(conn)
        get_medex_catalog(conn)
    finally:
        conn.close()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="MedTrust RAG — Non-Linear Hybrid Clinical Companion API",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_cors_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def supabase_mutation_sync_middleware(request: Request, call_next):
        response = await call_next(request)
        if (
            request.method in {"POST", "PUT", "DELETE"}
            and 200 <= response.status_code < 300
            and request.url.path.startswith("/api/")
            and not request.url.path.startswith("/api/compare/")
        ):
            trigger_background_sync()
        return response

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def app_download_portal():
        portal_file = Path(__file__).resolve().parent / "static" / "download.html"
        if portal_file.exists():
            return HTMLResponse(
                content=portal_file.read_text(encoding="utf-8"),
                media_type="text/html; charset=utf-8",
            )
        return HTMLResponse("<h1>MedTrust API</h1><p><a href='/api/health'>Health</a></p>")

    @app.get("/medtrust-logo.png", include_in_schema=False)
    def app_logo_png():
        logo_file = Path(__file__).resolve().parent / "static" / "medtrust-logo.png"
        if not logo_file.exists():
            raise HTTPException(status_code=404, detail="Logo not found")
        return FileResponse(logo_file, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/api/health")
    def health():
        providers = [p["name"] for p in get_provider_chain()]
        return {
            "status": "ok",
            "service": "medtrust-rag",
            "llm_providers": providers,
            "ai_ready": bool(providers),
            "supabase_connected": SupabaseSyncService().is_configured(),
        }

    @app.get("/api/app/version")
    def app_version():
        return {
            "latest_version": "1.6.0",
            "build_number": 12,
            "download_url": "https://github.com/al-fardin/medtrust/releases/latest/download/medtrust-app-arm64.apk",
            "universal_download_url": "https://github.com/al-fardin/medtrust/releases/latest/download/medtrust-app.apk",
            "release_notes": "Added branded Doctor Cat + 'Powered by APC' startup splash screen, connected all 21,000+ Bangladeshi MedEx medicines to AI Chat & Voice (for exact same-generic, same-strength company equivalents), added Live Specialist Doctor Finder ranked by Department Head & Professors, and upgraded the Chat & Voice UI.",
            "force_update": False,
        }

    @app.get("/api/files/{filename}")
    def serve_uploaded_file(filename: str, user: dict | None = Depends(get_optional_user)):
        # Strictly prevent path traversal, drive-letter escape (e.g. C:foo), and null-byte injection
        if any(bad in filename for bad in ("/", "\\", "..", ":", "\x00")) or not filename.strip():
            raise HTTPException(status_code=400, detail="Invalid filename")
        uploads_root = get_uploads_dir().resolve()
        target = (uploads_root / filename).resolve()
        if not target.is_relative_to(uploads_root):
            raise HTTPException(status_code=400, detail="Invalid filename")

        # Enforce multi-user isolation for any file owned by a registered user's patient profile
        conn = get_conn()
        try:
            like_pat = f"%{filename}"
            owner_patient_id = None
            for tbl in ("prescriptions", "lab_reports", "patient_documents"):
                row = conn.execute(
                    f"SELECT patient_id FROM {tbl} WHERE raw_file_path LIKE ? LIMIT 1",
                    (like_pat,),
                ).fetchone()
                if row:
                    owner_patient_id = row["patient_id"]
                    break
            if owner_patient_id:
                assert_patient_access(conn, owner_patient_id, user)
        finally:
            conn.close()

        if not target.exists():
            SupabaseSyncService().restore_upload_if_missing(filename)
        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="File not found")
        ext = target.suffix.lower()
        headers = {"X-Content-Type-Options": "nosniff"}
        if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
            headers["Content-Disposition"] = f'attachment; filename="{target.name}"'
        return FileResponse(target, headers=headers)

    for router in (
        auth.router,
        patients.router,
        prescriptions.router,
        documents.router,
        schedule.router,
        labs.router,
        audit.router,
        symptoms.router,
        reports.router,
        chat.router,
        voice.router,
        compare.router,
        kb.router,
        settings.router,
    ):
        app.include_router(router, prefix="/api")

    return app


app = create_app()
