import asyncio
from app.services.medex_compare import (
    normalize_generic_molecule,
    compare_resolved_medicines,
    parse_medex_brand_html,
    extract_strength_numbers,
    _brand_names_match,
    _lookup_local_formulary,
    is_safe_fuzzy_brand_match,
    _fuzzy_match_formulary_brand,
)


def test_normalize_generic_molecule_strips_pharmaceutical_salts():
    assert normalize_generic_molecule("Amlodipine Besilate") == "amlodipine"
    assert normalize_generic_molecule("Olmesartan Medoxomil") == "olmesartan"
    assert normalize_generic_molecule("Esomeprazole Magnesium Trihydrate") == "esomeprazole"
    assert normalize_generic_molecule("Metformin Hydrochloride") == "metformin"
    assert normalize_generic_molecule("Acetaminophen") == "paracetamol"


def test_parse_medex_brand_html_extracts_all_fields():
    sample_html = """
    <h1 class="page-heading-1-l brand"> Bizoran
      <small class="h1-subtitle" title="Dosage Form">Tablet</small>
    </h1>
    <div title="Generic Name"><a href="/generics/65"> Amlodipine Besilate + Olmesartan Medoxomil </a></div>
    <div title="Strength"> 5 mg+20 mg </div>
    <div title="Manufactured by"><a href="/companies/14"> Beximco Pharmaceuticals PLC. </a></div>
    <span style="color: #3a5571;"> Unit Price: </span> <span>৳ 13.00</span>
    """
    parsed = parse_medex_brand_html(sample_html, "https://medex.com.bd/brands/3077/bizoran-5-mg-tablet")
    assert parsed["brand_name"] == "Bizoran"
    assert parsed["dosage_form"] == "Tablet"
    assert parsed["normalized_ingredients"] == ["amlodipine", "olmesartan"]
    assert parsed["strength"] == "5 mg+20 mg"
    assert "Beximco" in parsed["manufacturer"]
    assert parsed["unit_price_bdt"] == "৳ 13.00"


def test_compare_exact_equivalent_fdc():
    med_a = {
        "brand_name": "Bizoran",
        "dosage_form": "Tablet",
        "generic_raw": "Amlodipine Besilate + Olmesartan Medoxomil",
        "normalized_ingredients": ["amlodipine", "olmesartan"],
        "strength": "5 mg+20 mg",
        "manufacturer": "Beximco Pharmaceuticals PLC.",
        "unit_price_bdt": "৳ 13.00",
        "source": "MedEx Bangladesh (Live)",
        "source_url": "https://medex.com.bd/brands/3077/bizoran-5-mg-tablet",
        "found": True,
    }
    med_b = {
        "brand_name": "Olmecar A",
        "dosage_form": "Tablet",
        "generic_raw": "Amlodipine + Olmesartan Medoxomil",
        "normalized_ingredients": ["amlodipine", "olmesartan"],
        "strength": "5 mg + 20 mg",
        "manufacturer": "Square Pharmaceuticals PLC.",
        "unit_price_bdt": "৳ 13.00",
        "source": "MedEx Bangladesh (Live)",
        "source_url": "https://medex.com.bd/brands/9999/olmecar-a",
        "found": True,
    }
    res = compare_resolved_medicines(med_a, med_b)
    assert res["verdict"] == "EXACT_EQUIVALENT"
    assert res["is_same_medicine"] is True
    assert res["risk_level"] == "green"


def test_compare_same_generic_different_strength_warns_amber():
    med_a = {
        "brand_name": "Seclo",
        "dosage_form": "Capsule",
        "generic_raw": "Omeprazole",
        "normalized_ingredients": ["omeprazole"],
        "strength": "20 mg",
        "found": True,
    }
    med_b = {
        "brand_name": "Losectil",
        "dosage_form": "Capsule",
        "generic_raw": "Omeprazole",
        "normalized_ingredients": ["omeprazole"],
        "strength": "40 mg",
        "found": True,
    }
    res = compare_resolved_medicines(med_a, med_b)
    assert res["verdict"] == "SAME_GENERIC_DIFFERENT_STRENGTH_OR_FORM"
    assert res["is_same_medicine"] is False
    assert res["risk_level"] == "amber"


def test_compare_missing_fdc_ingredient_flags_red():
    med_a = {
        "brand_name": "Bizoran",
        "dosage_form": "Tablet",
        "generic_raw": "Amlodipine + Olmesartan",
        "normalized_ingredients": ["amlodipine", "olmesartan"],
        "strength": "5 mg+20 mg",
        "found": True,
    }
    med_b = {
        "brand_name": "Amlocard",
        "dosage_form": "Tablet",
        "generic_raw": "Amlodipine",
        "normalized_ingredients": ["amlodipine"],
        "strength": "5 mg",
        "found": True,
    }
    res = compare_resolved_medicines(med_a, med_b)
    assert res["verdict"] == "DIFFERENT_MEDICINE"
    assert res["is_same_medicine"] is False
    assert res["risk_level"] == "red"
    assert "olmesartan" in res["missing_in_pharmacy"]


def test_extract_strength_numbers():
    assert extract_strength_numbers("5 mg+20 mg") == [5.0, 20.0]
    assert extract_strength_numbers("Bizoran 5/20") == [5.0, 20.0]
    assert extract_strength_numbers("Seclo 20mg") == [20.0]


def test_brand_names_match_prevents_fdc_modifier_drop_or_addition():
    # Must NOT accept single-ingredient "Olmecar" when user requested FDC "Olmecar A"
    assert _brand_names_match("Olmecar A", "Olmecar") is False
    assert _brand_names_match("Olmecar A", "Olmecar Plus") is False
    assert _brand_names_match("Napa Extra", "Napa") is False
    # Must NOT silently accept FDC variant when user requested single-ingredient brand
    assert _brand_names_match("Napa", "Napa Extra") is False
    assert _brand_names_match("Olmecar", "Olmecar Plus") is False
    # Valid matches
    assert _brand_names_match("Napa Extra", "Napa Extra") is True
    assert _brand_names_match("Seclo", "Seclo") is True
    assert _brand_names_match("Amlosart", "Amlosartan") is True


def test_local_formulary_fallback_resolves_fdc_brand():
    hit = _lookup_local_formulary("Bizoran 5/20")
    assert hit is not None
    assert hit["found"] is True
    assert set(hit["normalized_ingredients"]) == {"amlodipine", "olmesartan"}
    assert hit["source"] == "MedTrust Curated Formulary"


def test_compare_api_endpoint_validation():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    resp = client.post("/api/compare/medicines", json={"prescribed_medicine": "", "pharmacy_medicine": "Seclo 20"})
    assert resp.status_code in (400, 422)


def test_fuzzy_typo_correction_handles_1_2_letter_typos_safely():
    # Phonetic & 1-2 letter typos should match cleanly
    assert is_safe_fuzzy_brand_match("Seklo", "Seclo")[0] is True
    assert is_safe_fuzzy_brand_match("Secloo", "Seclo")[0] is True
    assert is_safe_fuzzy_brand_match("Losactil", "Losectil")[0] is True
    assert is_safe_fuzzy_brand_match("Bizaran", "Bizoran")[0] is True
    assert is_safe_fuzzy_brand_match("Amlokard", "Amlocard")[0] is True
    assert is_safe_fuzzy_brand_match("Olmevs AM", "Olmevas AM")[0] is True
    assert is_safe_fuzzy_brand_match("Nappa Extra", "Napa Extra")[0] is True

    # Clinical safety locks: NEVER cross FDC modifiers or unrelated look-alike drugs!
    assert is_safe_fuzzy_brand_match("Napa", "Napa Extra")[0] is False
    assert is_safe_fuzzy_brand_match("Olmecar A", "Olmecar")[0] is False
    assert is_safe_fuzzy_brand_match("Seclo", "Sergel")[0] is False

    # Formulary typo match returns corrected query & sets corrected_from
    corrected_q, hit = _fuzzy_match_formulary_brand("Seklo 20")
    assert corrected_q == "Seclo 20"
    assert hit is not None
    assert hit["normalized_ingredients"] == ["omeprazole"]
    assert hit["corrected_from"] == "Seklo"


def test_compare_same_therapeutic_class_different_generic_highlights_shared_purpose():
    # Remmo 20 (Rabeprazole) vs Seclo 20 (Omeprazole): different generics, BOTH gastric PPIs!
    med_a = {
        "brand_name": "Remmo",
        "dosage_form": "Tablet",
        "generic_raw": "Rabeprazole Sodium",
        "normalized_ingredients": ["rabeprazole"],
        "strength": "20 mg",
        "found": True,
    }
    med_b = {
        "brand_name": "Seclo",
        "dosage_form": "Capsule",
        "generic_raw": "Omeprazole",
        "normalized_ingredients": ["omeprazole"],
        "strength": "20 mg",
        "found": True,
    }
    res = compare_resolved_medicines(med_a, med_b)
    assert res["verdict"] == "DIFFERENT_MEDICINE"
    assert res["is_same_medicine"] is False
    assert res["risk_level"] == "amber"
    sim = res["therapeutic_similarity"]
    assert sim["same_purpose"] is True
    assert sim["same_drug_class"] is True
    assert "গ্যাস্ট্রিক" in sim["similarity_note_bn"]
    assert "gastric" in sim["similarity_note_en"].lower()
    assert "গ্যাস্ট্রিক" in res["headline_bn"]
