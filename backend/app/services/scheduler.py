from __future__ import annotations

import re
from typing import Any
from app.services.formulary import FormularyResolver, load_json_data


def _parse_frequency(pattern: str) -> tuple[int, int, int]:
    nums = re.findall(r"\d+", pattern or "1+0+0")
    if len(nums) >= 3:
        return int(nums[0]), int(nums[1]), int(nums[2])
    if len(nums) == 1:
        n = int(nums[0])
        if n == 2:
            return 1, 0, 1
        if n >= 3:
            return 1, 1, 1
        return 1, 0, 0
    return 1, 0, 0


def build_peak_schedule(medications: list[dict[str, Any]]) -> dict[str, Any]:
    timing_data = load_json_data("timing_rules.json")
    resolver = FormularyResolver()

    slots = [
        {
            "id": s["id"],
            "label": s["label"],
            "label_bn": s["label_bn"],
            "time_window": s["time_window"],
            "order": s["order"],
            "items": [],
        }
        for s in timing_data["slots"]
    ]
    slot_by_id = {s["id"]: s for s in slots}

    active_meds = [
        m for m in medications if m.get("status") == "active" and m.get("verified", True)
    ]

    # Map each med to candidate rule + physiological slots
    placed_records: list[dict[str, Any]] = []
    for med in active_meds:
        ings = med.get("ingredients") or resolver.resolve_brand(med["brand_name"]).ingredients
        normalized_ings = [
            {
                "generic": i.get("generic") or i.get("generic_name") or med["brand_name"],
                "drug_class": i.get("drug_class", "General"),
                "strength_value": i.get("strength_value", ""),
                "strength_unit": i.get("strength_unit", ""),
            }
            for i in ings
        ]
        matched_rule = None
        for rule in timing_data["drug_rules"]:
            for ing in normalized_ings:
                if rule["match_type"] == "generic" and ing["generic"].lower() == rule["match_value"].lower():
                    matched_rule = rule
                    break
                if rule["match_type"] == "class" and ing["drug_class"].lower().startswith(rule["match_value"].lower()):
                    matched_rule = rule
                    break
            if matched_rule:
                break

        morn, noon, night = _parse_frequency(med.get("frequency_pattern", "1+0+0"))
        meal_rel = (med.get("meal_relation") or "after_meal").lower()

        target_slots: list[str] = []
        if matched_rule:
            pref = matched_rule["preferred_slot"]
            second = matched_rule.get("second_slot")
            dose_count = (1 if morn else 0) + (1 if noon else 0) + (1 if night else 0)
            if dose_count <= 1:
                target_slots = [pref]
            elif dose_count == 2:
                target_slots = [pref, second or ("after_dinner_bedtime" if pref != "after_dinner_bedtime" else "with_breakfast")]
            else:
                target_slots = [pref, "midday_after_lunch", second or "after_dinner_bedtime"]
        else:
            if morn:
                if meal_rel == "empty_stomach":
                    target_slots.append("early_morning_empty")
                elif meal_rel == "before_meal":
                    target_slots.append("pre_breakfast")
                else:
                    target_slots.append("with_breakfast")
            if noon:
                target_slots.append("midday_after_lunch")
            if night:
                if meal_rel == "before_meal":
                    target_slots.append("pre_dinner")
                else:
                    target_slots.append("after_dinner_bedtime")
            if not target_slots:
                target_slots = ["with_breakfast"]

        # Deduplicate while preserving order
        target_slots = list(dict.fromkeys(target_slots))
        classes = {i["drug_class"] for i in normalized_ings}
        placed_records.append(
            {
                "med": med,
                "ingredients": normalized_ings,
                "classes": classes,
                "target_slots": target_slots,
                "meal_note": matched_rule["meal_note"] if matched_rule else meal_rel.replace("_", " ").title(),
                "rationale": matched_rule["rationale"]
                if matched_rule
                else "Scheduled according to prescribed frequency and meal relation.",
                "citation": matched_rule["citation"] if matched_rule else "Prescription Instruction",
            }
        )

    # Resolve absorption spacing conflicts using physiological slot hours (preserving dose count!)
    slot_hour = {
        "early_morning_empty": 6.0,
        "pre_breakfast": 7.25,
        "with_breakfast": 8.25,
        "midday_after_lunch": 14.0,
        "pre_dinner": 20.0,
        "after_dinner_bedtime": 22.0,
    }
    candidate_order = [
        "midday_after_lunch",
        "pre_dinner",
        "after_dinner_bedtime",
        "with_breakfast",
        "pre_breakfast",
    ]

    # Build per-record conflict constraints so moving a drug away from one conflict never collides with another
    record_conflicts: dict[int, list[tuple[int, float]]] = {i: [] for i in range(len(placed_records))}
    spacing_notes: list[dict[str, Any]] = []
    seen_notes: set[str] = set()

    # Order conflicts so higher-priority anchors (4h Thyroid/Antibiotic) resolve before 2h supplement-supplement
    ordered_conflicts = sorted(timing_data["spacing_conflicts"], key=lambda c: -float(c["min_gap_hours"]))
    for conflict in ordered_conflicts:
        min_gap = float(conflict["min_gap_hours"])
        idx_a = [i for i, r in enumerate(placed_records) if any(c.lower().startswith(conflict["class_a"].lower()) for c in r["classes"])]
        idx_b = [i for i, r in enumerate(placed_records) if any(c.lower().startswith(conflict["class_b"].lower()) for c in r["classes"])]
        for ia in idx_a:
            for ib in idx_b:
                if ia == ib or placed_records[ia]["med"].get("id") == placed_records[ib]["med"].get("id"):
                    continue
                record_conflicts[ia].append((ib, min_gap))
                record_conflicts[ib].append((ia, min_gap))

    for conflict in ordered_conflicts:
        min_gap = float(conflict["min_gap_hours"])
        idx_a = [i for i, r in enumerate(placed_records) if any(c.lower().startswith(conflict["class_a"].lower()) for c in r["classes"])]
        idx_b = [i for i, r in enumerate(placed_records) if any(c.lower().startswith(conflict["class_b"].lower()) for c in r["classes"])]
        for ia in idx_a:
            for ib in idx_b:
                if ia == ib or placed_records[ia]["med"].get("id") == placed_records[ib]["med"].get("id"):
                    continue
                mover_idx = ib if conflict["class_a"] in {"Thyroid Hormone", "Fluoroquinolone"} else ia
                mover = placed_records[mover_idx]

                new_mover_slots: list[str] = []
                for ms in mover["target_slots"]:
                    violates_any = any(
                        abs(slot_hour[ms] - slot_hour[peer_s]) < gap
                        for peer_idx, gap in record_conflicts[mover_idx]
                        for peer_s in placed_records[peer_idx]["target_slots"]
                    )
                    if not violates_any and ms not in new_mover_slots:
                        new_mover_slots.append(ms)
                        continue
                    chosen = None
                    # 1st priority: satisfies ALL peer min_gap constraints without colliding or duplicating dose slot
                    for cand in candidate_order:
                        if cand in new_mover_slots:
                            continue
                        ok = all(
                            abs(slot_hour[cand] - slot_hour[peer_s]) >= gap
                            for peer_idx, gap in record_conflicts[mover_idx]
                            for peer_s in placed_records[peer_idx]["target_slots"]
                        )
                        if ok:
                            chosen = cand
                            break
                    # 2nd priority: at least non-overlapping slot with all conflicting peers
                    if not chosen:
                        for cand in candidate_order:
                            if cand in new_mover_slots:
                                continue
                            if all(cand not in placed_records[peer_idx]["target_slots"] for peer_idx, _ in record_conflicts[mover_idx]):
                                chosen = cand
                                break
                    new_mover_slots.append(chosen or ms)

                mover["target_slots"] = new_mover_slots
                ra = placed_records[ia]
                rb = placed_records[ib]
                key = f"{conflict['class_a']}|{conflict['class_b']}|{ra['med']['brand_name']}|{rb['med']['brand_name']}"
                if key not in seen_notes:
                    seen_notes.add(key)
                    spacing_notes.append(
                        {
                            "drugs": [ra["med"]["brand_name"], rb["med"]["brand_name"]],
                            "min_gap_hours": conflict["min_gap_hours"],
                            "reason": conflict["reason"],
                            "citation": conflict["citation"],
                        }
                    )

    for rec in placed_records:
        med = rec["med"]
        for slot_id in rec["target_slots"]:
            if slot_id in slot_by_id:
                slot_by_id[slot_id]["items"].append(
                    {
                        "medication_id": med.get("id", med["brand_name"]),
                        "brand_name": med["brand_name"],
                        "strength_label": med.get("strength_label", ""),
                        "ingredients": rec["ingredients"],
                        "meal_note": rec["meal_note"],
                        "rationale": rec["rationale"],
                        "citation": rec["citation"],
                        "formulary_coverage": med.get("formulary_coverage", "curated_verified"),
                    }
                )

    return {
        "slots": slots,
        "spacing_notes": spacing_notes,
        "total_active_medications": len(active_meds),
    }
