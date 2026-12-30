from app.services.formulary import FormularyResolver
from app.services.clinical_rules import (
    scan_emergency_red_flags,
    run_deterministic_audit,
)
from app.services.scheduler import build_peak_schedule


def test_fdc_hidden_duplicate_ingredient_detected():
    resolver = FormularyResolver()
    bizoran = resolver.resolve_brand("Bizoran")
    assert bizoran.formulary_coverage == "curated_verified"
    generics = {i["generic"].lower() for i in bizoran.ingredients}
    assert generics == {"amlodipine", "olmesartan"}

    patient = {
        "id": "p1",
        "age": 62,
        "sex": "male",
        "is_pregnant": False,
        "is_lactating": False,
        "allergies": [],
        "chronic_conditions": ["Hypertension"],
    }
    active_meds = [
        {
            "id": "m1",
            "brand_name": "Bizoran",
            "strength_label": "5/20mg",
            "status": "active",
            "verified": True,
            "ingredients": bizoran.ingredients,
        },
        {
            "id": "m2",
            "brand_name": "Amlocard",
            "strength_label": "5mg",
            "status": "active",
            "verified": True,
            "ingredients": resolver.resolve_brand("Amlocard").ingredients,
        },
    ]
    audit = run_deterministic_audit(patient, active_meds, [], [])
    dup_titles = " ".join(f["title"] for f in audit["duplicate_ingredients"]).lower()
    assert "amlodipine" in dup_titles
    assert audit["overall_risk"] == "red"


def test_drug_drug_and_drug_lab_conflicts():
    resolver = FormularyResolver()
    patient = {
        "id": "p1",
        "age": 62,
        "sex": "male",
        "is_pregnant": False,
        "is_lactating": False,
        "allergies": ["Penicillin"],
        "chronic_conditions": ["CKD Stage 3a"],
    }
    active_meds = [
        {
            "id": "m1",
            "brand_name": "Seclo",
            "strength_label": "20mg",
            "status": "active",
            "verified": True,
            "ingredients": resolver.resolve_brand("Seclo").ingredients,
        },
        {
            "id": "m2",
            "brand_name": "Clopid",
            "strength_label": "75mg",
            "status": "active",
            "verified": True,
            "ingredients": resolver.resolve_brand("Clopid").ingredients,
        },
        {
            "id": "m3",
            "brand_name": "Voltalin",
            "strength_label": "50mg",
            "status": "active",
            "verified": True,
            "ingredients": resolver.resolve_brand("Voltalin").ingredients,
        },
    ]
    latest_labs = [
        {"canonical_code": "CREATININE", "test_name": "Serum Creatinine", "value_numeric": 2.1, "unit": "mg/dL", "measured_date": "2026-12-22"}
    ]
    audit = run_deterministic_audit(patient, active_meds, latest_labs, [])
    ddi_ids = {f["rule_id"] for f in audit["drug_drug_interactions"]}
    assert "ddi-ppi-clopidogrel" in ddi_ids
    lab_ids = {f["rule_id"] for f in audit["drug_lab_contraindications"]}
    assert "dl-nsaid-creatinine" in lab_ids
    assert len(audit["doctor_questions"]) >= 2


def test_historical_meds_excluded_from_active_audit_and_schedule():
    resolver = FormularyResolver()
    patient = {"id": "p1", "age": 40, "sex": "male", "is_pregnant": False, "is_lactating": False, "allergies": [], "chronic_conditions": []}
    meds = [
        {
            "id": "m_hist",
            "brand_name": "Voltalin",
            "strength_label": "50mg",
            "frequency_pattern": "1+0+1",
            "status": "historical",
            "verified": True,
            "ingredients": resolver.resolve_brand("Voltalin").ingredients,
        },
        {
            "id": "m_act",
            "brand_name": "Napa",
            "strength_label": "500mg",
            "frequency_pattern": "1+0+0",
            "status": "active",
            "verified": True,
            "ingredients": resolver.resolve_brand("Napa").ingredients,
        },
    ]
    latest_labs = [{"canonical_code": "CREATININE", "test_name": "Creatinine", "value_numeric": 2.2, "unit": "mg/dL", "measured_date": "2026-12-20"}]
    audit = run_deterministic_audit(patient, meds, latest_labs, [])
    assert audit["drug_lab_contraindications"] == []
    schedule = build_peak_schedule(meds)
    scheduled_brands = [item["brand_name"] for slot in schedule["slots"] for item in slot["items"]]
    assert "Voltalin" not in scheduled_brands
    assert "Napa" in scheduled_brands


def test_pregnancy_and_pediatric_safety_gates():
    resolver = FormularyResolver()
    pregnant_patient = {
        "id": "p_preg",
        "age": 29,
        "sex": "female",
        "is_pregnant": True,
        "is_lactating": False,
        "allergies": [],
        "chronic_conditions": ["Hypertension"],
    }
    meds = [
        {
            "id": "m1",
            "brand_name": "Bizoran",
            "strength_label": "5/20mg",
            "status": "active",
            "verified": True,
            "ingredients": resolver.resolve_brand("Bizoran").ingredients,
        }
    ]
    audit = run_deterministic_audit(pregnant_patient, meds, [], [])
    assert any("pregnancy" in g["title"].lower() for g in audit["population_gates"])
    assert audit["overall_risk"] == "red"

    child_patient = {
        "id": "p_child",
        "age": 8,
        "sex": "male",
        "is_pregnant": False,
        "is_lactating": False,
        "allergies": [],
        "chronic_conditions": [],
    }
    child_meds = [
        {
            "id": "m2",
            "brand_name": "Ciprocin",
            "strength_label": "250mg",
            "status": "active",
            "verified": True,
            "ingredients": resolver.resolve_brand("Ciprocin").ingredients,
        }
    ]
    child_audit = run_deterministic_audit(child_patient, child_meds, [], [])
    assert any("pediatric" in g["title"].lower() for g in child_audit["population_gates"])


def test_emergency_red_flag_scanner():
    res1 = scan_emergency_red_flags("আমার আব্বুর হঠাৎ বুকে ব্যথা এবং শ্বাসকষ্ট হচ্ছে", None, None)
    assert res1["triggered"] is True
    assert len(res1["triggers"]) >= 1

    res2 = scan_emergency_red_flags("Routine check", {"bp_sys": 190, "bp_dia": 125}, None)
    assert res2["triggered"] is True

    res3 = scan_emergency_red_flags("Lab check", None, [{"canonical_code": "FBS", "value_numeric": 48}])
    assert res3["triggered"] is True

    res_ok = scan_emergency_red_flags("When should I take Seclo?", {"bp_sys": 122, "bp_dia": 78}, None)
    assert res_ok["triggered"] is False


def test_peak_scheduler_spaces_iron_and_calcium():
    resolver = FormularyResolver()
    active_meds = [
        {"id": "m1", "brand_name": "Thyrox", "strength_label": "50mcg", "frequency_pattern": "1+0+0", "meal_relation": "empty_stomach", "status": "active", "verified": True, "ingredients": resolver.resolve_brand("Thyrox").ingredients},
        {"id": "m2", "brand_name": "Seclo", "strength_label": "20mg", "frequency_pattern": "1+0+0", "meal_relation": "before_meal", "status": "active", "verified": True, "ingredients": resolver.resolve_brand("Seclo").ingredients},
        {"id": "m3", "brand_name": "Coralcal-D", "strength_label": "500mg", "frequency_pattern": "1+0+0", "meal_relation": "after_meal", "status": "active", "verified": True, "ingredients": resolver.resolve_brand("Coralcal-D").ingredients},
        {"id": "m4", "brand_name": "Ferix", "strength_label": "150mg", "frequency_pattern": "1+0+0", "meal_relation": "after_meal", "status": "active", "verified": True, "ingredients": resolver.resolve_brand("Ferix").ingredients},
        {"id": "m5", "brand_name": "Atova", "strength_label": "20mg", "frequency_pattern": "0+0+1", "meal_relation": "bedtime", "status": "active", "verified": True, "ingredients": resolver.resolve_brand("Atova").ingredients},
    ]
    schedule = build_peak_schedule(active_meds)
    slot_map = {s["id"]: [i["brand_name"] for i in s["items"]] for s in schedule["slots"]}
    assert "Thyrox" in slot_map["early_morning_empty"]
    assert "Seclo" in slot_map["pre_breakfast"]
    assert "Atova" in slot_map["after_dinner_bedtime"]
    # Calcium & Iron must NOT land in the same slot
    for slot_items in slot_map.values():
        assert not ("Coralcal-D" in slot_items and "Ferix" in slot_items)
    assert len(schedule["spacing_notes"]) >= 1
