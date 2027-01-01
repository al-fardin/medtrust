from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock, patch
from app.db import init_db
from app.services.medex_catalog import MedExLocalCatalog, get_medex_catalog
from app.services.medex_compare import compare_two_medicines, resolve_medicine_6tier


def test_local_medex_catalog_loaded_and_fast():
    cat = get_medex_catalog()
    st = cat.stats()
    assert st["catalog_ready"] is True
    assert st["total_catalog_entries"] >= 20000
    assert st["unique_brand_names"] >= 5000

    # Benchmark exact + typo compare with network & LLM completely blocked ($0 cost proof!)
    t0 = time.perf_counter()
    with (
        patch("app.services.medex_compare._lookup_medex_live", new=AsyncMock(side_effect=AssertionError("Should NOT hit live HTTP!"))),
        patch("app.services.medex_compare._disambiguate_spelling_with_cheap_llm", side_effect=AssertionError("Should NOT call LLM!")),
    ):
        res_exact = asyncio.run(compare_two_medicines("Bizoran 5/20", "Olmevas AM 5/20"))
        res_typo = asyncio.run(compare_two_medicines("Seklo 20", "Losactil 20"))
        res_fdc_typo = asyncio.run(compare_two_medicines("Bizoran 5/20", "Olmevs AM 5/20"))
    elapsed_ms = (time.perf_counter() - t0) * 1000

    assert res_exact["verdict"] == "EXACT_EQUIVALENT"
    assert "Local Catalog" in res_exact["prescribed"]["source"]
    assert res_exact["prescribed"]["unit_price_bdt"].startswith("৳")

    assert res_typo["verdict"] == "EXACT_EQUIVALENT"
    assert res_typo["prescribed"]["brand_name"].lower() == "seclo"
    assert res_typo["prescribed"]["corrected_from"].lower() == "seklo"
    assert res_typo["pharmacy"]["brand_name"].lower() == "losectil"

    assert res_fdc_typo["verdict"] == "EXACT_EQUIVALENT"
    assert res_fdc_typo["pharmacy"]["brand_name"].lower() == "olmevas am"
    assert elapsed_ms < 500.0, f"Expected ultra-fast local compare (<500ms for 3 pairs), took {elapsed_ms:.1f}ms"


def test_local_catalog_write_through_cache_persists(tmp_path):
    conn = init_db(tmp_path / "cache_test.db")
    try:
        fresh = MedExLocalCatalog()
        assert fresh.lookup_exact("SuperNewMedX", "SuperNewMedX 10") is None
        fresh.upsert_live_hit(
            conn,
            {
                "brand_name": "SuperNewMedX",
                "dosage_form": "Tablet",
                "strength": "10 mg",
                "generic_raw": "Atorvastatin Calcium",
                "manufacturer": "Test Pharma Ltd.",
                "unit_price_bdt": "৳ 12.00",
                "source_url": "https://medex.com.bd/brands/99999/supernewmedx-10mg",
            },
        )
        # Fresh catalog instance reloads from SQLite cache cleanly
        reloaded = MedExLocalCatalog()
        reloaded.sync_from_db_cache(conn)
        hit = reloaded.lookup_exact("SuperNewMedX", "SuperNewMedX 10")
        assert hit is not None
        assert hit["generic_raw"] == "Atorvastatin Calcium"
        assert hit["unit_price_bdt"] == "৳ 12.00"
    finally:
        conn.close()


def test_cheap_spell_helper_grounds_bangla_script_to_local_catalog():
    with (
        patch("app.services.medex_compare._lookup_medex_live", new=AsyncMock(return_value=None)),
        patch("app.services.medex_compare._disambiguate_spelling_with_cheap_llm", return_value="Bizoran") as mock_spell,
    ):
        res = asyncio.run(resolve_medicine_6tier("বিজোরান 5/20"))
        assert mock_spell.called
        assert res["found"] is True
        assert res["brand_name"].lower() == "bizoran"
        assert "amlodipine" in res["normalized_ingredients"]
        assert "olmesartan" in res["normalized_ingredients"]
        assert "Local Catalog" in res["source"]


def test_catalog_rag_finds_beximco_equivalent_for_seclo_including_bangla_stt():
    cat = get_medex_catalog()
    # Both "বেক্সিমকোর" and speech-to-text phonetic "ম্যাক্সিমকোরে" must map to Beximco!
    ctx1 = cat.build_catalog_rag_context("সেকলো ২০ স্কয়ার কোম্পানির, বেক্সিমকোর কোন ট্যাবলেট আছে?")
    ctx2 = cat.build_catalog_rag_context("সেকলো তো স্কয়ার কোম্পানির, সেকলোর মতো ম্যাক্সিমকোরে কোন ট্যাবলেট আছে?")
    for ctx in (ctx1, ctx2):
        assert "Omeprazole" in ctx
        assert "Beximco Pharmaceuticals" in ctx
        assert ("Opton" in ctx) or ("Proceptin" in ctx)
        assert "20 mg" in ctx


def test_doctor_search_intent_and_department_head_ranking():
    from app.services.doctor_search import detect_doctor_query, parse_doctorbangladesh_html

    intent = detect_doctor_query("মেডিসিন স্পেশালিস্ট ময়মনসিংহ বিভাগে সেরা পাঁচজনের নাম বলো")
    assert intent is not None
    assert intent["specialty_slug"] == "medicine-specialist"
    assert intent["city_slug"] == "mymensingh"

    sample_html = """
    <h3>Dr. Junior One</h3>
    <ul><li>MBBS</li><li>Medicine Specialist</li><li>Consultant</li><li>Local Clinic</li></ul> (10)
    <h3>Prof. Dr. Senior Head</h3>
    <ul><li>MBBS, FCPS (Medicine), MD</li><li>Medicine Specialist</li><li>Professor &amp; Head, Department of Medicine</li><li>Mymensingh Medical College &amp; Hospital</li></ul> (90)
    <h3>Dr. Assoc Two</h3>
    <ul><li>MBBS, MD (Medicine)</li><li>Medicine Specialist</li><li>Associate Professor, Department of Medicine</li><li>Mymensingh Medical College &amp; Hospital</li></ul> (40)
    """
    ranked = parse_doctorbangladesh_html(sample_html, "https://www.doctorbangladesh.com/medicine-specialist-mymensingh/")
    assert len(ranked) == 3
    assert ranked[0]["name"] == "Prof. Dr. Senior Head"
    assert ranked[1]["name"] == "Dr. Assoc Two"
    assert ranked[2]["name"] == "Dr. Junior One"
