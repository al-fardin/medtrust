import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import '../services/medtrust_api.dart';
import '../theme.dart';
import 'clinical_screens.dart';

class ScanRecordsScreen extends StatefulWidget {
  final MedTrustApiClient api;
  final Map<String, dynamic>? activePatient;
  final bool isBangla;
  final VoidCallback onOpenSettings;
  final VoidCallback onGoHome;
  final VoidCallback onRecordsUpdated;
  final VoidCallback? onSwitchProfile;

  const ScanRecordsScreen({
    super.key,
    required this.api,
    required this.activePatient,
    required this.isBangla,
    required this.onOpenSettings,
    required this.onGoHome,
    required this.onRecordsUpdated,
    this.onSwitchProfile,
  });

  @override
  State<ScanRecordsScreen> createState() => _ScanRecordsScreenState();
}

class _ScanRecordsScreenState extends State<ScanRecordsScreen> {
  int _section = 0; // 0 = Prescriptions, 1 = Lab Reports, 2 = Document Gallery
  String _galleryFilter = 'all'; // all | prescription | lab_report | imaging | discharge | other
  bool _loading = false;
  bool _scanning = false;
  String? _statusMsg;
  String? _error;
  List<Map<String, dynamic>> _prescriptions = [];
  List<Map<String, dynamic>> _labs = [];
  List<Map<String, dynamic>> _documents = [];
  final ImagePicker _picker = ImagePicker();

  static const _commonLabs = [
    ('Serum Creatinine', 'CREATININE', 'mg/dL', 0.7, 1.3),
    ('HbA1c', 'HBA1C', '%', 4.0, 5.6),
    ('Fasting Blood Glucose', 'FBS', 'mmol/L', 3.9, 5.6),
    ('Hemoglobin (Hb)', 'HEMOGLOBIN', 'g/dL', 12.0, 16.5),
    ('Serum Potassium (K+)', 'POTASSIUM', 'mmol/L', 3.5, 5.1),
    ('TSH (Thyroid)', 'TSH', 'mIU/L', 0.4, 4.0),
    ('SGPT / ALT', 'ALT', 'U/L', 7.0, 56.0),
    ('LDL Cholesterol', 'LDL', 'mg/dL', 0.0, 100.0),
  ];

  @override
  void initState() {
    super.initState();
    _loadAll();
  }

  @override
  void didUpdateWidget(covariant ScanRecordsScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.activePatient?['id'] != widget.activePatient?['id'] ||
        oldWidget.api.baseUrl != widget.api.baseUrl ||
        oldWidget.api.authToken != widget.api.authToken) {
      setState(() {
        _prescriptions = [];
        _labs = [];
        _documents = [];
        _error = null;
      });
      _loadAll();
    }
  }

  Future<void> _loadAll() async {
    final pid = widget.activePatient?['id']?.toString();
    if (!widget.api.hasServer || pid == null) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await Future.wait([
        widget.api.listPrescriptions(pid),
        widget.api.listLabs(pid),
        widget.api.listDocuments(pid),
      ]);
      if (mounted) {
        setState(() {
          _prescriptions = res[0];
          _labs = res[1];
          _documents = res[2];
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _scanPrescription(ImageSource source) async {
    final pid = widget.activePatient?['id']?.toString();
    if (pid == null) return;
    try {
      final picked = await _picker.pickImage(source: source, imageQuality: 84, maxWidth: 1800);
      if (picked == null) return;
      setState(() {
        _scanning = true;
        _error = null;
        _statusMsg = widget.isBangla
            ? 'AI Vision দিয়ে প্রেসক্রিপশন পড়া হচ্ছে...'
            : 'Reading handwritten prescription with AI Vision...';
      });
      final extracted = await widget.api.uploadPrescriptionPhoto(patientId: pid, filePath: picked.path);
      if (!mounted) return;
      setState(() {
        _scanning = false;
        _statusMsg = null;
      });
      await _showVerifyRxSheet(extracted);
      await _loadAll();
      widget.onRecordsUpdated();
    } catch (e) {
      if (mounted) {
        setState(() {
          _scanning = false;
          _statusMsg = null;
          _error = 'Scan error: $e';
        });
      }
    }
  }

  Future<void> _scanLabReport(ImageSource source) async {
    final pid = widget.activePatient?['id']?.toString();
    if (pid == null) return;
    try {
      final picked = await _picker.pickImage(source: source, imageQuality: 84, maxWidth: 1800);
      if (picked == null) return;
      setState(() {
        _scanning = true;
        _error = null;
        _statusMsg = widget.isBangla
            ? 'AI Vision দিয়ে ল্যাব রিপোর্ট বিশ্লেষণ হচ্ছে...'
            : 'Extracting lab biomarkers with AI Vision...';
      });
      final extracted = await widget.api.uploadLabPhoto(patientId: pid, filePath: picked.path);
      if (!mounted) return;
      setState(() {
        _scanning = false;
        _statusMsg = null;
      });
      await _showVerifyLabSheet(extracted);
      await _loadAll();
      widget.onRecordsUpdated();
    } catch (e) {
      if (mounted) {
        setState(() {
          _scanning = false;
          _statusMsg = null;
          _error = 'Lab scan error: $e';
        });
      }
    }
  }

  Future<void> _uploadToGallery(ImageSource source) async {
    final pid = widget.activePatient?['id']?.toString();
    if (pid == null) return;
    final bn = widget.isBangla;
    try {
      final picked = await _picker.pickImage(source: source, imageQuality: 85, maxWidth: 2000);
      if (picked == null || !mounted) return;

      final titleCtrl = TextEditingController();
      final notesCtrl = TextEditingController();
      String docType = 'imaging';
      bool uploading = false;

      final saved = await showModalBottomSheet<bool>(
        context: context,
        isScrollControlled: true,
        backgroundColor: const Color(0xFF140B24),
        shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
        builder: (ctx) => StatefulBuilder(
          builder: (ctx, setSheet) => Padding(
            padding: EdgeInsets.fromLTRB(20, 20, 20, MediaQuery.of(ctx).viewInsets.bottom + 24),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    bn ? 'গ্যালারিতে ডকুমেন্ট সেভ করুন' : 'Save to Profile Gallery',
                    style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: Colors.white),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    bn
                        ? 'প্রোফাইল: ${widget.activePatient?['name'] ?? ''}'
                        : 'Profile: ${widget.activePatient?['name'] ?? ''}',
                    style: const TextStyle(fontSize: 12, color: MedTrustColors.violetLight, fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 14),
                  DropdownButtonFormField<String>(
                    initialValue: docType,
                    dropdownColor: const Color(0xFF1A0F30),
                    decoration: InputDecoration(labelText: bn ? 'ডকুমেন্টের ধরন' : 'Document Type'),
                    items: [
                      DropdownMenuItem(value: 'prescription', child: Text(bn ? 'প্রেসক্রিপশন (Prescription)' : 'Prescription')),
                      DropdownMenuItem(value: 'lab_report', child: Text(bn ? 'ল্যাব রিপোর্ট (Lab Report)' : 'Lab Report')),
                      DropdownMenuItem(value: 'imaging', child: Text(bn ? 'এক্স-রে / আল্ট্রাসনো / MRI' : 'X-Ray / USG / MRI')),
                      DropdownMenuItem(value: 'discharge', child: Text(bn ? 'ডিসচার্জ সামারি / হাসপাতাল কাগজ' : 'Discharge Summary')),
                      DropdownMenuItem(value: 'vaccine', child: Text(bn ? 'ভ্যাকসিন কার্ড' : 'Vaccination Card')),
                      DropdownMenuItem(value: 'other', child: Text(bn ? 'অন্যান্য মেডিকেল ডকুমেন্ট' : 'Other Medical Document')),
                    ],
                    onChanged: (v) => setSheet(() => docType = v ?? 'other'),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: titleCtrl,
                    decoration: InputDecoration(
                      labelText: bn ? 'শিরোনাম (যেমন: বুক এক্স-রে)' : 'Title (e.g., Chest X-Ray, ECG)',
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: notesCtrl,
                    maxLines: 2,
                    decoration: InputDecoration(
                      labelText: bn ? 'নোট (ঐচ্ছিক)' : 'Notes (optional)',
                    ),
                  ),
                  const SizedBox(height: 16),
                  FilledButton.icon(
                    onPressed: uploading
                        ? null
                        : () async {
                            setSheet(() => uploading = true);
                            try {
                              await widget.api.uploadGalleryDocument(
                                patientId: pid,
                                filePath: picked.path,
                                docType: docType,
                                title: titleCtrl.text.trim().isEmpty
                                    ? _docTypeLabel(docType, bn)
                                    : titleCtrl.text.trim(),
                                notes: notesCtrl.text.trim(),
                              );
                              if (ctx.mounted) Navigator.pop(ctx, true);
                            } catch (e) {
                              if (ctx.mounted) {
                                setSheet(() => uploading = false);
                                ScaffoldMessenger.of(ctx).showSnackBar(
                                  SnackBar(content: Text('Upload failed: $e')),
                                );
                              }
                            }
                          },
                    style: FilledButton.styleFrom(
                      backgroundColor: MedTrustColors.emerald,
                      foregroundColor: Colors.black,
                      minimumSize: const Size.fromHeight(48),
                    ),
                    icon: uploading
                        ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.black))
                        : const Icon(Icons.cloud_upload_rounded),
                    label: Text(
                      uploading
                          ? (bn ? 'আপলোড হচ্ছে...' : 'Uploading...')
                          : (bn ? 'গ্যালারিতে সেভ করুন' : 'Save to Gallery'),
                      style: const TextStyle(fontWeight: FontWeight.w800),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      );
      if (saved == true) {
        await _loadAll();
      }
    } catch (e) {
      if (mounted) setState(() => _error = 'Gallery upload error: $e');
    }
  }

  String _docTypeLabel(String type, bool bn) {
    switch (type) {
      case 'prescription':
        return bn ? 'প্রেসক্রিপশন' : 'Prescription';
      case 'lab_report':
        return bn ? 'ল্যাব রিপোর্ট' : 'Lab Report';
      case 'imaging':
        return bn ? 'ইমেজিং / X-Ray' : 'Imaging / X-Ray';
      case 'discharge':
        return bn ? 'ডিসচার্জ' : 'Discharge';
      case 'vaccine':
        return bn ? 'ভ্যাকসিন' : 'Vaccine';
      default:
        return bn ? 'ডকুমেন্ট' : 'Document';
    }
  }

  Color _docTypeColor(String type) {
    switch (type) {
      case 'prescription':
        return MedTrustColors.violetLight;
      case 'lab_report':
        return MedTrustColors.sky;
      case 'imaging':
        return MedTrustColors.emerald;
      case 'discharge':
        return MedTrustColors.amber;
      default:
        return Colors.white70;
    }
  }

  Future<void> _openImageViewer({
    required String title,
    required String subtitle,
    required String notes,
    required String date,
    required String fileUrl,
    required String docType,
    VoidCallback? onDelete,
  }) async {
    final fullUrl = widget.api.fullFileUrl(fileUrl);
    if (fullUrl.isEmpty) return;
    final bn = widget.isBangla;

    await showDialog<void>(
      context: context,
      barrierColor: Colors.black.withValues(alpha: 0.92),
      builder: (ctx) => Scaffold(
        backgroundColor: Colors.transparent,
        appBar: AppBar(
          backgroundColor: const Color(0xFF140A24).withValues(alpha: 0.90),
          title: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: Colors.white)),
              Text('$subtitle${date.isNotEmpty ? " • $date" : ""}', style: const TextStyle(fontSize: 11, color: MedTrustColors.textSecondary)),
            ],
          ),
          actions: [
            if (onDelete != null)
              IconButton(
                tooltip: bn ? 'মুছে ফেলুন' : 'Delete',
                onPressed: () async {
                  final ok = await showDialog<bool>(
                    context: ctx,
                    builder: (dCtx) => AlertDialog(
                      backgroundColor: const Color(0xFF1A0F30),
                      title: Text(bn ? 'ডকুমেন্ট মুছে ফেলবেন?' : 'Delete Document?'),
                      content: Text(
                        bn ? 'এই ফাইলটি প্রোফাইল গ্যালারি থেকে স্থায়ীভাবে মুছে যাবে।' : 'This document will be permanently removed from this profile.',
                        style: const TextStyle(color: MedTrustColors.textSecondary),
                      ),
                      actions: [
                        TextButton(onPressed: () => Navigator.pop(dCtx, false), child: Text(bn ? 'বাতিল' : 'Cancel')),
                        FilledButton(
                          style: FilledButton.styleFrom(backgroundColor: MedTrustColors.rose),
                          onPressed: () => Navigator.pop(dCtx, true),
                          child: Text(bn ? 'মুছুন' : 'Delete'),
                        ),
                      ],
                    ),
                  );
                  if (ok == true) {
                    if (ctx.mounted) Navigator.pop(ctx);
                    onDelete();
                  }
                },
                icon: const Icon(Icons.delete_outline_rounded, color: MedTrustColors.rose),
              ),
            IconButton(
              onPressed: () => Navigator.pop(ctx),
              icon: const Icon(Icons.close_rounded, color: Colors.white),
            ),
          ],
        ),
        body: Column(
          children: [
            Expanded(
              child: InteractiveViewer(
                minScale: 0.7,
                maxScale: 5.0,
                child: Center(
                  child: Image.network(
                    fullUrl,
                    headers: widget.api.authHeaders,
                    fit: BoxFit.contain,
                    loadingBuilder: (c, child, progress) {
                      if (progress == null) return child;
                      return const Center(child: CircularProgressIndicator(color: MedTrustColors.violetLight));
                    },
                    errorBuilder: (c, err, st) => Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const Icon(Icons.broken_image_outlined, size: 52, color: MedTrustColors.textMuted),
                        const SizedBox(height: 8),
                        Text(
                          bn ? 'ছবিটি লোড করা যায়নি' : 'Could not preview this file',
                          style: const TextStyle(color: MedTrustColors.textSecondary),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
            if (notes.isNotEmpty)
              Container(
                width: double.infinity,
                padding: const EdgeInsets.fromLTRB(18, 12, 18, 22),
                color: const Color(0xFF140A24).withValues(alpha: 0.94),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(
                        color: _docTypeColor(docType).withValues(alpha: 0.20),
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: Text(
                        _docTypeLabel(docType, bn),
                        style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: _docTypeColor(docType)),
                      ),
                    ),
                    const SizedBox(height: 6),
                    Text(notes, style: const TextStyle(fontSize: 13, color: Colors.white, height: 1.4)),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }

  Future<void> _showVerifyRxSheet(Map<String, dynamic> rx) async {
    final doctorCtrl = TextEditingController(text: rx['doctor_name']?.toString() ?? 'Attending Physician');
    var recordMode = rx['record_mode']?.toString() ?? 'active_current';
    final meds = List<Map<String, dynamic>>.from(
      (rx['medications'] as List? ?? []).map((e) => Map<String, dynamic>.from(e as Map)),
    );
    bool saving = false;

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: const Color(0xFF140B24),
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheet) => Padding(
          padding: EdgeInsets.fromLTRB(20, 20, 20, MediaQuery.of(ctx).viewInsets.bottom + 24),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  widget.isBangla ? 'স্ক্যান করা প্রেসক্রিপশন যাচাই করুন' : 'Review & Verify Scanned Rx',
                  style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: Colors.white),
                ),
                const SizedBox(height: 6),
                Text(
                  meds.isEmpty
                      ? 'No medicines auto-detected — add manually below or verify.'
                      : 'AI detected ${meds.length} medicine(s). Confirm active vs past and tap Verify & Save.',
                  style: const TextStyle(fontSize: 12, color: MedTrustColors.textSecondary),
                ),
                const SizedBox(height: 12),
                TextField(controller: doctorCtrl, decoration: const InputDecoration(labelText: 'Doctor Name')),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  initialValue: recordMode,
                  dropdownColor: const Color(0xFF1A0F30),
                  decoration: const InputDecoration(labelText: 'Prescription Mode'),
                  items: const [
                    DropdownMenuItem(value: 'active_current', child: Text('Active Current Treatment')),
                    DropdownMenuItem(value: 'historical_archive', child: Text('Past / Historical Archive')),
                  ],
                  onChanged: (v) => setSheet(() => recordMode = v ?? 'active_current'),
                ),
                const SizedBox(height: 12),
                for (var i = 0; i < meds.length; i++)
                  Container(
                    margin: const EdgeInsets.only(bottom: 8),
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.06),
                      borderRadius: BorderRadius.circular(14),
                      border: Border.all(color: Colors.white.withValues(alpha: 0.12)),
                    ),
                    child: Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                '${meds[i]['brand_name'] ?? ''} ${meds[i]['strength_label'] ?? ''}'.trim(),
                                style: const TextStyle(fontWeight: FontWeight.w800, color: Colors.white),
                              ),
                              Text(
                                '${meds[i]['frequency_pattern'] ?? '1+0+0'} • ${meds[i]['meal_relation'] ?? 'after_meal'}',
                                style: const TextStyle(fontSize: 11, color: MedTrustColors.violetLight),
                              ),
                            ],
                          ),
                        ),
                        IconButton(
                          icon: const Icon(Icons.delete_outline, color: MedTrustColors.rose, size: 20),
                          onPressed: () => setSheet(() => meds.removeAt(i)),
                        ),
                      ],
                    ),
                  ),
                const SizedBox(height: 12),
                FilledButton.icon(
                  onPressed: saving
                      ? null
                      : () async {
                          setSheet(() => saving = true);
                          try {
                            await widget.api.verifyPrescription(
                              rxId: rx['id'].toString(),
                              doctorName: doctorCtrl.text.trim(),
                              recordMode: recordMode,
                              medications: meds
                                  .map((m) => {
                                        'id': m['id'],
                                        'brand_name': m['brand_name'] ?? '',
                                        'strength_label': m['strength_label'] ?? '',
                                        'frequency_pattern': m['frequency_pattern'] ?? '1+0+0',
                                        'meal_relation': m['meal_relation'] ?? 'after_meal',
                                        'med_course_type': m['med_course_type'] ?? 'chronic_ongoing',
                                        'status': recordMode == 'historical_archive' ? 'historical' : 'active',
                                      })
                                  .toList(),
                            );
                            if (ctx.mounted) Navigator.pop(ctx);
                          } finally {
                            if (ctx.mounted) setSheet(() => saving = false);
                          }
                        },
                  style: FilledButton.styleFrom(
                    backgroundColor: MedTrustColors.emerald,
                    foregroundColor: Colors.black,
                    minimumSize: const Size.fromHeight(48),
                  ),
                  icon: const Icon(Icons.verified_rounded),
                  label: Text(
                    saving ? 'Saving...' : (widget.isBangla ? 'যাচাই ও সেভ করুন' : 'Verify & Save to Profile'),
                    style: const TextStyle(fontWeight: FontWeight.w800),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _showVerifyLabSheet(Map<String, dynamic> rep) async {
    final labCtrl = TextEditingController(text: rep['lab_name']?.toString() ?? 'Diagnostic Lab');
    final bms = List<Map<String, dynamic>>.from(
      (rep['biomarkers'] as List? ?? []).map((e) => Map<String, dynamic>.from(e as Map)),
    );
    bool saving = false;

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: const Color(0xFF140B24),
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheet) => Padding(
          padding: EdgeInsets.fromLTRB(20, 20, 20, MediaQuery.of(ctx).viewInsets.bottom + 24),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  widget.isBangla ? 'ল্যাব রিপোর্ট যাচাই করুন' : 'Review & Verify Lab Report',
                  style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: Colors.white),
                ),
                const SizedBox(height: 10),
                TextField(controller: labCtrl, decoration: const InputDecoration(labelText: 'Diagnostic Center / Lab Name')),
                const SizedBox(height: 12),
                for (var i = 0; i < bms.length; i++)
                  Container(
                    margin: const EdgeInsets.only(bottom: 8),
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.06),
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(bms[i]['test_name']?.toString() ?? '', style: const TextStyle(fontWeight: FontWeight.w700, color: Colors.white)),
                              Text(
                                '${bms[i]['value_numeric'] ?? bms[i]['value_text'] ?? ''} ${bms[i]['unit'] ?? ''} (${bms[i]['status'] ?? 'normal'})',
                                style: const TextStyle(fontSize: 12, color: MedTrustColors.sky),
                              ),
                            ],
                          ),
                        ),
                        IconButton(
                          icon: const Icon(Icons.delete_outline, color: MedTrustColors.rose, size: 20),
                          onPressed: () => setSheet(() => bms.removeAt(i)),
                        ),
                      ],
                    ),
                  ),
                const SizedBox(height: 12),
                FilledButton.icon(
                  onPressed: saving
                      ? null
                      : () async {
                          setSheet(() => saving = true);
                          try {
                            await widget.api.verifyLab(
                              reportId: rep['id'].toString(),
                              labName: labCtrl.text.trim(),
                              biomarkers: bms
                                  .map((b) => {
                                        'test_name': b['test_name'] ?? '',
                                        'canonical_code': b['canonical_code'] ?? '',
                                        'value_numeric': b['value_numeric'],
                                        'value_text': (b['value_text'] ?? b['value_numeric'] ?? '').toString(),
                                        'unit': b['unit'] ?? '',
                                        'ref_low': b['ref_low'],
                                        'ref_high': b['ref_high'],
                                      })
                                  .toList(),
                            );
                            if (ctx.mounted) Navigator.pop(ctx);
                          } finally {
                            if (ctx.mounted) setSheet(() => saving = false);
                          }
                        },
                  style: FilledButton.styleFrom(
                    backgroundColor: MedTrustColors.emerald,
                    foregroundColor: Colors.black,
                    minimumSize: const Size.fromHeight(48),
                  ),
                  icon: const Icon(Icons.verified_rounded),
                  label: Text(
                    saving ? 'Saving...' : (widget.isBangla ? 'যাচাই ও সেভ করুন' : 'Verify & Save Report'),
                    style: const TextStyle(fontWeight: FontWeight.w800),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _showManualRxDialog() async {
    final pid = widget.activePatient?['id']?.toString();
    if (pid == null) return;
    final docCtrl = TextEditingController();
    final brandCtrl = TextEditingController();
    final strCtrl = TextEditingController();
    final freqCtrl = TextEditingController(text: '1+0+1');
    var meal = 'after_meal';

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: const Color(0xFF1A0F30),
        title: Text(widget.isBangla ? 'ম্যানুয়াল ওষুধ যোগ করুন' : 'Add Prescription Manually'),
        content: StatefulBuilder(
          builder: (ctx, setModal) => SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(controller: docCtrl, decoration: const InputDecoration(hintText: 'Doctor Name (optional)')),
                const SizedBox(height: 8),
                TextField(controller: brandCtrl, decoration: const InputDecoration(hintText: 'Medicine Brand (e.g., Seclo, Bizoran)')),
                const SizedBox(height: 8),
                TextField(controller: strCtrl, decoration: const InputDecoration(hintText: 'Strength (e.g., 20mg, 5/20mg)')),
                const SizedBox(height: 8),
                TextField(controller: freqCtrl, decoration: const InputDecoration(hintText: 'Dose (e.g., 1+0+1, 1+0+0)')),
                const SizedBox(height: 8),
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
                doctorName: docCtrl.text.trim(),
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
    if (ok == true) {
      await _loadAll();
      widget.onRecordsUpdated();
    }
  }

  Future<void> _showManualLabDialog() async {
    final pid = widget.activePatient?['id']?.toString();
    if (pid == null) return;
    final labCtrl = TextEditingController();
    final valCtrl = TextEditingController();
    var selected = _commonLabs.first;

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: const Color(0xFF1A0F30),
        title: Text(widget.isBangla ? 'ল্যাব টেস্ট যোগ করুন' : 'Add Lab Biomarker'),
        content: StatefulBuilder(
          builder: (ctx, setModal) => SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(controller: labCtrl, decoration: const InputDecoration(hintText: 'Diagnostic Center (optional)')),
                const SizedBox(height: 10),
                DropdownButtonFormField<int>(
                  initialValue: _commonLabs.indexOf(selected),
                  dropdownColor: const Color(0xFF1A0F30),
                  items: List.generate(
                    _commonLabs.length,
                    (i) => DropdownMenuItem(value: i, child: Text('${_commonLabs[i].$1} (${_commonLabs[i].$3})')),
                  ),
                  onChanged: (idx) => setModal(() => selected = _commonLabs[idx ?? 0]),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: valCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: InputDecoration(
                    hintText: 'Value (${selected.$3}, Ref ${selected.$4}-${selected.$5})',
                  ),
                ),
              ],
            ),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(
            onPressed: () async {
              final numVal = double.tryParse(valCtrl.text.trim());
              if (numVal == null) return;
              await widget.api.addManualLab(
                patientId: pid,
                labName: labCtrl.text.trim(),
                reportType: selected.$1,
                biomarkers: [
                  {
                    'test_name': selected.$1,
                    'canonical_code': selected.$2,
                    'value_numeric': numVal,
                    'value_text': numVal.toString(),
                    'unit': selected.$3,
                    'ref_low': selected.$4,
                    'ref_high': selected.$5,
                  }
                ],
              );
              if (ctx.mounted) Navigator.pop(ctx, true);
            },
            child: const Text('Save'),
          ),
        ],
      ),
    );
    if (ok == true) {
      await _loadAll();
      widget.onRecordsUpdated();
    }
  }

  Color _bmColor(String status) {
    if (status == 'critical') return MedTrustColors.rose;
    if (status == 'high' || status == 'low') return MedTrustColors.amber;
    return MedTrustColors.emerald;
  }

  Widget _buildGallerySection(bool bn) {
    final filters = [
      ('all', bn ? 'সব (${_documents.length})' : 'All (${_documents.length})'),
      ('prescription', bn ? 'প্রেসক্রিপশন' : 'Rx'),
      ('lab_report', bn ? 'রিপোর্ট' : 'Labs'),
      ('imaging', bn ? 'X-Ray / USG' : 'Imaging'),
      ('discharge', bn ? 'ডিসচার্জ' : 'Discharge'),
      ('other', bn ? 'অন্যান্য' : 'Other'),
    ];
    final filtered = _galleryFilter == 'all'
        ? _documents
        : _documents.where((d) => d['doc_type'] == _galleryFilter).toList();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // Upload directly to Profile Gallery
        GlassCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                bn
                    ? 'প্রোফাইল গ্যালারি ভল্ট (${widget.activePatient?['name'] ?? ''})'
                    : 'Profile Document Gallery (${widget.activePatient?['name'] ?? ''})',
                style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w800, color: Colors.white),
              ),
              const SizedBox(height: 4),
              Text(
                bn
                    ? 'সব স্ক্যান করা প্রেসক্রিপশন, ল্যাব রিপোর্ট, এক্স-রে ও মেডিকেল কাগজ আলাদাভাবে এই প্রোফাইলে সংরক্ষিত থাকে।'
                    : 'All scanned prescriptions, lab reports, X-rays & medical photos stay cleanly organized per profile.',
                style: const TextStyle(fontSize: 11, color: MedTrustColors.textSecondary, height: 1.35),
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: FilledButton.icon(
                      onPressed: () => _uploadToGallery(ImageSource.camera),
                      style: FilledButton.styleFrom(
                        backgroundColor: MedTrustColors.emerald,
                        foregroundColor: Colors.black,
                        minimumSize: const Size.fromHeight(44),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
                      ),
                      icon: const Icon(Icons.add_a_photo_rounded, size: 18),
                      label: Text(bn ? 'ছবি তুলুন' : 'Camera Photo', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12)),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: OutlinedButton.icon(
                      onPressed: () => _uploadToGallery(ImageSource.gallery),
                      style: OutlinedButton.styleFrom(
                        minimumSize: const Size.fromHeight(44),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
                      ),
                      icon: const Icon(Icons.photo_library_rounded, size: 18),
                      label: Text(bn ? 'ফোন গ্যালারি' : 'Phone Gallery', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12)),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: 10),

        // Category Filter Chips
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: filters.map((f) {
              final active = _galleryFilter == f.$1;
              return Padding(
                padding: const EdgeInsets.only(right: 8),
                child: ChoiceChip(
                  label: Text(
                    f.$2,
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w700,
                      color: active ? Colors.white : MedTrustColors.textSecondary,
                    ),
                  ),
                  selected: active,
                  selectedColor: MedTrustColors.violet,
                  backgroundColor: Colors.white.withValues(alpha: 0.08),
                  side: BorderSide(color: active ? MedTrustColors.violetLight : Colors.white.withValues(alpha: 0.14)),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
                  onSelected: (_) => setState(() => _galleryFilter = f.$1),
                ),
              );
            }).toList(),
          ),
        ),
        const SizedBox(height: 12),

        if (filtered.isEmpty)
          GlassCard(
            child: Column(
              children: [
                const Icon(Icons.collections_outlined, size: 38, color: MedTrustColors.textMuted),
                const SizedBox(height: 8),
                Text(
                  bn
                      ? 'এই প্রোফাইলের গ্যালারিতে এখনো কোনো ছবি নেই। প্রেসক্রিপশন/রিপোর্ট স্ক্যান করুন অথবা উপরে থেকে ছবি যোগ করুন!'
                      : 'No documents in this profile gallery yet. Scan a prescription/report or upload any medical photo above!',
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: MedTrustColors.textSecondary, fontSize: 13, height: 1.4),
                ),
              ],
            ),
          )
        else
          GridView.builder(
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
              crossAxisCount: 2,
              crossAxisSpacing: 10,
              mainAxisSpacing: 10,
              childAspectRatio: 0.78,
            ),
            itemCount: filtered.length,
            itemBuilder: (ctx, i) {
              final doc = filtered[i];
              final docType = (doc['doc_type'] ?? 'other').toString();
              final fullUrl = widget.api.fullFileUrl(doc['file_url']?.toString());
              final isPdf = doc['is_pdf'] == true;
              final badgeColor = _docTypeColor(docType);

              return GestureDetector(
                onTap: () => _openImageViewer(
                  title: (doc['title'] ?? 'Document').toString(),
                  subtitle: (doc['subtitle'] ?? '').toString(),
                  notes: (doc['notes'] ?? '').toString(),
                  date: (doc['date'] ?? '').toString(),
                  fileUrl: (doc['file_url'] ?? '').toString(),
                  docType: docType,
                  onDelete: () async {
                    final kind = (doc['source_kind'] ?? 'gallery').toString();
                    final sid = (doc['source_id'] ?? doc['id']).toString();
                    if (kind == 'prescription') {
                      await widget.api.deletePrescription(sid);
                    } else if (kind == 'lab_report') {
                      await widget.api.deleteLab(sid);
                    } else {
                      await widget.api.deleteGalleryDocument(sid);
                    }
                    await _loadAll();
                    widget.onRecordsUpdated();
                  },
                ),
                child: Container(
                  decoration: BoxDecoration(
                    color: const Color(0xFF1A1030).withValues(alpha: 0.85),
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: Colors.white.withValues(alpha: 0.14)),
                  ),
                  clipBehavior: Clip.antiAlias,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Expanded(
                        child: Stack(
                          fit: StackFit.expand,
                          children: [
                            if (isPdf || fullUrl.isEmpty)
                              Container(
                                color: Colors.white.withValues(alpha: 0.06),
                                child: const Icon(Icons.picture_as_pdf_rounded, size: 44, color: MedTrustColors.rose),
                              )
                            else
                              Image.network(
                                fullUrl,
                                headers: widget.api.authHeaders,
                                fit: BoxFit.cover,
                                errorBuilder: (_, __, ___) => Container(
                                  color: Colors.white.withValues(alpha: 0.06),
                                  child: const Icon(Icons.description_outlined, size: 36, color: MedTrustColors.textMuted),
                                ),
                              ),
                            Positioned(
                              top: 8,
                              left: 8,
                              child: Container(
                                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                                decoration: BoxDecoration(
                                  color: Colors.black.withValues(alpha: 0.72),
                                  borderRadius: BorderRadius.circular(10),
                                  border: Border.all(color: badgeColor.withValues(alpha: 0.65)),
                                ),
                                child: Text(
                                  _docTypeLabel(docType, bn),
                                  style: TextStyle(fontSize: 9, fontWeight: FontWeight.w800, color: badgeColor),
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.all(10),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              (doc['title'] ?? 'Document').toString(),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: Colors.white),
                            ),
                            const SizedBox(height: 2),
                            Text(
                              (doc['date'] ?? '').toString(),
                              style: const TextStyle(fontSize: 10, color: MedTrustColors.textMuted),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              );
            },
          ),
      ],
    );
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
                const Icon(Icons.document_scanner_rounded, size: 42, color: MedTrustColors.violetLight),
                const SizedBox(height: 10),
                Text(
                  bn
                      ? 'প্রেসক্রিপশন ও ল্যাব রিপোর্ট স্ক্যান করতে আগে হোম থেকে একটি প্রোফাইল তৈরি করুন।'
                      : 'Create your personal profile in Home first to scan prescriptions and lab reports.',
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

    final profileName = widget.activePatient?['name']?.toString() ?? 'Profile';

    return ListView(
      padding: EdgeInsets.fromLTRB(16, 6, 16, 134 + sysBottom),
      children: [
        // Active Profile Context Banner (Profile-Wise Scanning & Gallery)
        GestureDetector(
          onTap: widget.onSwitchProfile ?? widget.onGoHome,
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
            decoration: BoxDecoration(
              color: MedTrustColors.violet.withValues(alpha: 0.22),
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: MedTrustColors.violetLight.withValues(alpha: 0.45)),
            ),
            child: Row(
              children: [
                CircleAvatar(
                  radius: 15,
                  backgroundColor: MedTrustColors.violet,
                  child: Text(
                    profileName.isNotEmpty ? profileName[0].toUpperCase() : 'P',
                    style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w800),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        bn ? 'অ্যাক্টিভ প্রোফাইল: $profileName' : 'Active Profile: $profileName',
                        style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: Colors.white),
                      ),
                      Text(
                        bn
                            ? 'সব স্ক্যান ও গ্যালারি শুধু এই প্রোফাইলে সেভ হবে'
                            : 'All scans & gallery photos stay isolated to this profile',
                        style: const TextStyle(fontSize: 10, color: MedTrustColors.violetLight),
                      ),
                    ],
                  ),
                ),
                const Icon(Icons.swap_horiz_rounded, color: MedTrustColors.violetLight, size: 20),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),

        // 3-Way Segmented Pill Switcher (Prescriptions | Lab Reports | Gallery)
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
                  onTap: () => setState(() => _section = 0),
                  child: Container(
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    decoration: BoxDecoration(
                      color: _section == 0 ? MedTrustColors.violet : Colors.transparent,
                      borderRadius: BorderRadius.circular(24),
                    ),
                    child: Text(
                      bn ? 'প্রেসক্রিপশন (${_prescriptions.length})' : 'Rx (${_prescriptions.length})',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontWeight: FontWeight.w800,
                        fontSize: 12,
                        color: _section == 0 ? Colors.white : MedTrustColors.textMuted,
                      ),
                    ),
                  ),
                ),
              ),
              Expanded(
                child: GestureDetector(
                  onTap: () => setState(() => _section = 1),
                  child: Container(
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    decoration: BoxDecoration(
                      color: _section == 1 ? MedTrustColors.sky : Colors.transparent,
                      borderRadius: BorderRadius.circular(24),
                    ),
                    child: Text(
                      bn ? 'রিপোর্ট (${_labs.length})' : 'Labs (${_labs.length})',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontWeight: FontWeight.w800,
                        fontSize: 12,
                        color: _section == 1 ? Colors.black : MedTrustColors.textMuted,
                      ),
                    ),
                  ),
                ),
              ),
              Expanded(
                child: GestureDetector(
                  onTap: () => setState(() => _section = 2),
                  child: Container(
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    decoration: BoxDecoration(
                      color: _section == 2 ? MedTrustColors.emerald : Colors.transparent,
                      borderRadius: BorderRadius.circular(24),
                    ),
                    child: Text(
                      bn ? 'গ্যালারি (${_documents.length})' : 'Gallery (${_documents.length})',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontWeight: FontWeight.w800,
                        fontSize: 12,
                        color: _section == 2 ? Colors.black : MedTrustColors.textMuted,
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),

        if (_error != null) ...[
          GlassCard(
            tint: MedTrustColors.rose.withValues(alpha: 0.16),
            borderColor: MedTrustColors.rose.withValues(alpha: 0.45),
            child: Text(_error!, style: const TextStyle(color: Colors.white, fontSize: 12)),
          ),
          const SizedBox(height: 12),
        ],

        if (_section == 2) ...[
          if (_loading)
            const Center(child: Padding(padding: EdgeInsets.all(24), child: CircularProgressIndicator(color: MedTrustColors.emerald)))
          else
            _buildGallerySection(bn),
        ] else ...[
          // Smart Camera + Gallery + Manual Studio Card for Rx & Lab Reports
          GlassCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: FilledButton.icon(
                        onPressed: _scanning
                            ? null
                            : () => _section == 0
                                ? _scanPrescription(ImageSource.camera)
                                : _scanLabReport(ImageSource.camera),
                        style: FilledButton.styleFrom(
                          backgroundColor: _section == 0 ? MedTrustColors.violet : MedTrustColors.sky,
                          foregroundColor: _section == 0 ? Colors.white : Colors.black,
                          minimumSize: const Size.fromHeight(48),
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
                        ),
                        icon: const Icon(Icons.camera_alt_rounded, size: 19),
                        label: Text(
                          bn ? 'ক্যামেরা স্ক্যান' : 'Camera Scan',
                          style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13),
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: _scanning
                            ? null
                            : () => _section == 0
                                ? _scanPrescription(ImageSource.gallery)
                                : _scanLabReport(ImageSource.gallery),
                        style: OutlinedButton.styleFrom(
                          minimumSize: const Size.fromHeight(48),
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
                        ),
                        icon: const Icon(Icons.photo_library_rounded, size: 19),
                        label: Text(bn ? 'গ্যালারি স্ক্যান' : 'From Gallery', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                TextButton.icon(
                  onPressed: _scanning ? null : () => _section == 0 ? _showManualRxDialog() : _showManualLabDialog(),
                  icon: const Icon(Icons.edit_note_rounded, size: 18),
                  label: Text(
                    _section == 0
                        ? (bn ? '+ ম্যানুয়ালি ওষুধ লিখুন' : '+ Add Prescription Manually')
                        : (bn ? '+ ম্যানুয়ালি ল্যাব রিপোর্ট যোগ করুন' : '+ Add Lab Biomarker Manually'),
                  ),
                ),
                if (_scanning && _statusMsg != null) ...[
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: MedTrustColors.violetLight)),
                      const SizedBox(width: 10),
                      Expanded(child: Text(_statusMsg!, style: const TextStyle(fontSize: 12, color: MedTrustColors.violetLight))),
                    ],
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 14),

          if (_loading)
            const Center(child: Padding(padding: EdgeInsets.all(24), child: CircularProgressIndicator(color: MedTrustColors.violet)))
          else if (_section == 0) ...[
            if (_prescriptions.isEmpty)
              GlassCard(
                child: Text(
                  bn
                      ? 'এই প্রোফাইলে এখনো কোনো প্রেসক্রিপশন নেই। উপরে ক্যামেরা স্ক্যান ব্যবহার করুন!'
                      : 'No prescriptions for $profileName yet. Tap Camera Scan or From Gallery above!',
                  style: const TextStyle(color: MedTrustColors.textSecondary, fontSize: 13),
                ),
              )
            else
              for (final rx in _prescriptions)
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: GlassCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            if (rx['file_url'] != null && rx['file_url'].toString().isNotEmpty) ...[
                              GestureDetector(
                                onTap: () => _openImageViewer(
                                  title: rx['doctor_name']?.toString() ?? 'Prescription',
                                  subtitle: rx['diagnosis']?.toString() ?? 'Scanned Prescription',
                                  notes: (rx['medications'] as List? ?? []).map((m) => '${m['brand_name']} ${m['strength_label'] ?? ''}').join(', '),
                                  date: rx['prescribed_date']?.toString() ?? '',
                                  fileUrl: rx['file_url'].toString(),
                                  docType: 'prescription',
                                ),
                                child: ClipRRect(
                                  borderRadius: BorderRadius.circular(12),
                                  child: Image.network(
                                    widget.api.fullFileUrl(rx['file_url']?.toString()),
                                    headers: widget.api.authHeaders,
                                    width: 48,
                                    height: 48,
                                    fit: BoxFit.cover,
                                    errorBuilder: (_, __, ___) => Container(
                                      width: 48,
                                      height: 48,
                                      color: Colors.white.withValues(alpha: 0.08),
                                      child: const Icon(Icons.image_outlined, color: MedTrustColors.violetLight),
                                    ),
                                  ),
                                ),
                              ),
                              const SizedBox(width: 10),
                            ],
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    rx['doctor_name']?.toString() ?? 'Prescription',
                                    style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: Colors.white),
                                  ),
                                  Text(
                                    '${rx['prescribed_date'] ?? ''} • ${rx['record_mode'] == 'historical_archive' ? 'Past Archive' : 'Active'}',
                                    style: const TextStyle(fontSize: 11, color: MedTrustColors.textMuted),
                                  ),
                                ],
                              ),
                            ),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
                              decoration: BoxDecoration(
                                color: (rx['verification_status'] == 'verified' ? MedTrustColors.emerald : MedTrustColors.amber)
                                    .withValues(alpha: 0.18),
                                borderRadius: BorderRadius.circular(14),
                              ),
                              child: Text(
                                rx['verification_status'] == 'verified' ? 'Verified' : 'Pending',
                                style: TextStyle(
                                  fontSize: 10,
                                  fontWeight: FontWeight.w800,
                                  color: rx['verification_status'] == 'verified' ? MedTrustColors.emerald : MedTrustColors.amber,
                                ),
                              ),
                            ),
                            IconButton(
                              onPressed: () async {
                                final ok = await showDialog<bool>(
                                  context: context,
                                  builder: (dCtx) => AlertDialog(
                                    backgroundColor: const Color(0xFF1A0F30),
                                    title: Text(bn ? 'প্রেসক্রিপশন মুছবেন?' : 'Delete Prescription?'),
                                    content: Text(
                                      bn ? 'এই প্রেসক্রিপশন ও এর ওষুধগুলো প্রোফাইল থেকে মুছে যাবে।' : 'This prescription and its medicines will be removed from this profile.',
                                      style: const TextStyle(color: MedTrustColors.textSecondary),
                                    ),
                                    actions: [
                                      TextButton(onPressed: () => Navigator.pop(dCtx, false), child: Text(bn ? 'বাতিল' : 'Cancel')),
                                      FilledButton(
                                        style: FilledButton.styleFrom(backgroundColor: MedTrustColors.rose),
                                        onPressed: () => Navigator.pop(dCtx, true),
                                        child: Text(bn ? 'মুছুন' : 'Delete'),
                                      ),
                                    ],
                                  ),
                                );
                                if (ok != true) return;
                                try {
                                  await widget.api.deletePrescription(rx['id'].toString());
                                  await _loadAll();
                                  widget.onRecordsUpdated();
                                } catch (e) {
                                  if (mounted) setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
                                }
                              },
                              icon: const Icon(Icons.delete_outline_rounded, size: 19, color: MedTrustColors.textMuted),
                            ),
                          ],
                        ),
                        const SizedBox(height: 10),
                        Wrap(
                          spacing: 6,
                          runSpacing: 6,
                          children: (rx['medications'] as List? ?? [])
                              .map((m) => Container(
                                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                                    decoration: BoxDecoration(
                                      color: Colors.white.withValues(alpha: 0.08),
                                      borderRadius: BorderRadius.circular(12),
                                    ),
                                    child: Text(
                                      '${m['brand_name']} ${m['strength_label'] ?? ''} (${m['frequency_pattern'] ?? ''})'.trim(),
                                      style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Colors.white),
                                    ),
                                  ))
                              .toList(),
                        ),
                        if (rx['verification_status'] != 'verified') ...[
                          const SizedBox(height: 10),
                          FilledButton(
                            onPressed: () async {
                              await _showVerifyRxSheet(rx);
                              await _loadAll();
                              widget.onRecordsUpdated();
                            },
                            style: FilledButton.styleFrom(backgroundColor: MedTrustColors.amber, foregroundColor: Colors.black),
                            child: Text(bn ? 'রিভিউ ও যাচাই করুন' : 'Review & Verify'),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
          ] else ...[
            if (_labs.isEmpty)
              GlassCard(
                child: Text(
                  bn
                      ? 'এই প্রোফাইলে এখনো কোনো ল্যাব রিপোর্ট নেই। উপরে ক্যামেরা স্ক্যান ব্যবহার করুন!'
                      : 'No lab reports for $profileName yet. Tap Camera Scan or From Gallery above!',
                  style: const TextStyle(color: MedTrustColors.textSecondary, fontSize: 13),
                ),
              )
            else
              for (final rep in _labs)
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: GlassCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            if (rep['file_url'] != null && rep['file_url'].toString().isNotEmpty) ...[
                              GestureDetector(
                                onTap: () => _openImageViewer(
                                  title: rep['lab_name']?.toString() ?? 'Lab Report',
                                  subtitle: rep['report_type']?.toString() ?? 'Diagnostic Panel',
                                  notes: (rep['biomarkers'] as List? ?? [])
                                      .map((b) => '${b['test_name']}: ${b['value_numeric'] ?? b['value_text']} ${b['unit'] ?? ''}')
                                      .join(' • '),
                                  date: rep['report_date']?.toString() ?? '',
                                  fileUrl: rep['file_url'].toString(),
                                  docType: 'lab_report',
                                ),
                                child: ClipRRect(
                                  borderRadius: BorderRadius.circular(12),
                                  child: Image.network(
                                    widget.api.fullFileUrl(rep['file_url']?.toString()),
                                    headers: widget.api.authHeaders,
                                    width: 48,
                                    height: 48,
                                    fit: BoxFit.cover,
                                    errorBuilder: (_, __, ___) => Container(
                                      width: 48,
                                      height: 48,
                                      color: Colors.white.withValues(alpha: 0.08),
                                      child: const Icon(Icons.biotech_rounded, color: MedTrustColors.sky),
                                    ),
                                  ),
                                ),
                              ),
                              const SizedBox(width: 10),
                            ],
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    rep['lab_name']?.toString() ?? 'Lab Report',
                                    style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: Colors.white),
                                  ),
                                  Text(
                                    '${rep['report_date'] ?? ''} • ${rep['report_type'] ?? ''}',
                                    style: const TextStyle(fontSize: 11, color: MedTrustColors.textMuted),
                                  ),
                                ],
                              ),
                            ),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
                              decoration: BoxDecoration(
                                color: (rep['verification_status'] == 'verified' ? MedTrustColors.emerald : MedTrustColors.amber)
                                    .withValues(alpha: 0.18),
                                borderRadius: BorderRadius.circular(14),
                              ),
                              child: Text(
                                rep['verification_status'] == 'verified' ? 'Verified' : 'Pending',
                                style: TextStyle(
                                  fontSize: 10,
                                  fontWeight: FontWeight.w800,
                                  color: rep['verification_status'] == 'verified' ? MedTrustColors.emerald : MedTrustColors.amber,
                                ),
                              ),
                            ),
                            IconButton(
                              onPressed: () async {
                                final ok = await showDialog<bool>(
                                  context: context,
                                  builder: (dCtx) => AlertDialog(
                                    backgroundColor: const Color(0xFF1A0F30),
                                    title: Text(bn ? 'ল্যাব রিপোর্ট মুছবেন?' : 'Delete Lab Report?'),
                                    content: Text(
                                      bn ? 'এই ল্যাব রিপোর্টটি প্রোফাইল থেকে স্থায়ীভাবে মুছে যাবে।' : 'This lab report will be permanently removed from this profile.',
                                      style: const TextStyle(color: MedTrustColors.textSecondary),
                                    ),
                                    actions: [
                                      TextButton(onPressed: () => Navigator.pop(dCtx, false), child: Text(bn ? 'বাতিল' : 'Cancel')),
                                      FilledButton(
                                        style: FilledButton.styleFrom(backgroundColor: MedTrustColors.rose),
                                        onPressed: () => Navigator.pop(dCtx, true),
                                        child: Text(bn ? 'মুছুন' : 'Delete'),
                                      ),
                                    ],
                                  ),
                                );
                                if (ok != true) return;
                                try {
                                  await widget.api.deleteLab(rep['id'].toString());
                                  await _loadAll();
                                  widget.onRecordsUpdated();
                                } catch (e) {
                                  if (mounted) setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
                                }
                              },
                              icon: const Icon(Icons.delete_outline_rounded, size: 19, color: MedTrustColors.textMuted),
                            ),
                          ],
                        ),
                        const SizedBox(height: 10),
                        for (final bm in (rep['biomarkers'] as List? ?? []))
                          Padding(
                            padding: const EdgeInsets.only(bottom: 6),
                            child: Row(
                              children: [
                                Expanded(
                                  child: Text(
                                    bm['test_name']?.toString() ?? '',
                                    style: const TextStyle(fontSize: 12, color: Colors.white),
                                  ),
                                ),
                                Text(
                                  '${bm['value_numeric'] ?? bm['value_text'] ?? ''} ${bm['unit'] ?? ''}',
                                  style: TextStyle(
                                    fontSize: 12,
                                    fontWeight: FontWeight.w800,
                                    color: _bmColor((bm['status'] ?? 'normal').toString()),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        if (rep['verification_status'] != 'verified') ...[
                          const SizedBox(height: 8),
                          FilledButton(
                            onPressed: () async {
                              await _showVerifyLabSheet(rep);
                              await _loadAll();
                              widget.onRecordsUpdated();
                            },
                            style: FilledButton.styleFrom(backgroundColor: MedTrustColors.amber, foregroundColor: Colors.black),
                            child: Text(bn ? 'রিভিউ ও যাচাই করুন' : 'Review & Verify'),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
          ],
        ],
      ],
    );
  }
}
