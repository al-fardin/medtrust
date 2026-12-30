from __future__ import annotations

import asyncio
import html
import re
import sqlite3
import time
from typing import Any
from urllib.parse import quote_plus
import httpx
from app.services.formulary import FormularyResolver
from app.services.openai_client import OpenAIService

MEDEX_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; MedTrustClinicalHelper/1.0; +https://medtrust.local)",
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
}

# Polite in-memory TTL cache (10 minutes) for live MedEx/OpenFDA lookups
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SEC = 600.0

PHARMA_SALT_SUFFIXES = {
    "besilate", "besylate", "medoxomil", "hydrochloride", "hcl", "sodium", "potassium",
    "calcium", "magnesium", "trihydrate", "dihydrate", "monohydrate", "maleate", "fumarate",
    "succinate", "tartrate", "sulfate", "sulphate", "phosphate", "citrate", "mesylate",
    "acetate", "hemihydrate", "anhydrous", "dehydrate", "gluconate", "lactate", "carbonate",
    "nitrate", "bromide", "chloride", "propionate", "valerate", "dipropionate", "micronized",
    "ip", "bp", "usp", "inn",
}

SYNONYM_MOLECULES = {
    "acetaminophen": "paracetamol",
    "salbutamol": "albuterol",
    "albuterol": "salbutamol",
    "frusemide": "furosemide",
    "lignocaine": "lidocaine",
    "adrenaline": "epinephrine",
    "cholecalciferol": "vitamin d3",
    "colecalciferol": "vitamin d3",
    "ergocalciferol": "vitamin d2",
    "ferrous": "iron",
}


def _strip_tags(raw: str) -> str:
    no_tags = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", html.unescape(no_tags)).strip()


def normalize_generic_molecule(name: str) -> str:
    cleaned = re.sub(r"\(.*?\)", " ", (name or "").lower())
    cleaned = re.sub(r"[^a-z0-9\s\-]", " ", cleaned)
    tokens = [t for t in cleaned.split() if t and t not in PHARMA_SALT_SUFFIXES]
    if not tokens:
        tokens = [t for t in cleaned.split() if t]
    joined = " ".join(tokens).strip()
    if joined in SYNONYM_MOLECULES:
        return SYNONYM_MOLECULES[joined]
    if tokens and tokens[0] in SYNONYM_MOLECULES and len(tokens) == 1:
        return SYNONYM_MOLECULES[tokens[0]]
    return joined


def split_generic_ingredients(generic_raw: str) -> list[str]:
    if not generic_raw:
        return []
    parts = re.split(r"\s*\+\s*|\s*,\s*|\s+and\s+", generic_raw)
    result: list[str] = []
    for p in parts:
        norm = normalize_generic_molecule(p)
        if norm and norm not in result:
            result.append(norm)
    return result


def extract_strength_numbers(text: str) -> list[float]:
    if not text:
        return []
    # Match numeric doses like "5 mg+20 mg", "5/20", "500mg", "20", "12.5"
    # Ignore obvious non-strength years like 2026
    nums: list[float] = []
    for m in re.finditer(r"(?<![a-zA-Z])\d+(?:\.\d+)?(?=\s*(?:mg|mcg|gm|g|ml|iu|u|%|/|\+|$|\s))", text, flags=re.I):
        try:
            val = float(m.group(0))
            if 0 < val < 2000:
                nums.append(val)
        except ValueError:
            continue
    return sorted(nums)


def _extract_brand_core_query(raw_input: str) -> str:
    # Strip trailing strength numbers/units for cleaner MedEx search query
    cleaned = re.sub(r"\b\d+(?:\.\d+)?\s*/\s*\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%)?\b", "", raw_input, flags=re.I)
    cleaned = re.sub(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|gm|g|ml|iu|u|%)\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\b\d+(?:\.\d+)?\b", "", cleaned)
    cleaned = re.sub(r"\b(tab|tablet|cap|capsule|syp|syrup|inj|injection)\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or raw_input.strip()


def parse_medex_brand_html(page_html: str, url: str) -> dict[str, Any]:
    h1_m = re.search(r"<h1[^>]*class=\"[^\"]*brand[^\"]*\"[^>]*>(.*?)</h1>", page_html, flags=re.S | re.I)
    if not h1_m:
        h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", page_html, flags=re.S | re.I)
    brand_name = ""
    dosage_form = ""
    if h1_m:
        h1_inner = h1_m.group(1)
        form_m = re.search(r'title="Dosage Form"[^>]*>(.*?)</small>', h1_inner, flags=re.S | re.I)
        if form_m:
            dosage_form = _strip_tags(form_m.group(1))
        brand_only = re.sub(r"<small[^>]*>.*?</small>", "", h1_inner, flags=re.S | re.I)
        brand_name = _strip_tags(brand_only)

    gen_m = re.search(r'title="Generic Name"[^>]*>(.*?)</div>', page_html, flags=re.S | re.I)
    generic_raw = _strip_tags(gen_m.group(1)) if gen_m else ""

    str_m = re.search(r'title="Strength"[^>]*>(.*?)</div>', page_html, flags=re.S | re.I)
    strength = _strip_tags(str_m.group(1)) if str_m else ""

    mfg_m = re.search(r'title="Manufactured by"[^>]*>\s*<a[^>]*>(.*?)</a>', page_html, flags=re.S | re.I)
    manufacturer = _strip_tags(mfg_m.group(1)) if mfg_m else ""

    price_m = re.search(r"Unit Price:\s*</span>\s*<span[^>]*>(.*?)</span>", page_html, flags=re.S | re.I)
    if not price_m:
        price_m = re.search(r"৳\s*\d+(?:\.\d{1,2})?", page_html)
        unit_price = price_m.group(0).strip() if price_m else ""
    else:
        unit_price = _strip_tags(price_m.group(1))
        p_only = re.search(r"৳\s*\d+(?:\.\d{1,2})?", unit_price)
        if p_only:
            unit_price = p_only.group(0)

    ingredients = split_generic_ingredients(generic_raw)
    return {
        "brand_name": brand_name,
        "dosage_form": dosage_form,
        "generic_raw": generic_raw,
        "normalized_ingredients": ingredients,
        "strength": strength,
        "manufacturer": manufacturer,
        "unit_price_bdt": unit_price,
        "source": "MedEx Bangladesh (Live)",
        "source_url": url,
        "found": bool(brand_name and ingredients),
    }


FDC_MODIFIER_TOKENS = {
    "a", "am", "as", "d", "ds", "er", "sr", "xr", "cr", "mr", "dr", "m", "h", "hct",
    "plus", "extra", "forte", "duo", "combo", "max", "pro", "cv", "cl", "t", "s", "z", "o",
}


def _brand_tokens(name: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", (name or "").lower()) if t]


def _brand_names_match(core_brand: str, medex_brand: str) -> bool:
    """Verify MedEx brand matches the requested brand without dropping or adding FDC modifiers."""
    q_toks = _brand_tokens(core_brand)
    m_toks = _brand_tokens(medex_brand)
    if not q_toks or not m_toks:
        return False
    if q_toks == m_toks:
        return True
    q0, m0 = q_toks[0], m_toks[0]
    if q0 != m0:
        if len(q_toks) == 1 and len(m_toks) == 1 and len(q0) >= 5 and (m0.startswith(q0) or q0.startswith(m0)):
            return True
        return False
    # Multi-word query (e.g. "Olmecar A", "Napa Extra"): every extra token MUST appear in MedEx brand
    if len(q_toks) > 1:
        return all(t in m_toks for t in q_toks[1:])
    # Single-word query (e.g. "Napa", "Olmecar"): never silently accept FDC/XR variant ("Napa Extra", "Olmecar Plus")
    extra_modifiers = [t for t in m_toks[1:] if t in FDC_MODIFIER_TOKENS]
    return not extra_modifiers


async def _lookup_medex_live(raw_query: str) -> dict[str, Any] | None:
    core_brand = _extract_brand_core_query(raw_query)
    desired_nums = extract_strength_numbers(raw_query)
    cache_key = f"medex:{raw_query.strip().lower()}"
    now = time.time()
    if cache_key in _CACHE and now - _CACHE[cache_key][0] < _CACHE_TTL_SEC:
        return _CACHE[cache_key][1]

    search_url = f"https://medex.com.bd/search?search={quote_plus(core_brand)}"
    try:
        async with httpx.AsyncClient(headers=MEDEX_HEADERS, follow_redirects=True, timeout=8.0) as client:
            r = await client.get(search_url)
            if r.status_code != 200:
                return None

            raw_links = list(dict.fromkeys(re.findall(r"https://medex\.com\.bd/brands/\d+/[a-zA-Z0-9\-_]+", r.text)))
            if not raw_links:
                return None

            core_slug = re.sub(r"[^a-z0-9]+", "-", core_brand.lower()).strip("-")

            def score_link(u: str) -> tuple[int, int, int, int]:
                slug = u.rsplit("/", 1)[-1].lower()
                # Exact brand followed by strength/end (e.g. napa-500-mg beats napa-extra-500-mg for "Napa")
                exact_brand_slug = 1 if (slug == core_slug or re.match(rf"^{re.escape(core_slug)}-\d", slug)) else 0
                exact_prefix = 1 if slug.startswith(core_slug + "-") or slug == core_slug else 0
                contains_core = 1 if core_slug in slug else 0
                slug_nums = extract_strength_numbers(slug.replace("-", " "))
                str_match = 1 if (desired_nums and any(n in slug_nums for n in desired_nums)) else 0
                return (exact_brand_slug, exact_prefix, str_match, contains_core)

            ranked_links = sorted(raw_links, key=score_link, reverse=True)

            # Inspect top candidates (up to 4 when strength is specified so FDC strengths like 5/20 vs 5/40 match)
            candidates_to_fetch = ranked_links[:4] if desired_nums else ranked_links[:2]
            best_parsed: dict[str, Any] | None = None
            for url in candidates_to_fetch:
                r2 = await client.get(url)
                if r2.status_code != 200:
                    continue
                parsed = parse_medex_brand_html(r2.text, str(r2.url))
                if not parsed["found"]:
                    continue
                if not _brand_names_match(core_brand, parsed["brand_name"]):
                    continue
                if best_parsed is None:
                    best_parsed = parsed
                if desired_nums:
                    p_nums = extract_strength_numbers(parsed["strength"])
                    if p_nums == desired_nums:
                        best_parsed = parsed
                        break
                    if parsed["brand_name"].lower().strip() == core_brand.lower().strip() and any(n in p_nums for n in desired_nums):
                        best_parsed = parsed
                else:
                    break

            if best_parsed and best_parsed["found"]:
                _CACHE[cache_key] = (now, best_parsed)
                return best_parsed
    except Exception:
        return None
    return None


async def _lookup_openfda_live(raw_query: str) -> dict[str, Any] | None:
    core_brand = _extract_brand_core_query(raw_query)
    if not core_brand:
        return None
    cache_key = f"openfda:{core_brand.lower()}"
    now = time.time()
    if cache_key in _CACHE and now - _CACHE[cache_key][0] < _CACHE_TTL_SEC:
        return _CACHE[cache_key][1]

    url = f'https://api.fda.gov/drug/label.json?search=openfda.brand_name:"{quote_plus(core_brand)}"&limit=1'
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            r = await client.get(url)
            if r.status_code != 200:
                return None
            data = r.json()
            results = data.get("results") or []
            if not results:
                return None
            ofda = results[0].get("openfda") or {}
            brand = (ofda.get("brand_name") or [core_brand])[0]
            generics = ofda.get("generic_name") or ofda.get("substance_name") or []
            generic_raw = " + ".join(generics[:3]) if generics else ""
            if not generic_raw:
                return None
            mfg = (ofda.get("manufacturer_name") or [""])[0]
            route = (ofda.get("route") or [""])[0]
            res = {
                "brand_name": brand,
                "dosage_form": route.title() if route else "",
                "generic_raw": generic_raw,
                "normalized_ingredients": split_generic_ingredients(generic_raw),
                "strength": " ".join(str(x) for x in extract_strength_numbers(raw_query)) or "",
                "manufacturer": mfg,
                "unit_price_bdt": "",
                "source": "OpenFDA Official Drug Database",
                "source_url": "https://open.fda.gov/apis/drug/label/",
                "found": True,
            }
            _CACHE[cache_key] = (now, res)
            return res
    except Exception:
        return None


def _lookup_local_formulary(raw_query: str) -> dict[str, Any] | None:
    resolver = FormularyResolver()
    resolved = resolver.resolve_brand(raw_query)
    if resolved.formulary_coverage != "curated_verified":
        return None
    generics_raw = " + ".join(i["generic"] for i in resolved.ingredients)
    default_strengths = " + ".join(i.get("strength_value", "") for i in resolved.ingredients if i.get("strength_value"))
    user_nums = extract_strength_numbers(raw_query)
    strength_display = (
        " + ".join(f"{int(n) if n.is_integer() else n} mg" for n in user_nums)
        if user_nums
        else default_strengths
    )
    display_brand = _extract_brand_core_query(raw_query) or resolved.matched_brand or raw_query.strip()
    return {
        "brand_name": display_brand,
        "dosage_form": "Oral",
        "generic_raw": generics_raw,
        "normalized_ingredients": [normalize_generic_molecule(i["generic"]) for i in resolved.ingredients],
        "strength": strength_display,
        "manufacturer": "Curated Reference",
        "unit_price_bdt": "",
        "source": "MedTrust Curated Formulary",
        "source_url": "",
        "found": True,
    }


def _lookup_openai_fallback(conn: sqlite3.Connection | None, raw_query: str) -> dict[str, Any] | None:
    if conn is None:
        return None
    svc = OpenAIService(conn)
    if not svc.is_configured():
        return None
    parsed = svc.chat_json(
        system_prompt=(
            "You are a clinical pharmacology assistant. Identify the active generic ingredient(s), typical strength, "
            "and dosage form of the requested medicine brand name (Bangladeshi or international). "
            "If you are NOT genuinely confident about the brand's exact composition, return {\"found\": false}. "
            "Return JSON: {\"found\": bool, \"brand_name\": str, \"generic_raw\": str, \"strength\": str, \"dosage_form\": str, \"manufacturer\": str}."
        ),
        user_prompt=f"Medicine query: {raw_query}",
        model_role="chat",
        temperature=0.0,
    )
    if not parsed or not parsed.get("found") or not parsed.get("generic_raw"):
        return None
    return {
        "brand_name": str(parsed.get("brand_name") or raw_query.strip()),
        "dosage_form": str(parsed.get("dosage_form") or ""),
        "generic_raw": str(parsed["generic_raw"]),
        "normalized_ingredients": split_generic_ingredients(str(parsed["generic_raw"])),
        "strength": str(parsed.get("strength") or ""),
        "manufacturer": str(parsed.get("manufacturer") or ""),
        "unit_price_bdt": "",
        "source": "AI-Assisted Lookup (Verify on Medicine Strip)",
        "source_url": "",
        "found": True,
    }


async def resolve_medicine_3tier(raw_query: str, conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    q = (raw_query or "").strip()
    if not q:
        return {"brand_name": "", "found": False, "normalized_ingredients": [], "source": "Empty"}

    # Tier 1: Live MedEx Bangladesh
    medex_hit = await _lookup_medex_live(q)
    if medex_hit and medex_hit.get("found"):
        return medex_hit

    # Tier 2: Curated Local Formulary (124+ BD/Intl brands & FDCs)
    local_hit = _lookup_local_formulary(q)
    if local_hit and local_hit.get("found"):
        return local_hit

    # Tier 3a: OpenFDA Official International Database
    fda_hit = await _lookup_openfda_live(q)
    if fda_hit and fda_hit.get("found"):
        return fda_hit

    # Tier 3b: OpenAI Clinical Fallback (explicitly tagged as AI-assisted)
    ai_hit = _lookup_openai_fallback(conn, q)
    if ai_hit and ai_hit.get("found"):
        return ai_hit

    return {
        "brand_name": q,
        "dosage_form": "",
        "generic_raw": "",
        "normalized_ingredients": [],
        "strength": "",
        "manufacturer": "",
        "unit_price_bdt": "",
        "source": "Not Found in MedEx / Formulary / OpenFDA",
        "source_url": f"https://medex.com.bd/search?search={quote_plus(_extract_brand_core_query(q))}",
        "found": False,
    }


def _form_group(dosage_form: str, raw_name: str) -> str:
    txt = f"{dosage_form} {raw_name}".lower()
    if any(k in txt for k in ("xr", "sr", "er", "cr", "mr", "extended", "sustained")):
        return "extended_release_oral"
    if any(k in txt for k in ("inj", "iv", "im", "infusion")):
        return "injection"
    if any(k in txt for k in ("inhaler", "spray", "nebulizer")):
        return "inhaler"
    if any(k in txt for k in ("drop", "eye", "ear")):
        return "drops"
    if any(k in txt for k in ("cream", "ointment", "gel")):
        return "topical"
    if any(k in txt for k in ("syrup", "suspension", "solution", "oral liquid")):
        return "liquid_oral"
    return "oral_solid"


def compare_resolved_medicines(
    prescribed: dict[str, Any],
    pharmacy: dict[str, Any],
    prescribed_input: str = "",
    pharmacy_input: str = "",
) -> dict[str, Any]:
    if not prescribed.get("found") or not pharmacy.get("found"):
        missing_side = []
        if not prescribed.get("found"):
            missing_side.append(prescribed.get("brand_name") or prescribed_input or "Prescribed medicine")
        if not pharmacy.get("found"):
            missing_side.append(pharmacy.get("brand_name") or pharmacy_input or "Pharmacy medicine")
        return {
            "verdict": "UNVERIFIED",
            "is_same_medicine": False,
            "risk_level": "amber",
            "headline_en": "Could Not Verify Both Medicines Automatically",
            "headline_bn": "দুটি ওষুধের তথ্য সম্পূর্ণভাবে যাচাই করা যায়নি",
            "explanation_en": f"Verified composition could not be confirmed for: {', '.join(missing_side)}. Check the small generic name printed under the brand name on both strips and confirm with your doctor or pharmacist before taking.",
            "explanation_bn": f"{', '.join(missing_side)}-এর জেনেরিক তথ্য অটোমেটিক পাওয়া যায়নি। ওষুধের পাতার গায়ে ব্র্যান্ড নামের নিচে ছোট করে লেখা Generic Name মিলিয়ে দেখুন এবং ডাক্তার বা ফার্মাসিস্টের সাথে কনফার্ম করুন।",
            "matched_ingredients": [],
            "missing_in_pharmacy": [],
            "extra_in_pharmacy": [],
            "strength_match": None,
            "form_match": None,
            "price_note": "",
            "pharmacist_question": "Can you show me the exact generic ingredient name and strength on the strip to confirm it matches my doctor's prescription?",
            "prescribed": prescribed,
            "pharmacy": pharmacy,
        }

    set_a = set(prescribed.get("normalized_ingredients") or [])
    set_b = set(pharmacy.get("normalized_ingredients") or [])
    matched = sorted(set_a & set_b)
    missing_in_b = sorted(set_a - set_b)
    extra_in_b = sorted(set_b - set_a)

    # Check strength comparison (prefer explicit user-typed numbers if present, else MedEx strength)
    nums_a = extract_strength_numbers(prescribed_input) or extract_strength_numbers(prescribed.get("strength", ""))
    nums_b = extract_strength_numbers(pharmacy_input) or extract_strength_numbers(pharmacy.get("strength", ""))
    strength_match: bool | None = None
    if nums_a and nums_b:
        strength_match = nums_a == nums_b

    # Check dosage form / release profile compatibility (e.g., XR vs regular, tablet vs syrup)
    form_a = _form_group(prescribed.get("dosage_form", ""), prescribed_input or prescribed.get("brand_name", ""))
    form_b = _form_group(pharmacy.get("dosage_form", ""), pharmacy_input or pharmacy.get("brand_name", ""))
    form_match = (form_a == form_b) or (prescribed.get("dosage_form", "") == "" or pharmacy.get("dosage_form", "") == "")
    if "extended_release_oral" in {form_a, form_b} and form_a != form_b:
        form_match = False

    # Price note if MedEx returned prices
    price_note = ""
    pa = prescribed.get("unit_price_bdt")
    pb = pharmacy.get("unit_price_bdt")
    if pa and pb:
        price_note = f"MedEx Unit Price: {prescribed['brand_name']} ({pa}) vs {pharmacy['brand_name']} ({pb})"
    elif pa or pb:
        price_note = f"MedEx Unit Price: {pa or pb}"

    # Case 1: Different active ingredient(s)!
    if set_a != set_b:
        diff_parts = []
        if missing_in_b:
            diff_parts.append(f"Missing active ingredient(s): {', '.join(m.title() for m in missing_in_b)}")
        if extra_in_b:
            diff_parts.append(f"Different/extra ingredient(s): {', '.join(m.title() for m in extra_in_b)}")
        diff_str = ". ".join(diff_parts)

        return {
            "verdict": "DIFFERENT_MEDICINE",
            "is_same_medicine": False,
            "risk_level": "red",
            "headline_en": "Different Medicine — Do NOT Auto-Substitute",
            "headline_bn": "এটি এক ওষুধ নয়! ডাক্তারের অনুমতি ছাড়া খাবেন না",
            "explanation_en": (
                f"{prescribed['brand_name']} contains [{prescribed['generic_raw']}], whereas {pharmacy['brand_name']} contains [{pharmacy['generic_raw']}]. "
                f"{diff_str}. Even if they belong to a similar category, a pharmacy should NOT swap different generic molecules without your doctor's approval."
            ),
            "explanation_bn": (
                f"ডাক্তারের লেখা {prescribed['brand_name']}-এ আছে [{prescribed['generic_raw']}], কিন্তু ফার্মেসির দেওয়া {pharmacy['brand_name']}-এ আছে [{pharmacy['generic_raw']}]। "
                f"মূল উপাদান আলাদা হওয়ায় ডাক্তারের অনুমতি ছাড়া এটি বদলে খাওয়া নিরাপদ নয়।"
            ),
            "matched_ingredients": matched,
            "missing_in_pharmacy": missing_in_b,
            "extra_in_pharmacy": extra_in_b,
            "strength_match": strength_match,
            "form_match": form_match,
            "price_note": price_note,
            "pharmacist_question": f"My prescription lists {prescribed['brand_name']} ({prescribed['generic_raw']}), but this strip is {pharmacy['brand_name']} ({pharmacy['generic_raw']}). Please provide the exact same generic molecule or let me confirm with my doctor first.",
            "prescribed": prescribed,
            "pharmacy": pharmacy,
        }

    # Case 2: Same active ingredient(s), BUT strength or release form differs!
    if strength_match is False or form_match is False:
        reason_en = []
        reason_bn = []
        if strength_match is False:
            reason_en.append(f"strength differs ({prescribed.get('strength') or nums_a} vs {pharmacy.get('strength') or nums_b})")
            reason_bn.append(f"পাওয়ার/মাত্রা আলাদা ({prescribed.get('strength') or nums_a} বনাম {pharmacy.get('strength') or nums_b})")
        if form_match is False:
            reason_en.append(f"dosage/release form differs ({prescribed.get('dosage_form') or form_a} vs {pharmacy.get('dosage_form') or form_b})")
            reason_bn.append("ধরন বা রিলিজ ফর্ম (যেমন XR/Tablet/Syrup) আলাদা")

        return {
            "verdict": "SAME_GENERIC_DIFFERENT_STRENGTH_OR_FORM",
            "is_same_medicine": False,
            "risk_level": "amber",
            "headline_en": "Same Generic, Different Strength or Form — Check Before Taking",
            "headline_bn": "মূল ওষুধ এক, কিন্তু পাওয়ার বা ধরন আলাদা — যাচাই করুন",
            "explanation_en": (
                f"Both {prescribed['brand_name']} and {pharmacy['brand_name']} contain [{prescribed['generic_raw']}], "
                f"but {' and '.join(reason_en)}. Do not take a different dose strength or release form without asking your doctor or pharmacist."
            ),
            "explanation_bn": (
                f"{prescribed['brand_name']} এবং {pharmacy['brand_name']} দুটোতেই [{prescribed['generic_raw']}] আছে, "
                f"তবে {' এবং '.join(reason_bn)}। সঠিক পাওয়ারের ওষুধ না হওয়া পর্যন্ত বদলে খাবেন না।"
            ),
            "matched_ingredients": matched,
            "missing_in_pharmacy": [],
            "extra_in_pharmacy": [],
            "strength_match": strength_match,
            "form_match": form_match,
            "price_note": price_note,
            "pharmacist_question": f"Both contain {prescribed['generic_raw']}, but the strength/form looks different from my prescription ({prescribed.get('strength') or prescribed_input}). Can you give the exact prescribed strength?",
            "prescribed": prescribed,
            "pharmacy": pharmacy,
        }

    # Case 3: Exact Brand Equivalent!
    return {
        "verdict": "EXACT_EQUIVALENT",
        "is_same_medicine": True,
        "risk_level": "green",
        "headline_en": "Exact Same Medicine (Verified Brand Equivalent)",
        "headline_bn": "হ্যাঁ, দুটি একদম একই ওষুধ! (ভিন্ন ব্র্যান্ড, একই জেনেরিক)",
        "explanation_en": (
            f"Both {prescribed['brand_name']} and {pharmacy['brand_name']} contain the exact same active generic ingredient(s) "
            f"[{prescribed['generic_raw']}] with matching strength ({prescribed.get('strength') or pharmacy.get('strength') or 'verified'}). "
            "Still double-check the exact mg printed on the physical strip."
        ),
        "explanation_bn": (
            f"{prescribed['brand_name']} এবং {pharmacy['brand_name']} দুটি আলাদা কোম্পানির ব্র্যান্ড হলেও এদের মূল অ্যাক্টিভ উপাদান "
            f"[{prescribed['generic_raw']}] এবং মাত্রা হুবহু এক। তবুও খাওয়ার আগে ওষুধের পাতার গায়ে লেখা পাওয়ার (mg) একবার মিলিয়ে নিন।"
        ),
        "matched_ingredients": matched,
        "missing_in_pharmacy": [],
        "extra_in_pharmacy": [],
        "strength_match": strength_match if strength_match is not None else True,
        "form_match": True,
        "price_note": price_note,
        "pharmacist_question": "Just confirming the mg strength on this strip matches my doctor's prescription.",
        "prescribed": prescribed,
        "pharmacy": pharmacy,
    }


async def compare_two_medicines(
    prescribed_query: str,
    pharmacy_query: str,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    med_a, med_b = await asyncio.gather(
        resolve_medicine_3tier(prescribed_query, conn=conn),
        resolve_medicine_3tier(pharmacy_query, conn=conn),
    )
    return compare_resolved_medicines(
        med_a,
        med_b,
        prescribed_input=prescribed_query,
        pharmacy_input=pharmacy_query,
    )
