import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../services/medtrust_api.dart';
import '../theme.dart';

class CloudNoticeCard extends StatelessWidget {
  final VoidCallback onOpenSettings;
  final bool isBangla;
  const CloudNoticeCard({super.key, required this.onOpenSettings, required this.isBangla});

  @override
  Widget build(BuildContext context) {
    return GlassCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.cloud_sync_rounded, color: MedTrustColors.violetLight),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  isBangla ? 'MedTrust ব্যাকএন্ড সার্ভার কানেক্ট করুন' : 'Connect Your MedTrust Server',
                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: Colors.white),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            isBangla
                ? 'Live MedEx ওষুধ যাচাই এখনই সরাসরি চলছে! সম্পূর্ণ প্রেসক্রিপশন রুটিন, সেফটি অডিট এবং এআই চ্যাট চালু করতে Settings থেকে আপনার MedTrust সার্ভার URL দিন।'
                : 'Live MedEx Brand Comparison already works standalone! Connect your MedTrust Backend URL in Settings to unlock Profiles, OCR Scan, Peak Schedule, Safety Audits & Voice AI.',
            style: const TextStyle(fontSize: 13, color: MedTrustColors.textSecondary, height: 1.45),
          ),
          const SizedBox(height: 14),
          FilledButton.icon(
            onPressed: onOpenSettings,
            style: FilledButton.styleFrom(
              backgroundColor: MedTrustColors.violet,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
            ),
            icon: const Icon(Icons.settings_rounded, size: 18),
            label: Text(isBangla ? 'সার্ভার সেটআপ করুন' : 'Configure Server URL'),
          ),
        ],
      ),
    );
  }
}

/// Combined Peak Daily Routine + Clinical Safety Audit hub with segmented pill toggle
class RoutineAndSafetyHub extends StatefulWidget {
  final MedTrustApiClient api;
  final Map<String, dynamic>? activePatient;
  final bool isBangla;
  final int refreshNonce;
  final VoidCallback onOpenSettings;
  final VoidCallback onGoHome;
  final VoidCallback onGoScan;

  const RoutineAndSafetyHub({
    super.key,
    required this.api,
    required this.activePatient,
    required this.isBangla,
    required this.refreshNonce,
    required this.onOpenSettings,
    required this.onGoHome,
    required this.onGoScan,
  });

  @override
  State<RoutineAndSafetyHub> createState() => _RoutineAndSafetyHubState();
}

class _RoutineAndSafetyHubState extends State<RoutineAndSafetyHub> {
  int _mode = 0; // 0 = Peak Routine, 1 = Safety Audit
  bool _loading = false;
  Map<String, dynamic>? _schedule;
  Map<String, dynamic>? _audit;
  String? _err;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(covariant RoutineAndSafetyHub oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.activePatient?['id'] != widget.activePatient?['id'] ||
        oldWidget.refreshNonce != widget.refreshNonce ||
        oldWidget.api.baseUrl != widget.api.baseUrl ||
        oldWidget.api.authToken != widget.api.authToken) {
      _load();
    }
  }

  Future<void> _load() async {
    final pid = widget.activePatient?['id']?.toString();
    if (!widget.api.hasServer || pid == null) return;
    setState(() {
      _loading = true;
      _err = null;
    });
    try {
      final res = await Future.wait([
        widget.api.getSchedule(pid),
        widget.api.runAudit(pid),
      ]);
      if (mounted) {
        setState(() {
          _schedule = res[0];
          _audit = res[1];
        });
      }
    } catch (e) {
      if (mounted) setState(() => _err = e.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final bn = widget.isBangla;
    final sysBottom = math.max(
      MediaQuery.viewPaddingOf(context).bottom,
      MediaQuery.paddingOf(context).bottom,
    );

    if (!widget.api.hasServer) {
      return ListView(
        padding: EdgeInsets.fromLTRB(16, 12, 16, 134 + sysBottom),
        children: [CloudNoticeCard(onOpenSettings: widget.onOpenSettings, isBangla: bn)],
      );
    }

    if (widget.activePatient == null) {
      return Padding(
        padding: const EdgeInsets.all(20),
        child: Center(
          child: GlassCard(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.shield_rounded, size: 42, color: MedTrustColors.violetLight),
                const SizedBox(height: 10),
                Text(
                  bn ? 'দৈনিক রুটিন ও সেফটি অডিট দেখতে আগে হোম থেকে প্রোফাইল তৈরি করুন।' : 'Create your profile in Home first to view your daily schedule and safety audit.',
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: MedTrustColors.textSecondary, height: 1.4),
                ),
                const SizedBox(height: 14),
                FilledButton(
                  onPressed: widget.onGoHome,
                  style: FilledButton.styleFrom(backgroundColor: MedTrustColors.violet),
                  child: Text(bn ? 'হোমে যান' : 'Go to Home'),
                ),
              ],
            ),
          ),
        ),
      );
    }

    return ListView(
      padding: EdgeInsets.fromLTRB(16, 8, 16, 134 + sysBottom),
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                _mode == 0
                    ? (bn ? 'দৈনিক ওষুধের রুটিন' : 'Peak Daily Routine')
                    : (bn ? 'ক্লিনিক্যাল সেফটি অডিট' : 'Clinical Safety Audit'),
                style: const TextStyle(fontSize: 21, fontWeight: FontWeight.w800, color: Colors.white),
              ),
            ),
            IconButton(
              onPressed: _load,
              icon: const Icon(Icons.refresh_rounded, color: MedTrustColors.violetLight),
            ),
          ],
        ),
        const SizedBox(height: 10),

        // Segmented Toggle: Routine | Safety Audit
        Container(
          padding: const EdgeInsets.all(4),
          decoration: BoxDecoration(
            color: Colors.black.withValues(alpha: 0.30),
            borderRadius: BorderRadius.circular(28),
            border: Border.all(color: Colors.white.withValues(alpha: 0.12)),
          ),
          child: Row(
            children: [
              Expanded(
                child: GestureDetector(
                  onTap: () => setState(() => _mode = 0),
                  child: Container(
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    decoration: BoxDecoration(
                      color: _mode == 0 ? MedTrustColors.violet : Colors.transparent,
                      borderRadius: BorderRadius.circular(24),
                    ),
                    child: Text(
                      bn ? 'রুটিন (Routine)' : 'Peak Routine',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontWeight: FontWeight.w800,
                        fontSize: 13,
                        color: _mode == 0 ? Colors.white : MedTrustColors.textMuted,
                      ),
                    ),
                  ),
                ),
              ),
              Expanded(
                child: GestureDetector(
                  onTap: () => setState(() => _mode = 1),
                  child: Container(
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    decoration: BoxDecoration(
                      color: _mode == 1 ? MedTrustColors.emerald : Colors.transparent,
                      borderRadius: BorderRadius.circular(24),
                    ),
                    child: Text(
                      bn ? 'সেফটি অডিট' : 'Safety Audit',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontWeight: FontWeight.w800,
                        fontSize: 13,
                        color: _mode == 1 ? Colors.black : MedTrustColors.textMuted,
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),

        if (_loading)
          const Center(child: Padding(padding: EdgeInsets.all(24), child: CircularProgressIndicator(color: MedTrustColors.violet)))
        else if (_err != null)
          GlassCard(
            tint: MedTrustColors.rose.withValues(alpha: 0.16),
            child: Text(_err!, style: const TextStyle(color: Colors.white)),
          )
        else if (_mode == 0)
          ..._buildRoutineWidgets(bn)
        else
          ..._buildAuditWidgets(bn),
      ],
    );
  }

  List<Widget> _buildRoutineWidgets(bool bn) {
    final slots = List<Map<String, dynamic>>.from(_schedule?['slots'] as List? ?? []);
    final notes = List<Map<String, dynamic>>.from(_schedule?['spacing_notes'] as List? ?? []);
    return [
      for (final n in notes)
        Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: GlassCard(
            tint: MedTrustColors.amber.withValues(alpha: 0.14),
            borderColor: MedTrustColors.amber.withValues(alpha: 0.45),
            padding: const EdgeInsets.all(12),
            child: Text(n['reason']?.toString() ?? '', style: const TextStyle(fontSize: 12, color: Color(0xFFFDE68A))),
          ),
        ),
      if (slots.every((s) => (s['items'] as List? ?? []).isEmpty))
        GlassCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                bn ? 'এখনো কোনো অ্যাক্টিভ ওষুধ যোগ করা হয়নি।' : 'No active prescriptions yet.',
                style: const TextStyle(color: MedTrustColors.textSecondary),
              ),
              const SizedBox(height: 10),
              FilledButton.icon(
                onPressed: widget.onGoScan,
                style: FilledButton.styleFrom(backgroundColor: MedTrustColors.violet),
                icon: const Icon(Icons.document_scanner_rounded, size: 18),
                label: Text(bn ? 'প্রেসক্রিপশন স্ক্যান করুন' : 'Scan or Add Prescription'),
              ),
            ],
          ),
        )
      else
        for (final slot in slots.where((s) => (s['items'] as List? ?? []).isNotEmpty))
          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: GlassCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          (bn ? slot['label_bn'] : slot['label'])?.toString() ?? '',
                          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: Colors.white),
                        ),
                      ),
                      Text(
                        slot['time_window']?.toString() ?? '',
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: MedTrustColors.violetLight),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: (slot['items'] as List)
                        .map((it) => Container(
                              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                              decoration: BoxDecoration(
                                color: Colors.white.withValues(alpha: 0.08),
                                borderRadius: BorderRadius.circular(12),
                                border: Border.all(color: Colors.white.withValues(alpha: 0.14)),
                              ),
                              child: Text(
                                '${it['brand_name']} ${it['strength_label'] ?? ''}'.trim(),
                                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Colors.white),
                              ),
                            ))
                        .toList(),
                  ),
                ],
              ),
            ),
          ),
    ];
  }

  List<Widget> _buildAuditWidgets(bool bn) {
    final risk = (_audit?['overall_risk'] ?? 'green').toString();
    final findings = (_audit?['findings'] as Map<String, dynamic>?) ?? {};
    final allAlerts = [
      ...List<Map<String, dynamic>>.from(findings['allergy_alerts'] as List? ?? []),
      ...List<Map<String, dynamic>>.from(findings['duplicate_ingredients'] as List? ?? []),
      ...List<Map<String, dynamic>>.from(findings['drug_drug_interactions'] as List? ?? []),
      ...List<Map<String, dynamic>>.from(findings['drug_lab_contraindications'] as List? ?? []),
    ];
    final questions = List<String>.from(findings['doctor_questions'] as List? ?? []);
    final riskCol = risk == 'red' ? MedTrustColors.rose : (risk == 'amber' ? MedTrustColors.amber : MedTrustColors.emerald);

    return [
      GlassCard(
        tint: riskCol.withValues(alpha: 0.16),
        borderColor: riskCol.withValues(alpha: 0.45),
        child: Row(
          children: [
            Icon(Icons.shield_rounded, color: riskCol, size: 30),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                risk == 'red'
                    ? (bn ? 'গুরুত্বপূর্ণ সতর্কতা পাওয়া গেছে — ডাক্তারের সাথে কথা বলুন' : 'Doctor Review Advised (${allAlerts.length} findings)')
                    : risk == 'amber'
                        ? 'Caution Notes Found (${allAlerts.length})'
                        : (bn ? 'সব অ্যাক্টিভ ওষুধ নিরাপদ দেখাচ্ছে' : 'All Active Medicines Look Clear'),
                style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: Colors.white),
              ),
            ),
          ],
        ),
      ),
      const SizedBox(height: 12),
      for (final a in allAlerts)
        Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: GlassCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(a['title']?.toString() ?? '', style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w800, color: Colors.white)),
                const SizedBox(height: 6),
                Text(a['summary']?.toString() ?? '', style: const TextStyle(fontSize: 12, color: MedTrustColors.textSecondary, height: 1.4)),
              ],
            ),
          ),
        ),
      if (questions.isNotEmpty)
        GlassCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                bn ? 'ডাক্তারকে জিজ্ঞেস করার প্রশ্ন' : 'Questions for Your Doctor',
                style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w800, color: MedTrustColors.violetLight),
              ),
              const SizedBox(height: 8),
              for (final q in questions)
                Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Text('• $q', style: const TextStyle(fontSize: 12, color: Colors.white, height: 1.4)),
                ),
            ],
          ),
        ),
    ];
  }
}
