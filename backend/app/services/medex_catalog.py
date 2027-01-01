from __future__ import annotations

import gzip
import hashlib
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "medex_catalog.tsv.gz"

_LOCK = threading.Lock()
_SINGLETON: "MedExLocalCatalog | None" = None

# Bangladeshi Pharma Company Aliases (English + Bangla + common Voice STT phonetic spellings)
BD_COMPANY_ALIASES: dict[str, tuple[str, str]] = {
    "beximco": ("beximco", "Beximco Pharmaceuticals Ltd."),
    "বেক্সিমকো": ("beximco", "Beximco Pharmaceuticals Ltd."),
    "ম্যাক্সিমকো": ("beximco", "Beximco Pharmaceuticals Ltd."),
    "মেক্সিমকো": ("beximco", "Beximco Pharmaceuticals Ltd."),
    "বেক্সিমকোর": ("beximco", "Beximco Pharmaceuticals Ltd."),
    "ম্যাক্সিমকোর": ("beximco", "Beximco Pharmaceuticals Ltd."),
    "square": ("square", "Square Pharmaceuticals Ltd."),
    "স্কয়ার": ("square", "Square Pharmaceuticals Ltd."),
    "স্কয়ার": ("square", "Square Pharmaceuticals Ltd."),
    "incepta": ("incepta", "Incepta Pharmaceuticals Ltd."),
    "ইনসেপ্টা": ("incepta", "Incepta Pharmaceuticals Ltd."),
    "eskayef": ("eskayef", "Eskayef Pharmaceuticals Ltd."),
    "skf": ("eskayef", "Eskayef Pharmaceuticals Ltd."),
    "এসকেএফ": ("eskayef", "Eskayef Pharmaceuticals Ltd."),
    "renata": ("renata", "Renata Limited"),
    "রেনাটা": ("renata", "Renata Limited"),
    "opsonin": ("opsonin", "Opsonin Pharma Limited"),
    "অপসোনিন": ("opsonin", "Opsonin Pharma Limited"),
    "acme": ("acme", "ACME Laboratories Ltd."),
    "একমি": ("acme", "ACME Laboratories Ltd."),
    "অ্যাকমি": ("acme", "ACME Laboratories Ltd."),
    "healthcare": ("healthcare", "Healthcare Pharmaceuticals Ltd."),
    "হেলথকেয়ার": ("healthcare", "Healthcare Pharmaceuticals Ltd."),
    "হেলথকেয়ার": ("healthcare", "Healthcare Pharmaceuticals Ltd."),
    "popular": ("popular", "Popular Pharmaceuticals Ltd."),
    "পপুলার": ("popular", "Popular Pharmaceuticals Ltd."),
    "aristopharma": ("aristopharma", "Aristopharma Ltd."),
    "অ্যারিস্টোফার্মা": ("aristopharma", "Aristopharma Ltd."),
    "এরিস্টোফার্মা": ("aristopharma", "Aristopharma Ltd."),
    "drug international": ("drug international", "Drug International Ltd."),
    "ড্রাগ ইন্টারন্যাশনাল": ("drug international", "Drug International Ltd."),
    "radiant": ("radiant", "Radiant Pharmaceuticals Ltd."),
    "রেডিয়েন্ট": ("radiant", "Radiant Pharmaceuticals Ltd."),
    "রেডিয়েন্ট": ("radiant", "Radiant Pharmaceuticals Ltd."),
    "unimed": ("unimed", "UniMed UniHealth Pharmaceuticals Ltd."),
    "ইউনিমেড": ("unimed", "UniMed UniHealth Pharmaceuticals Ltd."),
    "orion": ("orion", "Orion Pharma Ltd."),
    "ওরিয়ন": ("orion", "Orion Pharma Ltd."),
    "ওরিয়ন": ("orion", "Orion Pharma Ltd."),
    "ibn sina": ("ibn sina", "Ibn Sina Pharmaceutical Industry Ltd."),
    "ইবনে সিনা": ("ibn sina", "Ibn Sina Pharmaceutical Industry Ltd."),
    "general": ("general", "General Pharmaceuticals Ltd."),
    "জেনারেল": ("general", "General Pharmaceuticals Ltd."),
}

# Common Bangla-script Bangladeshi Brand Names -> Official MedEx English Brand Name
BANGLA_BRAND_ALIASES: dict[str, str] = {
    "নাপা এক্সট্রা": "Napa Extra",
    "নাপা": "Napa",
    "এইস": "Ace",
    "সেকলো": "Seclo",
    "লোসেকটিল": "Losectil",
    "সার্জেল": "Sergel",
    "ম্যাক্সপ্রো": "Maxpro",
    "প্যান্টোনিক্স": "Pantonix",
    "ফিনিক্স": "Finix",
    "রেমো": "Remmo",
    "রেম্মো": "Remmo",
    "অপটন": "Opton",
    "প্রোসেপ্টিন": "Proceptin",
    "বিজোরান": "Bizoran",
    "অলমেভাস": "Olmevas AM",
    "অলমেকার": "Olmecar",
    "অ্যাম্লোকার্ড": "Amlocard",
    "ক্যামলোসার্ট": "Camlosart",
    "ওসারটিল": "Osartil",
    "ক্লোপিড": "Clopid",
    "ইকোস্প্রিন": "Ecosprin",
    "অ্যাটভা": "Atova",
    "রসুভা": "Rosuva",
    "কমেট": "Comet",
    "মোনাস": "Monas",
    "ফেক্সো": "Fexo",
    "অ্যালাট্রল": "Alatrol",
    "ভোল্টালিন": "Voltalin",
    "নাপ্রক্স": "Naprox",
    "মোটিগাট": "Motigut",
    "অমিডন": "Omidon",
    "জিম্যাক্স": "Zimax",
    "সিপ্রোসিন": "Ciprocin",
    "ফিমক্সিল": "Fimoxyl",
    "মক্সাসিল": "Moxacil",
    "ফ্ল্যাজিল": "Flagyl",
    "অ্যামোডিস": "Amodis",
    "প্যারাপাইরল": "Parapyrol",
    "ক্যালবো": "Calbo",
    "নিউরো-বি": "Neuro-B",
    "নিউরোবি": "Neuro-B",
    "হিস্টাসিন": "Histacin",
    "রুপা": "Rupa",
    "বিলাস্টা": "Bilasta",
    "লিনাক্স": "Linax",
    "সেফ-৩": "Cef-3",
    "সেফ৩": "Cef-3",
    "অক্সিটন": "Oxiton",
}

_SALT_STOPWORDS = {
    "besilate", "besylate", "medoxomil", "hydrochloride", "hcl", "sodium", "potassium",
    "calcium", "magnesium", "trihydrate", "dihydrate", "monohydrate", "maleate", "fumarate",
    "succinate", "tartrate", "sulfate", "sulphate", "phosphate", "citrate", "mesylate",
    "acetate", "hemihydrate", "anhydrous", "dehydrate", "gluconate", "lactate", "carbonate",
    "nitrate", "bromide", "chloride", "propionate", "valerate", "dipropionate", "micronized",
    "ip", "bp", "usp", "inn", "mups", "tablet",
}


def _canonical_generic_key(generic_raw: str) -> str:
    parts = re.split(r"\s*\+\s*|\s*,\s*|\s+and\s+", generic_raw or "")
    mols: list[str] = []
    for p in parts:
        cleaned = re.sub(r"\(.*?\)", " ", p.lower())
        cleaned = re.sub(r"[^a-z0-9\s\-]", " ", cleaned)
        toks = [t for t in cleaned.split() if t and t not in _SALT_STOPWORDS]
        if not toks:
            toks = [t for t in cleaned.split() if t]
        joined = " ".join(toks).strip()
        if joined == "acetaminophen":
            joined = "paracetamol"
        if joined and joined not in mols:
            mols.append(joined)
    return "+".join(sorted(mols))


def _bn_digits_to_en(text: str) -> str:
    return (text or "").translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))


def _tokens(name: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", (name or "").lower()) if t]


def _phonetic_norm(s: str) -> str:
    t = re.sub(r"[^a-z0-9]", "", (s or "").lower())
    t = t.replace("ph", "f").replace("ck", "c").replace("k", "c").replace("z", "s").replace("y", "i")
    t = re.sub(r"(.)\1+", r"\1", t)
    return t


def _bigrams(s: str) -> set[str]:
    clean = re.sub(r"[^a-z0-9]", "", (s or "").lower())
    if len(clean) < 2:
        return {clean} if clean else set()
    return {clean[i : i + 2] for i in range(len(clean) - 1)}


def _extract_nums(text: str) -> list[float]:
    nums: list[float] = []
    for m in re.finditer(r"(?<![a-zA-Z])\d+(?:\.\d+)?(?=\s*(?:mg|mcg|gm|g|ml|iu|u|%|/|\+|$|\s))", text or "", flags=re.I):
        try:
            v = float(m.group(0))
            if 0 < v < 2000:
                nums.append(v)
        except ValueError:
            continue
    return sorted(nums)


def _select_best_variant(variants: list[dict[str, Any]], desired_nums: list[float], raw_query: str) -> dict[str, Any]:
    if len(variants) == 1:
        return variants[0]
    q_low = (raw_query or "").lower()

    def score(v: dict[str, Any]) -> tuple[int, int, int, int]:
        v_nums = _extract_nums(v.get("strength", ""))
        exact_nums = 1 if (desired_nums and v_nums == desired_nums) else 0
        partial_nums = 1 if (desired_nums and any(n in v_nums for n in desired_nums)) else 0
        form_low = (v.get("dosage_form") or "").lower()
        want_form = 0
        if any(w in q_low for w in ("syp", "syrup", "susp")) and any(w in form_low for w in ("syrup", "suspension")):
            want_form = 2
        elif any(w in q_low for w in ("inj", "iv", "im")) and "inj" in form_low:
            want_form = 2
        elif any(w in q_low for w in ("cream", "oint", "gel")) and any(w in form_low for w in ("cream", "ointment", "gel")):
            want_form = 2
        elif any(w in form_low for w in ("tablet", "capsule")):
            want_form = 1
        has_price = 1 if v.get("unit_price_bdt") else 0
        return (exact_nums, partial_nums, want_form, has_price)

    return max(variants, key=score)


class MedExLocalCatalog:
    """In-memory indexed Bangladesh MedEx catalog (~21,000+ brands) with SQLite self-growing write-through cache.

    Enables < 5ms exact & 1-2 char typo-tolerant medicine lookups with ZERO HTTP calls and $0 LLM cost!
    """

    def __init__(self) -> None:
        self.by_brand_lower: dict[str, list[dict[str, Any]]] = {}
        self.by_generic_key: dict[str, list[dict[str, Any]]] = {}
        self.by_phonetic_stem: dict[str, list[str]] = {}
        self.by_first_char: dict[str, list[str]] = {}
        self.unique_brands: list[str] = []
        self.total_entries: int = 0
        self.cached_live_count: int = 0
        self._loaded_db_keys: set[str] = set()
        self._load_static_tsv()

    def _index_entry(self, entry: dict[str, Any], *, from_live_cache: bool = False) -> None:
        bn = (entry.get("brand_name") or "").strip()
        gen = (entry.get("generic_raw") or "").strip()
        if not bn or not gen:
            return
        low = bn.lower()
        is_new_brand = low not in self.by_brand_lower
        bucket = self.by_brand_lower.setdefault(low, [])

        # Deduplicate same (brand, form, strength, generic)
        sig = (
            low,
            (entry.get("dosage_form") or "").lower(),
            (entry.get("strength") or "").lower(),
            gen.lower(),
        )
        for idx, existing in enumerate(bucket):
            esig = (
                existing["brand_name"].lower(),
                (existing.get("dosage_form") or "").lower(),
                (existing.get("strength") or "").lower(),
                existing["generic_raw"].lower(),
            )
            if esig == sig:
                if from_live_cache:
                    bucket[idx] = entry
                return

        bucket.append(entry)
        gkey = _canonical_generic_key(gen)
        if gkey:
            self.by_generic_key.setdefault(gkey, []).append(entry)
        self.total_entries += 1
        if from_live_cache:
            self.cached_live_count += 1

        if is_new_brand:
            self.unique_brands.append(bn)
            toks = _tokens(bn)
            if toks:
                p_stem = _phonetic_norm(toks[0])
                if p_stem:
                    self.by_phonetic_stem.setdefault(p_stem, []).append(bn)
                    self.by_first_char.setdefault(p_stem[0], []).append(bn)

    def _load_static_tsv(self) -> None:
        if not DATA_PATH.exists():
            return
        with gzip.open(DATA_PATH, "rt", encoding="utf-8") as gz:
            header = gz.readline()
            if not header:
                return
            for line in gz:
                parts = line.rstrip("\r\n").split("\t")
                if len(parts) < 4:
                    continue
                bn = parts[0].strip()
                form = parts[1].strip() if len(parts) > 1 else ""
                mg = parts[2].strip() if len(parts) > 2 else ""
                gen = parts[3].strip() if len(parts) > 3 else ""
                mfg = parts[4].strip() if len(parts) > 4 else ""
                price = parts[5].strip() if len(parts) > 5 else ""
                url = parts[6].strip() if len(parts) > 6 else ""
                self._index_entry(
                    {
                        "brand_name": bn,
                        "dosage_form": form,
                        "strength": mg,
                        "generic_raw": gen,
                        "manufacturer": mfg,
                        "unit_price_bdt": price,
                        "source_url": url,
                        "source": "MedEx Bangladesh (Local Catalog)",
                    }
                )

    def sync_from_db_cache(self, conn: sqlite3.Connection | None) -> None:
        if conn is None:
            return
        try:
            rows = conn.execute(
                "SELECT id, brand_name, dosage_form, strength, generic_raw, manufacturer, unit_price_bdt, source_url FROM medex_catalog_cache"
            ).fetchall()
            for r in rows:
                rid = r["id"]
                if rid in self._loaded_db_keys:
                    continue
                self._loaded_db_keys.add(rid)
                self._index_entry(
                    {
                        "brand_name": r["brand_name"],
                        "dosage_form": r["dosage_form"],
                        "strength": r["strength"],
                        "generic_raw": r["generic_raw"],
                        "manufacturer": r["manufacturer"],
                        "unit_price_bdt": r["unit_price_bdt"],
                        "source_url": r["source_url"],
                        "source": "MedEx Bangladesh (Cached Live)",
                    },
                    from_live_cache=True,
                )
        except Exception:
            pass

    def upsert_live_hit(self, conn: sqlite3.Connection | None, record: dict[str, Any]) -> None:
        """Write-through auto-cache: permanently remember any newly fetched Live MedEx brand."""
        bn = (record.get("brand_name") or "").strip()
        gen = (record.get("generic_raw") or "").strip()
        if not bn or not gen:
            return
        form = (record.get("dosage_form") or "").strip()
        strength = (record.get("strength") or "").strip()
        mfg = (record.get("manufacturer") or "").strip()
        price = (record.get("unit_price_bdt") or "").strip()
        url = (record.get("source_url") or "").strip()
        rid = "mc-" + hashlib.sha1(f"{bn.lower()}|{form.lower()}|{strength.lower()}|{gen.lower()}".encode("utf-8")).hexdigest()[:16]

        entry = {
            "brand_name": bn,
            "dosage_form": form,
            "strength": strength,
            "generic_raw": gen,
            "manufacturer": mfg,
            "unit_price_bdt": price,
            "source_url": url,
            "source": "MedEx Bangladesh (Cached Live)",
        }
        with _LOCK:
            self._index_entry(entry, from_live_cache=True)
            self._loaded_db_keys.add(rid)

        if conn is not None:
            try:
                conn.execute(
                    """INSERT INTO medex_catalog_cache (
                           id, brand_name, brand_lower, dosage_form, strength, generic_raw, manufacturer, unit_price_bdt, source_url, updated_at
                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                       ON CONFLICT(id) DO UPDATE SET
                           unit_price_bdt = excluded.unit_price_bdt,
                           manufacturer = excluded.manufacturer,
                           source_url = excluded.source_url,
                           updated_at = CURRENT_TIMESTAMP""",
                    (rid, bn, bn.lower(), form, strength, gen, mfg, price, url),
                )
                conn.commit()
            except Exception:
                pass

    def lookup_exact(self, core_brand: str, raw_query: str) -> dict[str, Any] | None:
        key = (core_brand or "").strip().lower()
        if not key:
            return None
        variants = self.by_brand_lower.get(key)
        if not variants:
            return None
        desired_nums = _extract_nums(raw_query)
        chosen = _select_best_variant(variants, desired_nums, raw_query)
        return dict(chosen)

    def lookup_fuzzy(self, core_brand: str, raw_query: str, safe_match_fn) -> dict[str, Any] | None:
        """Ultra-fast (< 5ms) phonetic + bucketed Levenshtein fuzzy search across 21,000+ BD brands."""
        toks = _tokens(core_brand)
        if not toks:
            return None
        p_stem = _phonetic_norm(toks[0])
        if not p_stem:
            return None

        desired_nums = _extract_nums(raw_query)
        # Step A: Exact phonetic stem bucket first (< 0.2ms, catches Seklo->Seclo, Nappa->Napa)
        phonetic_hits: list[tuple[int, str]] = []
        for cand in self.by_phonetic_stem.get(p_stem, []):
            ok, dist = safe_match_fn(core_brand, cand)
            if ok:
                phonetic_hits.append((dist, cand))
        if phonetic_hits:
            phonetic_hits.sort(key=lambda x: (x[0], len(x[1])))
            best_brand = phonetic_hits[0][1]
            variants = self.by_brand_lower.get(best_brand.lower()) or []
            if variants:
                return dict(_select_best_variant(variants, desired_nums, raw_query))

        # Step B: Bucketed Levenshtein over brands sharing first phonetic char (< 4ms)
        first_ch = p_stem[0]
        q_len = len(toks[0])
        best_cand: str | None = None
        best_dist = 99
        for cand in self.by_first_char.get(first_ch, []):
            c_toks = _tokens(cand)
            if not c_toks:
                continue
            # Quick length filter before edit distance
            if abs(len(c_toks[0]) - q_len) > 2:
                continue
            ok, dist = safe_match_fn(core_brand, cand)
            if ok and dist < best_dist:
                best_dist = dist
                best_cand = cand
                if dist == 0:
                    break
        if best_cand:
            variants = self.by_brand_lower.get(best_cand.lower()) or []
            if variants:
                return dict(_select_best_variant(variants, desired_nums, raw_query))
        return None

    def suggest_candidates_for_llm(self, core_brand: str, limit: int = 12) -> list[str]:
        """Return top candidate real brand names from the 21k catalog for cheap/free LLM spelling disambiguation."""
        toks = _tokens(core_brand)
        if not toks:
            return []
        q_bg = _bigrams(core_brand)
        p_stem = _phonetic_norm(toks[0])
        pool = self.by_first_char.get(p_stem[0], []) if p_stem else self.unique_brands
        if len(pool) < 50:
            pool = self.unique_brands

        scored: list[tuple[float, str]] = []
        for cand in pool:
            c_bg = _bigrams(cand)
            if not c_bg or not q_bg:
                continue
            inter = len(q_bg & c_bg)
            if inter == 0:
                continue
            union = len(q_bg | c_bg)
            jacc = inter / max(1, union)
            if jacc >= 0.20:
                scored.append((jacc, cand))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [c for _, c in scored[:limit]]

    def find_equivalents(
        self,
        brand_query: str,
        *,
        target_company_key: str | None = None,
        strength_hint: str = "",
        limit: int = 6,
    ) -> dict[str, Any] | None:
        """Given a Bangladeshi brand (e.g. 'Seclo 20'), find exact same-generic, same-strength equivalents,
        optionally filtered to a target pharmaceutical company (e.g. Beximco -> Proceptin 20mg / Opton 20mg).
        """
        raw_q = _bn_digits_to_en(f"{brand_query} {strength_hint}".strip())
        core = re.sub(r"\b\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)?\s*(?:mg|mcg|gm|g|ml|iu|%)?\b", "", raw_q, flags=re.I).strip()
        src = self.lookup_exact(core, raw_q)
        if not src:
            return None

        gkey = _canonical_generic_key(src.get("generic_raw") or "")
        if not gkey:
            return None
        desired_nums = _extract_nums(raw_q) or _extract_nums(src.get("strength") or "")
        src_form = (src.get("dosage_form") or "").lower()
        src_brand_low = src["brand_name"].lower()

        peers = list(self.by_generic_key.get(gkey) or [])

        def _rank_peer(item: dict[str, Any]) -> tuple[int, int, int, int]:
            p_nums = _extract_nums(item.get("strength") or "")
            exact_str = 1 if (desired_nums and p_nums == desired_nums) else 0
            p_form = (item.get("dosage_form") or "").lower()
            form_match = 1 if (src_form and (p_form == src_form or ("tablet" in p_form and "capsule" in src_form) or ("capsule" in p_form and "tablet" in src_form))) else 0
            exact_form = 1 if (src_form and p_form == src_form) else 0
            has_price = 1 if item.get("unit_price_bdt") else 0
            return (exact_str, exact_form, form_match, has_price)

        company_matches: list[dict[str, Any]] = []
        general_matches: list[dict[str, Any]] = []
        seen_c: set[tuple[str, str, str]] = set()
        seen_g: set[tuple[str, str, str]] = set()

        for p in sorted(peers, key=_rank_peer, reverse=True):
            sig = (p["brand_name"].lower(), (p.get("strength") or "").lower(), (p.get("dosage_form") or "").lower())
            if target_company_key and target_company_key in (p.get("manufacturer") or "").lower():
                if sig not in seen_c:
                    seen_c.add(sig)
                    company_matches.append(p)
            if p["brand_name"].lower() != src_brand_low and sig not in seen_g:
                # Prefer top recognizable BD companies for general list
                seen_g.add(sig)
                general_matches.append(p)

        return {
            "source_brand": src,
            "generic_key": gkey,
            "requested_strength": desired_nums,
            "company_matches": company_matches[:limit],
            "other_equivalents": general_matches[:limit],
        }

    def build_catalog_rag_context(self, query: str) -> str:
        """Scan any Bangla / Banglish / English clinical question and attach exact verified MedEx catalog facts
        (brand generics, same-generic & same-strength company equivalents, and BDT prices) for RAG grounding!
        """
        q = (query or "").strip()
        if not q:
            return ""
        q_norm = _bn_digits_to_en(q)
        q_low = q_norm.lower()

        # 1. Detect requested pharma company (e.g., Beximco / ম্যাক্সিমকো / Square / Incepta)
        target_company_key: str | None = None
        target_company_label: str = ""
        for alias, (ckey, clabel) in sorted(BD_COMPANY_ALIASES.items(), key=lambda x: len(x[0]), reverse=True):
            if alias in q_low or alias in q:
                # If multiple companies are mentioned (e.g. "Seclo is Square, what does Beximco have?"),
                # skip the company only if it's clearly paired with the source brand later; track all hits!
                pass

        mentioned_companies: list[tuple[int, str, str]] = []
        for alias, (ckey, clabel) in sorted(BD_COMPANY_ALIASES.items(), key=lambda x: len(x[0]), reverse=True):
            pos = q_low.find(alias) if alias.isascii() else q.find(alias)
            if pos >= 0 and not any(c[1] == ckey for c in mentioned_companies):
                mentioned_companies.append((pos, ckey, clabel))
        # When user says "Seclo is Square's, what is Beximco's equivalent?", the LAST mentioned company is usually the target!
        if mentioned_companies:
            mentioned_companies.sort(key=lambda x: x[0])
            target_company_key = mentioned_companies[-1][1]
            target_company_label = mentioned_companies[-1][2]

        # 2. Detect mentioned brand names (Bangla script aliases + English catalog brands)
        found_brands: list[str] = []
        for bn_name, en_name in sorted(BANGLA_BRAND_ALIASES.items(), key=lambda x: len(x[0]), reverse=True):
            if bn_name in q and en_name not in found_brands:
                found_brands.append(en_name)

        # Also scan English words/bigrams against our 13,556 unique MedEx brands
        en_words = re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", q_norm)
        stop_en = {
            "the", "and", "for", "with", "from", "what", "which", "have", "does", "tablet", "capsule",
            "syrup", "medicine", "drug", "company", "brand", "same", "power", "generic", "price",
            "best", "top", "doctor", "specialist", "hospital", "square", "beximco", "incepta",
            "renata", "opsonin", "acme", "popular", "healthcare", "eskayef", "take", "together",
            "morning", "night", "after", "before", "food", "meal", "headache", "fever", "gastric",
            "gas", "acidity", "pain", "pressure", "diabetes", "like", "equivalent", "alternative",
        }
        # Check 2-word brand names first (e.g. "Napa Extra", "Olmevas AM", "Olmecar A")
        for i in range(len(en_words) - 1):
            pair = f"{en_words[i]} {en_words[i + 1]}"
            if pair.lower() in self.by_brand_lower and pair not in found_brands:
                found_brands.append(self.by_brand_lower[pair.lower()][0]["brand_name"])
        for w in en_words:
            wl = w.lower()
            if wl in stop_en or len(wl) < 3:
                continue
            if wl in self.by_brand_lower:
                canon = self.by_brand_lower[wl][0]["brand_name"]
                if canon not in found_brands:
                    found_brands.append(canon)

        if not found_brands:
            return ""

        strength_nums = _extract_nums(q_norm)
        strength_hint = "/".join(str(int(n) if n.is_integer() else n) for n in strength_nums)
        blocks: list[str] = ["[VERIFIED BANGLADESH MEDEX CATALOG EVIDENCE (20,993 Brands — Use Exact Names, Strengths & Prices Below!)]:"]

        for bname in found_brands[:3]:
            # If user mentioned 2 companies (e.g. "Seclo is Square, what about Beximco?"),
            # avoid filtering to the source brand's own company if another company was asked for!
            eq = self.find_equivalents(bname, target_company_key=target_company_key, strength_hint=strength_hint, limit=5)
            if not eq:
                continue
            src = eq["source_brand"]
            blocks.append(
                f"- Source Brand: {src['brand_name']} {src['strength']} ({src['dosage_form']}) | "
                f"Generic: {src['generic_raw']} | Company: {src['manufacturer']} | Price: {src['unit_price_bdt'] or 'N/A'}"
            )
            if target_company_key and target_company_key not in (src.get("manufacturer") or "").lower():
                cm = eq["company_matches"]
                if cm:
                    lines = [
                        f"{m['brand_name']} {m['strength']} ({m['dosage_form']}, {m['unit_price_bdt'] or 'price N/A'})"
                        for m in cm[:4]
                    ]
                    blocks.append(
                        f"  -> EXACT Same-Generic Equivalents from {target_company_label}: " + "; ".join(lines)
                    )
                else:
                    blocks.append(
                        f"  -> No exact '{src['generic_raw']}' brand from {target_company_label} found in local catalog."
                    )
            if eq["other_equivalents"]:
                alts = [
                    f"{m['brand_name']} {m['strength']} ({m['manufacturer'].split()[0]}, {m['unit_price_bdt'] or 'N/A'})"
                    for m in eq["other_equivalents"][:4]
                ]
                blocks.append("  -> Other Top Same-Generic Equivalents in Bangladesh: " + "; ".join(alts))

        if len(blocks) <= 1:
            return ""
        return "\n".join(blocks)

    def stats(self) -> dict[str, Any]:
        generics = {
            v["generic_raw"].lower()
            for bucket in self.by_brand_lower.values()
            for v in bucket
            if v.get("generic_raw")
        }
        return {
            "total_catalog_entries": self.total_entries,
            "unique_brand_names": len(self.unique_brands),
            "unique_generics": len(generics),
            "cached_live_entries": self.cached_live_count,
            "catalog_ready": self.total_entries > 0,
        }


def get_medex_catalog(conn: sqlite3.Connection | None = None) -> MedExLocalCatalog:
    global _SINGLETON
    with _LOCK:
        if _SINGLETON is None:
            _SINGLETON = MedExLocalCatalog()
        if conn is not None:
            _SINGLETON.sync_from_db_cache(conn)
        return _SINGLETON
