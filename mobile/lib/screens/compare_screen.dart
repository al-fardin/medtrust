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
    ('Bizoran 5/20 vs Olmevas AM 5/20', 'Bizoran 5/20', 'Olmevas AM 5/20'),
    ('Bizoran 5/20 vs Amlocard 5', 'Bizoran 5/20', 'Amlocard 5'),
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
          : 'Enter both the doctor\'s prescribed medicine and pharmacy brand.');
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
    } catch (e) {
      if (mounted) setState(() => _error = 'Could not compare medicines: $e');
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
    if (level == 'green') return Icons.verified_user_rounded;
    if (level == 'amber') return Icons.warning_amber_rounded;
    return Icons.gpp_bad_rounded;
  }

  Widget _buildProfileCard(String role, Color accent, MedicineProfile med) {
    return GlassCard(
      padding: const EdgeInsets.all(15),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  role.toUpperCase(),
                  style: const TextStyle(
                    fontSize: 10,
                    fontWeight: FontWeight.w700,
                    letterSpacing: 0.8,
                    color: MedTrustColors.violetLight,
                  ),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: accent.withValues(alpha: 0.16),
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: accent.withValues(alpha: 0.4)),
                ),
                child: Text(
                  med.source,
                  style: TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: accent),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: Text(
                  med.brandName.isEmpty ? 'Unknown' : med.brandName,
                  style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w800, color: Colors.white),
                ),
              ),
              if (med.dosageForm.isNotEmpty)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  decoration: BoxDecoration(
                    color: Colors.white.withValues(alpha: 0.08),
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Text(med.dosageForm, style: const TextStyle(fontSize: 11, color: MedTrustColors.textPrimary)),
                ),
            ],
          ),
          if (med.correctedFrom.isNotEmpty) ...[
            const SizedBox(height: 6),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              decoration: BoxDecoration(
                color: MedTrustColors.amber.withValues(alpha: 0.16),
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: MedTrustColors.amber.withValues(alpha: 0.4)),
              ),
              child: Text(
                'Auto-corrected spelling: "${med.correctedFrom}" → ${med.brandName}',
                style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: Color(0xFFFDE68A)),
              ),
            ),
          ],
          if (med.found) ...[
            const SizedBox(height: 12),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.black.withValues(alpha: 0.25),
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: Colors.white.withValues(alpha: 0.08)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('ACTIVE GENERIC INGREDIENT(S)', style: TextStyle(fontSize: 9, fontWeight: FontWeight.w700, color: MedTrustColors.textMuted)),
                  const SizedBox(height: 4),
                  Text(med.genericRaw, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: Colors.white)),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    children: med.normalizedIngredients
                        .where((ing) => ing.trim().isNotEmpty)
                        .map((ing) => Container(
                              padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                              decoration: BoxDecoration(
                                color: MedTrustColors.sky.withValues(alpha: 0.16),
                                borderRadius: BorderRadius.circular(10),
                                border: Border.all(color: MedTrustColors.sky.withValues(alpha: 0.35)),
                              ),
                              child: Text(
                                ing[0].toUpperCase() + ing.substring(1),
                                style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Color(0xFFBFDBFE)),
                              ),
                            ))
                        .toList(),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: Colors.black.withValues(alpha: 0.22),
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text('STRENGTH', style: TextStyle(fontSize: 9, fontWeight: FontWeight.w700, color: MedTrustColors.textMuted)),
                        const SizedBox(height: 3),
                        Text(
                          med.strength.isNotEmpty ? med.strength : 'Not listed',
                          style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: Colors.white),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: Colors.black.withValues(alpha: 0.22),
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text('UNIT PRICE', style: TextStyle(fontSize: 9, fontWeight: FontWeight.w700, color: MedTrustColors.textMuted)),
                        const SizedBox(height: 3),
                        Text(
                          med.unitPriceBdt.isNotEmpty ? med.unitPriceBdt : '—',
                          style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: MedTrustColors.emerald),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
            if (med.manufacturer.isNotEmpty) ...[
              const SizedBox(height: 10),
              Row(
                children: [
                  const Icon(Icons.business_rounded, size: 14, color: MedTrustColors.violetLight),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(med.manufacturer, style: const TextStyle(fontSize: 12, color: MedTrustColors.textSecondary)),
                  ),
                ],
              ),
            ],
          ] else ...[
            const SizedBox(height: 8),
            const Text(
              'Could not verify automatically. Check the generic name printed below the brand name on the physical medicine strip.',
              style: TextStyle(fontSize: 12, color: MedTrustColors.amber),
            ),
          ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final bn = widget.isBangla;
    final bottomInset = MediaQuery.viewPaddingOf(context).bottom;
    return ListView(
      padding: EdgeInsets.fromLTRB(16, 8, 16, 134 + bottomInset),
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                bn ? 'ফার্মেসির ওষুধ যাচাই' : 'Pharmacy Brand Checker',
                style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800, color: Colors.white),
              ),
            ),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
              decoration: BoxDecoration(
                color: MedTrustColors.emerald.withValues(alpha: 0.16),
                borderRadius: BorderRadius.circular(20),
                border: Border.all(color: MedTrustColors.emerald.withValues(alpha: 0.4)),
              ),
              child: const Text(
                'Live MedEx',
                style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: MedTrustColors.emerald),
              ),
            ),
          ],
        ),
        const SizedBox(height: 6),
        Text(
          bn
              ? 'ফার্মেসি ডাক্তারের লেখার বদলে অন্য ব্র্যান্ড দিয়েছে? MedEx বাংলাদেশ ও আন্তর্জাতিক ডেটাবেজ থেকে সাথে সাথে মিলিয়ে নিন।'
              : 'Pharmacy gave a different brand? Cross-check active generic ingredients, strength & MedEx unit prices live.',
          style: const TextStyle(fontSize: 13, color: MedTrustColors.textSecondary, height: 1.4),
        ),
        const SizedBox(height: 16),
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
                decoration: const InputDecoration(hintText: 'e.g., Bizoran 5/20 or Seclo 20'),
                textInputAction: TextInputAction.next,
              ),
              const SizedBox(height: 10),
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
              const SizedBox(height: 6),
              Text(
                bn ? '২. ফার্মেসির দেওয়া বিকল্প ব্র্যান্ড' : '2. Pharmacy\'s Given Brand',
                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: MedTrustColors.sky),
              ),
              const SizedBox(height: 6),
              TextField(
                controller: _pharmacyCtrl,
                decoration: const InputDecoration(hintText: 'e.g., Olmevas AM 5/20 or Losectil 20'),
                textInputAction: TextInputAction.done,
                onSubmitted: (_) => _compare(),
              ),
              const SizedBox(height: 14),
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
                      ? (bn ? 'MedEx থেকে যাচাই হচ্ছে...' : 'Checking MedEx...')
                      : (bn ? 'তুলনা ও যাচাই করুন' : 'Compare Medicines'),
                  style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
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
          GlassCard(
            tint: _riskColor(_result!.riskLevel).withValues(alpha: 0.16),
            borderColor: _riskColor(_result!.riskLevel).withValues(alpha: 0.52),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: _riskColor(_result!.riskLevel).withValues(alpha: 0.22),
                        borderRadius: BorderRadius.circular(16),
                      ),
                      child: Icon(_riskIcon(_result!.riskLevel), color: _riskColor(_result!.riskLevel), size: 28),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            bn ? _result!.headlineBn : _result!.headlineEn,
                            style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: Colors.white),
                          ),
                          const SizedBox(height: 3),
                          Text(
                            bn ? _result!.headlineEn : _result!.headlineBn,
                            style: const TextStyle(fontSize: 12, color: MedTrustColors.textPrimary),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Text(
                  bn ? _result!.explanationBn : _result!.explanationEn,
                  style: const TextStyle(fontSize: 13, color: Colors.white, height: 1.45),
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    ..._result!.matchedIngredients.map((m) => Chip(
                          avatar: const Icon(Icons.check_circle, size: 15, color: MedTrustColors.emerald),
                          label: Text('Match: $m', style: const TextStyle(fontSize: 11, color: MedTrustColors.emerald)),
                          backgroundColor: MedTrustColors.emerald.withValues(alpha: 0.14),
                          side: BorderSide(color: MedTrustColors.emerald.withValues(alpha: 0.4)),
                        )),
                    ..._result!.missingInPharmacy.map((m) => Chip(
                          avatar: const Icon(Icons.cancel, size: 15, color: MedTrustColors.rose),
                          label: Text('Missing: $m', style: const TextStyle(fontSize: 11, color: Color(0xFFFFE4E6))),
                          backgroundColor: MedTrustColors.rose.withValues(alpha: 0.2),
                          side: BorderSide(color: MedTrustColors.rose.withValues(alpha: 0.45)),
                        )),
                    ..._result!.extraInPharmacy.map((m) => Chip(
                          avatar: const Icon(Icons.warning_rounded, size: 15, color: MedTrustColors.amber),
                          label: Text('Different: $m', style: const TextStyle(fontSize: 11, color: Color(0xFFFEF3C7))),
                          backgroundColor: MedTrustColors.amber.withValues(alpha: 0.2),
                          side: BorderSide(color: MedTrustColors.amber.withValues(alpha: 0.45)),
                        )),
                  ],
                ),
                if (_result!.priceNote.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
                    decoration: BoxDecoration(
                      color: Colors.black.withValues(alpha: 0.28),
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: Text(_result!.priceNote, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: MedTrustColors.emerald)),
                  ),
                ],
                if (_result!.pharmacistQuestion.isNotEmpty) ...[
                  const SizedBox(height: 10),
                  Container(
                    padding: const EdgeInsets.all(11),
                    decoration: BoxDecoration(
                      color: Colors.black.withValues(alpha: 0.25),
                      borderRadius: BorderRadius.circular(14),
                      border: Border.all(color: Colors.white.withValues(alpha: 0.12)),
                    ),
                    child: Text(
                      'Ask Pharmacist / Doctor: "${_result!.pharmacistQuestion}"',
                      style: const TextStyle(fontSize: 12, color: MedTrustColors.textPrimary),
                    ),
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 12),
          _buildProfileCard("Doctor's Prescribed Medicine", MedTrustColors.violetLight, _result!.prescribed),
          const SizedBox(height: 12),
          _buildProfileCard("Pharmacy's Given Medicine", MedTrustColors.sky, _result!.pharmacy),
        ],
      ],
    );
  }
}
