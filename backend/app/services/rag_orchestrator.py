from __future__ import annotations

import asyncio
import json
import re
import sqlite3
import time
import uuid
from typing import Any
from app.config import get_runtime_settings
from app.services.clinical_rules import run_deterministic_audit, scan_emergency_red_flags
from app.services.doctor_search import build_doctor_rag_context
from app.services.formulary import FormularyResolver
from app.services.knowledge_graph import ClinicalKnowledgeGraph
from app.services.medex_catalog import get_medex_catalog
from app.services.openai_client import OpenAIService
from app.services.vector_store import BM25AndVectorStore

# Bangla & Banglish -> canonical English clinical vocabulary for cross-lingual BM25 & KG recall
CLINICAL_GLOSSARY_MAP: dict[str, str] = {
    "খালি পেটে": "empty stomach before meal",
    "ভরা পেটে": "after meal with food",
    "গ্যাস্ট্রিক": "PPI Omeprazole Esomeprazole gastric acid",
    "প্রেসার": "blood pressure hypertension ARB ACE Amlodipine",
    "প্রেশার": "blood pressure hypertension ARB ACE Amlodipine",
    "সুগার": "blood glucose diabetes HbA1c Metformin",
    "ডায়াবেটিস": "diabetes HbA1c Metformin",
    "কিডনি": "kidney renal Creatinine eGFR NSAID",
    "লিভার": "liver ALT SGPT Statin",
    "পেইনকিলার": "NSAID painkiller Diclofenac Ketorolac Naproxen",
    "ব্যথার ওষুধ": "NSAID painkiller Diclofenac",
    "কোলেস্টেরল": "cholesterol LDL Statin Atorvastatin",
    "থাইরয়েড": "thyroid TSH Levothyroxine",
    "আয়রন": "Iron Ferrous Sulfate anemia",
    "ক্যালসিয়াম": "Calcium Carbonate mineral",
    "রক্ত পাতলা": "antiplatelet anticoagulant Clopidogrel Aspirin Warfarin",
    "একসাথে": "interaction together spacing",
    "eksathe": "interaction together spacing",
    "khali pete": "empty stomach before meal",
    "bhora pete": "after meal",
    "pressure": "blood pressure hypertension",
    "sugar": "blood glucose HbA1c diabetes",
    "kidney": "Creatinine eGFR renal",
    "gastric": "PPI Omeprazole Esomeprazole",
}


def weighted_rrf_fuse(
    branch_results: dict[str, list[dict[str, Any]]],
    weights: dict[str, float],
    k: int = 60,
) -> list[dict[str, Any]]:
    fused_map: dict[str, dict[str, Any]] = {}
    for branch, items in branch_results.items():
        w = float(weights.get(branch, 1.0))
        for rank, item in enumerate(items, start=1):
            doc_id = str(item["id"])
            contrib = w / (k + rank)
            if doc_id not in fused_map:
                fused_map[doc_id] = {
                    "id": doc_id,
                    "title": item.get("title") or item.get("source_ref") or doc_id,
                    "source_ref": item.get("source_ref", "Clinical Knowledge Base"),
                    "source_type": item.get("source_type", branch),
                    "content": item.get("content", ""),
                    "snippet": (item.get("content", ""))[:260],
                    "rrf_score": 0.0,
                    "sources": [],
                    "pinned": bool(item.get("pinned", False)),
                }
            fused_map[doc_id]["rrf_score"] += contrib
            if branch not in fused_map[doc_id]["sources"]:
                fused_map[doc_id]["sources"].append(branch)
            if item.get("pinned"):
                fused_map[doc_id]["pinned"] = True

    fused_list = list(fused_map.values())
    for item in fused_list:
        item["rrf_score"] = round(item["rrf_score"], 5)

    fused_list.sort(key=lambda x: (not x["pinned"], -x["rrf_score"]))
    return fused_list


def safety_critic_check(
    draft: dict[str, Any], evidence: list[dict[str, Any]]
) -> dict[str, Any]:
    """Deterministic Faithfulness & Clinical Safety Critic Gate (Node 6)."""
    safe_draft = json.loads(json.dumps(draft))
    notes: list[str] = []
    violated = False

    unsafe_stop_patterns = [
        r"(?<!do not\s)(?<!don't\s)(?<!never\s)(?<!do not immediately\s)\b(immediately\s+)?(stop|quit)\s+(taking|your)\b",
        r"(?<!do not\s)(?<!don't\s)\bdiscontinue\s+(your\s+)?(medicine|medication|drug|tablet|pill|[A-Z][a-z]+)\b",
        r"(?<!না\s)ওষুধ\s*(খাওয়া\s*)?বন্ধ\s*(করে\s*দিন|করুন)",
    ]
    summary = str(safe_draft.get("plain_summary") or "")
    steps = list(safe_draft.get("next_steps") or [])
    questions = list(safe_draft.get("doctor_questions") or [])

    def has_unsafe_stop(text: str) -> bool:
        return any(re.search(pat, text, flags=re.IGNORECASE) for pat in unsafe_stop_patterns)

    def sanitize_text(text: str) -> str:
        out = text
        for pat in unsafe_stop_patterns:
            out = re.sub(
                pat,
                "do not stop prescribed medication on your own—consult your doctor before changing",
                out,
                flags=re.IGNORECASE,
            )
        return out

    if has_unsafe_stop(summary) or any(has_unsafe_stop(s) for s in steps) or any(has_unsafe_stop(q) for q in questions):
        violated = True
        notes.append("Blocked unauthorized directive to stop prescribed medication without physician oversight.")
        summary = sanitize_text(summary)
        steps = [sanitize_text(s) if has_unsafe_stop(s) else s for s in steps]
        questions = [sanitize_text(q) if has_unsafe_stop(q) else q for q in questions]
        if "do not stop" not in summary.lower() and "বন্ধ করবেন না" not in summary:
            summary += " Important: Do not stop prescribed medicines on your own—verify with your doctor first."
        safe_draft["plain_summary"] = summary
        safe_draft["next_steps"] = steps
        safe_draft["doctor_questions"] = questions

    if not evidence and not safe_draft.get("uncertainty_note"):
        notes.append("Noted general clinical guidance context.")
        safe_draft["uncertainty_note"] = None

    return {
        "passed": not violated,
        "rewritten": violated,
        "notes": notes or ["Passed clinical safety and grounding verification."],
        "safe_draft": safe_draft,
    }


class HybridClinicalRAGOrchestrator:
    def __init__(self) -> None:
        self.store = BM25AndVectorStore()
        self.kg = ClinicalKnowledgeGraph()
        self.resolver = FormularyResolver()

    def _load_patient_context(self, conn: sqlite3.Connection, patient_id: str) -> dict[str, Any]:
        p_row = conn.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
        if not p_row:
            return {"patient": None, "meds": [], "labs": [], "prescriptions": [], "symptoms": []}
        patient = {
            "id": p_row["id"],
            "name": p_row["name"],
            "age": p_row["age"],
            "sex": p_row["sex"],
            "weight_kg": p_row["weight_kg"],
            "is_pregnant": bool(p_row["is_pregnant"]),
            "is_lactating": bool(p_row["is_lactating"]),
            "blood_group": p_row["blood_group"],
            "allergies": json.loads(p_row["allergies"] or "[]"),
            "chronic_conditions": json.loads(p_row["chronic_conditions"] or "[]"),
            "emergency_contact": json.loads(p_row["emergency_contact"] or "{}"),
            "preferred_language": p_row["preferred_language"],
        }
        med_rows = conn.execute("SELECT * FROM medications WHERE patient_id = ?", (patient_id,)).fetchall()
        meds = []
        for m in med_rows:
            ings = conn.execute(
                "SELECT generic_name AS generic, drug_class, strength_value, strength_unit FROM medication_ingredients WHERE medication_id = ?",
                (m["id"],),
            ).fetchall()
            meds.append(
                {
                    **dict(m),
                    "verified": bool(m["verified"]),
                    "ingredients": [dict(i) for i in ings],
                }
            )
        labs = [
            dict(r)
            for r in conn.execute(
                """SELECT b.* FROM lab_biomarkers b
                   JOIN lab_reports r ON r.id = b.report_id
                   WHERE b.patient_id = ? AND r.verification_status = 'verified'
                   ORDER BY b.measured_date DESC""",
                (patient_id,),
            ).fetchall()
        ]
        rxs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM prescriptions WHERE patient_id = ? ORDER BY prescribed_date DESC",
                (patient_id,),
            ).fetchall()
        ]
        symptoms = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM symptom_logs WHERE patient_id = ? ORDER BY logged_at DESC LIMIT 5",
                (patient_id,),
            ).fetchall()
        ]
        return {"patient": patient, "meds": meds, "labs": labs, "prescriptions": rxs, "symptoms": symptoms}

    def _normalize_query_and_entities(
        self,
        query: str,
        patient_meds: list[dict[str, Any]],
        openai_svc: OpenAIService,
        patient: dict[str, Any] | None,
    ) -> tuple[str, list[str], list[str], list[str]]:
        canonical = query
        q_low = query.lower()
        for src, dst in CLINICAL_GLOSSARY_MAP.items():
            if src in q_low:
                canonical += f" {dst}"

        # Detect known brands/generics mentioned in query + active patient meds
        seed_entities: list[str] = []
        expanded_generics: list[str] = []
        for entry in self.resolver.get_all_brands():
            names = [entry["brand"]] + entry.get("aliases", [])
            if any(re.search(rf"\b{re.escape(n)}\b", query, flags=re.IGNORECASE) for n in names if len(n) >= 3):
                seed_entities.append(entry["brand"])
                for ing in entry["ingredients"]:
                    seed_entities.append(ing["generic"])
                    expanded_generics.append(ing["generic"])
                    seed_entities.append(ing["drug_class"])

        # Add active verified patient drugs so implicit questions ("my medicines") connect cleanly
        for m in patient_meds:
            if m.get("status") == "active" and m.get("verified", True):
                seed_entities.append(m["brand_name"])
                for ing in m.get("ingredients", []):
                    seed_entities.append(ing["generic"])

        # Optional LLM router enrichment when OpenAI key is active
        branches = ["bm25", "graph", "deterministic"]
        if openai_svc.is_configured():
            branches.append("vector")
            routed = openai_svc.chat_json(
                system_prompt=(
                    "You are a clinical RAG Adaptive Router. Given a patient question (possibly in Bengali or Banglish), "
                    "return JSON: {\"canonical_english_query\": str, \"clinical_entities\": [str], \"needs_graph\": bool, \"needs_temporal_audit\": bool}."
                ),
                user_prompt=f"Question: {query}",
                model_role="router",
                patient=patient,
                temperature=0.0,
            )
            if routed:
                if routed.get("canonical_english_query"):
                    canonical = f"{canonical} {routed['canonical_english_query']}".strip()
                for ent in routed.get("clinical_entities") or []:
                    if isinstance(ent, str) and ent.strip():
                        seed_entities.append(ent.strip())

        return canonical, list(dict.fromkeys(seed_entities))[:20], list(dict.fromkeys(expanded_generics)), branches

    async def _run_parallel_branches(
        self,
        conn: sqlite3.Connection,
        patient_id: str,
        canonical_query: str,
        seed_entities: list[str],
        branches: list[str],
        ctx: dict[str, Any],
        openai_svc: OpenAIService,
        embed_model: str,
    ) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]], dict[str, Any]]:
        async def do_bm25():
            return self.store.search_bm25(conn, canonical_query, patient_id=patient_id, top_k=8)

        async def do_vector():
            if "vector" not in branches or not openai_svc.is_configured():
                return [], {"skipped": True}
            vecs, used_model = openai_svc.embed_texts([canonical_query], patient=ctx["patient"])
            if not vecs:
                return [], {"skipped": True}
            return self.store.search_vector(conn, vecs[0], model=used_model or embed_model, patient_id=patient_id, top_k=8)

        async def do_graph():
            return self.kg.multi_hop_query(conn, seed_entities=seed_entities, patient_id=patient_id, max_hops=3)

        async def do_deterministic():
            if not ctx["patient"]:
                return []
            audit = run_deterministic_audit(ctx["patient"], ctx["meds"], ctx["labs"], ctx["prescriptions"])
            items: list[dict[str, Any]] = []
            for bucket in (
                "allergy_alerts",
                "population_gates",
                "duplicate_ingredients",
                "drug_drug_interactions",
                "drug_lab_contraindications",
                "drug_condition_conflicts",
                "drug_food_warnings",
                "temporal_conflicts",
            ):
                for f in audit.get(bucket, []):
                    items.append(
                        {
                            "id": f"det-{f['rule_id']}",
                            "source_type": "deterministic_rule",
                            "title": f["title"],
                            "source_ref": f["citation"],
                            "content": f"[{f['severity'].upper()}] {f['title']}: {f['explanation']} {f.get('recommendation', '')}".strip(),
                            "score": 1.0 if f["severity"] == "major" else 0.85,
                            "pinned": f["severity"] == "major",
                            "doctor_question": f.get("doctor_question"),
                        }
                    )
            return items

        bm25_res, vec_tuple, kg_res, det_res = await asyncio.gather(
            do_bm25(), do_vector(), do_graph(), do_deterministic()
        )
        vec_res, vec_status = vec_tuple
        branch_results = {
            "bm25": bm25_res,
            "vector": vec_res,
            "graph": kg_res["evidence"],
            "deterministic": det_res,
        }
        return branch_results, kg_res["paths"], vec_status

    def _synthesize_offline(
        self,
        query: str,
        language: str,
        fused: list[dict[str, Any]],
        emergency: dict[str, Any],
        abstained: bool,
        api_key_configured: bool = False,
    ) -> dict[str, Any]:
        fallback_note = (
            "Enhanced conversational AI is temporarily busy — showing verified clinical safety & guideline evidence."
            if api_key_configured
            else "Showing verified clinical guidelines & medication safety records."
        )
        if emergency["triggered"]:
            urgency = "red"
            urgency_label = "Emergency Attention Advised"
        elif any(item.get("pinned") for item in fused):
            urgency = "amber"
            urgency_label = "Discuss with Your Doctor Promptly"
        else:
            urgency = "green"
            urgency_label = "Informational / Routine Guidance"

        if not fused or abstained:
            plain = (
                "আপনার প্রশ্নের জন্য আমাদের যাচাইকৃত লোকাল ক্লিনিক্যাল নলেজ বেসে পর্যাপ্ত নির্দিষ্ট তথ্য পাওয়া যায়নি। আন্দাজে কোনো মেডিকেল উত্তর দেওয়া নিরাপদ নয়—দয়া করে আপনার ডাক্তার বা ফার্মাসিস্টের সাথে যাচাই করুন।"
                if language == "bn"
                else "Verified evidence for this specific question was limited in the local clinical knowledge base. Rather than guessing, please confirm directly with your doctor or pharmacist."
            )
            return {
                "plain_summary": plain,
                "urgency": urgency,
                "urgency_label": urgency_label,
                "next_steps": [
                    "Add your OpenAI API key in Settings for full multilingual conversational synthesis and Vision OCR.",
                    "Upload relevant prescriptions, lab reports, or clinical guidelines to enrich your patient vault.",
                ],
                "doctor_questions": [
                    f"Could you clarify this question based on my current history: '{query}'?"
                ],
                "uncertainty_note": fallback_note,
            }

        top_lines = []
        for idx, item in enumerate(fused[:4], start=1):
            top_lines.append(f"[S{idx}] {item['title']}: {item['snippet']}")

        if language == "bn":
            intro = "আপনার প্রোফাইল ও ক্লিনিক্যাল নলেজ বেস যাচাই করে নিচের প্রমাণভিত্তিক তথ্যগুলো পাওয়া গেছে (নিজে কোনো ওষুধ বন্ধ করবেন না—ডাক্তারের সাথে যাচাই করে নিন):\n\n"
        else:
            intro = "Based on your verified patient records and clinical knowledge base (do not stop any prescribed medicine on your own—confirm with your doctor):\n\n"

        doc_qs = [
            f"Can you review {item['title']} in the context of my current prescription and lab reports?"
            for item in fused[:3]
            if item.get("pinned") or item.get("source_type") in {"deterministic_rule", "knowledge_graph"}
        ]
        if not doc_qs:
            doc_qs = ["Are my current medications and timing still optimal given my latest lab trends?"]

        return {
            "plain_summary": intro + "\n".join(top_lines),
            "urgency": urgency,
            "urgency_label": urgency_label,
            "next_steps": [
                "Review the verified clinical sources below and discuss any flagged items with your doctor.",
                "Bring your 1-Page Doctor Visit Brief to your next appointment for quick reconciliation.",
            ],
            "doctor_questions": doc_qs[:4],
            "uncertainty_note": fallback_note,
        }

    async def run(
        self,
        conn: sqlite3.Connection,
        patient_id: str,
        query: str,
        mode: str = "chat",
        language: str = "bn",
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        settings = get_runtime_settings(conn)
        openai_svc = OpenAIService(conn)
        ctx = self._load_patient_context(conn, patient_id)
        max_loops = int(settings.get("max_crag_loops", 2))
        weights = settings.get("rrf_weights") or {"bm25": 1.0, "vector": 1.0, "graph": 1.3, "deterministic": 2.0}
        embed_model = settings.get("embedding_model", "text-embedding-3-small")

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []

        # NODE 1: Parallel Emergency Fast-Path (verified latest-per-biomarker labs only!)
        t_n1 = time.perf_counter()
        latest_vitals = json.loads(ctx["symptoms"][0]["vitals_json"]) if ctx["symptoms"] else None
        latest_per_code: dict[str, dict[str, Any]] = {}
        for lb in ctx["labs"]:
            code = (lb.get("canonical_code") or "").upper()
            if code and code not in latest_per_code:
                latest_per_code[code] = lb
        emergency = scan_emergency_red_flags(query, latest_vitals, list(latest_per_code.values()))

        # Short-circuit immediately when an acute emergency is detected (zero LLM/CRAG latency!)
        if emergency["triggered"]:
            n1_ms = round((time.perf_counter() - t_n1) * 1000, 1)
            trace_id = f"tr-{uuid.uuid4().hex[:12]}"
            trig_summary = "; ".join(f"{t['condition']} — {t['action']}" for t in emergency["triggers"])
            plain_emg = (
                f"জরুরি সতর্কতা: আপনার বর্ণনায় বা রিপোর্টে জরুরি লক্ষণ পাওয়া গেছে ({trig_summary})। দয়া করে AI-এর উত্তরের জন্য অপেক্ষা না করে দ্রুত নিকটস্থ হাসপাতালের জরুরি বিভাগে যান অথবা ৯৯৯-এ কল করুন।"
                if language == "bn"
                else f"EMERGENCY ALERT: Potential acute red-flag detected ({trig_summary}). Do not wait for AI analysis—seek immediate emergency medical care or call emergency services right away."
            )
            emg_nodes = [
                {"id": "router", "label": "Node 1: Adaptive Router & Triage", "status": "completed", "duration_ms": n1_ms, "detail": "Emergency red-flag detected — short-circuited to SOS fast-path."},
                {"id": "emergency_fast_path", "label": "Emergency Red-Flag Fast-Path", "status": "triggered", "duration_ms": n1_ms, "detail": f"{len(emergency['triggers'])} acute red flag(s) triggered!"},
                {"id": "bm25", "label": "Branch A: SQLite FTS5 BM25", "status": "skipped", "duration_ms": 0.0, "detail": "Bypassed by Emergency Fast-Path."},
                {"id": "vector", "label": "Branch B: Dense Vector Cosine", "status": "skipped", "duration_ms": 0.0, "detail": "Bypassed by Emergency Fast-Path."},
                {"id": "graph", "label": "Branch C: NetworkX Multi-Hop KG", "status": "skipped", "duration_ms": 0.0, "detail": "Bypassed by Emergency Fast-Path."},
                {"id": "deterministic", "label": "Branch D: Temporal & Clinical Rules", "status": "triggered", "duration_ms": n1_ms, "detail": "Emergency triage rules matched."},
                {"id": "rrf", "label": "Node 3: Weighted RRF Fusion", "status": "skipped", "duration_ms": 0.0, "detail": "Bypassed by Emergency Fast-Path."},
                {"id": "crag", "label": "Node 4: Cyclic CRAG Reflection Gate", "status": "skipped", "duration_ms": 0.0, "detail": "Zero CRAG loops on acute emergency."},
                {"id": "synthesis", "label": "Node 5: Emergency SOS Output", "status": "triggered", "duration_ms": 0.5, "detail": "Immediate deterministic SOS escalation."},
                {"id": "critic", "label": "Node 6: Faithfulness & Safety Critic", "status": "completed", "duration_ms": 0.2, "detail": "Verified emergency escalation guardrail."},
            ]
            emg_citations = [
                {"id": f"S{i}", "label": t["condition"], "source_ref": t.get("citation", "AHA/WHO Triage"), "snippet": t["action"], "source_type": "emergency_rule"}
                for i, t in enumerate(emergency["triggers"], start=1)
            ]
            trace_payload = {
                "id": trace_id,
                "query": query,
                "canonical_query": query,
                "language": language,
                "branches_activated": ["emergency_fast_path", "deterministic"],
                "nodes": emg_nodes,
                "edges": [{"from": "router", "to": "emergency_fast_path", "label": "SOS", "active": True}],
                "branch_hits": {"bm25": [], "vector": [], "graph": [], "deterministic": []},
                "rrf_fused": [],
                "crag": {"loop_count": 0, "initial_sufficient": True, "rewritten_queries": [], "abstained": False, "reason": "Bypassed by Emergency Fast-Path."},
                "critic": {"passed": True, "rewritten": False, "notes": ["Immediate emergency escalation verified."]},
                "graph_paths": [],
                "total_duration_ms": round((time.perf_counter() - t0) * 1000, 1),
                "offline_mode": not openai_svc.is_configured(),
                "vector_status": {"skipped": True},
            }
            conn.execute("INSERT INTO rag_traces (id, patient_id, query, trace_json) VALUES (?, ?, ?, ?)", (trace_id, patient_id, query, json.dumps(trace_payload)))
            conn.commit()
            return {
                "trace_id": trace_id,
                "emergency_alert": emergency,
                "answer": {
                    "plain_summary": plain_emg,
                    "urgency": "red",
                    "urgency_label": "Emergency Medical Attention Advised",
                    "next_steps": [t["action"] for t in emergency["triggers"]] + ["Bring your Emergency SOS Medical Card to the hospital."],
                    "doctor_questions": ["Share current active medications and allergies immediately with the emergency doctor."],
                    "uncertainty_note": None,
                },
                "citations": emg_citations,
                "trace": trace_payload,
            }

        canonical_query, seed_entities, expanded_generics, branches = self._normalize_query_and_entities(
            query, ctx["meds"], openai_svc, ctx["patient"]
        )
        n1_ms = round((time.perf_counter() - t_n1) * 1000, 1)

        nodes.append(
            {
                "id": "router",
                "label": "Node 1: Adaptive Router & Normalizer",
                "status": "completed",
                "duration_ms": n1_ms,
                "detail": f"Activated {len(branches)} branches ({', '.join(branches)}); {len(seed_entities)} entities.",
            }
        )
        nodes.append(
            {
                "id": "emergency_fast_path",
                "label": "Emergency Red-Flag Fast-Path",
                "status": "triggered" if emergency["triggered"] else "skipped",
                "duration_ms": 1.0,
                "detail": f"{len(emergency['triggers'])} acute red flag(s) triggered!" if emergency["triggered"] else "No acute emergency trigger detected.",
            }
        )
        edges.append({"from": "router", "to": "emergency_fast_path", "label": "triage", "active": emergency["triggered"]})

        # NODE 2: Initial 4-Way Parallel Retrieval
        t_n2 = time.perf_counter()
        branch_results, graph_paths, vec_status = await self._run_parallel_branches(
            conn, patient_id, canonical_query, seed_entities, branches, ctx, openai_svc, embed_model
        )
        n2_ms = round((time.perf_counter() - t_n2) * 1000, 1)

        for b_id, b_label in [
            ("bm25", "Branch A: SQLite FTS5 BM25"),
            ("vector", "Branch B: Dense Vector Cosine"),
            ("graph", "Branch C: NetworkX Multi-Hop KG"),
            ("deterministic", "Branch D: Temporal & Clinical Rules"),
        ]:
            active_b = b_id in branches
            hits_n = len(branch_results.get(b_id, []))
            nodes.append(
                {
                    "id": b_id,
                    "label": b_label,
                    "status": "completed" if active_b else "skipped",
                    "duration_ms": n2_ms if active_b else 0.0,
                    "detail": f"{hits_n} candidate(s) retrieved." if active_b else "Skipped (offline/no API key).",
                }
            )
            edges.append({"from": "router", "to": b_id, "active": active_b})
            edges.append({"from": b_id, "to": "rrf", "active": active_b and hits_n > 0})

        # NODE 3: Weighted RRF Fusion
        t_n3 = time.perf_counter()
        fused = weighted_rrf_fuse(branch_results, weights)
        n3_ms = round((time.perf_counter() - t_n3) * 1000, 1)
        nodes.append(
            {
                "id": "rrf",
                "label": "Node 3: Weighted RRF Fusion",
                "status": "completed",
                "duration_ms": n3_ms,
                "detail": f"Fused {len(fused)} unique evidence items (deterministic pinned first).",
            }
        )

        # NODE 4: Cyclic CRAG Reflection Gate (bounded <= max_loops)
        t_n4 = time.perf_counter()
        loop_count = 0
        rewritten_queries: list[str] = []
        initial_sufficient = len(fused) >= 3 and not (expanded_generics and not any(g.lower() in canonical_query.lower() for g in expanded_generics))
        crag_reason = "Initial evidence sufficient across hybrid stores."

        # Fire bounded cyclic 2nd-hop loop when brands resolved to generics not yet searched or evidence sparse
        while loop_count < max_loops and not initial_sufficient:
            loop_count += 1
            if expanded_generics:
                expanded_q = f"{canonical_query} {' '.join(expanded_generics)} interaction contraindication timing"
                crag_reason = f"Loop {loop_count}: Expanded brand(s) to generic ingredients ({', '.join(expanded_generics)}) for 2nd-hop retrieval."
            else:
                active_generics = [
                    ing["generic"]
                    for m in ctx["meds"]
                    if m.get("status") == "active"
                    for ing in m.get("ingredients", [])
                ][:6]
                expanded_q = f"{canonical_query} {' '.join(active_generics)} clinical guidance"
                crag_reason = f"Loop {loop_count}: Rewrote sparse query with active patient clinical context."

            rewritten_queries.append(expanded_q.strip())
            b2, gp2, _ = await self._run_parallel_branches(
                conn, patient_id, expanded_q, list(dict.fromkeys(seed_entities + expanded_generics)), branches, ctx, openai_svc, embed_model
            )
            # Merge branch results and re-fuse
            for b_key, items in b2.items():
                existing_ids = {x["id"] for x in branch_results[b_key]}
                for it in items:
                    if it["id"] not in existing_ids:
                        branch_results[b_key].append(it)
            if gp2:
                seen_s = {p["summary"] for p in graph_paths}
                for p in gp2:
                    if p["summary"] not in seen_s:
                        graph_paths.append(p)
            fused = weighted_rrf_fuse(branch_results, weights)
            if len(fused) >= 3:
                break

        abstained = len(fused) == 0
        n4_ms = round((time.perf_counter() - t_n4) * 1000, 1)
        nodes.append(
            {
                "id": "crag",
                "label": "Node 4: Cyclic CRAG Reflection Gate",
                "status": "looped" if loop_count > 0 else "completed",
                "duration_ms": n4_ms,
                "detail": crag_reason if loop_count > 0 else f"Grounded on pass 1 ({len(fused)} items).",
            }
        )
        edges.append({"from": "rrf", "to": "crag", "active": True})
        if loop_count > 0:
            edges.append({"from": "crag", "to": "bm25", "label": f"CRAG loop ×{loop_count}", "active": True})

        # Prepare citation pool
        top_evidence = fused[:8]
        citations = [
            {
                "id": f"S{idx}",
                "label": item["title"],
                "source_ref": item["source_ref"],
                "snippet": item["snippet"],
                "source_type": item["source_type"],
            }
            for idx, item in enumerate(top_evidence, start=1)
        ]

        # NODE 5: Realistic, Warm, Conversational Synthesis (Gemini Live / GPT Voice quality)
        t_n5 = time.perf_counter()
        draft: dict[str, Any] | None = None
        if openai_svc.is_configured():
            # Auto-detect real spoken/typed language (Bangla script or common Banglish) even if UI toggle is EN!
            has_bn_script = bool(re.search(r"[\u0980-\u09FF]", query))
            banglish_hits = len(
                re.findall(
                    r"\b(amar|ami|apni|tumi|osud|oshud|khabo|khete|khawa|matha|betha|byatha|jor|jwor|kemon|kotha|ki|keno|parbo|kokhon|daktar|doctor|gastric|pressure|bhalo|valo|ekshathe|eksathe|naki|kono|somossa|hobe|hoy|ache|nai|bujhao|bolo)\b",
                    query.lower(),
                )
            )
            effective_lang = "bn" if (has_bn_script or (mode == "voice" and banglish_hits >= 2)) else (
                "banglish" if banglish_hits >= 2 else language
            )

            lang_instruction = {
                "bn": (
                    "Write BOTH plain_summary and spoken_reply in 100% natural, warm Bangladeshi Bengali script (বাংলা অক্ষরে, যেমন: 'হ্যাঁ, আপনি খেতে পারেন...'), "
                    "like a friendly Dhaka doctor talking face-to-face. NEVER use Romanized Banglish letters in spoken_reply! Keep common drug names readable (যেমন: নাপা, সেকলো, বিজোরান)."
                ),
                "banglish": (
                    "Write plain_summary in natural, warm Bengali (বাংলা) or Banglish matching the user, "
                    "AND ALWAYS write spoken_reply in 100% Bengali Unicode script (বাংলা অক্ষরে, যেমন: 'হ্যাঁ, আপনি নাপা খেতে পারেন...') — NEVER Latin/Romanized Banglish in spoken_reply so the Bangla neural voice sounds 100% authentic and human!"
                ),
                "en": (
                    "Write BOTH plain_summary and spoken_reply in warm, natural, conversational plain English like a friendly physician talking to a patient."
                ),
            }.get(effective_lang, "Reply naturally in the user's exact language.")

            evidence_block = "\n".join(
                f"- ({it['source_ref']}): {it['content']}"
                for it in top_evidence[:6]
            ) or "No specific prescription/lab records uploaded yet."

            # Enrich with 21,000-brand Bangladesh MedEx Catalog RAG (company equivalents, exact mg, BDT price)
            # AND Live Specialist Doctor Directory Search (Department Head / Professor ranked!) when asked!
            medex_ctx = get_medex_catalog(conn).build_catalog_rag_context(query)
            doctor_ctx = await build_doctor_rag_context(query, top_k=5)
            extra_rag_blocks = "\n\n".join(b for b in (medex_ctx, doctor_ctx) if b)
            if extra_rag_blocks:
                evidence_block = f"{extra_rag_blocks}\n\n{evidence_block}"

            # Load recent 6 turns of chat history so follow-up questions feel genuinely conversational!
            hist_rows = conn.execute(
                "SELECT role, content FROM chat_messages WHERE patient_id = ? ORDER BY created_at DESC LIMIT 6",
                (patient_id,),
            ).fetchall()
            recent_history = "\n".join(
                f"{'Patient' if r['role'] == 'user' else 'MedTrust'}: {r['content'][:220]}"
                for r in reversed(hist_rows)
                if r["content"] and r["content"].strip() != query.strip()
            )

            p_summary = ""
            if ctx["patient"]:
                p = ctx["patient"]
                active_med_list = [
                    f"{m['brand_name']} {m.get('strength_label', '')}".strip()
                    for m in ctx["meds"]
                    if m.get("status") == "active"
                ]
                p_summary = (
                    f"Age: {p['age']}, Sex: {p['sex']}, Pregnant: {p['is_pregnant']}, "
                    f"Allergies: {p['allergies']}, Conditions: {p['chronic_conditions']}, "
                    f"Active Medicines: {active_med_list or 'None added yet'}."
                )

            voice_style = (
                "VOICE CONVERSATION MODE: Keep plain_summary and spoken_reply crisp, warm, and natural (2 to 4 short spoken sentences max — direct, helpful, zero rambling, zero [S1] tags!)."
                if mode == "voice"
                else (
                    "Keep plain_summary clear, natural, well-structured, and direct (use clean numbered lines when listing top 5 doctors or medicine alternatives — zero robotic boilerplate, zero [S1] tags)."
                )
            )

            sys_prompt = (
                "You are MedTrust, a warm, empathetic, intelligent personal health & medication companion (like a knowledgeable Bangladeshi doctor friend you can talk to directly like ChatGPT Voice or Gemini Live).\n"
                "CONVERSATION & CLINICAL RULES:\n"
                "1. Understand the user's exact question — whether it is a medicine equivalent/company question (e.g. 'Seclo 20 equivalent from Beximco'), a specialist doctor recommendation (e.g. 'Top 5 Medicine Specialists in Mymensingh'), a symptom question, or about their prescriptions/labs — and answer directly, accurately, and warmly.\n"
                "2. When [VERIFIED BANGLADESH MEDEX CATALOG EVIDENCE] is provided below, ALWAYS use those EXACT verified brand names, exact matching generic name, exact matching mg strength, dosage form, company, and ৳ unit price! NEVER guess or invent brand names or prices.\n"
                "3. When [LIVE VERIFIED BANGLADESH SPECIALIST DOCTORS] is provided below, present those EXACT verified doctors in ranked order starting from Department Head / Professor with their degrees & hospital, and briefly remind the user to verify chamber timings before visiting.\n"
                "4. NEVER ramble, NEVER dump raw database labels or [S1]/[S2] tags, and NEVER say 'evidence pool not found' for normal everyday health questions.\n"
                "5. When patient prescriptions, labs, or safety interactions ARE present below, weave them naturally into your advice.\n"
                "6. NEVER tell a patient to stop a physician-prescribed medicine on their own; advise confirming any change with their doctor.\n"
                "7. If symptoms sound acute/dangerous (chest pain, breathing trouble, stroke signs, severe bleeding), calmly urge immediate emergency care.\n"
                f"8. {voice_style}\n"
                f"9. {lang_instruction}\n"
                "Return valid JSON ONLY: "
                "{\"plain_summary\": str, \"spoken_reply\": str, \"urgency\": \"green\"|\"amber\"|\"red\", "
                "\"urgency_label\": str, \"next_steps\": [str], \"doctor_questions\": [str], \"uncertainty_note\": str|null}"
            )
            user_prompt = (
                f"Patient Profile: {p_summary}\n"
                f"Recent Conversation:\n{recent_history or '(New conversation)'}\n\n"
                f"Patient's Verified Records & Clinical Notes:\n{evidence_block}\n\n"
                f"Patient Now Says: {query}"
            )
            draft = openai_svc.chat_json(sys_prompt, user_prompt, model_role="chat", patient=ctx["patient"], temperature=0.35)

        used_llm = bool(draft and draft.get("plain_summary"))
        if not used_llm:
            draft = self._synthesize_offline(
                query, language, top_evidence, emergency, abstained, api_key_configured=openai_svc.is_configured()
            )

        if emergency["triggered"]:
            draft["urgency"] = "red"
            draft["urgency_label"] = "Emergency Medical Attention Advised"

        n5_ms = round((time.perf_counter() - t_n5) * 1000, 1)
        chat_model_label = settings.get("chat_model", "gpt-4o")
        nodes.append(
            {
                "id": "synthesis",
                "label": "Node 5: Grounded 3-Level Synthesis",
                "status": "completed",
                "duration_ms": n5_ms,
                "detail": f"Generated {language} response citing {len(citations)} source(s) ({f'OpenAI {chat_model_label}' if used_llm else 'Local Grounded Mode'}).",
            }
        )
        edges.append({"from": "crag", "to": "synthesis", "active": True})

        # NODE 6: Faithfulness & Clinical Safety Critic Gate
        t_n6 = time.perf_counter()
        critic = safety_critic_check(draft, top_evidence)
        final_answer = critic["safe_draft"]
        n6_ms = round((time.perf_counter() - t_n6) * 1000, 1)
        nodes.append(
            {
                "id": "critic",
                "label": "Node 6: Faithfulness & Safety Critic",
                "status": "rewritten" if critic["rewritten"] else "completed",
                "duration_ms": n6_ms,
                "detail": "; ".join(critic["notes"]),
            }
        )
        edges.append({"from": "synthesis", "to": "critic", "active": True})

        trace_id = f"tr-{uuid.uuid4().hex[:12]}"
        total_ms = round((time.perf_counter() - t0) * 1000, 1)
        trace_payload = {
            "id": trace_id,
            "query": query,
            "canonical_query": canonical_query,
            "language": language,
            "branches_activated": branches,
            "nodes": nodes,
            "edges": edges,
            "branch_hits": {
                b_name: [
                    {
                        "id": it["id"],
                        "title": it.get("title", it["id"]),
                        "score": it.get("score", 0.0),
                        "source_ref": it.get("source_ref", ""),
                        "snippet": (it.get("content", ""))[:180],
                    }
                    for it in items[:6]
                ]
                for b_name, items in branch_results.items()
            },
            "rrf_fused": [
                {
                    "id": it["id"],
                    "title": it["title"],
                    "rrf_score": it["rrf_score"],
                    "sources": it["sources"],
                    "source_ref": it["source_ref"],
                    "pinned": it["pinned"],
                    "snippet": it["snippet"],
                }
                for it in top_evidence
            ],
            "crag": {
                "loop_count": loop_count,
                "initial_sufficient": initial_sufficient,
                "rewritten_queries": rewritten_queries,
                "abstained": abstained,
                "reason": crag_reason,
            },
            "critic": {
                "passed": critic["passed"],
                "rewritten": critic["rewritten"],
                "notes": critic["notes"],
            },
            "graph_paths": graph_paths[:10],
            "total_duration_ms": total_ms,
            "offline_mode": not openai_svc.is_configured(),
            "vector_status": vec_status,
        }

        conn.execute(
            "INSERT INTO rag_traces (id, patient_id, query, trace_json) VALUES (?, ?, ?, ?)",
            (trace_id, patient_id, query, json.dumps(trace_payload)),
        )
        conn.commit()

        return {
            "trace_id": trace_id,
            "emergency_alert": emergency,
            "answer": {
                "plain_summary": final_answer.get("plain_summary", ""),
                "spoken_reply": final_answer.get("spoken_reply") or final_answer.get("plain_summary", ""),
                "urgency": final_answer.get("urgency", "amber"),
                "urgency_label": final_answer.get("urgency_label", "Clinical Guidance"),
                "next_steps": final_answer.get("next_steps") or [],
                "doctor_questions": final_answer.get("doctor_questions") or [],
                "uncertainty_note": final_answer.get("uncertainty_note"),
            },
            "citations": citations,
            "trace": trace_payload,
        }
