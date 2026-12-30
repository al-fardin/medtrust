from __future__ import annotations

import io
import sqlite3
from datetime import date
from typing import Any
from pypdf import PdfReader
from app.services.formulary import FormularyResolver, resolve_biomarker_meta
from app.services.openai_client import OpenAIService


def extract_prescription_from_upload(
    conn: sqlite3.Connection,
    filename: str,
    file_bytes: bytes,
    content_type: str,
) -> dict[str, Any]:
    openai_svc = OpenAIService(conn)
    resolver = FormularyResolver()
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    system_prompt = (
        "You are a precision clinical prescription OCR & structuring assistant. "
        "Extract every prescribed medication carefully. If handwriting is unclear or uncertain, set confidence below 0.80—NEVER guess silently. "
        "Return strict JSON: {"
        "\"doctor_name\": str, \"specialty\": str, \"prescribed_date\": \"YYYY-MM-DD\", \"diagnosis\": str, "
        "\"extraction_notes\": str, "
        "\"medications\": [{\"brand_name\": str, \"strength_label\": str, \"frequency_pattern\": \"1+0+1\", "
        "\"meal_relation\": \"before_meal\"|\"after_meal\"|\"empty_stomach\"|\"bedtime\"|\"anytime\", "
        "\"med_course_type\": \"short_course\"|\"chronic_ongoing\", \"duration_days\": int|null, "
        "\"confidence\": float, \"inferred_generics\": [{\"generic\": str, \"drug_class\": str}]}]}"
    )

    extracted: dict[str, Any] | None = None
    if ext == "pdf":
        text = ""
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            text = "\n".join(p.extract_text() or "" for p in reader.pages).strip()
        except Exception:
            text = ""
        if text and openai_svc.is_configured():
            extracted = openai_svc.chat_json(
                system_prompt,
                f"Extract prescription data from this PDF text:\n\n{text[:8000]}",
                model_role="chat",
                temperature=0.1,
            )
    elif openai_svc.is_configured():
        mime = content_type if content_type.startswith("image/") else "image/jpeg"
        extracted = openai_svc.vision_extract_json(
            system_prompt,
            "Read this prescription image carefully and extract all medicines, dosage patterns (like 1+0+1), meal timing, and per-medicine OCR confidence.",
            file_bytes,
            mime_type=mime,
        )

    if not extracted:
        return {
            "doctor_name": "Pending Verification",
            "specialty": "",
            "prescribed_date": date.today().isoformat(),
            "diagnosis": "",
            "extraction_notes": (
                "Automatic image scanning is currently unavailable on this server. Please enter or confirm your medicines manually below."
                if not openai_svc.is_configured()
                else "Automatic scanning could not read the document clearly; please enter or edit the medicine rows below."
            ),
            "medications": [],
        }

    enriched_meds: list[dict[str, Any]] = []
    for raw_m in extracted.get("medications") or []:
        brand = str(raw_m.get("brand_name") or "").strip()
        if not brand:
            continue
        resolved = resolver.resolve_brand(brand, fallback_ingredients=raw_m.get("inferred_generics"))
        enriched_meds.append(
            {
                "brand_name": brand,
                "strength_label": str(raw_m.get("strength_label") or ""),
                "frequency_pattern": str(raw_m.get("frequency_pattern") or "1+0+0"),
                "meal_relation": str(raw_m.get("meal_relation") or "after_meal"),
                "med_course_type": raw_m.get("med_course_type") if raw_m.get("med_course_type") in {"short_course", "chronic_ongoing"} else "chronic_ongoing",
                "duration_days": raw_m.get("duration_days"),
                "confidence": float(raw_m.get("confidence", 0.78)),
                "formulary_coverage": resolved.formulary_coverage,
                "ingredients": resolved.ingredients,
            }
        )

    return {
        "doctor_name": str(extracted.get("doctor_name") or "Attending Physician"),
        "specialty": str(extracted.get("specialty") or ""),
        "prescribed_date": str(extracted.get("prescribed_date") or date.today().isoformat()),
        "diagnosis": str(extracted.get("diagnosis") or ""),
        "extraction_notes": str(extracted.get("extraction_notes") or "Extracted via OpenAI Vision — please verify every medicine before activating."),
        "medications": enriched_meds,
    }


def extract_lab_from_upload(
    conn: sqlite3.Connection,
    filename: str,
    file_bytes: bytes,
    content_type: str,
) -> dict[str, Any]:
    openai_svc = OpenAIService(conn)
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    system_prompt = (
        "You are a precision diagnostic lab report extractor. Extract all lab test values accurately. "
        "Return strict JSON: {"
        "\"lab_name\": str, \"report_date\": \"YYYY-MM-DD\", \"report_type\": str, "
        "\"biomarkers\": [{\"test_name\": str, \"canonical_code\": str, \"value_numeric\": float|null, "
        "\"value_text\": str, \"unit\": str, \"ref_low\": float|null, \"ref_high\": float|null}]}"
    )

    extracted: dict[str, Any] | None = None
    if ext == "pdf":
        text = ""
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            text = "\n".join(p.extract_text() or "" for p in reader.pages).strip()
        except Exception:
            text = ""
        if text and openai_svc.is_configured():
            extracted = openai_svc.chat_json(
                system_prompt,
                f"Extract lab biomarkers from this diagnostic report text:\n\n{text[:8000]}",
                model_role="chat",
                temperature=0.1,
            )
    elif openai_svc.is_configured():
        mime = content_type if content_type.startswith("image/") else "image/jpeg"
        extracted = openai_svc.vision_extract_json(
            system_prompt,
            "Read this diagnostic lab report image carefully and extract every test name, numeric value, unit, and reference range.",
            file_bytes,
            mime_type=mime,
        )

    if not extracted:
        return {
            "lab_name": "Diagnostic Lab",
            "report_date": date.today().isoformat(),
            "report_type": "Lab Panel (Manual Review)",
            "biomarkers": [],
        }

    cleaned_bms: list[dict[str, Any]] = []
    for bm in extracted.get("biomarkers") or []:
        tname = str(bm.get("test_name") or "").strip()
        if not tname:
            continue
        meta = resolve_biomarker_meta(tname, str(bm.get("canonical_code") or ""))
        code = (meta["code"] if meta else (str(bm.get("canonical_code") or tname).upper().replace(" ", "_")[:24]))
        ref_low = bm.get("ref_low") if bm.get("ref_low") is not None else (meta["ref_low"] if meta else None)
        ref_high = bm.get("ref_high") if bm.get("ref_high") is not None else (meta["ref_high"] if meta else None)
        cleaned_bms.append(
            {
                "test_name": tname,
                "canonical_code": code,
                "value_numeric": bm.get("value_numeric"),
                "value_text": str(bm.get("value_text") or (bm.get("value_numeric") if bm.get("value_numeric") is not None else "")),
                "unit": str(bm.get("unit") or (meta["unit"] if meta else "")),
                "ref_low": ref_low,
                "ref_high": ref_high,
            }
        )

    return {
        "lab_name": str(extracted.get("lab_name") or "Diagnostic Lab"),
        "report_date": str(extracted.get("report_date") or date.today().isoformat()),
        "report_type": str(extracted.get("report_type") or "Diagnostic Panel"),
        "biomarkers": cleaned_bms,
    }
