# MedTrust — Hybrid Clinical RAG & Medication Safety Platform

**Download the Native Flutter Android App:** https://al-fardin.github.io/medtrust/

MedTrust is a consumer-grade healthcare and medication safety platform built with a **Non-Linear Hybrid Clinical RAG** backend (FastAPI + SQLite WAL/FTS5 + Dense Vectors + NetworkX Knowledge Graph + Deterministic Clinical Safety Engine + Cyclic CRAG + Safety Critic), a **VisionOS Liquid Glass** web interface (Next.js), and a **Native Flutter Android App** (`mobile/`).

---

## Core Capabilities

- **Live MedEx Bangladesh Pharmacy Brand Comparator:** Instantly cross-checks whether a pharmacy's substituted brand matches your doctor's prescribed medicine across active generic molecules (with pharmaceutical salt normalization), mg strength, dosage form, manufacturer, and MedEx BDT (`৳`) unit prices — with 3-tier fallback (`MedEx Bangladesh Live` → `Curated BD/Intl Formulary` → `OpenFDA` → `AI-Assisted Lookup`).
- **Peak Medication Scheduler:** Resolves daily dosing windows (`6 AM` empty stomach through `10 PM` bedtime) with deterministic spacing rules (e.g., Iron ↔ Calcium 2h separation, Levothyroxine 4h separation).
- **Clinical Safety Audit:** Detects hidden Fixed-Dose Combination (FDC) duplicate ingredients, Drug×Drug interactions, Drug×Lab contraindications, and allergy/pregnancy/pediatric safety gates.
- **Automatic Multi-Provider LLM Failover:** If your primary `OPENAI_API_KEY` runs out of credits (`429` / `insufficient_quota`) or fails, MedTrust automatically fails over across free/backup OpenAI-compatible APIs:
  1. **OpenAI** (`OPENAI_API_KEY`) — Primary
  2. **Google Gemini Free Tier** (`GEMINI_API_KEY`) — Backup 1
  3. **Groq Free Tier** (`GROQ_API_KEY`) — Backup 2
  4. **xAI Grok** (`XAI_API_KEY`) — Backup 3
  5. **Deterministic Clinical Engine** — Always-on zero-key fallback

---

## Project Structure

- `mobile/` — Native Flutter Android App (`medtrust-app.apk` built & released via GitHub Actions)
- `landing/` — Mobile App Download Portal deployed to GitHub Pages (`https://al-fardin.github.io/medtrust/`)
- `backend/` — FastAPI Non-Linear Hybrid RAG + Live MedEx Comparator + Dockerfile
- `frontend/` — Next.js Consumer Web Interface
- `render.yaml` — One-click cloud backend deployment blueprint for Render

---

## Quick Backend Setup

1. Copy `backend/.env.example` to `backend/.env` (never commit `.env`).
2. Add your `OPENAI_API_KEY` and optional free backup keys (`GEMINI_API_KEY`, `GROQ_API_KEY`, `XAI_API_KEY`).
3. Run locally or deploy `backend/` via Docker / Render (`render.yaml`):
   ```bash
   cd backend
   pip install -r requirements.txt
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```

> **Clinical Safety Notice:** MedTrust is an educational and clinical decision-support companion. It never diagnoses diseases or advises stopping physician-prescribed therapy on your own. Always confirm medication changes with your licensed doctor or pharmacist.
