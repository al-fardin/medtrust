# MedTrust RAG Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build **MedTrust RAG** at `F:\medtrust-rag`—a local-first, OpenAI-powered, **Non-Linear Hybrid Clinical RAG Platform** that extracts and verifies prescriptions and lab reports, computes peak-effectiveness medication schedules, performs ingredient-level second-opinion safety audits, bridges patient–doctor visits (Doctor Brief, SOS Card, Symptom Detective, Care Chat), and visualizes every retrieval branch and CRAG loop live in an interactive **RAG X-Ray** inspector.

**Architecture:** FastAPI Python backend + Next.js (App Router, TypeScript, Tailwind CSS) frontend running locally on `127.0.0.1` (`:8000` / `:3000`). The core engine is an Adaptive DAG + Cyclic Corrective RAG (CRAG) orchestrator fanning out in parallel across 4 synchronized local stores (SQLite Temporal, SQLite FTS5 BM25, Dimension-Safe NumPy Dense Vector Index, NetworkX Clinical Knowledge Graph) plus a Deterministic Clinical Safety & Scheduling Engine—fused via Weighted RRF and guarded by a Faithfulness & Safety Critic Gate.

**Tech Stack:** Python `3.13.5`, FastAPI, Uvicorn, Pydantic v2, SQLite3 (WAL + FTS5), NumPy, NetworkX, OpenAI Python SDK (`gpt-4o`, `gpt-4o-mini`, `text-embedding-3-small`), PyPDF, Pillow, Pytest; Node `v24.18.0`, Next.js (App Router), React, TypeScript, Tailwind CSS, Lucide React, Recharts.

**Spec:** [medtrust-rag-design.md](file:///C:/Users/Al%20Fardin/.gemini/antigravity/brain/0ccccf26-2ebc-4d19-aa2d-cbf95c6e769a/medtrust-rag-design.md)

## Global Constraints

- **Location & Binding:** Project lives strictly at `F:\medtrust-rag`; data lives at `F:\medtrust-rag\data\`; servers bind to `127.0.0.1` only.
- **Windows + Python 3.13 Compatibility:** Zero fragile native C++ builds (no `chromadb`, `faiss-cpu`, `sqlcipher`). Use pure-Python + standard binary wheels only.
- **No Linear Toy RAG:** Orchestrator must execute parallel multi-store branching, Weighted RRF fusion, bounded cyclic CRAG reflection (`max_loops <= 2`), and emit full DAG X-Ray traces.
- **Clinical Safety Invariants:** Never auto-activate low-confidence (`<0.85`) OCR prescriptions without user verification; never prescribe new drugs or instruct patients to unilaterally stop prescribed medication; always run pediatric (`<18y`) and pregnancy/lactation safety gates; always strip direct PII (full name, phone, address) from text LLM prompts; mask API keys (`sk-...xxxx`) on every API response.
- **UI Craft Standard (`ui-ux-pro-max` + `make-interfaces-feel-better` + `frontend-design-direction`):** Calm Clinical Editorial aesthetic (warm porcelain `#F7FAFA`, crisp white cards `#FFFFFF`, deep clinical teal `#0F766E`, cerulean accent `#0891B2`, accessible traffic-light semantics paired with Lucide SVG icons—zero emoji icons, zero purple AI gradients, zero `transition: all`, `tabular-nums` on all clinical figures, `Figtree` + `Noto Sans` + `Noto Sans Bengali` + `JetBrains Mono`, WCAG AA+ contrast, `prefers-reduced-motion`, full Loading/Empty/Error/Partial/Success states, verified visually at `1440x900` and `390x844`).

## Review Focus

1. **Multi-ingredient FDC hidden duplicates & interactions** (e.g., *Bizoran* [`Amlodipine + Olmesartan`] + *Amlocard* [`Amlodipine`]): must detect duplicate `Amlodipine` at the ingredient level (pinned in Task 2).
2. **Historical vs. active prescriptions:** Uploading a 2-year-old finished prescription marked `historical_archive` must appear in longitudinal RAG memory without polluting today's active medication schedule or active safety audit (pinned in Task 2 & Task 5).
3. **No OpenAI API key configured (offline / first-run state):** App must boot cleanly, load Demo Patient, run deterministic safety audits, BM25 + Knowledge Graph retrieval, and show a clear non-crashing UI prompt to configure the OpenAI key for Vision/Embeddings/LLM (pinned in Task 3, Task 4 & Task 6).
4. **Embedding model/dimension change mismatch:** Switching embedding model or dimension in Settings must never crash NumPy dot-products; vector store must skip mismatched dims, flag `reindex_required = True`, and support 1-click re-indexing (pinned in Task 3).
5. **Unsafe LLM response / Emergency panic value:** If a user enters chest pain + shortness of breath or a critical lab value (`Glucose 48` / `BP 190/125`), Node 1 must fire the 🔴 Emergency Fast-Path immediately; and if a synthesized draft contains a "stop taking your medicine" directive, Node 6 Safety Critic must intercept and sanitize it (pinned in Task 4).

---

### Task 1: Workspace Bootstrap, SQLite Schema & FTS5 Foundation

**Files:**
- Create: `F:\medtrust-rag\.gitignore`
- Create: `F:\medtrust-rag\backend\requirements.txt`
- Create: `F:\medtrust-rag\backend\app\__init__.py`
- Create: `F:\medtrust-rag\backend\app\config.py`
- Create: `F:\medtrust-rag\backend\app\db.py`
- Create: `F:\medtrust-rag\backend\app\schemas.py`
- Test: `F:\medtrust-rag\backend\tests\test_db.py`

**Interfaces:**
- Produces:
  - `SettingsConfig` & `get_runtime_settings(conn) -> dict`, `save_api_key(key: str) -> None`, `get_masked_api_key() -> str` in `app/config.py`
  - `init_db(db_path: Path) -> sqlite3.Connection` & `get_conn() -> sqlite3.Connection` in `app/db.py` (creates all 14 tables + `kb_chunks_fts` FTS5 triggers)
  - Core Pydantic v2 schemas (`PatientCreate`, `PatientOut`, `MedicationIngredientIn`, `MedicationIn`, `PrescriptionVerifyIn`, `LabVerifyIn`, `SymptomCreate`, `ChatRequest`, `SettingsUpdate`, `RAGTraceOut`) in `app/schemas.py`

- [ ] **Step 1: Initialize `F:\medtrust-rag` repo, `.gitignore`, `requirements.txt`, and Python venv**
  - Install `fastapi`, `uvicorn[standard]`, `pydantic>=2.7`, `openai>=1.50`, `numpy`, `networkx`, `pypdf`, `pillow`, `python-multipart`, `python-dotenv`, `pytest`, `httpx`.
- [ ] **Step 2: Write failing tests in `backend/tests/test_db.py`**
  - `test_init_db_creates_tables_and_fts5_triggers`: inserts a row into `kb_chunks` and asserts `SELECT rowid, bm25(kb_chunks_fts) FROM kb_chunks_fts WHERE kb_chunks_fts MATCH 'Omeprazole'` returns the row; deletes chunk and confirms FTS sync.
  - `test_api_key_masking_never_leaks_secret`: saves dummy key `sk-proj-1234567890abcdef`, asserts masked output is `sk-...cdef` and raw key never appears in `get_public_settings()`.
- [ ] **Step 3: Run `pytest tests/test_db.py -v` and confirm FAIL**
- [ ] **Step 4: Implement `config.py`, `db.py`, and `schemas.py`**
  - SQLite WAL mode, foreign keys ON, all tables from Spec §5.1 including `medication_ingredients` and `(embedding_model, embedding_dim)` columns on `kb_chunks`.
- [ ] **Step 5: Run `pytest tests/test_db.py -v` and confirm PASS; commit.**

---

### Task 2: Curated Clinical Seed Pack, Deterministic Safety Engine & Peak Medication Scheduler

**Files:**
- Create: `F:\medtrust-rag\backend\app\data\brands_fdc.json` (120+ Bangladeshi & international brands including multi-ingredient FDCs with source provenance)
- Create: `F:\medtrust-rag\backend\app\data\interactions.json` (curated major/moderate drug–drug & drug–food rules with mechanisms & citations)
- Create: `F:\medtrust-rag\backend\app\data\contraindications.json` (drug–lab thresholds, drug–condition rules, pregnancy/lactation & pediatric red flags)
- Create: `F:\medtrust-rag\backend\app\data\timing_rules.json` (physiological slot rules + absorption spacing conflicts)
- Create: `F:\medtrust-rag\backend\app\data\lab_ranges.json` (common biomarkers with reference ranges, panic thresholds, and panic-free plain-language descriptions)
- Create: `F:\medtrust-rag\backend\app\data\demo_patient.json` (realistic demo family profile with multi-doctor prescriptions including a hidden FDC duplicate + renal lab conflict + 3 historical lab dates for trend charts)
- Create: `F:\medtrust-rag\backend\app\services\formulary.py`
- Create: `F:\medtrust-rag\backend\app\services\clinical_rules.py`
- Create: `F:\medtrust-rag\backend\app\services\scheduler.py`
- Test: `F:\medtrust-rag\backend\tests\test_clinical_engine.py`

**Interfaces:**
- Consumes: `app/db.py`, `app/schemas.py`
- Produces:
  - `FormularyResolver.resolve_brand(brand_name: str) -> ResolvedDrug` (returns ingredients list, drug classes, and `formulary_coverage` badge)
  - `scan_emergency_red_flags(text: str, vitals: dict | None, biomarkers: list[dict] | None) -> EmergencyTriageResult`
  - `run_deterministic_audit(patient: dict, active_meds: list[dict], latest_labs: list[dict], all_prescriptions: list[dict]) -> DeterministicAuditResult`
  - `build_peak_schedule(active_meds: list[dict]) -> DailyScheduleOut`

- [ ] **Step 1: Write failing tests in `backend/tests/test_clinical_engine.py`**
  - `test_fdc_hidden_duplicate_ingredient_detected`: *Bizoran* (`Amlodipine + Olmesartan`) + *Amlocard* (`Amlodipine`) triggers high-severity duplicate ingredient alert for `Amlodipine`.
  - `test_drug_drug_and_drug_lab_conflicts`: *Seclo* (`Omeprazole`) + *Clopid* (`Clopidogrel`) triggers Major DDI; *Creatinine 2.1 mg/dL* + *Voltalin* (`Diclofenac`) triggers Drug–Lab renal contraindication.
  - `test_historical_meds_excluded_from_active_audit_and_schedule`: verifies only `status == 'active'` verified meds enter schedule/audit.
  - `test_pregnancy_and_pediatric_safety_gates`: pregnant profile on `Olmesartan` (ARB) triggers 🔴 Pregnancy Contraindication + suppresses adult-only assumptions; child (`age=8`) triggers pediatric scope notice.
  - `test_emergency_red_flag_scanner`: detects chest pain + shortness of breath, `Glucose 48 mg/dL`, and `BP 190/125`.
  - `test_peak_scheduler_spaces_iron_and_calcium`: verifies `Omeprazole` lands in `pre_breakfast`, `Levothyroxine` in `early_morning_empty`, `Atorvastatin` in `bedtime`, and `Iron` vs `Calcium` are placed in slots ≥2h apart with cited rationale.
- [ ] **Step 2: Run `pytest tests/test_clinical_engine.py -v` and confirm FAIL**
- [ ] **Step 3: Author curated JSON seed files and implement `formulary.py`, `clinical_rules.py`, and `scheduler.py`**
- [ ] **Step 4: Run `pytest tests/test_clinical_engine.py -v` and confirm PASS; commit.**

---

### Task 3: 4-Store Hybrid Knowledge Layer (BM25 + Dimension-Safe Vector Store + NetworkX Knowledge Graph + Dynamic KB Manager)

**Files:**
- Create: `F:\medtrust-rag\backend\app\services\openai_client.py`
- Create: `F:\medtrust-rag\backend\app\services\vector_store.py`
- Create: `F:\medtrust-rag\backend\app\services\knowledge_graph.py`
- Create: `F:\medtrust-rag\backend\app\services\kb_manager.py`
- Test: `F:\medtrust-rag\backend\tests\test_hybrid_stores.py`

**Interfaces:**
- Consumes: `app/db.py`, `app/config.py`, `app/services/formulary.py`
- Produces:
  - `OpenAIService` (PII-lite text scrubber, dynamic key/model/base_url, `embed_texts`, `chat_json`, `vision_extract`, graceful offline fallback when no key set)
  - `BM25AndVectorStore`: `index_chunk(...)`, `search_bm25(query, patient_id, top_k)`, `search_vector(query_vec, model, dim, patient_id, top_k)`, `check_reindex_status(conn)`, `reindex_all_chunks(conn, openai_service)`
  - `ClinicalKnowledgeGraph`: `sync_from_seed(conn)`, `sync_patient_records(conn, patient_id)`, `multi_hop_query(seed_entities: list[str], patient_id: str, max_hops: int = 3) -> GraphRetrievalResult`, `export_subgraph(patient_id: str) -> dict`
  - `KBManager`: `seed_clinical_kb(conn)`, `ingest_unstructured_doc(conn, filename, content_bytes, title, source_ref)` (retrieval-only + provenance node), `ingest_structured_json_pack(conn, payload)` (Pydantic-validated clinical rules), `delete_document(conn, doc_id)`

- [ ] **Step 1: Write failing tests in `backend/tests/test_hybrid_stores.py`**
  - `test_pii_scrubber_removes_name_phone_address`: ensures patient full name, phone, and address are stripped before LLM calls while keeping age/sex/clinical terms.
  - `test_vector_store_handles_dimension_mismatch_gracefully`: stores 8-dim mock vectors, queries with 16-dim mock vector, asserts no crash and `reindex_required == True`.
  - `test_knowledge_graph_3_hop_traversal`: traverses `Patient -> Bizoran -> Olmesartan -> ARB -> Hyperkalemia / Pregnancy` and returns full typed hop paths.
  - `test_unstructured_kb_upload_isolated_from_deterministic_rules`: uploads a TXT/PDF doc mentioning a fake interaction, verifies BM25 retrieves it as `user_unstructured_doc`, while deterministic safety rules & `curated` graph edges remain untouched.
  - `test_offline_mode_without_api_key`: verifies BM25 + Knowledge Graph work with `OPENAI_API_KEY=""`.
- [ ] **Step 2: Run `pytest tests/test_hybrid_stores.py -v` and confirm FAIL**
- [ ] **Step 3: Implement `openai_client.py`, `vector_store.py`, `knowledge_graph.py`, and `kb_manager.py`**
- [ ] **Step 4: Run `pytest tests/test_hybrid_stores.py -v` and confirm PASS; commit.**

---

### Task 4: Non-Linear Hybrid RAG Orchestrator (Adaptive DAG + Weighted RRF + Cyclic CRAG + Safety Critic + X-Ray Trace)

**Files:**
- Create: `F:\medtrust-rag\backend\app\services\rag_orchestrator.py`
- Test: `F:\medtrust-rag\backend\tests\test_rag_orchestrator.py`

**Interfaces:**
- Consumes: `OpenAIService`, `BM25AndVectorStore`, `ClinicalKnowledgeGraph`, `clinical_rules.py`
- Produces:
  - `HybridClinicalRAGOrchestrator.run(conn, patient_id: str, query: str, mode: str = "chat", language: str = "bn") -> RAGResponseWithTrace`
  - `weighted_rrf_fuse(branch_results: dict[str, list[Candidate]], weights: dict[str, float], k: int = 60) -> list[FusedEvidence]`
  - `safety_critic_check(draft: dict, evidence: list[FusedEvidence]) -> CriticVerdict`

- [ ] **Step 1: Write failing tests in `backend/tests/test_rag_orchestrator.py`**
  - `test_weighted_rrf_fusion_and_deterministic_pinning`: verifies exact RRF score ordering and deterministic safety hits pinned to top.
  - `test_emergency_fast_path_fires_in_node1`: query with acute chest pain + dyspnea sets `emergency_alert.triggered == True` and records `emergency_fast_path` in DAG trace.
  - `test_cyclic_crag_loop_triggers_second_hop_and_terminates`: mock unresolved brand/sparse first pass → verifies Node 4 loops back to Node 2 with expanded generic query, respects `max_loops <= 2`, and logs `loop_count` in trace.
  - `test_safety_critic_blocks_stop_medicine_directive`: passes a draft telling patient `"immediately stop taking Bizoran"` → verifies Critic flags violation and rewrites/appends mandatory physician-consultation guardrail.
  - `test_dag_trace_persisted_for_xray`: asserts complete JSON trace (nodes, edges, parallel branch scores, RRF list, CRAG loops, critic verdict, timings) is stored in `rag_traces` and retrievable by `trace_id`.
- [ ] **Step 2: Run `pytest tests/test_rag_orchestrator.py -v` and confirm FAIL**
- [ ] **Step 3: Implement `rag_orchestrator.py` with `asyncio.gather` parallel branch execution, Bangla/Banglish canonical query normalizer, RRF fusion, bounded cyclic CRAG reflection, 3-level panic-free synthesis, and Safety Critic Gate**
- [ ] **Step 4: Run `pytest tests/test_rag_orchestrator.py -v` and confirm PASS; commit.**

---

### Task 5: Multimodal Extractors & Complete FastAPI REST API Surface

**Files:**
- Create: `F:\medtrust-rag\backend\app\services\extractors.py`
- Create: `F:\medtrust-rag\backend\app\routers\patients.py`
- Create: `F:\medtrust-rag\backend\app\routers\prescriptions.py`
- Create: `F:\medtrust-rag\backend\app\routers\schedule.py`
- Create: `F:\medtrust-rag\backend\app\routers\labs.py`
- Create: `F:\medtrust-rag\backend\app\routers\audit.py`
- Create: `F:\medtrust-rag\backend\app\routers\symptoms.py`
- Create: `F:\medtrust-rag\backend\app\routers\reports.py`
- Create: `F:\medtrust-rag\backend\app\routers\chat.py`
- Create: `F:\medtrust-rag\backend\app\routers\kb.py`
- Create: `F:\medtrust-rag\backend\app\routers\settings.py`
- Create: `F:\medtrust-rag\backend\app\main.py`
- Test: `F:\medtrust-rag\backend\tests\test_api_e2e.py`

**Interfaces:**
- Consumes: All Task 1–4 services
- Produces: Complete REST API mounted under `/api/*` at `http://127.0.0.1:8000` matching Spec §7, plus uploaded file serving for verification preview (`/api/files/{filename}` scoped strictly to `data/uploads/` with path-traversal protection).

- [ ] **Step 1: Write failing E2E API tests in `backend/tests/test_api_e2e.py`**
  - Tests `POST /api/patients/seed-demo`, `GET /api/schedule/{id}`, `POST /api/audit/{id}/run` (asserts hidden FDC duplicate + renal conflict detected), `GET /api/labs/{id}/trends`, `POST /api/prescriptions/{id}/verify` (Active vs Historical + Supersede), `POST /api/symptoms` (asserts side-effect correlation returned), `GET /api/reports/{id}/doctor-brief`, `GET /api/reports/{id}/sos-card`, `POST /api/chat` + `GET /api/traces/{trace_id}`, `GET /api/graph/{id}`, `POST/DELETE /api/kb/documents`, and `GET/PUT /api/settings` (masked API key).
- [ ] **Step 2: Run `pytest tests/test_api_e2e.py -v` and confirm FAIL**
- [ ] **Step 3: Implement `extractors.py`, all routers, and `app/main.py` with auto-seed lifespan**
- [ ] **Step 4: Run full backend test suite `pytest -v` and confirm 100% PASS; commit.**

---

### Task 6: World-Class Clinical Next.js Design System & App Shell (`F:\medtrust-rag\frontend`)

**Files:**
- Create: `F:\medtrust-rag\frontend\` (Next.js App Router + TypeScript + Tailwind CSS + `lucide-react` + `recharts`)
- Create: `F:\medtrust-rag\frontend\src\app\globals.css` (design tokens, concentric radii, `tabular-nums`, explicit transition utilities, `prefers-reduced-motion`, crisp `@media print` rules)
- Create: `F:\medtrust-rag\frontend\src\app\layout.tsx` (`Figtree` + `Noto Sans` + `Noto Sans Bengali` + `JetBrains Mono` fonts + `PatientProvider`)
- Create: `F:\medtrust-rag\frontend\src\lib\api.ts` (strongly typed API client + error handling)
- Create: `F:\medtrust-rag\frontend\src\context\PatientContext.tsx` (active family profile, UI language `en`/`bn`, API key status)
- Create: `F:\medtrust-rag\frontend\src\components\AppShell.tsx` (desktop clinical sidebar + mobile navigation bar, Family Profile Switcher + Add Member Modal, OpenAI Status pill, Language Toggle, Emergency Banner helper)
- Create: `F:\medtrust-rag\frontend\src\components\ui\ClinicalPrimitives.tsx` (reusable `StatusBadge`, `TrafficLightPill`, `EmptyState`, `ErrorBanner`, `SkeletonCard`, `ConfidenceMeter` — zero emoji icons, WCAG AA+ contrast, 44px hit targets)

- [ ] **Step 1: Scaffold Next.js frontend and install `lucide-react` & `recharts`**
- [ ] **Step 2: Implement clinical design tokens in `globals.css`, fonts in `layout.tsx`, typed API client, `PatientContext`, `AppShell`, and `ClinicalPrimitives`**
- [ ] **Step 3: Verify `npm run build` / TypeScript passes cleanly; commit.**

---

### Task 7: Core Clinical Pages — Dashboard, Prescriptions + Verification Gate, Peak Schedule & Lab Trends

**Files:**
- Create: `F:\medtrust-rag\frontend\src\app\page.tsx` (Overview Clinical Cockpit: Safety Status, Next Med Due, Latest Lab Alerts, Active Meds, 1-click "Load Demo Family Profile" CTA, Quick Upload)
- Create: `F:\medtrust-rag\frontend\src\app\prescriptions\page.tsx` (Drag-and-drop Image/PDF upload + Manual Rx fallback + Split-Screen **Human-in-the-Loop Verification Gate** with amber `<85%` confidence badges, FDC ingredient breakdown, Active vs Historical selector, Supersede dropdown)
- Create: `F:\medtrust-rag\frontend\src\app\schedule\page.tsx` (6-Slot Physiological Daily Medication Timeline with meal badges, absorption spacing callouts, Brand + Generic breakdown, Print Routine Card)
- Create: `F:\medtrust-rag\frontend\src\app\labs\page.tsx` (Lab PDF/Image upload + Verification Gate + **Panic-Free 3-Level Explainer** cards + interactive `Recharts` Longitudinal Trend Charts with accessible tabular data view)

- [ ] **Step 1: Build `/`, `/prescriptions`, `/schedule`, and `/labs` using `ClinicalPrimitives` and full Loading/Empty/Error/Partial/Success state coverage**
- [ ] **Step 2: Verify `npx tsc --noEmit` and `npm run build` pass with zero errors; commit.**

---

### Task 8: Trust & Intelligence Pages — Safety Audit, Symptom Detective, Doctor Brief & SOS Card, Care Chat + Interactive RAG X-Ray & Dynamic KB/Settings

**Files:**
- Create: `F:\medtrust-rag\frontend\src\app\audit\page.tsx` (Categorized Second-Opinion Safety Audit: Duplicate Ingredients/FDC, Drug–Drug, Drug–Lab, Pregnancy/Pediatric Gate, Drug–Food, cited evidence, deep-link to RAG X-Ray, copyable/printable "Questions to Ask Your Doctor")
- Create: `F:\medtrust-rag\frontend\src\app\symptoms\page.tsx` (Vitals & Symptom Logger + automatic RAG temporal side-effect correlation cards + vitals history)
- Create: `F:\medtrust-rag\frontend\src\app\reports\page.tsx` (Print-ready **1-Page Doctor Visit Brief** in crisp clinical English with optional Bangla takeaway + wallet-ready **Emergency SOS Medical Card**)
- Create: `F:\medtrust-rag\frontend\src\components\RagXRayDrawer.tsx` (Interactive SVG Non-Linear DAG Execution Visualizer: Node 1 Router & Emergency Check → 4-Store Parallel Scores [BM25 / Vector / KG Multi-Hop / Temporal Rules] → RRF Fusion ranking → Cyclic CRAG loop badge → Safety Critic Gate + interactive Knowledge Graph neighborhood viewer)
- Create: `F:\medtrust-rag\frontend\src\app\chat\page.tsx` (Multilingual Care Chat বাংলা/Banglish/English with clickable inline citations `[S1]`, 3-Level Panic-Free cards, Emergency 🔴 banner, and toggleable `RagXRayDrawer`)
- Create: `F:\medtrust-rag\frontend\src\app\settings\page.tsx` (OpenAI API key manager with masked display & live test button, model/base-URL/RRF/CRAG tuning, 1-click Vector Re-index button, Dynamic KB Manager for PDF/MD/TXT & Structured Clinical JSON packs)

- [ ] **Step 1: Build `/audit`, `/symptoms`, `/reports`, `RagXRayDrawer.tsx`, `/chat`, and `/settings`**
- [ ] **Step 2: Verify `npx tsc --noEmit` and `npm run build` pass with zero errors; commit.**

---

### Task 9: Windows Launchers, Documentation, Full Test Pass & Rendered Visual Finish Gate

**Files:**
- Create: `F:\medtrust-rag\start.ps1` (starts FastAPI on `127.0.0.1:8000` and Next.js on `127.0.0.1:3000` with clean health check)
- Create: `F:\medtrust-rag\start.bat` (double-click wrapper for `start.ps1`)
- Create: `F:\medtrust-rag\README.md` (setup, architecture diagram, OpenAI key setup, testing, clinical safety notice)
- Copy Spec & Plan to `F:\medtrust-rag\docs\superpowers\`

- [ ] **Step 1: Create `start.ps1`, `start.bat`, `README.md`, and archive docs inside `F:\medtrust-rag\docs\superpowers\`**
- [ ] **Step 2: Run full backend `pytest -v` and frontend `npm run build` (both must pass 100%)**
- [ ] **Step 3: Boot local Backend + Frontend, load Demo Family Profile, and inspect rendered UI in the built-in browser at `1440x900` (desktop) and `390x844` (mobile) across Dashboard, Schedule, Labs, Audit, Chat + RAG X-Ray, and Settings—fix any visual/overflow/contrast defects immediately**
- [ ] **Step 4: Final commit and clean handoff report to the user.**
