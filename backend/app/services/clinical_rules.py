from __future__ import annotations

from collections import defaultdict
from typing import Any
from app.services.formulary import FormularyResolver, load_json_data, load_lab_reference_map


def _compare(val: float, op: str, threshold: float) -> bool:
    if op == ">":
        return val > threshold
    if op == ">=":
        return val >= threshold
    if op == "<":
        return val < threshold
    if op == "<=":
        return val <= threshold
    return False


def scan_emergency_red_flags(
    text: str = "",
    vitals: dict[str, Any] | None = None,
    biomarkers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    rules = load_json_data("emergency_rules.json")
    lab_map = load_lab_reference_map()
    triggers: list[dict[str, str]] = []
    seen: set[str] = set()

    text_low = (text or "").lower()
    for phrase in rules["symptom_phrases"]:
        if any(kw.lower() in text_low for kw in phrase["keywords"]):
            if phrase["id"] not in seen:
                seen.add(phrase["id"])
                triggers.append(
                    {
                        "id": phrase["id"],
                        "condition": phrase["condition"],
                        "action": phrase["action"],
                        "citation": rules["metadata"]["source"],
                    }
                )

    if vitals:
        for vt in rules["vital_thresholds"]:
            raw_v = vitals.get(vt["field"])
            if raw_v is None:
                continue
            try:
                num_v = float(raw_v)
            except (TypeError, ValueError):
                continue
            if _compare(num_v, vt["operator"], float(vt["value"])):
                tid = f"vital-{vt['field']}-{vt['operator']}-{vt['value']}"
                if tid not in seen:
                    seen.add(tid)
                    triggers.append(
                        {
                            "id": tid,
                            "condition": f"{vt['label']} (Recorded: {num_v})",
                            "action": "Seek immediate emergency medical evaluation.",
                            "citation": rules["metadata"]["source"],
                        }
                    )

    if biomarkers:
        for bm in biomarkers:
            code = (bm.get("canonical_code") or "").upper()
            val = bm.get("value_numeric")
            if val is None or code not in lab_map:
                continue
            meta = lab_map[code]
            try:
                num = float(val)
            except (TypeError, ValueError):
                continue
            p_low = meta.get("panic_low")
            p_high = meta.get("panic_high")
            if p_low is not None and num <= float(p_low):
                triggers.append(
                    {
                        "id": f"lab-panic-low-{code}",
                        "condition": f"Critical Low {meta['name']}: {num} {meta['unit']} (≤ {p_low})",
                        "action": "Contact a physician or Emergency Department immediately.",
                        "citation": "Critical Lab Panic Value Threshold",
                    }
                )
            if p_high is not None and num >= float(p_high):
                triggers.append(
                    {
                        "id": f"lab-panic-high-{code}",
                        "condition": f"Critical High {meta['name']}: {num} {meta['unit']} (≥ {p_high})",
                        "action": "Contact a physician or Emergency Department immediately.",
                        "citation": "Critical Lab Panic Value Threshold",
                    }
                )

    return {"triggered": len(triggers) > 0, "triggers": triggers}


def _extract_active_ingredients(med: dict[str, Any], resolver: FormularyResolver) -> list[dict[str, str]]:
    ings = med.get("ingredients") or []
    if ings:
        normalized = []
        for i in ings:
            normalized.append(
                {
                    "generic": i.get("generic") or i.get("generic_name") or med["brand_name"],
                    "drug_class": i.get("drug_class", "General"),
                }
            )
        return normalized
    resolved = resolver.resolve_brand(med["brand_name"])
    return resolved.ingredients


def _ingredient_matches(ing: dict[str, str], match_type: str, match_value: str) -> bool:
    target = match_value.lower().strip()
    if match_type == "generic":
        return ing["generic"].lower().strip() == target
    if match_type == "class":
        cls_low = ing["drug_class"].lower().strip()
        return cls_low == target or cls_low.startswith(target)
    return False


def run_deterministic_audit(
    patient: dict[str, Any],
    medications: list[dict[str, Any]],
    latest_labs: list[dict[str, Any]],
    all_prescriptions: list[dict[str, Any]],
) -> dict[str, Any]:
    resolver = FormularyResolver()
    interactions_data = load_json_data("interactions.json")
    contra_data = load_json_data("contraindications.json")

    # Only ACTIVE & VERIFIED medications enter current clinical safety audit
    active_meds = [
        m
        for m in medications
        if m.get("status") == "active" and m.get("verified", True)
    ]

    # Flatten active ingredients with back-reference to brand & prescription
    flat_ings: list[dict[str, Any]] = []
    unlisted_notices: list[dict[str, Any]] = []
    for med in active_meds:
        ings = _extract_active_ingredients(med, resolver)
        if med.get("formulary_coverage") in {"unlisted", "ai_inferred"}:
            unlisted_notices.append(
                {
                    "rule_id": f"unlisted-{med.get('id', med['brand_name'])}",
                    "severity": "minor",
                    "title": f"{med['brand_name']} is outside the local curated formulary",
                    "explanation": "Automated interaction rules may not cover unlisted brands completely. Confirm active generic ingredients with your doctor or pharmacist.",
                    "doctor_question": f"Can you confirm the exact generic ingredient(s) of {med['brand_name']} and whether it interacts with my other medicines?",
                    "citation": "MedTrust Formulary Coverage Transparency Policy",
                    "involved_drugs": [med["brand_name"]],
                }
            )
        for ing in ings:
            flat_ings.append(
                {
                    "med_id": med.get("id", med["brand_name"]),
                    "brand_name": med["brand_name"],
                    "prescription_id": med.get("prescription_id", ""),
                    "generic": ing["generic"],
                    "drug_class": ing["drug_class"],
                }
            )

    duplicate_ingredients: list[dict[str, Any]] = []
    drug_drug: list[dict[str, Any]] = []
    drug_lab: list[dict[str, Any]] = []
    drug_condition: list[dict[str, Any]] = []
    drug_food: list[dict[str, Any]] = []
    allergy_alerts: list[dict[str, Any]] = []
    population_gates: list[dict[str, Any]] = []
    temporal_conflicts: list[dict[str, Any]] = []
    doctor_questions: list[str] = []

    def add_q(q: str | None) -> None:
        if q and q not in doctor_questions:
            doctor_questions.append(q)

    # 1. Duplicate Active Ingredient (catches FDC hidden duplicates!) & Same-Class Duplication
    high_risk_dup_classes = {
        "ppi": "PPI",
        "nsaid": "NSAID",
        "arb": "ARB",
        "ace inhibitor": "ACE Inhibitor",
        "statin": "Statin",
        "sulfonylurea": "Sulfonylurea",
        "beta blocker": "Beta Blocker",
    }
    by_generic: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_class: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in flat_ings:
        by_generic[item["generic"].lower()].append(item)
        cls_low = item["drug_class"].lower()
        for prefix in high_risk_dup_classes:
            if cls_low.startswith(prefix):
                by_class[prefix].append(item)
                break

    for g_key, items in by_generic.items():
        distinct_meds = {i["med_id"] for i in items}
        if len(distinct_meds) >= 2:
            brands = sorted({i["brand_name"] for i in items})
            g_name = items[0]["generic"]
            q = f"Both {' and '.join(brands)} contain {g_name}—am I accidentally taking a duplicate dose?"
            duplicate_ingredients.append(
                {
                    "rule_id": f"dup-generic-{g_key}",
                    "severity": "major",
                    "title": f"Duplicate Active Ingredient: {g_name} (in {', '.join(brands)})",
                    "explanation": f"Multiple active medicines ({', '.join(brands)}) contain the exact same generic ingredient ({g_name}). This often happens across fixed-dose combination tablets or prescriptions from two doctors.",
                    "recommendation": "Do not stop either tablet suddenly on your own. Call or visit your prescribing doctor promptly to reconcile the duplicate dose.",
                    "doctor_question": q,
                    "citation": "WHO / Clinical Medication Reconciliation Standard",
                    "involved_drugs": brands,
                }
            )
            add_q(q)

    for c_key, items in by_class.items():
        distinct_generics = {i["generic"].lower() for i in items}
        if len(distinct_generics) >= 2:
            brands = sorted({i["brand_name"] for i in items})
            cls_label = high_risk_dup_classes[c_key]
            q = f"I have two medicines from the same class ({cls_label}: {', '.join(brands)})—should I only be taking one?"
            duplicate_ingredients.append(
                {
                    "rule_id": f"dup-class-{c_key}",
                    "severity": "moderate",
                    "title": f"Same-Class Therapy Overlap: {cls_label} ({', '.join(brands)})",
                    "explanation": f"Two different active medicines belong to the same therapeutic class ({cls_label}), increasing side-effect risk without clear added benefit.",
                    "recommendation": "Confirm with your doctor whether both are intentionally prescribed.",
                    "doctor_question": q,
                    "citation": "BNF Therapeutic Duplication Review",
                    "involved_drugs": brands,
                }
            )
            add_q(q)

    # 2. Drug-Drug Interactions
    seen_ddi: set[str] = set()
    for rule in interactions_data["drug_drug"]:
        matches_a = [i for i in flat_ings if _ingredient_matches(i, rule["a_type"], rule["a_value"])]
        matches_b = [i for i in flat_ings if _ingredient_matches(i, rule["b_type"], rule["b_value"])]
        if matches_a and matches_b:
            # Ensure they come from distinct meds or distinct ingredients
            pair_meds = sorted({m["brand_name"] for m in matches_a + matches_b})
            if len({m["med_id"] for m in matches_a + matches_b}) >= 2 or rule["a_value"].lower() != rule["b_value"].lower():
                if rule["id"] not in seen_ddi:
                    seen_ddi.add(rule["id"])
                    drug_drug.append(
                        {
                            "rule_id": rule["id"],
                            "severity": rule["severity"],
                            "title": rule["title"],
                            "explanation": rule["mechanism"],
                            "recommendation": rule["recommendation"],
                            "doctor_question": rule["doctor_question"],
                            "citation": rule["citation"],
                            "involved_drugs": pair_meds,
                        }
                    )
                    add_q(rule["doctor_question"])

    # 3. Drug-Lab Contraindications (latest biomarker per canonical_code)
    latest_by_code: dict[str, dict[str, Any]] = {}
    for lab in latest_labs:
        code = (lab.get("canonical_code") or "").upper()
        if not code or lab.get("value_numeric") is None:
            continue
        prev = latest_by_code.get(code)
        if not prev or str(lab.get("measured_date", "")) >= str(prev.get("measured_date", "")):
            latest_by_code[code] = lab

    seen_dl: set[str] = set()
    for rule in contra_data["drug_lab"]:
        lab = latest_by_code.get(rule["biomarker_code"].upper())
        if not lab:
            continue
        val = float(lab["value_numeric"])
        if not _compare(val, rule["operator"], float(rule["threshold"])):
            continue
        matched_meds = [i for i in flat_ings if _ingredient_matches(i, rule["drug_type"], rule["drug_value"])]
        if matched_meds and rule["id"] not in seen_dl:
            seen_dl.add(rule["id"])
            brands = sorted({m["brand_name"] for m in matched_meds})
            drug_lab.append(
                {
                    "rule_id": rule["id"],
                    "severity": rule["severity"],
                    "title": f"{rule['title']} ({lab.get('test_name', rule['biomarker_code'])}: {val} {lab.get('unit', '')})",
                    "explanation": rule["explanation"],
                    "recommendation": "Do not stop chronic medicines on your own; show this lab-medication conflict to your physician promptly.",
                    "doctor_question": rule["doctor_question"],
                    "citation": rule["citation"],
                    "involved_drugs": brands,
                    "involved_biomarker": f"{lab.get('test_name', rule['biomarker_code'])} = {val} {lab.get('unit', '')} ({lab.get('measured_date', '')})",
                }
            )
            add_q(rule["doctor_question"])

    # 4. Drug-Condition Conflicts
    cond_text = " ".join(patient.get("chronic_conditions") or []).lower()
    seen_dc: set[str] = set()
    for rule in contra_data["drug_condition"]:
        if not any(kw in cond_text for kw in rule["condition_keywords"]):
            continue
        matched_meds = [i for i in flat_ings if _ingredient_matches(i, rule["drug_type"], rule["drug_value"])]
        if matched_meds and rule["id"] not in seen_dc:
            seen_dc.add(rule["id"])
            brands = sorted({m["brand_name"] for m in matched_meds})
            drug_condition.append(
                {
                    "rule_id": rule["id"],
                    "severity": rule["severity"],
                    "title": rule["title"],
                    "explanation": rule["explanation"],
                    "doctor_question": rule["doctor_question"],
                    "citation": rule["citation"],
                    "involved_drugs": brands,
                }
            )
            add_q(rule["doctor_question"])

    # 5. Allergy Alerts (exact generic or drug class match, avoiding false positives like Sulfa vs Ferrous Sulfate)
    allergies = [a.lower().strip() for a in (patient.get("allergies") or []) if a.strip()]
    sulfonamide_generics = {"sulfamethoxazole", "sulfasalazine", "gliclazide", "glimepiride", "hydrochlorothiazide", "furosemide", "celecoxib"}
    for alg in allergies:
        for item in flat_ings:
            g_low = item["generic"].lower()
            c_low = item["drug_class"].lower()
            b_low = item["brand_name"].lower()
            if alg in {"sulfa", "sulfonamide", "sulfonamides"}:
                matched = g_low in sulfonamide_generics or "sulfonamide" in c_low
            else:
                matched = alg in g_low or alg in c_low or alg in b_low
            if matched:
                q = f"I have a recorded {alg.title()} allergy, and {item['brand_name']} ({item['generic']}) is listed—is this safe?"
                allergy_alerts.append(
                    {
                        "rule_id": f"allergy-{alg}-{item['med_id']}",
                        "severity": "major",
                        "title": f"Allergy Conflict: {item['brand_name']} ({item['generic']} / {item['drug_class']}) vs. Recorded {alg.title()} Allergy",
                        "explanation": f"{item['brand_name']} contains {item['generic']} ({item['drug_class']}), which matches the patient's recorded allergy ({alg.title()}).",
                        "recommendation": "Verify immediately with the prescribing doctor or pharmacist before taking.",
                        "doctor_question": q,
                        "citation": "Patient Allergy Profile Cross-Check",
                        "involved_drugs": [item["brand_name"]],
                    }
                )
                add_q(q)

    # 6. Population Safety Gates (Pregnancy / Lactation / Pediatric <18y)
    age = int(patient.get("age", 30))
    is_pregnant = bool(patient.get("is_pregnant", False))
    is_lactating = bool(patient.get("is_lactating", False))

    if is_pregnant or is_lactating:
        label = "Pregnancy" if is_pregnant else "Lactation"
        population_gates.append(
            {
                "rule_id": "pop-gate-maternal-scope",
                "severity": "moderate",
                "title": f"{label} Clinical Safety Scope Notice",
                "explanation": f"Standard adult lab reference ranges and routine timing guidance may differ during {label.lower()}. Every active medication should be confirmed with an OB/GYN or physician.",
                "citation": "ACOG / WHO Maternal Medication Safety Policy",
            }
        )
        if is_pregnant:
            for rule in contra_data["population_gates"]["pregnancy_high_risk"]:
                matched = [i for i in flat_ings if _ingredient_matches(i, rule["drug_type"], rule["drug_value"])]
                if matched:
                    brands = sorted({m["brand_name"] for m in matched})
                    population_gates.append(
                        {
                            "rule_id": f"preg-{rule['drug_value'].lower()}",
                            "severity": rule["severity"],
                            "title": f"{rule['title']} ({', '.join(brands)})",
                            "explanation": rule["explanation"],
                            "doctor_question": rule["doctor_question"],
                            "citation": rule["citation"],
                            "involved_drugs": brands,
                        }
                    )
                    add_q(rule["doctor_question"])

    if age < 18:
        population_gates.append(
            {
                "rule_id": "pop-gate-pediatric-scope",
                "severity": "moderate",
                "title": f"Pediatric Safety Gate (Age {age}y)",
                "explanation": "Adult lab reference ranges and fixed adult doses do not apply to patients under 18. Dosing must always be weight-verified by a pediatrician.",
                "citation": "AAP / WHO Pediatric Clinical Safety Policy",
            }
        )
        for rule in contra_data["population_gates"]["pediatric_high_risk"]:
            if age < rule["max_age"]:
                matched = [i for i in flat_ings if _ingredient_matches(i, rule["drug_type"], rule["drug_value"])]
                if matched:
                    brands = sorted({m["brand_name"] for m in matched})
                    population_gates.append(
                        {
                            "rule_id": f"peds-{rule['drug_value'].lower()}",
                            "severity": rule["severity"],
                            "title": f"{rule['title']} ({', '.join(brands)})",
                            "explanation": rule["explanation"],
                            "doctor_question": rule["doctor_question"],
                            "citation": rule["citation"],
                            "involved_drugs": brands,
                        }
                    )
                    add_q(rule["doctor_question"])

    # 7. Drug-Food & Lifestyle Warnings
    seen_df: set[str] = set()
    for rule in interactions_data["drug_food"]:
        matched = [i for i in flat_ings if _ingredient_matches(i, rule["target_type"], rule["target_value"])]
        if matched and rule["id"] not in seen_df:
            seen_df.add(rule["id"])
            brands = sorted({m["brand_name"] for m in matched})
            drug_food.append(
                {
                    "rule_id": rule["id"],
                    "severity": rule["severity"],
                    "title": f"{', '.join(brands)} × {rule['food_factor']}",
                    "explanation": rule["guidance"],
                    "citation": rule["citation"],
                    "involved_drugs": brands,
                }
            )

    # 8. Temporal Cross-Doctor Active Rx Notice
    active_rx_ids = {m.get("prescription_id") for m in active_meds if m.get("prescription_id")}
    active_rxs = [r for r in all_prescriptions if r.get("id") in active_rx_ids]
    doctors = sorted({r.get("doctor_name", "Unknown") for r in active_rxs if r.get("doctor_name")})
    if len(doctors) >= 2 and (duplicate_ingredients or drug_drug):
        temporal_conflicts.append(
            {
                "rule_id": "temporal-multi-doctor",
                "severity": "moderate",
                "title": f"Multi-Doctor Prescription Overlap ({', '.join(doctors)})",
                "explanation": "Active medications come from multiple prescribing doctors and contain overlapping or interacting therapies. Bringing a 1-Page Doctor Visit Brief helps both doctors reconcile safely.",
                "citation": "MedTrust Longitudinal Prescription Reconciliation",
            }
        )

    # Compute overall traffic-light risk
    all_clinical_findings = (
        duplicate_ingredients
        + drug_drug
        + drug_lab
        + drug_condition
        + allergy_alerts
        + population_gates
    )
    if any(f.get("severity") == "major" for f in all_clinical_findings):
        overall_risk = "red"
    elif any(f.get("severity") == "moderate" for f in all_clinical_findings) or drug_food:
        overall_risk = "amber"
    else:
        overall_risk = "green"

    return {
        "overall_risk": overall_risk,
        "duplicate_ingredients": duplicate_ingredients,
        "drug_drug_interactions": drug_drug,
        "drug_lab_contraindications": drug_lab,
        "drug_condition_conflicts": drug_condition,
        "drug_food_warnings": drug_food,
        "allergy_alerts": allergy_alerts,
        "population_gates": population_gates,
        "temporal_conflicts": temporal_conflicts,
        "unlisted_formulary_notices": unlisted_notices,
        "doctor_questions": doctor_questions[:8],
    }


def correlate_symptom_with_meds(
    symptom_text: str, active_meds: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    resolver = FormularyResolver()
    text_low = symptom_text.lower()
    notes: list[dict[str, Any]] = []

    # Symptom synonym map (including Bangla/Banglish common phrasing)
    synonym_groups = {
        "ankle swelling": ["ankle swelling", "swollen feet", "edema", "পা ফুলে", "pa fule"],
        "dizziness": ["dizziness", "dizzy", "lightheaded", "মাথা ঘোরা", "matha ghora"],
        "dry cough": ["dry cough", "cough", "শুকনো কাশি", "kashi"],
        "stomach": ["stomach", "acidity", "heartburn", "nausea", "পেট ব্যথা", "গ্যাস", "bomi"],
        "dark stools": ["dark stool", "black stool", "stools look dark", "কালো পায়খানা"],
        "muscle": ["muscle pain", "muscle ache", "body ache", "মাংসপেশি ব্যথা"],
        "drowsiness": ["drowsy", "sleepy", "drowsiness", "ঘুম ঘুম"],
        "rash": ["rash", "itching", "hives", "চুলকানি", "র‍্যাশ"],
    }

    for med in active_meds:
        if med.get("status") != "active" or not med.get("verified", True):
            continue
        resolved = resolver.resolve_brand(med["brand_name"])
        matched_effects: list[str] = []
        for eff in resolved.common_side_effects:
            eff_low = eff.lower()
            if eff_low in text_low:
                matched_effects.append(eff)
                continue
            for canonical, variants in synonym_groups.items():
                if canonical in eff_low and any(v in text_low for v in variants):
                    matched_effects.append(eff)
                    break

        if matched_effects:
            generics = [i["generic"] for i in resolved.ingredients]
            notes.append(
                {
                    "brand_name": med["brand_name"],
                    "generic_names": generics,
                    "matched_effect": ", ".join(dict.fromkeys(matched_effects)),
                    "guidance": f"'{', '.join(dict.fromkeys(matched_effects))}' is a known reported effect of {med['brand_name']} ({', '.join(generics)}). Do not stop taking it on your own—note when it started and mention it to your doctor.",
                    "citation": resolved.source,
                }
            )
    return notes
