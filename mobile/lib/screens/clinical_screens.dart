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
                : 'Live MedEx Brand Comparison already works standalone on your phone! Connect your MedTrust Backend URL in Settings to unlock Personal Health Profiles, Peak Schedule, Safety Audits, and Hybrid RAG AI Chat.',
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

class RoutineAndAuditScreen extends StatefulWidget {
  final MedTrustApiClient api;
  final Map<String, dynamic>? activePatient;
  final bool isBangla;
  final bool showAuditMode;
  final VoidCallback onOpenSettings;
  final VoidCallback onProfileChanged;

  const RoutineAndAuditScreen({
    super.key,
    required this.api,
    required this.activePatient,
    required this.isBangla,
    required this.showAuditMode,
    required this.onOpenSettings,
    required this.onProfileChanged,
  });

  @override
  State<RoutineAndAuditScreen> createState() => _RoutineAndAuditScreenState();
}

class _RoutineAndAuditScreenState extends State<RoutineAndAuditScreen> {
  bool _loading = false;
  Map<String, dynamic>? _data;
  String? _err;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(covariant RoutineAndAuditScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.activePatient?['id'] != widget.activePatient?['id'] ||
        oldWidget.showAuditMode != widget.showAuditMode ||
        oldWidget.api.baseUrl != widget.api.baseUrl) {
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
      final res = widget.showAuditMode
          ? await widget.api.runAudit(pid)
          : await widget.api.getSchedule(pid);
      if (mounted) setState(() => _data = res);
    } catch (e) {
      if (mounted) setState(() => _err = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _showAddRxDialog() async {
    final pid = widget.activePatient?['id']?.toString();
    if (pid == null) return;
    final brandCtrl = TextEditingController();
    final strCtrl = TextEditingController();
    final freqCtrl = TextEditingController(text: '1+0+1');
    var meal = 'after_meal';

    final added = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: const Color(0xFF1A0F30),
        title: Text(widget.isBangla ? 'নতুন ওষুধ যোগ করুন' : 'Add Active Medicine'),
        content: StatefulBuilder(
          builder: (ctx, setModal) => SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(controller: brandCtrl, decoration: const InputDecoration(hintText: 'Brand (e.g. Seclo, Bizoran)')),
                const SizedBox(height: 10),
                TextField(controller: strCtrl, decoration: const InputDecoration(hintText: 'Strength (e.g. 20mg, 5/20mg)')),
                const SizedBox(height: 10),
                TextField(controller: freqCtrl, decoration: const InputDecoration(hintText: 'Dose (e.g. 1+0+1, 1+0+0)')),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  initialValue: meal,
                  dropdownColor: const Color(0xFF1A0F30),
                  items: const [
                    DropdownMenuItem(value: 'before_meal', child: Text('Before Food')),
                    DropdownMenuItem(value: 'after_meal', child: Text('After Food')),
                    DropdownMenuItem(value: 'empty_stomach', child: Text('Empty Stomach')),
                    DropdownMenuItem(value: 'bedtime', child: Text('Bedtime')),
                  ],
                  onChanged: (v) => setModal(() => meal = v ?? 'after_meal'),
                ),
              ],
            ),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(
            onPressed: () async {
              if (brandCtrl.text.trim().isEmpty) return;
              await widget.api.addQuickPrescription(
                patientId: pid,
                doctorName: 'My Physician',
                brandName: brandCtrl.text.trim(),
                strength: strCtrl.text.trim(),
                frequency: freqCtrl.text.trim().isEmpty ? '1+0+0' : freqCtrl.text.trim(),
                mealRelation: meal,
              );
              if (ctx.mounted) Navigator.pop(ctx, true);
            },
            child: const Text('Save'),
          ),
        ],
      ),
    );
    if (added == true) _load();
  }

  @override
  Widget build(BuildContext context) {
    final bn = widget.isBangla;
    final bottomInset = MediaQuery.viewPaddingOf(context).bottom;
    if (!widget.api.hasServer) {
      return ListView(
        padding: EdgeInsets.fromLTRB(16, 12, 16, 134 + bottomInset),
        children: [CloudNoticeCard(onOpenSettings: widget.onOpenSettings, isBangla: bn)],
      );
    }
    if (widget.activePatient == null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Text(
            bn ? 'প্রথমে Home ট্যাব থেকে আপনার প্রোফাইল তৈরি করুন।' : 'Create your real health profile in the Home tab first.',
            textAlign: TextAlign.center,
            style: const TextStyle(color: MedTrustColors.textSecondary),
          ),
        ),
      );
    }
    if (_loading) {
      return const Center(child: CircularProgressIndicator(color: MedTrustColors.violet));
    }
    if (_err != null) {
      return ListView(
        padding: const EdgeInsets.all(16),
        children: [
          GlassCard(
            tint: MedTrustColors.rose.withValues(alpha: 0.16),
            child: Text(_err!, style: const TextStyle(color: Colors.white)),
          ),
        ],
      );
    }

    if (!widget.showAuditMode) {
      final slots = List<Map<String, dynamic>>.from(_data?['slots'] as List? ?? []);
      final notes = List<Map<String, dynamic>>.from(_data?['spacing_notes'] as List? ?? []);
      return ListView(
        padding: EdgeInsets.fromLTRB(16, 8, 16, 124 + bottomInset),
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  bn ? 'দৈনিক ওষুধের রুটিন' : 'Peak Daily Routine',
                  style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800, color: Colors.white),
                ),
              ),
              FilledButton.icon(
                onPressed: _showAddRxDialog,
                style: FilledButton.styleFrom(backgroundColor: MedTrustColors.violet),
                icon: const Icon(Icons.add, size: 18),
                label: Text(bn ? 'ওষুধ যোগ' : 'Add Med'),
              ),
            ],
          ),
          const SizedBox(height: 12),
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
              child: Text(
                bn ? 'এখনো কোনো অ্যাক্টিভ ওষুধ যোগ করা হয়নি। উপরে "ওষুধ যোগ" বাটনে ট্যাপ করুন।' : 'No active medicines yet. Tap "Add Med" above to generate your optimal schedule.',
                style: const TextStyle(color: MedTrustColors.textSecondary),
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
        ],
      );
    }

    // Safety Audit Mode
    final risk = (_data?['overall_risk'] ?? 'green').toString();
    final findings = (_data?['findings'] as Map<String, dynamic>?) ?? {};
    final allAlerts = [
      ...List<Map<String, dynamic>>.from(findings['allergy_alerts'] as List? ?? []),
      ...List<Map<String, dynamic>>.from(findings['duplicate_ingredients'] as List? ?? []),
      ...List<Map<String, dynamic>>.from(findings['drug_drug_interactions'] as List? ?? []),
      ...List<Map<String, dynamic>>.from(findings['drug_lab_contraindications'] as List? ?? []),
    ];
    final questions = List<String>.from(findings['doctor_questions'] as List? ?? []);
    final riskCol = risk == 'red' ? MedTrustColors.rose : (risk == 'amber' ? MedTrustColors.amber : MedTrustColors.emerald);

    return ListView(
      padding: EdgeInsets.fromLTRB(16, 8, 16, 124 + bottomInset),
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                bn ? 'ক্লিনিক্যাল সেফটি অডিট' : 'Clinical Safety Audit',
                style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800, color: Colors.white),
              ),
            ),
            IconButton(onPressed: _load, icon: const Icon(Icons.refresh_rounded, color: MedTrustColors.violetLight)),
          ],
        ),
        const SizedBox(height: 10),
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
        if (questions.isNotEmpty) ...[
          const SizedBox(height: 6),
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
        ],
      ],
    );
  }
}

class CareAiScreen extends StatefulWidget {
  final MedTrustApiClient api;
  final Map<String, dynamic>? activePatient;
  final bool isBangla;
  final VoidCallback onOpenSettings;

  const CareAiScreen({
    super.key,
    required this.api,
    required this.activePatient,
    required this.isBangla,
    required this.onOpenSettings,
  });

  @override
  State<CareAiScreen> createState() => _CareAiScreenState();
}

class _CareAiScreenState extends State<CareAiScreen> {
  final _ctrl = TextEditingController();
  final List<Map<String, String>> _messages = [];
  bool _sending = false;

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    final text = _ctrl.text.trim();
    final pid = widget.activePatient?['id']?.toString();
    if (text.isEmpty || pid == null) return;
    _ctrl.clear();
    setState(() {
      _messages.add({'role': 'user', 'text': text});
      _sending = true;
    });
    try {
      final resp = await widget.api.askCareAi(
        patientId: pid,
        message: text,
        language: widget.isBangla ? 'bn' : 'en',
      );
      final ans = resp['answer_markdown']?.toString() ?? resp['answer']?.toString() ?? 'Response received.';
      if (mounted) setState(() => _messages.add({'role': 'ai', 'text': ans}));
    } catch (e) {
      if (mounted) setState(() => _messages.add({'role': 'ai', 'text': 'Error: $e'}));
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final bn = widget.isBangla;
    final bottomInset = MediaQuery.viewPaddingOf(context).bottom;
    if (!widget.api.hasServer) {
      return ListView(
        padding: EdgeInsets.fromLTRB(16, 12, 16, 134 + bottomInset),
        children: [CloudNoticeCard(onOpenSettings: widget.onOpenSettings, isBangla: bn)],
      );
    }
    if (widget.activePatient == null) {
      return Center(
        child: Text(
          bn ? 'প্রথমে Home ট্যাব থেকে প্রোফাইল তৈরি করুন।' : 'Create a profile in the Home tab first.',
          style: const TextStyle(color: MedTrustColors.textSecondary),
        ),
      );
    }
    return Column(
      children: [
        Expanded(
          child: ListView.builder(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 16),
            itemCount: _messages.isEmpty ? 1 : _messages.length,
            itemBuilder: (ctx, i) {
              if (_messages.isEmpty) {
                return GlassCard(
                  child: Text(
                    bn
                        ? 'আপনার ওষুধ, ল্যাব রিপোর্ট বা ডোজ নিয়ে বাংলা, Banglish বা English-এ প্রশ্ন করুন।'
                        : 'Ask anything about your prescriptions, lab trends, or safe medicine timing in English, Bangla, or Banglish.',
                    style: const TextStyle(color: MedTrustColors.textSecondary, height: 1.45),
                  ),
                );
              }
              final m = _messages[i];
              final isUser = m['role'] == 'user';
              return Align(
                alignment: isUser ? Alignment.centerRight : Alignment.centerLeft,
                child: Container(
                  margin: const EdgeInsets.only(bottom: 10),
                  padding: const EdgeInsets.all(13),
                  constraints: BoxConstraints(maxWidth: MediaQuery.of(ctx).size.width * 0.82),
                  decoration: BoxDecoration(
                    color: isUser
                        ? MedTrustColors.violet.withValues(alpha: 0.85)
                        : const Color(0xFF1A1030).withValues(alpha: 0.85),
                    borderRadius: BorderRadius.circular(18),
                    border: Border.all(color: Colors.white.withValues(alpha: 0.14)),
                  ),
                  child: Text(m['text'] ?? '', style: const TextStyle(color: Colors.white, fontSize: 13, height: 1.45)),
                ),
              );
            },
          ),
        ),
        Padding(
          padding: EdgeInsets.fromLTRB(16, 6, 16, 118 + MediaQuery.viewPaddingOf(context).bottom),
          child: Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _ctrl,
                  decoration: InputDecoration(
                    hintText: bn ? 'আপনার প্রশ্ন লিখুন...' : 'Ask MedTrust AI...',
                  ),
                  onSubmitted: (_) => _send(),
                ),
              ),
              const SizedBox(width: 8),
              IconButton.filled(
                onPressed: _sending ? null : _send,
                style: IconButton.styleFrom(
                  backgroundColor: MedTrustColors.violet,
                  minimumSize: const Size(48, 48),
                ),
                icon: _sending
                    ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                    : const Icon(Icons.send_rounded, color: Colors.white),
              ),
            ],
          ),
        ),
      ],
    );
  }
}
