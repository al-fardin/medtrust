import 'package:flutter/material.dart';
import '../services/medex_service.dart';
import '../services/medtrust_api.dart';
import '../theme.dart';

class CompareScreen extends StatefulWidget {
  final MedTrustApiClient api;
  final bool isBangla;
  const CompareScreen({super.key, required this.api, required this.isBangla});

  @override
  State<CompareScreen> createState() => _CompareScreenState();
}

class _CompareScreenState extends State<CompareScreen> {
  final _prescribedCtrl = TextEditingController();
  final _pharmacyCtrl = TextEditingController();
  bool _loading = false;
  String? _error;
  MedicineCompareOutcome? _result;

  static const _presets = [
    ('Seclo 20 vs Losectil 20', 'Seclo 20', 'Losectil 20'),
    ('Remmo 20 vs Seclo 20', 'Remmo 20', 'Seclo 20'),
    ('Bizoran 5/20 vs Olmevas AM 5/20', 'Bizoran 5/20', 'Olmevas AM 5/20'),
    ('Napa 500 vs Napa Extra', 'Napa 500', 'Napa Extra'),
  ];

  @override
  void dispose() {
    _prescribedCtrl.dispose();
    _pharmacyCtrl.dispose();
    super.dispose();
  }

  Future<void> _compare([String? a, String? b]) async {
    final medA = (a ?? _prescribedCtrl.text).trim();
    final medB = (b ?? _pharmacyCtrl.text).trim();
    if (medA.isEmpty || medB.isEmpty) {
      setState(() => _error = widget.isBangla
          ? 'ডাক্তারের ও ফার্মেসির দুটি ওষুধের নাম লিখুন।'
          : 'Please enter both the prescribed medicine and the pharmacy brand.');
      return;
    }
    if (a != null) _prescribedCtrl.text = a;
    if (b != null) _pharmacyCtrl.text = b;
    FocusScope.of(context).unfocus();
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final outcome = await widget.api.compareMedicines(medA, medB);
      if (mounted) setState(() => _result = outcome);
    } catch (_) {
      if (mounted) {
        setState(() => _error = widget.isBangla
            ? 'এই মুহূর্তে ওষুধ যাচাই করা যাচ্ছে না। অনুগ্রহ করে ইন্টারনেট সংযোগ দেখে আবার চেষ্টা করুন।'
            : 'Could not compare medicines right now. Please check your connection and try again.');
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Color _riskColor(String level) {
    if (level == 'green') return MedTrustColors.emerald;
    if (level == 'amber') return MedTrustColors.amber;
    return MedTrustColors.rose;
  }

  IconData _riskIcon(String level) {
    if (level == 'green') return Icons.verified_rounded;
    if (level == 'amber') return Icons.info_rounded;
    return Icons.gpp_bad_rounded;
  }

  String _verdictPillLabel(MedicineCompareOutcome res, bool bn) {
    if (res.isSameMedicine) {
      return bn ? 'হুবহু একই ওষুধ' : 'EXACT EQUIVALENT';
    }
    if (res.verdict == 'SAME_GENERIC_DIFFERENT_STRENGTH_OR_FORM') {
      return bn ? 'পাওয়ার / ধরন আলাদা' : 'CHECK STRENGTH OR FORM';
    }
    if (res.similarity.sameDrugClass) {
      return bn ? 'ভিন্ন জেনেরিক • একই কাজ' : 'SAME PURPOSE • DIFFERENT GENERIC';
    }
    if (res.similarity.samePurpose) {
      return bn ? 'ভিন্ন ওষুধ • একই রোগের কাজ' : 'SIMILAR USE • DIFFERENT MEDICINE';
    }
    if (res.verdict == 'UNVERIFIED') {
      return bn ? 'তথ্য অসম্পূর্ণ' : 'NEEDS MANUAL CHECK';
    }
    return bn ? 'সম্পূর্ণ ভিন্ন ওষুধ' : 'DIFFERENT MEDICINE';
  }

  Widget _buildComparisonRow({
    required String label,
    required IconData icon,
    required Widget left,
    required Widget right,
    bool highlightMatch = false,
  }) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 11),
      decoration: BoxDecoration(
        color: highlightMatch
            ? MedTrustColors.emerald.withValues(alpha: 0.08)
            : Colors.black.withValues(alpha: 0.22),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(
          color: highlightMatch
              ? MedTrustColors.emerald.withValues(alpha: 0.28)
              : Colors.white.withValues(alpha: 0.07),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, size: 13, color: MedTrustColors.violetLight),
              const SizedBox(width: 6),
              Text(
                label.toUpperCase(),
                style: const TextStyle(
                  fontSize: 9.5,
                  fontWeight: FontWeight.w800,
                  letterSpacing: 0.7,
                  color: MedTrustColors.textMuted,
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(child: left),
              Container(
                width: 1,
                height: 30,
                margin: const EdgeInsets.symmetric(horizontal: 10),
                color: Colors.white.withValues(alpha: 0.12),
              ),
              Expanded(child: right),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildResultWindow(MedicineCompareOutcome res, bool bn) {
    final accent = _riskColor(res.riskLevel);
    final sim = res.similarity;
    final pA = res.prescribed;
    final pB = res.pharmacy;
    final purposeA = bn ? sim.prescribedPurposeBn : sim.prescribedPurposeEn;
    final purposeB = bn ? sim.pharmacyPurposeBn : sim.pharmacyPurposeEn;
    final classA = bn ? sim.prescribedClassBn : sim.prescribedClassEn;
    final classB = bn ? sim.pharmacyClassBn : sim.pharmacyClassEn;
    final simNote = bn ? sim.similarityNoteBn : sim.similarityNoteEn;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // 1. Sleek Hero Verdict Card
        Container(
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(26),
            gradient: LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [
                accent.withValues(alpha: 0.24),
                const Color(0xFF170D2C).withValues(alpha: 0.94),
              ],
            ),
            border: Border.all(color: accent.withValues(alpha: 0.55), width: 1.3),
            boxShadow: [
              BoxShadow(
                color: accent.withValues(alpha: 0.18),
                blurRadius: 24,
                offset: const Offset(0, 10),
              ),
            ],
          ),
          padding: const EdgeInsets.all(18),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  Container(
                    width: 48,
                    height: 48,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: accent.withValues(alpha: 0.20),
                      border: Border.all(color: accent.withValues(alpha: 0.55)),
                    ),
                    child: Icon(_riskIcon(res.riskLevel), color: accent, size: 26),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
                          decoration: BoxDecoration(
                            color: accent.withValues(alpha: 0.18),
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(color: accent.withValues(alpha: 0.45)),
                          ),
                          child: Text(
                            _verdictPillLabel(res, bn),
                            style: TextStyle(
                              fontSize: 10,
                              fontWeight: FontWeight.w800,
                              letterSpacing: 0.4,
                              color: accent,
                            ),
                          ),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          bn ? res.headlineBn : res.headlineEn,
                          style: const TextStyle(
                            fontSize: 17,
                            fontWeight: FontWeight.w800,
                            color: Colors.white,
                            height: 1.25,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Text(
                bn ? res.explanationBn : res.explanationEn,
                style: const TextStyle(
                  fontSize: 13.5,
                  color: Color(0xFFF3EEFF),
                  height: 1.55,
                ),
              ),

              // Ingredient Match / Difference Chips
              if (res.matchedIngredients.isNotEmpty ||
                  res.missingInPharmacy.isNotEmpty ||
                  res.extraInPharmacy.isNotEmpty) ...[
                const SizedBox(height: 12),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    ...res.matchedIngredients
                        .where((m) => m.trim().isNotEmpty)
                        .map((m) => _statusPill(
                              Icons.check_circle_rounded,
                              '${bn ? "মিলেছে" : "Match"}: ${_cap(m)}',
                              MedTrustColors.emerald,
                            )),
                    ...res.missingInPharmacy
                        .where((m) => m.trim().isNotEmpty)
                        .map((m) => _statusPill(
                              Icons.remove_circle_rounded,
                              '${bn ? "নেই" : "Missing"}: ${_cap(m)}',
                              MedTrustColors.rose,
                            )),
                    ...res.extraInPharmacy
                        .where((m) => m.trim().isNotEmpty)
                        .map((m) => _statusPill(
                              Icons.swap_horiz_rounded,
                              '${bn ? "ভিন্ন" : "Different"}: ${_cap(m)}',
                              MedTrustColors.amber,
                            )),
                  ],
                ),
              ],
            ],
          ),
        ),

        // 2. Shared Purpose / Subtle Clinical Similarity Highlight (e.g., Remmo 20 & Seclo 20 both for Gastric!)
        if (!res.isSameMedicine && sim.samePurpose && simNote.isNotEmpty) ...[
          const SizedBox(height: 12),
          Container(
            padding: const EdgeInsets.all(15),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(22),
              gradient: LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [
                  MedTrustColors.sky.withValues(alpha: 0.16),
                  MedTrustColors.violet.withValues(alpha: 0.14),
                ],
              ),
              border: Border.all(color: MedTrustColors.sky.withValues(alpha: 0.42)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const Icon(Icons.auto_awesome_rounded, size: 17, color: MedTrustColors.sky),
                    const SizedBox(width: 7),
                    Expanded(
                      child: Text(
                        bn
                            ? 'কাজের মিল • ${purposeA.isNotEmpty ? purposeA : "একই ধরনের কাজ"}'
                            : 'Shared Purpose • ${purposeA.isNotEmpty ? purposeA : "Same Category"}',
                        style: const TextStyle(
                          fontSize: 12.5,
                          fontWeight: FontWeight.w800,
                          color: Color(0xFFBAE6FD),
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 7),
                Text(
                  simNote,
                  style: const TextStyle(fontSize: 12.5, color: Colors.white, height: 1.5),
                ),
              ],
            ),
          ),
        ],

        // 3. Head-to-Head Side-by-Side Comparison Matrix Card
        const SizedBox(height: 12),
        GlassCard(
          padding: const EdgeInsets.all(15),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Column Headers
              Row(
                children: [
                  Expanded(
                    child: _sideHeader(
                      bn ? 'ডাক্তারের লেখা' : 'PRESCRIBED',
                      pA.brandName.isEmpty ? '—' : pA.brandName,
                      pA.correctedFrom,
                      MedTrustColors.violetLight,
                      bn,
                    ),
                  ),
                  Container(
                    margin: const EdgeInsets.symmetric(horizontal: 6),
                    padding: const EdgeInsets.all(6),
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: Colors.white.withValues(alpha: 0.08),
                    ),
                    child: const Text(
                      'VS',
                      style: TextStyle(fontSize: 9, fontWeight: FontWeight.w900, color: MedTrustColors.textMuted),
                    ),
                  ),
                  Expanded(
                    child: _sideHeader(
                      bn ? 'ফার্মেসির দেওয়া' : 'PHARMACY',
                      pB.brandName.isEmpty ? '—' : pB.brandName,
                      pB.correctedFrom,
                      MedTrustColors.sky,
                      bn,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),

              // Row 1: Active Generic
              _buildComparisonRow(
                label: bn ? 'মূল উপাদান (Generic)' : 'Active Generic Ingredient',
                icon: Icons.science_rounded,
                highlightMatch: res.isSameMedicine,
                left: Text(
                  pA.found && pA.genericRaw.isNotEmpty ? pA.genericRaw : (bn ? 'পাওয়া যায়নি' : 'Not found'),
                  style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w700,
                    color: pA.found ? Colors.white : MedTrustColors.amber,
                    height: 1.35,
                  ),
                ),
                right: Text(
                  pB.found && pB.genericRaw.isNotEmpty ? pB.genericRaw : (bn ? 'পাওয়া যায়নি' : 'Not found'),
                  style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w700,
                    color: pB.found ? Colors.white : MedTrustColors.amber,
                    height: 1.35,
                  ),
                ),
              ),

              // Row 2: Clinical Purpose / Used For (Always shown when known!)
              if (purposeA.isNotEmpty || purposeB.isNotEmpty) ...[
                const SizedBox(height: 8),
                _buildComparisonRow(
                  label: bn ? 'কী কাজে ব্যবহৃত হয়' : 'Primary Purpose & Class',
                  icon: Icons.medical_information_rounded,
                  highlightMatch: sim.samePurpose,
                  left: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        purposeA.isNotEmpty ? purposeA : '—',
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Colors.white),
                      ),
                      if (classA.isNotEmpty)
                        Text(classA, style: const TextStyle(fontSize: 10.5, color: MedTrustColors.violetLight)),
                    ],
                  ),
                  right: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        purposeB.isNotEmpty ? purposeB : '—',
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Colors.white),
                      ),
                      if (classB.isNotEmpty)
                        Text(classB, style: const TextStyle(fontSize: 10.5, color: MedTrustColors.sky)),
                    ],
                  ),
                ),
              ],

              // Row 3: Strength & Dosage Form
              const SizedBox(height: 8),
              _buildComparisonRow(
                label: bn ? 'মাত্রা ও ধরন' : 'Strength & Form',
                icon: Icons.medication_rounded,
                left: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      pA.strength.isNotEmpty ? pA.strength : '—',
                      style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w800, color: Colors.white),
                    ),
                    if (pA.dosageForm.isNotEmpty)
                      Text(pA.dosageForm, style: const TextStyle(fontSize: 10.5, color: MedTrustColors.textSecondary)),
                  ],
                ),
                right: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      pB.strength.isNotEmpty ? pB.strength : '—',
                      style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w800, color: Colors.white),
                    ),
                    if (pB.dosageForm.isNotEmpty)
                      Text(pB.dosageForm, style: const TextStyle(fontSize: 10.5, color: MedTrustColors.textSecondary)),
                  ],
                ),
              ),

              // Row 4: Manufacturer & Unit Price
              const SizedBox(height: 8),
              _buildComparisonRow(
                label: bn ? 'কোম্পানি ও প্রতি পিস দাম' : 'Manufacturer & Unit Price',
                icon: Icons.payments_outlined,
                left: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      pA.unitPriceBdt.isNotEmpty ? pA.unitPriceBdt : '—',
                      style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: MedTrustColors.emerald),
                    ),
                    if (pA.manufacturer.isNotEmpty)
                      Text(
                        pA.manufacturer,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontSize: 10.5, color: MedTrustColors.textSecondary),
                      ),
                  ],
                ),
                right: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      pB.unitPriceBdt.isNotEmpty ? pB.unitPriceBdt : '—',
                      style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: MedTrustColors.emerald),
                    ),
                    if (pB.manufacturer.isNotEmpty)
                      Text(
                        pB.manufacturer,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontSize: 10.5, color: MedTrustColors.textSecondary),
                      ),
                  ],
                ),
              ),
            ],
          ),
        ),

        // 4. Clean Guidance Footer
        if (res.pharmacistQuestion.isNotEmpty) ...[
          const SizedBox(height: 10),
          Container(
            padding: const EdgeInsets.all(13),
            decoration: BoxDecoration(
              color: Colors.white.withValues(alpha: 0.05),
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: Colors.white.withValues(alpha: 0.10)),
            ),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(Icons.tips_and_updates_outlined, size: 17, color: MedTrustColors.violetLight),
                const SizedBox(width: 9),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        bn ? 'ফার্মাসিস্ট বা ডাক্তারকে যা জিজ্ঞেস করবেন' : 'What to Confirm at the Pharmacy',
                        style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: MedTrustColors.violetLight),
                      ),
                      const SizedBox(height: 3),
                      Text(
                        res.pharmacistQuestion,
                        style: const TextStyle(fontSize: 12, color: MedTrustColors.textSecondary, height: 1.4),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ],
      ],
    );
  }

  Widget _sideHeader(String role, String name, String correctedFrom, Color accent, bool bn) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          role,
          style: TextStyle(fontSize: 9.5, fontWeight: FontWeight.w800, letterSpacing: 0.6, color: accent),
        ),
        const SizedBox(height: 3),
        Text(
          name,
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: Colors.white),
        ),
        if (correctedFrom.isNotEmpty) ...[
          const SizedBox(height: 3),
          Text(
            bn ? '"$correctedFrom" থেকে ঠিক করা' : 'Corrected from "$correctedFrom"',
            style: const TextStyle(fontSize: 10, color: MedTrustColors.amber, fontWeight: FontWeight.w600),
          ),
        ],
      ],
    );
  }

  Widget _statusPill(IconData icon, String text, Color color) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.16),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: color.withValues(alpha: 0.42)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 13, color: color),
          const SizedBox(width: 5),
          Text(text, style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: color)),
        ],
      ),
    );
  }

  String _cap(String s) {
    final t = s.trim();
    if (t.isEmpty) return '';
    return t[0].toUpperCase() + t.substring(1);
  }

  @override
  Widget build(BuildContext context) {
    final bn = widget.isBangla;
    final bottomInset = MediaQuery.viewPaddingOf(context).bottom;
    return ListView(
      padding: EdgeInsets.fromLTRB(16, 8, 16, 134 + bottomInset),
      children: [
        Text(
          bn ? 'ওষুধ যাচাই ও তুলনা' : 'Medicine Brand Checker',
          style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800, color: Colors.white),
        ),
        const SizedBox(height: 5),
        Text(
          bn
              ? 'ফার্মেসি ডাক্তারের লেখার বদলে অন্য ব্র্যান্ড দিয়েছে? মূল উপাদান, কাজ ও মাত্রা একই কিনা সাথে সাথে মিলিয়ে নিন।'
              : 'Pharmacy offered a different brand? Instantly check if the active ingredient, purpose, and strength match.',
          style: const TextStyle(fontSize: 13, color: MedTrustColors.textSecondary, height: 1.4),
        ),
        const SizedBox(height: 14),
        GlassCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                bn ? '১. ডাক্তারের প্রেসক্রিপশনের ওষুধ' : '1. Doctor\'s Prescribed Medicine',
                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: MedTrustColors.violetLight),
              ),
              const SizedBox(height: 6),
              TextField(
                controller: _prescribedCtrl,
                decoration: InputDecoration(
                  hintText: bn ? 'যেমন: Remmo 20 বা Bizoran 5/20' : 'e.g., Remmo 20 or Bizoran 5/20',
                ),
                textInputAction: TextInputAction.next,
              ),
              const SizedBox(height: 8),
              Center(
                child: IconButton.filledTonal(
                  onPressed: () {
                    final tmp = _prescribedCtrl.text;
                    _prescribedCtrl.text = _pharmacyCtrl.text;
                    _pharmacyCtrl.text = tmp;
                  },
                  style: IconButton.styleFrom(backgroundColor: Colors.white.withValues(alpha: 0.1)),
                  icon: const Icon(Icons.swap_vert_rounded, color: MedTrustColors.violetLight),
                ),
              ),
              const SizedBox(height: 4),
              Text(
                bn ? '২. ফার্মেসির দেওয়া বিকল্প ব্র্যান্ড' : '2. Pharmacy\'s Given Brand',
                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: MedTrustColors.sky),
              ),
              const SizedBox(height: 6),
              TextField(
                controller: _pharmacyCtrl,
                decoration: InputDecoration(
                  hintText: bn ? 'যেমন: Seclo 20 বা Olmevas AM 5/20' : 'e.g., Seclo 20 or Olmevas AM 5/20',
                ),
                textInputAction: TextInputAction.done,
                onSubmitted: (_) => _compare(),
              ),
              const SizedBox(height: 12),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: _presets
                    .map((p) => ActionChip(
                          label: Text(p.$1, style: const TextStyle(fontSize: 11, color: MedTrustColors.textPrimary)),
                          backgroundColor: Colors.white.withValues(alpha: 0.07),
                          side: BorderSide(color: Colors.white.withValues(alpha: 0.12)),
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
                          onPressed: () => _compare(p.$2, p.$3),
                        ))
                    .toList(),
              ),
              const SizedBox(height: 14),
              FilledButton.icon(
                onPressed: _loading ? null : () => _compare(),
                style: FilledButton.styleFrom(
                  backgroundColor: MedTrustColors.violet,
                  foregroundColor: Colors.white,
                  minimumSize: const Size.fromHeight(48),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
                ),
                icon: _loading
                    ? const SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                      )
                    : const Icon(Icons.compare_arrows_rounded),
                label: Text(
                  _loading
                      ? (bn ? 'যাচাই হচ্ছে...' : 'Checking medicines...')
                      : (bn ? 'তুলনা ও যাচাই করুন' : 'Compare Medicines'),
                  style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14),
                ),
              ),
            ],
          ),
        ),
        if (_error != null) ...[
          const SizedBox(height: 12),
          GlassCard(
            tint: MedTrustColors.rose.withValues(alpha: 0.16),
            borderColor: MedTrustColors.rose.withValues(alpha: 0.5),
            child: Text(_error!, style: const TextStyle(color: Colors.white, fontSize: 13)),
          ),
        ],
        if (_result != null) ...[
          const SizedBox(height: 16),
          _buildResultWindow(_result!, bn),
        ],
      ],
    );
  }
}
