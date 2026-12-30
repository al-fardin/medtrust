from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def load_json_data(filename: str) -> dict[str, Any]:
    return json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))


def _normalize_token(text: str) -> str:
    cleaned = re.sub(r"\b\d+(\.\d+)?\s*/\s*\d+(\.\d+)?\s*(mg|mcg|gm|g|ml|iu|u|%)?\b", "", text.lower())
    cleaned = re.sub(r"\b\d+(\.\d+)?\s*(mg|mcg|gm|g|ml|iu|u|%)\b", "", cleaned)
    cleaned = re.sub(r"\b\d+(\.\d+)?\b", "", cleaned)
    cleaned = re.sub(r"\b(tab|tablet|cap|capsule|syp|syrup|inj|sr|er|ds|forte)\b", "", cleaned)
    cleaned = re.sub(r"[^a-z0-9\s\-]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


@dataclass
class ResolvedDrug:
    brand_name: str
    matched_brand: str | None
    ingredients: list[dict[str, str]]
    common_side_effects: list[str]
    formulary_coverage: str
    source: str


class FormularyResolver:
    def __init__(self, extra_brands: list[dict[str, Any]] | None = None) -> None:
        raw = load_json_data("brands_fdc.json")
        self.source = raw["metadata"]["source"]
        self.entries: list[dict[str, Any]] = list(raw["brands"])
        if extra_brands:
            self.entries.extend(extra_brands)
        self._lookup: dict[str, dict[str, Any]] = {}
        self._generic_lookup: dict[str, dict[str, Any]] = {}
        self._build_index()

    def _build_index(self) -> None:
        self._lookup.clear()
        self._generic_lookup.clear()
        for entry in self.entries:
            brand = entry["brand"].strip()
            keys = [brand.lower(), _normalize_token(brand)]
            for alias in entry.get("aliases", []):
                keys.append(alias.lower().strip())
                keys.append(_normalize_token(alias))
            for k in keys:
                if k:
                    self._lookup[k] = entry
            for ing in entry.get("ingredients", []):
                g = ing["generic"].lower().strip()
                if g and g not in self._generic_lookup:
                    self._generic_lookup[g] = {
                        "brand": ing["generic"],
                        "ingredients": [ing],
                        "common_side_effects": entry.get("common_side_effects", []),
                    }

    def resolve_brand(
        self,
        brand_name: str,
        fallback_ingredients: list[dict[str, str]] | None = None,
    ) -> ResolvedDrug:
        raw_low = brand_name.strip().lower()
        norm = _normalize_token(brand_name)

        hit = self._lookup.get(raw_low) or self._lookup.get(norm)
        if not hit:
            # Longest n-gram match first so FDC brands (e.g. "Osartil Plus", "Telma AM", "Napa Extra")
            # never drop their second active ingredient by matching the 1-word base brand first.
            parts = norm.split()
            if len(parts) >= 2:
                hit = self._lookup.get(f"{parts[0]} {parts[1]}")
            if not hit and parts:
                hit = self._lookup.get(parts[0])
        if not hit:
            hit = self._generic_lookup.get(raw_low) or self._generic_lookup.get(norm)

        if hit:
            ingredients = [
                {
                    "generic": ing["generic"],
                    "drug_class": ing.get("drug_class", "General"),
                    "strength_value": ing.get("strength_value", ing.get("default_strength", "")),
                    "strength_unit": ing.get("strength_unit", ""),
                }
                for ing in hit.get("ingredients", [])
            ]
            return ResolvedDrug(
                brand_name=brand_name,
                matched_brand=hit["brand"],
                ingredients=ingredients,
                common_side_effects=list(hit.get("common_side_effects", [])),
                formulary_coverage="curated_verified",
                source=self.source,
            )

        if fallback_ingredients:
            cleaned_fb = [
                {
                    "generic": ing.get("generic") or ing.get("generic_name") or brand_name,
                    "drug_class": ing.get("drug_class", "General"),
                    "strength_value": ing.get("strength_value", ""),
                    "strength_unit": ing.get("strength_unit", ""),
                }
                for ing in fallback_ingredients
            ]
            return ResolvedDrug(
                brand_name=brand_name,
                matched_brand=None,
                ingredients=cleaned_fb,
                common_side_effects=[],
                formulary_coverage="ai_inferred",
                source="AI-Assisted Extraction (Not in Local Curated Formulary)",
            )

        return ResolvedDrug(
            brand_name=brand_name,
            matched_brand=None,
            ingredients=[
                {
                    "generic": brand_name.strip(),
                    "drug_class": "Unclassified",
                    "strength_value": "",
                    "strength_unit": "",
                }
            ],
            common_side_effects=[],
            formulary_coverage="unlisted",
            source="Not in Local Curated Formulary — Verify with Doctor/Pharmacist",
        )

    def get_all_brands(self) -> list[dict[str, Any]]:
        return self.entries


def load_lab_reference_map() -> dict[str, dict[str, Any]]:
    raw = load_json_data("lab_ranges.json")
    by_code: dict[str, dict[str, Any]] = {}
    for item in raw["biomarkers"]:
        by_code[item["code"].upper()] = item
    return by_code


def resolve_biomarker_meta(test_name: str, canonical_code: str = "") -> dict[str, Any] | None:
    raw = load_json_data("lab_ranges.json")
    code_up = canonical_code.strip().upper()
    name_low = test_name.strip().lower()
    for item in raw["biomarkers"]:
        if code_up and item["code"].upper() == code_up:
            return item
        if item["name"].lower() == name_low:
            return item
        for alias in item.get("aliases", []):
            a_low = alias.lower().strip()
            if a_low == name_low:
                return item
            # Word-boundary matching only (short <=3 char aliases like "Cr", "Hb" require exact/token match)
            if len(a_low) >= 4 and re.search(rf"\b{re.escape(a_low)}\b", name_low):
                return item
            if len(a_low) <= 3 and re.search(rf"(?:^|[\s\(]){re.escape(a_low)}(?:$|[\s\)\.])", name_low):
                return item
    return None
