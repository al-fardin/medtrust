# MedTrust RAG — Complete Design Document

**Project Location:** `F:\medtrust-rag`  
**Date:** 2026-12-30  
**Status:** Ready for User Approval (Builder Architecture Review Completed)

---

## 1. Intent & Why

Patients and families—especially when managing chronic illness or seeing multiple doctors—face three painful realities:
1. **Confusing prescriptions & medication timing:** Handwritten or dense brand-name prescriptions (`1+0+1`, before/after meal) make it easy to miss absorption rules (e.g., empty-stomach PPIs, spacing Calcium & Iron) or unknowingly take duplicate active ingredients hidden inside different brand names or combination drugs.
2. **Anxiety-inducing lab reports:** Seeing flagged medical jargon triggers panic rather than clarity, and tracking whether values are improving or worsening across months of scattered PDFs/photos is hard.
3. **Weak patient–doctor bridge:** Patients cannot summarize 2 years of prescriptions, labs, allergies, and side effects in a 5-minute consultation, and ordinary AI chatbots either hallucinate drug facts or hide *why* they gave an answer—breaking trust.

**MedTrust RAG** is a **local-first, Non-Linear Hybrid Clinical RAG Platform** that acts as a **patient advocate and second-opinion safety companion ("partial doctor")**. It never replaces a physician or prescribes/stops medication on its own; instead, it brings **peace of mind (স্বস্তি)** and **radical transparency (বিশ্বাস)** by combining multimodal extraction, human-in-the-loop verification, deterministic clinical safety rules, a 4-store non-linear hybrid RAG engine, and a live **RAG X-Ray** inspector showing every step of its reasoning with citations.

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- **Prescription Detection & Verification:** Extract medicines (brand, active ingredients/generics, strength, schedule `1+0+1`, duration, meal instruction) from prescription photos/PDFs via OpenAI Vision with per-field confidence and a mandatory **Human-in-the-Loop Verification Gate** (supporting both *Active Current Rx* and *Historical Archive Rx* modes).
- **Peak-Effectiveness Medication Schedule:** Generate a conflict-free daily medication timeline factoring in meal timing, absorption spacing (e.g., iron vs. calcium/antacids), and time-of-day optimization, exportable/printable.
- **Lab Report Analysis & Longitudinal Trends:** Extract structured biomarkers from PDF/image lab reports, explain them with a **Panic-Free 3-Level Explainer** (Plain meaning → 🟢/🟡/🔴 Traffic-Light Triage → Next action), and plot historical trends across report dates.
- **Second-Opinion & Red-Flag Auditor:** Cross-check active prescriptions (at the **individual active-ingredient level**, catching fixed-dose combinations!) against other active prescriptions, patient allergies, conditions, pregnancy/pediatric status, and lab reports to detect duplicate generics/classes, drug–drug interactions, drug–lab contraindications, and drug–food warnings—producing cited alerts and **"Questions to Ask Your Doctor"**.
- **Patient–Doctor Trust Modules:**
  - **1-Page Doctor Visit Brief** (crisp English clinical printable summary for the doctor's chamber, with optional Bangla patient takeaway).
  - **Symptom & Side-Effect Detective** (daily vitals/symptom log correlated temporally against active meds' known adverse effects).
  - **Emergency SOS Medical Card** (printable ID card with blood group, severe allergies, critical meds, emergency contact).
  - **Multilingual Care Chat** (বাংলা, Banglish, English) grounded in the active patient profile + clinical KB.
- **True Non-Linear Hybrid RAG + Live X-Ray:** Implement a genuinely non-linear DAG + Cyclic Corrective RAG (CRAG) engine over 4 synchronized local stores (SQLite Temporal, SQLite FTS5 BM25, Dense Vector Index, NetworkX Clinical Knowledge Graph) plus a Deterministic Rules Engine, visualized live in an interactive **RAG X-Ray** panel.
- **Dynamic OpenAI-First Platform:** Default to OpenAI (`gpt-4o`, `gpt-4o-mini`, `text-embedding-3-small`) with UI-configurable API key, model selection, OpenAI-compatible custom base URL, dimension-safe vector re-indexing, RRF weights, and dynamic upload/management of custom medical knowledge base documents.
- **Local-First Storage & Cloud-API Transparency:** All patient files, SQLite databases, vector embeddings, and graph data stay strictly inside `F:\medtrust-rag\data\` bound to `127.0.0.1` (zero external databases). Because OpenAI cloud APIs process uploaded documents and queries, the UI shows clear outbound-API transparency and automatically strips direct non-clinical identifiers (full name, phone, address) from text prompts sent to the LLM.

### Non-Goals
- Not an EMR/hospital billing system or telemedicine video platform.
- Not a diagnostic or prescribing engine—will never prescribe new drugs or instruct patients to stop physician-prescribed medications.
- Not connected to WhatsApp/Facebook (explicitly deferred by user).
- Not multi-user cloud SaaS (designed for a single trusted local household workstation on `127.0.0.1`).

### Anti-Goals (Failure even if code technically works)
- **Linear toy RAG:** A simple `query → embed → top-k → prompt` chain is explicitly rejected.
- **Silent handwriting guesses:** Activating low-confidence OCR medicine names without user confirmation is unsafe and unacceptable.
- **Hallucinated safety claims:** Inventing drug interactions or brand-to-generic mappings without grounded evidence or explicit uncertainty disclosure.
- **False-positive schedule/audit floods:** Treating 2-year-old finished courses as currently active medications.
- **Unsafe adult assumptions on children/pregnancy:** Applying adult lab ranges or drug rules to pediatric or pregnant/lactating profiles without explicit safety gates.
- **Broken Windows installs:** Relying on native C++ packages that fail to build on Windows + Python 3.13.

---

## 3. Environment & Technical Constraints

Verified on the target machine:
- **OS:** Windows (PowerShell 5.1)
- **Target Directory:** `F:\medtrust-rag`
- **Python:** `3.13.5` (pure-Python + reliable wheel stack only: `fastapi`, `uvicorn`, `pydantic`, `openai`, `numpy`, `networkx`, `pypdf`, `pillow`, `python-multipart`, `pytest`, built-in `sqlite3` with `FTS5` — zero C++ compiler build failures).
- **Node.js / npm:** `Node v24.18.0`, `npm 11.16.0`
- **Git:** `2.50.1`
- **Primary LLM Provider:** OpenAI API Key (entered dynamically in UI Settings or `.env` on `F:\medtrust-rag`; `.gitignore`d and masked `sk-...xxxx` on all API reads).

---

## 4. Approaches Considered & Selected Approach

### Approaches Considered
1. **Approach 1 — Full-Stack Local-First Web Platform (`FastAPI` Python Backend + `Next.js/React/TypeScript` Frontend + Local 4-Store Hybrid Engine on `F:` Drive)** *(Selected)*
   - *Trade-offs:* Two local processes (backend `127.0.0.1:8000`, frontend `127.0.0.1:3000`) and slightly more scaffolding, mitigated by a one-click `start.ps1` / `start.bat` launcher. Unlocks rich interactive UI: visual daily medication timeline, split-screen prescription verification gate, Recharts lab trend graphs, printable Doctor Brief & SOS Card, and an interactive Non-Linear RAG X-Ray DAG & Knowledge Graph explorer.
2. **Approach 2 — Single-Process Python Streamlit App** *(Rejected)*
   - *Trade-offs:* Faster initial setup, but poor interactivity for human-in-the-loop prescription editing, custom printable clinical documents, calm editorial medical UX, and interactive DAG X-Ray inspection.

**Decision:** User selected **Approach 1** with **OpenAI** as the default provider and explicitly required a **Non-Linear Hybrid Architecture**.

---

## 5. Non-Linear Hybrid RAG Architecture (Core Engineering)

Unlike a linear RAG chain, **MedTrust RAG** executes an **Adaptive DAG + Cyclic Corrective RAG (CRAG)** workflow over **4 synchronized local stores + 1 Deterministic Clinical Safety Engine**.

```text
                       ┌───────────────────────────────────────┐
                       │  User Query / Uploaded Doc / Symptom  │
                       └───────────────────┬───────────────────┘
                                           ▼
                   ┌───────────────────────────────────────────────┐
                   │ NODE 1: Parallel Triage & Adaptive Router     │
                   │  ├─► Deterministic Emergency Red-Flag Scanner │──► [🔴 Immediate SOS Fast-Path]
                   │  └─► LLM Intent, Language & Canonical Query   │
                   │      Normalizer (Bangla/Banglish → EN terms)  │
                   └───────────────────────┬───────────────────────┘
                                           │ (Activates relevant branches only)
            ┌──────────────────┬───────────┴──────────┬───────────────────────┐
            ▼                  ▼                      ▼                       ▼
   ┌─────────────────┐ ┌──────────────────┐ ┌─────────────────────┐ ┌────────────────────┐
   │ BRANCH A        │ │ BRANCH B         │ │ BRANCH C            │ │ BRANCH D           │
   │ Lexical BM25    │ │ Dense Semantic   │ │ Knowledge Graph     │ │ Temporal SQL &     │
   │ (SQLite FTS5)   │ │ Vector (NumPy +  │ │ Multi-Hop (NetworkX)│ │ Deterministic      │
   │ Exact brands,   │ │ text-embed-3-sm) │ │ Brand→Ingredients→  │ │ Clinical Rules     │
   │ mg, lab codes   │ │ Multilingual     │ │ Class→Interaction/  │ │ Trends, Allergies, │
   │                 │ │ semantic recall  │ │ Lab/Food/SideEffect │ │ Pregnancy/Peds Gate│
   └────────┬────────┘ └────────┬─────────┘ └──────────┬──────────┘ └─────────┬──────────┘
            └───────────────────┴──────────┬───────────┴──────────────────────┘
                                           ▼
                   ┌───────────────────────────────────────────────┐
                   │ NODE 3: Weighted RRF Fusion & Deduplication   │
                   │   RRF(d) = Σ (w_b / (k + rank_b(d)))          │
                   │   + Priority Pinning for Deterministic Rules  │
                   └───────────────────────┬───────────────────────┘
                                           ▼
                   ┌───────────────────────────────────────────────┐
                   │ NODE 4: Cyclic CRAG Reflection Gate (≤2 loops)│
                   │  • Brand→Ingredients unresolved?              │
                   │  • Older vs. newer Rx/Lab contradiction?      │
                   │  • Evidence insufficient for safe answer?     │
                   └───────┬──────────────────────────┬────────────┘
                           │ (Needs 2nd hop / rewrite)│ (Sufficient or max loops)
                           ▼                          ▼
              [Query Decomposition /          ┌──────────────────────────────────┐
               2nd-Hop Targeted Loop] ──────► │ NODE 5: Grounded Synthesis       │
               (loops back to Node 2)         │  (gpt-4o: 3-Level Explainer +    │
                                              │   Citations + Doctor Questions)  │
                                              └────────────────┬─────────────────┘
                                                               ▼
                                              ┌──────────────────────────────────┐
                                              │ NODE 6: Faithfulness & Safety    │
                                              │ Critic Gate + DAG Trace Logger   │
                                              │  • Blocks unsupported claims     │
                                              │  • Blocks "stop meds" directives │
                                              │  • Emits full X-Ray Trace JSON   │
                                              └──────────────────────────────────┘
```

### 5.1 Four Synchronized Local Stores (`F:\medtrust-rag\data\`)
1. **Relational & Temporal Store (`medtrust.db` — SQLite WAL mode):**
   - `patients`: id, name, age, sex, weight_kg, is_pregnant (bool), is_lactating (bool), blood_group, allergies (JSON), chronic_conditions (JSON), emergency_contact (JSON), preferred_language (`bn`/`en`/`banglish`), created_at.
   - `prescriptions`: id, patient_id, doctor_name, specialty, prescribed_date, diagnosis, raw_file_path, extraction_json, record_mode (`active_current`/`historical_archive`), verification_status (`pending_review`/`verified`), superseded_by_id (nullable), created_at.
   - `medications`: id, prescription_id, patient_id, brand_name, strength_label, frequency_pattern (`1+0+1`), meal_relation (`before_meal`/`after_meal`/`empty_stomach`/`anytime`/`bedtime`), med_course_type (`short_course`/`chronic_ongoing`), duration_days, start_date, end_date, status (`active`/`completed`/`paused`/`historical`/`superseded`), confidence (float), verified (bool), formulary_coverage (`curated_verified`/`ai_inferred`/`unlisted`).
   - `medication_ingredients`: id, medication_id, generic_name, drug_class, strength_value, strength_unit *(normalized ingredient-level table so Fixed-Dose Combination drugs like `Amlodipine + Olmesartan` or `Paracetamol + Caffeine` are audited per active ingredient!)*.
   - `lab_reports`: id, patient_id, lab_name, report_date, report_type, raw_file_path, verification_status, summary_json, created_at.
   - `lab_biomarkers`: id, report_id, patient_id, test_name, canonical_code, value_numeric, value_text, unit, ref_low, ref_high, status (`low`/`normal`/`high`/`critical`), measured_date.
   - `symptom_logs`: id, patient_id, logged_at, symptom_text, severity (`1-5`), vitals_json (bp_sys, bp_dia, fasting_glucose, pp_glucose, temp_f, heart_rate), correlated_med_notes_json.
   - `safety_audits`: id, patient_id, triggered_by, overall_risk (`green`/`amber`/`red`), findings_json, trace_id, created_at.
   - `kb_documents` & `kb_chunks`: id, source_type (`seed_clinical`/`user_structured_json`/`user_unstructured_doc`/`patient_prescription`/`patient_lab`), patient_id (nullable for global KB), title, source_ref, effective_date, content, metadata_json, embedding_model, embedding_dim, embedding_blob (`float32` bytes), created_at.
   - `graph_nodes` & `graph_edges`: persisted Clinical Knowledge Graph (`node_id`, `node_type`, `label`, `trust_level` [`curated`/`patient_verified`/`advisory`], `props_json`; `source_id`, `target_id`, `relation`, `trust_level`, `props_json`, `patient_id`).
   - `chat_messages` & `rag_traces`: persisted chat history + complete Non-Linear DAG X-Ray traces.
   - `app_settings`: dynamic settings (model names, custom base URL, RRF weights, confidence threshold, max CRAG loops). OpenAI API key stored separately in local `.env` (never returned unmasked by any API endpoint).
2. **Lexical BM25 Store (`kb_chunks_fts` — SQLite FTS5 virtual table):**
   - Triggers keep FTS5 synchronized with `kb_chunks`. Node 1's canonical query normalizer maps Bangla/Banglish medical phrasing to canonical English terms in parallel so BM25 catches exact brand names (`Seclo`, `Bizoran`), dosages (`500mg`), and lab codes (`HbA1c`, `eGFR`).
3. **Dense Vector Index (`NumPy` in-memory normalized matrix backed by `kb_chunks.embedding_blob`):**
   - Default OpenAI `text-embedding-3-small` (1536-dim `float32`).
   - Dimension-safe versioning: stores `(embedding_model, embedding_dim)` per chunk; if the user switches embedding models in Settings, the UI displays a clear warning and 1-click **"Re-index Vectors"** action rather than failing on dimension mismatch.
   - Graceful degradation: without an API key configured yet, deterministic safety rules + BM25 + Knowledge Graph + Demo Patient still work immediately, with a clear banner prompting the user to add their OpenAI key for Vision, Embeddings, and LLM synthesis.
4. **Clinical Knowledge Graph (`NetworkX` DiGraph hydrated from `graph_nodes`/`graph_edges`):**
   - Typed multi-hop clinical traversal:
     - `Patient` → `TAKES_ACTIVE` → `BrandDrug` → `CONTAINS_INGREDIENT` → `GenericDrug` → `BELONGS_TO_CLASS` → `DrugClass`
     - `GenericDrug` / `DrugClass` → `INTERACTS_WITH` → `GenericDrug` / `DrugClass`
     - `GenericDrug` / `DrugClass` → `CONTRAINDICATED_WITH` → `BiomarkerThreshold` / `Condition` / `PregnancyOrPediatricFlag`
     - `GenericDrug` → `HAS_TIMING_RULE` → `TimingRule`
     - `GenericDrug` → `MAY_CAUSE` → `SideEffect`
     - `GenericDrug` → `AVOID_FOOD` → `FoodFactor`
   - **Strict Trust Isolation for Custom KB Uploads:** Unstructured user uploads (`PDF`, `MD`, `TXT`) are indexed for **retrieval + document provenance nodes only** and never auto-mutate deterministic clinical safety rules. Only validated **Structured Clinical JSON** packs (checked via Pydantic schema) can add new curated `INTERACTS_WITH` / `CONTRAINDICATED_WITH` / brand-mapping rules.

### 5.2 Deterministic Clinical Safety & Scheduling Engine (Zero-Hallucination Core)
Critical patient safety checks NEVER rely solely on LLM prose:
- **Curated Starter Clinical Pack (Transparent MVP Coverage):**
  - 120+ common Bangladeshi & international brands **including multi-ingredient FDCs** (e.g., *Napa, Napa Extra, Seclo, Sergel, Maxpro, Bizoran [Amlodipine+Olmesartan], Osartil Plus [Losartan+HCTZ], Amdocal Plus [Amlodipine+Atenolol], Comet, Glucophage, Atova, Rosuva, Ecosprin, Clopid, Ciprocin, Azith, Monas, Fexo, Alatrol, Thyrox, Coralcal-D, Ferix, Voltalin, Ketorol*, etc.), each with source provenance.
  - Any medication not found in the curated formulary is explicitly labeled **`Not in Local Curated Formulary — AI-Assisted Reference (Verify with Doctor/Pharmacist)`** so coverage gaps are always transparent.
- **Deterministic Checks Run on Every Audit:**
  1. *Duplicate Ingredient / Same Therapeutic Class* (across single drugs AND hidden inside FDCs).
  2. *Drug–Drug Interactions* (Major / Moderate / Minor with mechanism & citation).
  3. *Drug–Lab & Drug–Condition Contraindications* (e.g., Creatinine/eGFR + NSAID/Metformin; ALT/AST + Statin/high-dose Paracetamol; Potassium + ARB/ACEi; Asthma + non-selective Beta-blocker; Allergy exact/class match).
  4. *Population Safety Gates (Pediatric `<18y` & Pregnancy/Lactation):* Displays explicit clinical scope notice for adult lab ranges and runs high-risk teratogenic/pediatric red-flag rules (e.g., ACEi/ARB, Statins, NSAIDs, Tetracyclines, Fluoroquinolones).
  5. *Temporal Conflict Detection:* Flags if a newly verified active prescription contradicts an existing active prescription from another doctor/date.
- **Peak-Effectiveness Medication Scheduler (Constraint Solver):**
  - Schedules only `status = 'active'` verified medications into 6 physiological slots:
    1. `Early Morning (Empty Stomach — 60 min before breakfast)`
    2. `Pre-Breakfast (30–45 min before meal)`
    3. `With / After Breakfast`
    4. `Midday / After Lunch`
    5. `Evening / Before Dinner`
    6. `After Dinner / Bedtime`
  - Automatically resolves absorption spacing conflicts (e.g., separating Iron & Calcium or Ciprofloxacin & Antacids by ≥2 hours) with cited rationale.

### 5.3 Multimodal Intake, Prescription Lifecycle & Verification Gate
- **Upload Formats:** `PNG`, `JPG`, `WEBP`, `PDF` (text extraction via `pypdf` + Vision fallback for scanned PDFs/images) plus manual structured entry fallback.
- **Extraction:** OpenAI `gpt-4o` structured output with per-field confidence (`0.0–1.0`) and JSON-repair fallback for compatible endpoints.
- **Verification Gate (`pending_review` → `verified`):**
  - Side-by-side original image/PDF preview + editable rows; confidence `< 0.85` highlighted in amber.
  - Explicit **Record Mode** selector: `Active Current Rx` vs. `Historical Archive Only` (prevents old finished prescriptions from flooding today's schedule/audit).
  - Optional **"Supersedes an older prescription"** selector + `Short Course` vs. `Chronic Ongoing` tag (short courses past `end_date` prompt *"Course ended — mark completed?"* rather than silently vanishing or staying stuck forever).

### 5.4 Emergency Red-Flag Triage & Safety Critic Gate
- **Node 1 Deterministic Emergency Scanner:** Immediately flags emergency symptoms/vitals/lab panic values (chest pain + dyspnea, severe allergic swelling, stroke signs, glucose `<55` or `>400 mg/dL`, BP `≥180/120`, Potassium `≥6.0`) with an unmistakable 🔴 **Emergency Action Banner** directing immediate emergency medical care.
- **Node 6 Faithfulness & Safety Critic Gate:** Enforces inline citations, explicit uncertainty disclosure, and zero directives to stop prescribed medication without a physician.

---

## 6. Frontend UX & Module Map (`Next.js` + `React` + `TypeScript` + `Tailwind CSS`)

**Design Direction:** Calm Clinical Editorial UI — warm alabaster surfaces (`#F8FAFC`), crisp white cards, deep clinical teal primary (`#0F766E`), calm traffic-light semantics (Emerald 🟢 / Amber 🟡 / Rose 🔴), `Noto Sans Bengali` + `Plus Jakarta Sans` fonts.

**Language Strategy:**
- UI chrome supports **English / বাংলা** toggle.
- AI explanations, Panic-Free 3-Level cards, and Care Chat support **বাংলা / English / Banglish**.
- Printable **1-Page Doctor Visit Brief** & **Emergency SOS Card** render in crisp **English clinical format** (standard for physicians) with an optional Bangla patient takeaway section.

### Pages / Modules
1. **Overview Dashboard (`/`):** Family Profile switcher + 1-click **"Load Demo Family Profile"** (pre-loaded with multi-doctor prescriptions, a hidden FDC duplicate/lab conflict, and multi-date lab trends for instant testing), Safety Status card, Next Med Due, Latest Lab Alerts, Quick Upload CTA.
2. **Prescriptions & Verification (`/prescriptions`):** Upload image/PDF or manual entry → Split-screen Verification Gate (confidence badges, FDC ingredient breakdown, Active vs. Historical mode, Supersede toggle).
3. **Peak Medication Schedule (`/schedule`):** Visual 6-slot daily timeline with meal & spacing rationale badges + Print/Save Routine Card.
4. **Lab Reports & Trends (`/labs`):** Upload + Verification Gate, Panic-Free 3-Level Explainer cards, interactive `Recharts` longitudinal trend charts.
5. **Second-Opinion Safety Audit (`/audit`):** Run/view full cross-check audit (Duplicate Ingredients, Drug–Drug, Drug–Lab, Pregnancy/Peds Gate, Drug–Food), cited evidence, **"Inspect in RAG X-Ray"** link, printable **"Questions to Ask Your Doctor"** checklist.
6. **Symptom & Side-Effect Log (`/symptoms`):** Quick vitals & symptom logger with automatic RAG temporal side-effect correlation.
7. **Doctor Brief & SOS Card (`/reports`):** `@media print`-styled **1-Page Doctor Visit Brief** & **Emergency SOS Medical Card**.
8. **Care Chat + Live RAG X-Ray (`/chat`):** Multilingual patient-aware chat with clickable inline citations + toggleable **Non-Linear RAG X-Ray Drawer** (visual DAG trace showing Router branches, 4-store parallel scores, RRF fusion, CRAG loop iterations, Critic verdict, and interactive mini Knowledge Graph neighborhood).
9. **Dynamic Knowledge Base & Settings (`/settings`):** OpenAI API key config (masked + connection test), model/base-URL/RRF/CRAG tuning, 1-click Vector Re-index button, Dynamic KB Manager (view seeded pack, upload unstructured PDF/MD/TXT retrieval docs OR validated structured JSON clinical rule packs, inspect chunks, delete).

---

## 7. Key Architect Decisions Made (For Your Review)

During the internal architecture review, I made the following concrete calls so the build is clinically safe, technically solid on Windows + Python 3.13, and free of edge-case traps (let me know if you want to change any of these):

1. **Local-First Storage + Cloud-API Transparency:** All records stay strictly local on `F:\medtrust-rag\data\` (`127.0.0.1` only, no login friction), while OpenAI cloud calls strip direct personal identifiers (name/phone/address) from text prompts and show clear outbound-API disclosure.
2. **Ingredient-Level FDC Normalization + Curated Starter Pack:** Medications normalize down to individual active ingredients so multi-ingredient Bangladeshi/international combination drugs (e.g., *Bizoran*, *Osartil Plus*, *Napa Extra*) are properly audited. Unlisted drugs are transparently labeled rather than silently guessed.
3. **Pediatric & Pregnancy/Lactation Safety Gates:** Patient profiles include weight & pregnancy/lactation flags; adult-only lab ranges carry clear exclusion notices for children/pregnancy alongside high-risk contraindication checks.
4. **Strict Trust Separation for Custom KB Uploads:** Unstructured PDF/MD/TXT uploads enrich hybrid retrieval without auto-modifying deterministic safety rules; only schema-validated JSON packs can add deterministic clinical rules.
5. **Prescription Lifecycle Controls:** Verification Gate distinguishes *Active Current Rx* vs. *Historical Archive* and *Short Course* vs. *Chronic Ongoing*, preventing 2-year-old finished courses from creating false-positive alarms.
6. **Dimension-Safe Vector Store & Pragmatic Localization:** Switching embedding models triggers a clean 1-click re-index rather than crashing; AI outputs support বাংলা/English/Banglish while clinician printouts (Doctor Brief & SOS Card) use crisp clinical English.

---

## 8. What Is Left to the Builder

- Exact directory layout inside `F:\medtrust-rag\backend` and `F:\medtrust-rag\frontend`.
- Exact prompt templates for Vision extraction, Adaptive Router/Query Normalizer, CRAG reflection, 3-Level Panic-Free synthesis, and Safety Critic.
- Curated starter clinical JSON seed files (120+ brands/FDCs, drug interactions, drug–lab contraindications, pregnancy/peds red flags, timing rules, lab reference ranges, demo family profile).
- Automated `pytest` backend test suite + frontend TypeScript/production build verification.
- One-click Windows launchers (`F:\medtrust-rag\start.ps1`, `start.bat`) and `README.md`.
