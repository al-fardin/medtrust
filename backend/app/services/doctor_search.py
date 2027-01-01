from __future__ import annotations

import html as html_lib
import re
import time
from typing import Any
import httpx

_DOC_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_DOC_CACHE_TTL = 3600.0  # 1 hour polite cache

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
}

# Bangladesh Cities / Divisions (Bangla + English aliases -> doctorbangladesh URL slug + display name)
BD_CITY_MAP: dict[str, tuple[str, str]] = {
    "dhaka": ("dhaka", "Dhaka"),
    "ঢাকা": ("dhaka", "Dhaka"),
    "mymensingh": ("mymensingh", "Mymensingh"),
    "ময়মনসিংহ": ("mymensingh", "Mymensingh"),
    "ময়মনসিংহ": ("mymensingh", "Mymensingh"),
    "chittagong": ("chittagong", "Chattogram"),
    "chattogram": ("chittagong", "Chattogram"),
    "চট্টগ্রাম": ("chittagong", "Chattogram"),
    "চিটাগং": ("chittagong", "Chattogram"),
    "sylhet": ("sylhet", "Sylhet"),
    "সিলেট": ("sylhet", "Sylhet"),
    "rajshahi": ("rajshahi", "Rajshahi"),
    "রাজশাহী": ("rajshahi", "Rajshahi"),
    "khulna": ("khulna", "Khulna"),
    "খুলনা": ("khulna", "Khulna"),
    "barisal": ("barisal", "Barishal"),
    "barishal": ("barisal", "Barishal"),
    "বরিশাল": ("barisal", "Barishal"),
    "rangpur": ("rangpur", "Rangpur"),
    "রংপুর": ("rangpur", "Rangpur"),
    "comilla": ("comilla", "Cumilla"),
    "cumilla": ("comilla", "Cumilla"),
    "কুমিল্লা": ("comilla", "Cumilla"),
    "bogra": ("bogra", "Bogura"),
    "bogura": ("bogra", "Bogura"),
    "বগুড়া": ("bogra", "Bogura"),
    "বগুড়া": ("bogra", "Bogura"),
    "narayanganj": ("narayanganj", "Narayanganj"),
    "নারায়ণগঞ্জ": ("narayanganj", "Narayanganj"),
    "নারায়ণগঞ্জ": ("narayanganj", "Narayanganj"),
    "gazipur": ("gazipur", "Gazipur"),
    "গাজীপুর": ("gazipur", "Gazipur"),
    "jessore": ("jessore", "Jashore"),
    "jashore": ("jessore", "Jashore"),
    "যশোর": ("jessore", "Jashore"),
    "kushtia": ("kushtia", "Kushtia"),
    "কুষ্টিয়া": ("kushtia", "Kushtia"),
    "কুষ্টিয়া": ("kushtia", "Kushtia"),
    "pabna": ("pabna", "Pabna"),
    "পাবনা": ("pabna", "Pabna"),
    "dinajpur": ("dinajpur", "Dinajpur"),
    "দিনাজপুর": ("dinajpur", "Dinajpur"),
    "faridpur": ("faridpur", "Faridpur"),
    "ফরিদপুর": ("faridpur", "Faridpur"),
    "cox's bazar": ("coxs-bazar", "Cox's Bazar"),
    "coxs bazar": ("coxs-bazar", "Cox's Bazar"),
    "কক্সবাজার": ("coxs-bazar", "Cox's Bazar"),
}

# Medical Specialties (Bangla + English aliases -> doctorbangladesh URL prefix + display name)
BD_SPECIALTY_MAP: list[tuple[list[str], str, str]] = [
    (["medicine specialist", "internal medicine", "মেডিসিন স্পেশালিস্ট", "মেডিসিন বিশেষজ্ঞ", "মেডিসিন ডাক্তার", "মেডিসিন", "medicine doctor", "medicine"], "medicine-specialist", "Medicine Specialist"),
    (["cardiologist", "cardiology", "heart specialist", "কার্ডিওলজিস্ট", "হৃদরোগ", "হার্টের ডাক্তার", "হার্ট"], "cardiologist", "Cardiologist (Heart)"),
    (["gynecologist", "gynecology", "obs", "গাইনি", "গাইনোকোলজিস্ট", "প্রসূতি", "স্ত্রী রোগ"], "gynecologist", "Gynecologist & Obstetrician"),
    (["pediatrician", "child specialist", "শিশু বিশেষজ্ঞ", "শিশু ডাক্তার", "বাচ্চার ডাক্তার", "পেডিয়াট্রিশিয়ান"], "child-specialist", "Child Specialist (Pediatrics)"),
    (["neurologist", "neurology", "neuromedicine", "নিউরোলজিস্ট", "নিউরোমেডিসিন", "স্নায়ুরোগ", "ব্রেইন"], "neurologist", "Neurologist (Neuromedicine)"),
    (["orthopedic", "orthopaedic", "bone specialist", "অর্থোপেডিক", "হাড়", "হাড়ের ডাক্তার"], "orthopedic-specialist", "Orthopedic Specialist"),
    (["dermatologist", "skin specialist", "চর্মরোগ", "স্কিন", "ডার্মাটোলজিস্ট"], "skin-specialist", "Dermatologist (Skin)"),
    (["gastroenterologist", "gastro", "liver", "গ্যাস্ট্রোএন্টারোলজিস্ট", "গ্যাস্ট্রো", "লিভার", "পরিপাকতন্ত্র"], "gastroenterologist", "Gastroenterologist & Liver Specialist"),
    (["nephrologist", "kidney specialist", "কিডনি", "নেফ্রোলজিস্ট"], "kidney-specialist", "Kidney Specialist (Nephrologist)"),
    (["endocrinologist", "diabetes", "hormone", "thyroid", "ডায়াবেটিস", "ডায়াবেটিস", "হরমোন", "থাইরয়েড", "থাইরয়েড"], "diabetes-hormone-specialist", "Diabetes & Hormone Specialist"),
    (["ent specialist", "ear nose throat", "নাক কান গলা", "ইএনটি"], "ent-specialist", "ENT Specialist"),
    (["eye specialist", "ophthalmologist", "চক্ষু", "চোখের ডাক্তার"], "eye-specialist", "Eye Specialist (Ophthalmologist)"),
    (["chest specialist", "pulmonologist", "asthma", "বক্ষব্যাধি", "শ্বাসকষ্ট", "ফুসফুস"], "chest-specialist", "Chest & Respiratory Specialist"),
    (["urologist", "urology", "ইউরোলজিস্ট", "মূত্রনালী"], "urologist", "Urologist"),
    (["psychiatrist", "mental health", "মানসিক", "সাইকিয়াট্রিস্ট", "সাইকিয়াট্রিস্ট"], "psychiatrist", "Psychiatrist (Mental Health)"),
    (["oncologist", "cancer specialist", "ক্যান্সার", "অনকোলজিস্ট"], "cancer-specialist", "Cancer Specialist (Oncologist)"),
    (["general surgeon", "surgery", "সার্জারি", "সার্জন"], "general-surgeon", "General Surgeon"),
    (["rheumatologist", "arthritis", "বাত ব্যথা", "রিউমাটোলজিস্ট"], "rheumatologist", "Rheumatologist"),
]

_DOCTOR_INTENT_KEYWORDS = (
    "specialist", "স্পেশালিস্ট", "বিশেষজ্ঞ", "ডাক্তার", "doctor", "doctors",
    "professor", "প্রফেসর", "অধ্যাপক", "department head", "বিভাগীয় প্রধান",
    "সেরা", "ভালো ডাক্তার", "best doctor", "top 5", "top five", "পাঁচজন", "৫ জন",
    "chamber", "চেম্বার", "suggest doctor", "ডাক্তারের নাম", "ডাক্তার সাজেস্ট",
)


def detect_doctor_query(query: str) -> dict[str, Any] | None:
    """Detect if the user is asking for specialist doctors in Bangladesh and extract specialty + city."""
    q = (query or "").strip()
    q_low = q.lower()
    if not any(kw in q_low or kw in q for kw in _DOCTOR_INTENT_KEYWORDS):
        return None

    # Find city/division
    city_slug = ""
    city_name = ""
    for alias, (slug, disp) in BD_CITY_MAP.items():
        if alias in q_low or alias in q:
            city_slug = slug
            city_name = disp
            break

    # Find specialty
    spec_slug = ""
    spec_name = ""
    for aliases, slug, disp in BD_SPECIALTY_MAP:
        if any(a in q_low or a in q for a in aliases):
            spec_slug = slug
            spec_name = disp
            break

    # Require at least a city + doctor keyword, or a specialty + explicit "best/top/list/specialist" request
    if not city_slug and not spec_slug:
        return None
    if not city_slug:
        # Default to Dhaka only if user explicitly asks for top/best specialists in Bangladesh
        if any(w in q_low or w in q for w in ("bangladesh", "বাংলাদেশ", "সেরা", "best", "top")):
            city_slug, city_name = "dhaka", "Dhaka"
        else:
            return None
    if not spec_slug:
        spec_slug, spec_name = "medicine-specialist", "Medicine Specialist"

    return {
        "specialty_slug": spec_slug,
        "specialty_name": spec_name,
        "city_slug": city_slug,
        "city_name": city_name,
    }


def _score_doctor_seniority(doc: dict[str, Any]) -> tuple[int, int]:
    """Rank strictly by academic & clinical seniority:
    Department Head > Professor > Associate Professor > Assistant Professor / Senior Consultant,
    with major teaching hospital & specialist degree bonuses (FCPS, MD, FRCP, MRCP, MACP).
    """
    desig = (doc.get("designation") or "").lower()
    name_low = (doc.get("name") or "").lower()
    deg = (doc.get("degrees") or "").upper()
    hosp = (doc.get("hospital") or "").lower()

    score = 0
    is_retd = any(r in desig for r in ("retd", "former", "ex-", "ex "))
    if "head" in desig or "chairman" in desig:
        score += 95 if is_retd else 120
    elif "professor" in desig or name_low.startswith("prof."):
        if "associate professor" in desig:
            score += 65
        elif "assistant professor" in desig:
            score += 48
        else:
            score += 85 if is_retd else 100
    elif "senior consultant" in desig or "chief consultant" in desig:
        score += 55
    elif "consultant" in desig:
        score += 40
    elif "registrar" in desig or "resident" in desig:
        score += 25

    if any(h in hosp for h in ("medical college", "bsmmu", "pg hospital", "dmch", "mmch", "cmch", "somch", "rmch", "kmch", "birdem", "nicvd", "evercare", "square", "united")):
        score += 18

    for badge in ("FCPS", "MD", "MS", "FRCP", "MRCP", "MACP", "MRCOG", "FRCS", "FACC", "D-CARD"):
        if badge in deg:
            score += 8

    reviews = int(doc.get("reviews_count") or 0)
    return (score, reviews)


def parse_doctorbangladesh_html(page_html: str, source_url: str) -> list[dict[str, Any]]:
    doctors: list[dict[str, Any]] = []
    matches = list(re.finditer(r"<h3[^>]*>(.*?)</h3>(.*?)(?=<h3|</main|</article|\Z)", page_html, flags=re.S | re.I))
    for m in matches:
        raw_h3 = m.group(1)
        link_m = re.search(r'href="([^"]+)"', raw_h3)
        profile_url = link_m.group(1) if link_m else source_url
        name = re.sub(r"<[^>]+>", "", html_lib.unescape(raw_h3)).strip()
        if not name or not any(p in name for p in ("Dr.", "Prof.", "Brig.", "Col.", "Lt.")):
            continue

        body_html = m.group(2)
        # Extract clean lines from list items / divs / paragraphs
        lines_raw = re.split(r"</(?:li|p|div|br)>|<br\s*/?>", body_html, flags=re.I)
        lines: list[str] = []
        for seg in lines_raw:
            t = re.sub(r"<[^>]+>", " ", html_lib.unescape(seg))
            t = re.sub(r"\s+", " ", t).strip()
            if t and t not in {"★", "View", "View Profile"} and not t.startswith("BMDC Reg"):
                lines.append(t)

        degrees = ""
        specialty_text = ""
        designation = ""
        hospital = ""
        reviews = 0

        rev_m = re.search(r"\((\d{1,4})\)", body_html)
        if rev_m:
            reviews = int(rev_m.group(1))

        for ln in lines[:10]:
            ln_low = ln.lower()
            if not degrees and any(d in ln.upper() for d in ("MBBS", "BDS", "FCPS", "MD", "MS", "BCS")):
                degrees = ln
            elif not designation and any(k in ln_low for k in ("professor", "head", "consultant", "registrar", "resident", "director", "chairman", "medical officer")):
                designation = ln
            elif not hospital and any(h in ln_low for h in ("hospital", "medical college", "institute", "university", "center", "centre", "clinic", "birdem", "bsmmu", "square", "evercare", "ibn sina", "popular", "lazz", "nexus", "pranto")):
                hospital = ln
            elif not specialty_text and any(s in ln_low for s in ("specialist", "surgeon", "physician", "cardiologist", "gynecologist", "neurologist", "pediatric", "medicine")):
                specialty_text = ln

        if not (degrees or designation or hospital):
            continue

        doc = {
            "name": name,
            "degrees": degrees,
            "specialty_text": specialty_text,
            "designation": designation,
            "hospital": hospital,
            "reviews_count": reviews,
            "profile_url": profile_url,
            "source": "DoctorBangladesh Live Directory",
        }
        doc["seniority_score"] = _score_doctor_seniority(doc)[0]
        doctors.append(doc)

    # Deduplicate by name and rank by seniority + reviews
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for d in doctors:
        k = d["name"].lower()
        if k not in seen:
            seen.add(k)
            unique.append(d)
    unique.sort(key=_score_doctor_seniority, reverse=True)
    return unique


async def search_bangladesh_specialists(
    specialty_slug: str,
    city_slug: str,
    *,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    cache_key = f"{specialty_slug}:{city_slug}"
    now = time.time()
    if cache_key in _DOC_CACHE and now - _DOC_CACHE[cache_key][0] < _DOC_CACHE_TTL:
        return _DOC_CACHE[cache_key][1][:top_k]

    # Try primary URL pattern + common DoctorBangladesh slug variants
    candidate_urls = [
        f"https://www.doctorbangladesh.com/{specialty_slug}-{city_slug}/",
        f"https://www.doctorbangladesh.com/{specialty_slug}-in-{city_slug}/",
    ]
    if specialty_slug == "medicine-specialist":
        candidate_urls.append(f"https://www.doctorbangladesh.com/best-medicine-specialist-{city_slug}/")
    elif specialty_slug == "cardiologist":
        candidate_urls.append(f"https://www.doctorbangladesh.com/heart-specialist-{city_slug}/")
    elif specialty_slug == "gynecologist":
        candidate_urls.append(f"https://www.doctorbangladesh.com/gynecologist-in-{city_slug}/")

    try:
        async with httpx.AsyncClient(headers=_HEADERS, follow_redirects=True, timeout=10.0) as client:
            for url in candidate_urls:
                r = await client.get(url)
                if r.status_code != 200 or len(r.text) < 5000:
                    continue
                parsed = parse_doctorbangladesh_html(r.text, str(r.url))
                if parsed:
                    _DOC_CACHE[cache_key] = (now, parsed)
                    return parsed[:top_k]
    except Exception:
        return []
    return []


async def build_doctor_rag_context(query: str, top_k: int = 5) -> str:
    """If the user is asking for top specialist doctors in a Bangladesh city/division,
    fetch live verified directory listings ranked from Department Head & Professors downwards.
    """
    intent = detect_doctor_query(query)
    if not intent:
        return ""
    docs = await search_bangladesh_specialists(
        intent["specialty_slug"],
        intent["city_slug"],
        top_k=top_k,
    )
    if not docs:
        return ""

    lines = [
        f"[LIVE VERIFIED BANGLADESH SPECIALIST DOCTORS — {intent['specialty_name']} in {intent['city_name']} (Ranked by Department Head / Professor / Academic Credentials)]:"
    ]
    for idx, d in enumerate(docs, start=1):
        parts = [f"{idx}. {d['name']}"]
        if d.get("degrees"):
            parts.append(f"Degrees: {d['degrees']}")
        if d.get("designation"):
            parts.append(f"Position: {d['designation']}")
        if d.get("hospital"):
            parts.append(f"Hospital: {d['hospital']}")
        lines.append(" | ".join(parts))
    lines.append(
        "Important instruction: Present these EXACT verified doctors in ranked order (starting from Department Head / Professor) and remind the user to call/confirm current chamber hours before visiting."
    )
    return "\n".join(lines)
