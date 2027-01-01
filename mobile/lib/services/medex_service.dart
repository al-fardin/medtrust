import 'dart:convert';
import 'package:http/http.dart' as http;

class MedicineProfile {
  final String brandName;
  final String dosageForm;
  final String genericRaw;
  final List<String> normalizedIngredients;
  final String strength;
  final String manufacturer;
  final String unitPriceBdt;
  final String source;
  final String sourceUrl;
  final String correctedFrom;
  final bool found;

  MedicineProfile({
    required this.brandName,
    required this.dosageForm,
    required this.genericRaw,
    required this.normalizedIngredients,
    required this.strength,
    required this.manufacturer,
    required this.unitPriceBdt,
    required this.source,
    required this.sourceUrl,
    this.correctedFrom = '',
    required this.found,
  });

  factory MedicineProfile.fromJson(Map<String, dynamic> j) {
    return MedicineProfile(
      brandName: (j['brand_name'] ?? '').toString(),
      dosageForm: (j['dosage_form'] ?? '').toString(),
      genericRaw: (j['generic_raw'] ?? '').toString(),
      normalizedIngredients: (j['normalized_ingredients'] as List? ?? [])
          .map((e) => e.toString())
          .toList(),
      strength: (j['strength'] ?? '').toString(),
      manufacturer: (j['manufacturer'] ?? '').toString(),
      unitPriceBdt: (j['unit_price_bdt'] ?? '').toString(),
      source: (j['source'] ?? '').toString(),
      sourceUrl: (j['source_url'] ?? '').toString(),
      correctedFrom: (j['corrected_from'] ?? '').toString(),
      found: j['found'] == true,
    );
  }
}

class TherapeuticSimilarity {
  final bool samePurpose;
  final bool sameDrugClass;
  final String prescribedPurposeEn;
  final String prescribedPurposeBn;
  final String pharmacyPurposeEn;
  final String pharmacyPurposeBn;
  final String prescribedClassEn;
  final String prescribedClassBn;
  final String pharmacyClassEn;
  final String pharmacyClassBn;
  final String similarityNoteEn;
  final String similarityNoteBn;

  const TherapeuticSimilarity({
    this.samePurpose = false,
    this.sameDrugClass = false,
    this.prescribedPurposeEn = '',
    this.prescribedPurposeBn = '',
    this.pharmacyPurposeEn = '',
    this.pharmacyPurposeBn = '',
    this.prescribedClassEn = '',
    this.prescribedClassBn = '',
    this.pharmacyClassEn = '',
    this.pharmacyClassBn = '',
    this.similarityNoteEn = '',
    this.similarityNoteBn = '',
  });

  factory TherapeuticSimilarity.fromJson(Map<String, dynamic>? j) {
    if (j == null) return const TherapeuticSimilarity();
    return TherapeuticSimilarity(
      samePurpose: j['same_purpose'] == true,
      sameDrugClass: j['same_drug_class'] == true,
      prescribedPurposeEn: (j['prescribed_purpose_en'] ?? '').toString(),
      prescribedPurposeBn: (j['prescribed_purpose_bn'] ?? '').toString(),
      pharmacyPurposeEn: (j['pharmacy_purpose_en'] ?? '').toString(),
      pharmacyPurposeBn: (j['pharmacy_purpose_bn'] ?? '').toString(),
      prescribedClassEn: (j['prescribed_class_en'] ?? '').toString(),
      prescribedClassBn: (j['prescribed_class_bn'] ?? '').toString(),
      pharmacyClassEn: (j['pharmacy_class_en'] ?? '').toString(),
      pharmacyClassBn: (j['pharmacy_class_bn'] ?? '').toString(),
      similarityNoteEn: (j['similarity_note_en'] ?? '').toString(),
      similarityNoteBn: (j['similarity_note_bn'] ?? '').toString(),
    );
  }
}

class MedicineCompareOutcome {
  final String verdict;
  final bool isSameMedicine;
  final String riskLevel; // green | amber | red
  final String headlineEn;
  final String headlineBn;
  final String explanationEn;
  final String explanationBn;
  final TherapeuticSimilarity similarity;
  final List<String> matchedIngredients;
  final List<String> missingInPharmacy;
  final List<String> extraInPharmacy;
  final String priceNote;
  final String pharmacistQuestion;
  final MedicineProfile prescribed;
  final MedicineProfile pharmacy;

  MedicineCompareOutcome({
    required this.verdict,
    required this.isSameMedicine,
    required this.riskLevel,
    required this.headlineEn,
    required this.headlineBn,
    required this.explanationEn,
    required this.explanationBn,
    this.similarity = const TherapeuticSimilarity(),
    required this.matchedIngredients,
    required this.missingInPharmacy,
    required this.extraInPharmacy,
    required this.priceNote,
    required this.pharmacistQuestion,
    required this.prescribed,
    required this.pharmacy,
  });

  factory MedicineCompareOutcome.fromJson(Map<String, dynamic> j) {
    return MedicineCompareOutcome(
      verdict: (j['verdict'] ?? 'UNVERIFIED').toString(),
      isSameMedicine: j['is_same_medicine'] == true,
      riskLevel: (j['risk_level'] ?? 'amber').toString(),
      headlineEn: (j['headline_en'] ?? '').toString(),
      headlineBn: (j['headline_bn'] ?? '').toString(),
      explanationEn: (j['explanation_en'] ?? '').toString(),
      explanationBn: (j['explanation_bn'] ?? '').toString(),
      similarity: TherapeuticSimilarity.fromJson(j['therapeutic_similarity'] as Map<String, dynamic>?),
      matchedIngredients: (j['matched_ingredients'] as List? ?? []).map((e) => e.toString()).toList(),
      missingInPharmacy: (j['missing_in_pharmacy'] as List? ?? []).map((e) => e.toString()).toList(),
      extraInPharmacy: (j['extra_in_pharmacy'] as List? ?? []).map((e) => e.toString()).toList(),
      priceNote: (j['price_note'] ?? '').toString(),
      pharmacistQuestion: (j['pharmacist_question'] ?? '').toString(),
      prescribed: MedicineProfile.fromJson((j['prescribed'] as Map<String, dynamic>?) ?? {}),
      pharmacy: MedicineProfile.fromJson((j['pharmacy'] as Map<String, dynamic>?) ?? {}),
    );
  }
}

/// Native Dart Live MedEx Bangladesh + Curated Formulary + OpenFDA Comparator
/// Works standalone on Android even before a cloud backend server is configured,
/// and seamlessly delegates to the MedTrust backend API when connected!
class NativeMedExService {
  static const _headers = {
    'User-Agent': 'Mozilla/5.0 (Linux; Android 14) MedTrustMobile/1.0',
    'Accept': 'text/html,application/xhtml+xml',
  };

  static const _salts = {
    'besilate', 'besylate', 'medoxomil', 'hydrochloride', 'hcl', 'sodium',
    'potassium', 'calcium', 'magnesium', 'trihydrate', 'dihydrate', 'monohydrate',
    'maleate', 'fumarate', 'succinate', 'tartrate', 'sulfate', 'sulphate',
    'phosphate', 'citrate', 'mesylate', 'acetate', 'hemihydrate', 'anhydrous',
    'gluconate', 'lactate', 'carbonate', 'nitrate', 'bromide', 'chloride', 'ip', 'bp', 'usp',
  };

  static const _synonyms = {
    'acetaminophen': 'paracetamol',
    'salbutamol': 'albuterol',
    'frusemide': 'furosemide',
    'lignocaine': 'lidocaine',
    'adrenaline': 'epinephrine',
    'cholecalciferol': 'vitamin d3',
    'colecalciferol': 'vitamin d3',
  };

  static const _fdcModifiers = {
    'a', 'am', 'as', 'd', 'ds', 'er', 'sr', 'xr', 'cr', 'mr', 'dr', 'm', 'h',
    'hct', 'plus', 'extra', 'forte', 'duo', 'combo', 'max', 'pro', 'cv', 'cl',
  };

  // Built-in local fallback for common Bangladeshi FDCs not listed verbatim on MedEx
  static const Map<String, Map<String, dynamic>> _curatedFallback = {
    'bizoran': {'generic': 'Amlodipine + Olmesartan', 'ing': ['amlodipine', 'olmesartan'], 'strength': '5 mg+20 mg'},
    'olmecar a': {'generic': 'Amlodipine + Olmesartan', 'ing': ['amlodipine', 'olmesartan'], 'strength': '5 mg+20 mg'},
    'seclo': {'generic': 'Omeprazole', 'ing': ['omeprazole'], 'strength': '20 mg'},
    'losectil': {'generic': 'Omeprazole', 'ing': ['omeprazole'], 'strength': '20 mg'},
    'sergel': {'generic': 'Esomeprazole', 'ing': ['esomeprazole'], 'strength': '20 mg'},
    'maxpro': {'generic': 'Esomeprazole', 'ing': ['esomeprazole'], 'strength': '20 mg'},
    'napa': {'generic': 'Paracetamol', 'ing': ['paracetamol'], 'strength': '500 mg'},
    'napa extra': {'generic': 'Paracetamol + Caffeine', 'ing': ['paracetamol', 'caffeine'], 'strength': '500 mg+65 mg'},
    'ace': {'generic': 'Paracetamol', 'ing': ['paracetamol'], 'strength': '500 mg'},
    'ace plus': {'generic': 'Paracetamol + Caffeine', 'ing': ['paracetamol', 'caffeine'], 'strength': '500 mg+65 mg'},
    'amlocard': {'generic': 'Amlodipine', 'ing': ['amlodipine'], 'strength': '5 mg'},
    'clopid': {'generic': 'Clopidogrel', 'ing': ['clopidogrel'], 'strength': '75 mg'},
    'ecosprin': {'generic': 'Aspirin', 'ing': ['aspirin'], 'strength': '75 mg'},
    'atova': {'generic': 'Atorvastatin', 'ing': ['atorvastatin'], 'strength': '20 mg'},
    'comet': {'generic': 'Metformin', 'ing': ['metformin'], 'strength': '500 mg'},
    'monas': {'generic': 'Montelukast', 'ing': ['montelukast'], 'strength': '10 mg'},
    'fexo': {'generic': 'Fexofenadine', 'ing': ['fexofenadine'], 'strength': '120 mg'},
  };

  static String _stripTags(String raw) {
    return raw
        .replaceAll(RegExp(r'<[^>]+>'), ' ')
        .replaceAll('&amp;', '&')
        .replaceAll('&nbsp;', ' ')
        .replaceAll('&#x9F3;', '৳')
        .replaceAll('&#2547;', '৳')
        .replaceAll(RegExp(r'\s+'), ' ')
        .trim();
  }

  static String normalizeMolecule(String raw) {
    final cleaned = raw
        .toLowerCase()
        .replaceAll(RegExp(r'\(.*?\)'), ' ')
        .replaceAll(RegExp(r'[^a-z0-9\s\-]'), ' ');
    var tokens = cleaned.split(RegExp(r'\s+')).where((t) => t.isNotEmpty && !_salts.contains(t)).toList();
    if (tokens.isEmpty) {
      tokens = cleaned.split(RegExp(r'\s+')).where((t) => t.isNotEmpty).toList();
    }
    final joined = tokens.join(' ').trim();
    return _synonyms[joined] ?? joined;
  }

  static List<String> splitIngredients(String raw) {
    if (raw.trim().isEmpty) return [];
    final parts = raw.split(RegExp(r'\s*\+\s*|\s*,\s*|\s+and\s+', caseSensitive: false));
    final out = <String>[];
    for (final p in parts) {
      final n = normalizeMolecule(p);
      if (n.isNotEmpty && !out.contains(n)) out.add(n);
    }
    return out;
  }

  static List<double> extractStrengthNumbers(String text) {
    final matches = RegExp(r'(?<![a-zA-Z])\d+(?:\.\d+)?(?=\s*(?:mg|mcg|gm|g|ml|iu|u|%|/|\+|$|\s))', caseSensitive: false)
        .allMatches(text);
    final nums = <double>[];
    for (final m in matches) {
      final v = double.tryParse(m.group(0) ?? '');
      if (v != null && v > 0 && v < 2000) nums.add(v);
    }
    nums.sort();
    return nums;
  }

  static String extractCoreBrand(String raw) {
    var c = raw.replaceAll(RegExp(r'\b\d+(?:\.\d+)?\s*/\s*\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%)?\b', caseSensitive: false), '');
    c = c.replaceAll(RegExp(r'\b\d+(?:\.\d+)?\s*(?:mg|mcg|gm|g|ml|iu|u|%)\b', caseSensitive: false), '');
    c = c.replaceAll(RegExp(r'\b\d+(?:\.\d+)?\b'), '');
    c = c.replaceAll(RegExp(r'\b(tab|tablet|cap|capsule|syp|syrup|inj|injection)\b', caseSensitive: false), '');
    c = c.replaceAll(RegExp(r'\s+'), ' ').trim();
    return c.isNotEmpty ? c : raw.trim();
  }

  static int _levenshtein(String a, String b) {
    if (a == b) return 0;
    if (a.isEmpty) return b.length;
    if (b.isEmpty) return a.length;
    var prev = List<int>.generate(b.length + 1, (i) => i);
    for (var i = 1; i <= a.length; i++) {
      final curr = List<int>.filled(b.length + 1, 0);
      curr[0] = i;
      for (var j = 1; j <= b.length; j++) {
        final cost = a[i - 1] == b[j - 1] ? 0 : 1;
        curr[j] = [curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost].reduce((x, y) => x < y ? x : y);
      }
      prev = curr;
    }
    return prev[b.length];
  }

  static String _phonetic(String s) {
    var t = s.toLowerCase().replaceAll(RegExp(r'[^a-z0-9]'), '');
    t = t.replaceAll('ph', 'f').replaceAll('ck', 'c').replaceAll('k', 'c').replaceAll('z', 's').replaceAll('y', 'i');
    return t.replaceAllMapped(RegExp(r'(.)\1+'), (m) => m.group(1)!);
  }

  static bool isSafeFuzzyMatch(String query, String candidate) {
    final qToks = query.toLowerCase().split(RegExp(r'[^a-z0-9]+')).where((t) => t.isNotEmpty).toList();
    final mToks = candidate.toLowerCase().split(RegExp(r'[^a-z0-9]+')).where((t) => t.isNotEmpty).toList();
    if (qToks.isEmpty || mToks.isEmpty) return false;
    final qMods = qToks.skip(1).toList();
    final mMods = mToks.skip(1).toList();
    if (qMods.length != mMods.length) return false;
    for (var i = 0; i < qMods.length; i++) {
      if (qMods[i] == mMods[i]) continue;
      if (qMods[i].length >= 4 && mMods[i].length >= 4 && _levenshtein(qMods[i], mMods[i]) <= 1) continue;
      return false;
    }
    final pq = _phonetic(qToks.first);
    final pm = _phonetic(mToks.first);
    if (pq.isEmpty || pm.isEmpty) return false;
    if (pq == pm) return true;
    if (pq[0] != pm[0]) return false;
    final dist = _levenshtein(qToks.first, mToks.first) < _levenshtein(pq, pm)
        ? _levenshtein(qToks.first, mToks.first)
        : _levenshtein(pq, pm);
    final minLen = qToks.first.length < mToks.first.length ? qToks.first.length : mToks.first.length;
    final maxAllowed = minLen < 4 ? 0 : (minLen <= 5 ? 1 : 2);
    return dist <= maxAllowed;
  }

  static bool brandNamesMatch(String coreBrand, String medexBrand) {
    final qToks = coreBrand.toLowerCase().split(RegExp(r'[^a-z0-9]+')).where((t) => t.isNotEmpty).toList();
    final mToks = medexBrand.toLowerCase().split(RegExp(r'[^a-z0-9]+')).where((t) => t.isNotEmpty).toList();
    if (qToks.isEmpty || mToks.isEmpty) return false;
    if (qToks.join(' ') == mToks.join(' ')) return true;
    if (qToks.first != mToks.first) {
      if (qToks.length == 1 && mToks.length == 1 && qToks.first.length >= 5) {
        return mToks.first.startsWith(qToks.first) || qToks.first.startsWith(mToks.first);
      }
      return false;
    }
    if (qToks.length > 1) {
      return qToks.skip(1).every((t) => mToks.contains(t));
    }
    return !mToks.skip(1).any((t) => _fdcModifiers.contains(t));
  }

  static MedicineProfile? _parseMedExHtml(String html, String url) {
    final h1Match = RegExp(r'<h1[^>]*class="[^"]*brand[^"]*"[^>]*>(.*?)</h1>', dotAll: true, caseSensitive: false).firstMatch(html)
        ?? RegExp(r'<h1[^>]*>(.*?)</h1>', dotAll: true, caseSensitive: false).firstMatch(html);
    var brandName = '';
    var dosageForm = '';
    if (h1Match != null) {
      final inner = h1Match.group(1) ?? '';
      final fMatch = RegExp(r'title="Dosage Form"[^>]*>(.*?)</small>', dotAll: true, caseSensitive: false).firstMatch(inner);
      if (fMatch != null) dosageForm = _stripTags(fMatch.group(1) ?? '');
      brandName = _stripTags(inner.replaceAll(RegExp(r'<small[^>]*>.*?</small>', dotAll: true, caseSensitive: false), ''));
    }

    final genMatch = RegExp(r'title="Generic Name"[^>]*>(.*?)</div>', dotAll: true, caseSensitive: false).firstMatch(html);
    final genericRaw = genMatch != null ? _stripTags(genMatch.group(1) ?? '') : '';

    final strMatch = RegExp(r'title="Strength"[^>]*>(.*?)</div>', dotAll: true, caseSensitive: false).firstMatch(html);
    final strength = strMatch != null ? _stripTags(strMatch.group(1) ?? '') : '';

    final mfgMatch = RegExp(r'title="Manufactured by"[^>]*>\s*<a[^>]*>(.*?)</a>', dotAll: true, caseSensitive: false).firstMatch(html);
    final manufacturer = mfgMatch != null ? _stripTags(mfgMatch.group(1) ?? '') : '';

    var unitPrice = '';
    final priceBlock = RegExp(r'Unit Price:\s*</span>\s*<span[^>]*>(.*?)</span>', dotAll: true, caseSensitive: false).firstMatch(html);
    if (priceBlock != null) {
      final txt = _stripTags(priceBlock.group(1) ?? '');
      final pOnly = RegExp(r'৳\s*\d+(?:\.\d{1,2})?').firstMatch(txt);
      unitPrice = pOnly?.group(0) ?? txt;
    } else {
      final fallbackPrice = RegExp(r'৳\s*\d+(?:\.\d{1,2})?').firstMatch(html);
      if (fallbackPrice != null) unitPrice = fallbackPrice.group(0) ?? '';
    }

    final ingredients = splitIngredients(genericRaw);
    if (brandName.isEmpty || ingredients.isEmpty) return null;
    return MedicineProfile(
      brandName: brandName,
      dosageForm: dosageForm,
      genericRaw: genericRaw,
      normalizedIngredients: ingredients,
      strength: strength,
      manufacturer: manufacturer,
      unitPriceBdt: unitPrice,
      source: 'MedEx Bangladesh (Live)',
      sourceUrl: url,
      found: true,
    );
  }

  static Future<MedicineProfile> resolveMedicine(String rawQuery) async {
    final q = rawQuery.trim();
    final core = extractCoreBrand(q);
    final desiredNums = extractStrengthNumbers(q);

    // Tier 1: Direct Live MedEx Bangladesh lookup
    try {
      final searchUri = Uri.https('medex.com.bd', '/search', {'search': core});
      final resp = await http.get(searchUri, headers: _headers).timeout(const Duration(seconds: 9));
      if (resp.statusCode == 200) {
        final rawLinks = RegExp(r'https://medex\.com\.bd/brands/\d+/[a-zA-Z0-9\-_]+')
            .allMatches(resp.body)
            .map((m) => m.group(0)!)
            .toSet()
            .toList();

        final coreSlug = core.toLowerCase().replaceAll(RegExp(r'[^a-z0-9]+'), '-').replaceAll(RegExp(r'^-|-$'), '');
        rawLinks.sort((a, b) {
          int score(String u) {
            final slug = u.split('/').last.toLowerCase();
            var s = 0;
            if (slug == coreSlug || RegExp('^${RegExp.escape(coreSlug)}-\\d').hasMatch(slug)) s += 100;
            if (slug.startsWith('$coreSlug-') || slug == coreSlug) s += 40;
            final slugNums = extractStrengthNumbers(slug.replaceAll('-', ' '));
            if (desiredNums.isNotEmpty && desiredNums.any((n) => slugNums.contains(n))) s += 20;
            if (slug.contains(coreSlug)) s += 10;
            return s;
          }
          return score(b).compareTo(score(a));
        });

        MedicineProfile? best;
        final limit = desiredNums.isNotEmpty ? 4 : 2;
        for (final url in rawLinks.take(limit)) {
          final r2 = await http.get(Uri.parse(url), headers: _headers).timeout(const Duration(seconds: 8));
          if (r2.statusCode != 200) continue;
          final parsed = _parseMedExHtml(r2.body, url);
          if (parsed == null || !brandNamesMatch(core, parsed.brandName)) continue;
          best ??= parsed;
          if (desiredNums.isNotEmpty) {
            final pNums = extractStrengthNumbers(parsed.strength);
            if (pNums.join(',') == desiredNums.join(',')) {
              return parsed;
            }
          } else {
            return parsed;
          }
        }
        if (best != null) return best;
      }
    } catch (_) {
      // Fall through cleanly to Tier 2 & Tier 3
    }

    // Tier 2: Built-in Curated BD Formulary (Exact or safe 1-2 char typo match)
    final key = core.toLowerCase();
    String? matchedKey = _curatedFallback.containsKey(key) ? key : null;
    if (matchedKey == null) {
      for (final k in _curatedFallback.keys) {
        if (isSafeFuzzyMatch(core, k)) {
          matchedKey = k;
          break;
        }
      }
    }
    if (matchedKey != null) {
      final entry = _curatedFallback[matchedKey]!;
      return MedicineProfile(
        brandName: matchedKey.split(' ').map((w) => w.isEmpty ? '' : w[0].toUpperCase() + w.substring(1)).join(' '),
        dosageForm: 'Oral',
        genericRaw: entry['generic'] as String,
        normalizedIngredients: List<String>.from(entry['ing'] as List),
        strength: desiredNums.isNotEmpty
            ? desiredNums.map((n) => '${n == n.roundToDouble() ? n.toInt() : n} mg').join(' + ')
            : entry['strength'] as String,
        manufacturer: 'Curated Reference',
        unitPriceBdt: '',
        source: 'MedTrust Curated Formulary',
        sourceUrl: '',
        correctedFrom: matchedKey != key ? core : '',
        found: true,
      );
    }

    // Tier 3: OpenFDA Official International Database
    try {
      final fdaUri = Uri.parse(
        'https://api.fda.gov/drug/label.json?search=openfda.brand_name:"${Uri.encodeComponent(core)}"&limit=1',
      );
      final r = await http.get(fdaUri).timeout(const Duration(seconds: 7));
      if (r.statusCode == 200) {
        final data = jsonDecode(r.body) as Map<String, dynamic>;
        final results = data['results'] as List? ?? [];
        if (results.isNotEmpty) {
          final ofda = (results.first as Map<String, dynamic>)['openfda'] as Map<String, dynamic>? ?? {};
          final generics = (ofda['generic_name'] as List? ?? ofda['substance_name'] as List? ?? [])
              .map((e) => e.toString())
              .toList();
          if (generics.isNotEmpty) {
            final genericRaw = generics.take(3).join(' + ');
            return MedicineProfile(
              brandName: ((ofda['brand_name'] as List?)?.first ?? core).toString(),
              dosageForm: ((ofda['route'] as List?)?.first ?? '').toString(),
              genericRaw: genericRaw,
              normalizedIngredients: splitIngredients(genericRaw),
              strength: desiredNums.isNotEmpty ? desiredNums.join(' / ') : '',
              manufacturer: ((ofda['manufacturer_name'] as List?)?.first ?? '').toString(),
              unitPriceBdt: '',
              source: 'OpenFDA Official Database',
              sourceUrl: 'https://open.fda.gov/apis/drug/label/',
              found: true,
            );
          }
        }
      }
    } catch (_) {}

    return MedicineProfile(
      brandName: q,
      dosageForm: '',
      genericRaw: '',
      normalizedIngredients: const [],
      strength: '',
      manufacturer: '',
      unitPriceBdt: '',
      source: 'Not Found Automatically',
      sourceUrl: 'https://medex.com.bd/search?search=${Uri.encodeComponent(core)}',
      found: false,
    );
  }

  static Future<MedicineCompareOutcome> compareStandalone(String medA, String medB) async {
    final results = await Future.wait([resolveMedicine(medA), resolveMedicine(medB)]);
    final a = results[0];
    final b = results[1];

    if (!a.found || !b.found) {
      final missing = [if (!a.found) medA, if (!b.found) medB].join(', ');
      return MedicineCompareOutcome(
        verdict: 'UNVERIFIED',
        isSameMedicine: false,
        riskLevel: 'amber',
        headlineEn: 'Could Not Verify Both Medicines Automatically',
        headlineBn: 'দুটি ওষুধের তথ্য সম্পূর্ণভাবে যাচাই করা যায়নি',
        explanationEn: 'Could not auto-verify composition for: $missing. Check the generic name printed on both medicine strips and confirm with your doctor.',
        explanationBn: '$missing-এর জেনেরিক তথ্য অটোমেটিক পাওয়া যায়নি। ওষুধের পাতার গায়ে লেখা Generic Name মিলিয়ে ডাক্তার বা ফার্মাসিস্টের সাথে কনফার্ম করুন।',
        matchedIngredients: const [],
        missingInPharmacy: const [],
        extraInPharmacy: const [],
        priceNote: '',
        pharmacistQuestion: 'Please show me the exact generic ingredient name and mg strength on the strip.',
        prescribed: a,
        pharmacy: b,
      );
    }

    final setA = a.normalizedIngredients.toSet();
    final setB = b.normalizedIngredients.toSet();
    final matched = setA.intersection(setB).toList()..sort();
    final missingInB = setA.difference(setB).toList()..sort();
    final extraInB = setB.difference(setA).toList()..sort();

    final numsA = extractStrengthNumbers(medA).isNotEmpty ? extractStrengthNumbers(medA) : extractStrengthNumbers(a.strength);
    final numsB = extractStrengthNumbers(medB).isNotEmpty ? extractStrengthNumbers(medB) : extractStrengthNumbers(b.strength);
    final strengthMismatch = numsA.isNotEmpty && numsB.isNotEmpty && numsA.join(',') != numsB.join(',');

    final priceNote = (a.unitPriceBdt.isNotEmpty && b.unitPriceBdt.isNotEmpty)
        ? 'MedEx Price: ${a.brandName} (${a.unitPriceBdt}) vs ${b.brandName} (${b.unitPriceBdt})'
        : (a.unitPriceBdt.isNotEmpty ? 'MedEx Price: ${a.unitPriceBdt}' : (b.unitPriceBdt.isNotEmpty ? 'MedEx Price: ${b.unitPriceBdt}' : ''));

    if (missingInB.isNotEmpty || extraInB.isNotEmpty) {
      return MedicineCompareOutcome(
        verdict: 'DIFFERENT_MEDICINE',
        isSameMedicine: false,
        riskLevel: 'red',
        headlineEn: 'Different Medicine — Do NOT Auto-Substitute',
        headlineBn: 'এটি এক ওষুধ নয়! ডাক্তারের অনুমতি ছাড়া খাবেন না',
        explanationEn: '${a.brandName} contains [${a.genericRaw}], whereas ${b.brandName} contains [${b.genericRaw}]. Do not substitute different generic molecules without your doctor\'s approval.',
        explanationBn: 'ডাক্তারের লেখা ${a.brandName}-এ আছে [${a.genericRaw}], কিন্তু ফার্মেসির দেওয়া ${b.brandName}-এ আছে [${b.genericRaw}]। মূল উপাদান আলাদা হওয়ায় ডাক্তারের অনুমতি ছাড়া বদলে খাবেন না।',
        matchedIngredients: matched,
        missingInPharmacy: missingInB,
        extraInPharmacy: extraInB,
        priceNote: priceNote,
        pharmacistQuestion: 'My prescription lists ${a.brandName} (${a.genericRaw}), but this strip is ${b.brandName} (${b.genericRaw}). Please provide the exact same generic molecule.',
        prescribed: a,
        pharmacy: b,
      );
    }

    if (strengthMismatch) {
      return MedicineCompareOutcome(
        verdict: 'SAME_GENERIC_DIFFERENT_STRENGTH_OR_FORM',
        isSameMedicine: false,
        riskLevel: 'amber',
        headlineEn: 'Same Generic, Different Strength — Check Before Taking',
        headlineBn: 'মূল ওষুধ এক, কিন্তু পাওয়ার (mg) আলাদা — যাচাই করুন',
        explanationEn: 'Both ${a.brandName} and ${b.brandName} contain [${a.genericRaw}], but strength differs (${a.strength} vs ${b.strength}).',
        explanationBn: '${a.brandName} এবং ${b.brandName} দুটোতেই [${a.genericRaw}] আছে, তবে পাওয়ার আলাদা (${a.strength} বনাম ${b.strength})। সঠিক পাওয়ার ছাড়া খাবেন না।',
        matchedIngredients: matched,
        missingInPharmacy: const [],
        extraInPharmacy: const [],
        priceNote: priceNote,
        pharmacistQuestion: 'Both contain ${a.genericRaw}, but the mg strength looks different from my prescription.',
        prescribed: a,
        pharmacy: b,
      );
    }

    return MedicineCompareOutcome(
      verdict: 'EXACT_EQUIVALENT',
      isSameMedicine: true,
      riskLevel: 'green',
      headlineEn: 'Exact Same Medicine (Verified Brand Equivalent)',
      headlineBn: 'হ্যাঁ, দুটি একদম একই ওষুধ! (ভিন্ন ব্র্যান্ড, একই জেনেরিক)',
      explanationEn: 'Both ${a.brandName} and ${b.brandName} contain the exact same active generic ingredient(s) [${a.genericRaw}] with matching strength (${a.strength.isNotEmpty ? a.strength : b.strength}).',
      explanationBn: '${a.brandName} এবং ${b.brandName} ভিন্ন কোম্পানির ব্র্যান্ড হলেও এদের মূল অ্যাক্টিভ উপাদান [${a.genericRaw}] ও মাত্রা হুবহু এক। খাওয়ার আগে পাতার গায়ে লেখা mg একবার মিলিয়ে নিন।',
      matchedIngredients: matched,
      missingInPharmacy: const [],
      extraInPharmacy: const [],
      priceNote: priceNote,
      pharmacistQuestion: 'Just confirming the exact mg strength on this strip matches my prescription.',
      prescribed: a,
      pharmacy: b,
    );
  }
}
