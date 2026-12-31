import 'dart:convert';
import 'package:http/http.dart' as http;
import 'medex_service.dart';

class MedTrustApiClient {
  String baseUrl;

  MedTrustApiClient({this.baseUrl = ''});

  bool get hasServer => baseUrl.trim().isNotEmpty;

  String get _cleanBase => baseUrl.trim().replaceAll(RegExp(r'/+$'), '');

  Future<Map<String, dynamic>> checkHealth() async {
    if (!hasServer) {
      return {'ok': false, 'message': 'No cloud backend configured (Standalone MedEx mode active)'};
    }
    final resp = await http.get(Uri.parse('$_cleanBase/api/health')).timeout(const Duration(seconds: 45));
    if (resp.statusCode == 200) {
      final j = jsonDecode(resp.body) as Map<String, dynamic>;
      return {'ok': true, ...j};
    }
    throw Exception('Server returned HTTP ${resp.statusCode}');
  }

  Future<MedicineCompareOutcome> compareMedicines(String prescribed, String pharmacy) async {
    if (hasServer) {
      try {
        final resp = await http
            .post(
              Uri.parse('$_cleanBase/api/compare/medicines'),
              headers: {'Content-Type': 'application/json'},
              body: jsonEncode({'prescribed_medicine': prescribed, 'pharmacy_medicine': pharmacy}),
            )
            .timeout(const Duration(seconds: 15));
        if (resp.statusCode == 200) {
          return MedicineCompareOutcome.fromJson(jsonDecode(resp.body) as Map<String, dynamic>);
        }
      } catch (_) {
        // Automatic fallback to native on-device MedEx + OpenFDA engine!
      }
    }
    return NativeMedExService.compareStandalone(prescribed, pharmacy);
  }

  Future<List<Map<String, dynamic>>> listPatients() async {
    if (!hasServer) return [];
    final resp = await http.get(Uri.parse('$_cleanBase/api/patients')).timeout(const Duration(seconds: 45));
    if (resp.statusCode != 200) throw Exception('Failed to load profiles');
    return List<Map<String, dynamic>>.from(jsonDecode(resp.body) as List);
  }

  Future<Map<String, dynamic>> createPatient({
    required String name,
    required int age,
    required String sex,
    required String lang,
  }) async {
    final resp = await http
        .post(
          Uri.parse('$_cleanBase/api/patients'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'name': name,
            'age': age,
            'sex': sex,
            'preferred_language': lang,
          }),
        )
        .timeout(const Duration(seconds: 35));
    if (resp.statusCode != 200) throw Exception('Could not create profile');
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<Map<String, dynamic>> getSchedule(String patientId) async {
    final resp = await http.get(Uri.parse('$_cleanBase/api/schedule/$patientId')).timeout(const Duration(seconds: 45));
    if (resp.statusCode != 200) throw Exception('Could not load schedule');
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<Map<String, dynamic>> runAudit(String patientId) async {
    final resp = await http.post(Uri.parse('$_cleanBase/api/audit/$patientId/run')).timeout(const Duration(seconds: 45));
    if (resp.statusCode != 200) throw Exception('Could not run safety audit');
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  // ---- SMART PRESCRIPTIONS (LIST, VISION OCR UPLOAD, VERIFY, MANUAL) ----
  Future<List<Map<String, dynamic>>> listPrescriptions(String patientId) async {
    final resp = await http
        .get(Uri.parse('$_cleanBase/api/prescriptions?patient_id=${Uri.encodeComponent(patientId)}'))
        .timeout(const Duration(seconds: 45));
    if (resp.statusCode != 200) throw Exception('Could not load prescriptions');
    return List<Map<String, dynamic>>.from(jsonDecode(resp.body) as List);
  }

  Future<Map<String, dynamic>> uploadPrescriptionPhoto({
    required String patientId,
    required String filePath,
  }) async {
    final req = http.MultipartRequest('POST', Uri.parse('$_cleanBase/api/prescriptions/extract'));
    req.fields['patient_id'] = patientId;
    req.files.add(await http.MultipartFile.fromPath('file', filePath));
    final streamed = await req.send().timeout(const Duration(seconds: 65));
    final resp = await http.Response.fromStream(streamed);
    if (resp.statusCode != 200) {
      throw Exception('Prescription scan failed (${resp.statusCode}): ${resp.body}');
    }
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<Map<String, dynamic>> verifyPrescription({
    required String rxId,
    required String doctorName,
    required String recordMode,
    required List<Map<String, dynamic>> medications,
  }) async {
    final resp = await http
        .post(
          Uri.parse('$_cleanBase/api/prescriptions/$rxId/verify'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'doctor_name': doctorName,
            'record_mode': recordMode,
            'medications': medications,
          }),
        )
        .timeout(const Duration(seconds: 35));
    if (resp.statusCode != 200) throw Exception('Could not verify prescription');
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<Map<String, dynamic>> addQuickPrescription({
    required String patientId,
    required String doctorName,
    required String brandName,
    required String strength,
    required String frequency,
    required String mealRelation,
    String recordMode = 'active_current',
  }) async {
    final today = DateTime.now().toIso8601String().substring(0, 10);
    final resp = await http
        .post(
          Uri.parse('$_cleanBase/api/prescriptions/manual'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'patient_id': patientId,
            'doctor_name': doctorName.isEmpty ? 'Attending Doctor' : doctorName,
            'prescribed_date': today,
            'record_mode': recordMode,
            'medications': [
              {
                'brand_name': brandName,
                'strength_label': strength,
                'frequency_pattern': frequency,
                'meal_relation': mealRelation,
                'med_course_type': 'chronic_ongoing',
              }
            ],
          }),
        )
        .timeout(const Duration(seconds: 35));
    if (resp.statusCode != 200) throw Exception('Could not add prescription');
    final created = Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
    final meds = List<Map<String, dynamic>>.from(created['medications'] as List? ?? []);
    return verifyPrescription(
      rxId: created['id'].toString(),
      doctorName: doctorName.isEmpty ? 'Attending Doctor' : doctorName,
      recordMode: recordMode,
      medications: meds
          .map((m) => {
                'id': m['id'],
                'brand_name': m['brand_name'],
                'strength_label': m['strength_label'],
                'frequency_pattern': m['frequency_pattern'],
                'meal_relation': m['meal_relation'],
                'med_course_type': m['med_course_type'],
                'status': recordMode == 'historical_archive' ? 'historical' : 'active',
              })
          .toList(),
    );
  }

  // ---- SMART LAB REPORTS (LIST, VISION OCR UPLOAD, VERIFY, MANUAL) ----
  Future<List<Map<String, dynamic>>> listLabs(String patientId) async {
    final resp = await http
        .get(Uri.parse('$_cleanBase/api/labs?patient_id=${Uri.encodeComponent(patientId)}'))
        .timeout(const Duration(seconds: 45));
    if (resp.statusCode != 200) throw Exception('Could not load lab reports');
    return List<Map<String, dynamic>>.from(jsonDecode(resp.body) as List);
  }

  Future<Map<String, dynamic>> uploadLabPhoto({
    required String patientId,
    required String filePath,
  }) async {
    final req = http.MultipartRequest('POST', Uri.parse('$_cleanBase/api/labs/extract'));
    req.fields['patient_id'] = patientId;
    req.files.add(await http.MultipartFile.fromPath('file', filePath));
    final streamed = await req.send().timeout(const Duration(seconds: 65));
    final resp = await http.Response.fromStream(streamed);
    if (resp.statusCode != 200) {
      throw Exception('Lab report scan failed (${resp.statusCode}): ${resp.body}');
    }
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<Map<String, dynamic>> verifyLab({
    required String reportId,
    required String labName,
    required List<Map<String, dynamic>> biomarkers,
  }) async {
    final resp = await http
        .post(
          Uri.parse('$_cleanBase/api/labs/$reportId/verify'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'lab_name': labName,
            'biomarkers': biomarkers,
          }),
        )
        .timeout(const Duration(seconds: 35));
    if (resp.statusCode != 200) throw Exception('Could not verify lab report');
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<Map<String, dynamic>> addManualLab({
    required String patientId,
    required String labName,
    required String reportType,
    required List<Map<String, dynamic>> biomarkers,
  }) async {
    final today = DateTime.now().toIso8601String().substring(0, 10);
    final resp = await http
        .post(
          Uri.parse('$_cleanBase/api/labs/manual'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'patient_id': patientId,
            'lab_name': labName.isEmpty ? 'Diagnostic Center' : labName,
            'report_date': today,
            'report_type': reportType,
            'biomarkers': biomarkers,
          }),
        )
        .timeout(const Duration(seconds: 35));
    if (resp.statusCode != 200) throw Exception('Could not save lab report');
    final created = Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
    return verifyLab(
      reportId: created['id'].toString(),
      labName: labName.isEmpty ? 'Diagnostic Center' : labName,
      biomarkers: biomarkers,
    );
  }

  Future<Map<String, dynamic>> askCareAi({
    required String patientId,
    required String message,
    required String language,
  }) async {
    final resp = await http
        .post(
          Uri.parse('$_cleanBase/api/chat'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'patient_id': patientId,
            'message': message,
            'language': language,
          }),
        )
        .timeout(const Duration(seconds: 55));
    if (resp.statusCode != 200) throw Exception('Care AI request failed');
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<List<Map<String, dynamic>>> getChatHistory(String patientId) async {
    final resp = await http
        .get(Uri.parse('$_cleanBase/api/chat/$patientId/history'))
        .timeout(const Duration(seconds: 30));
    if (resp.statusCode != 200) return [];
    return List<Map<String, dynamic>>.from(jsonDecode(resp.body) as List);
  }

  Future<Map<String, dynamic>> voiceConverse({
    required String patientId,
    required String audioPath,
    required String language,
    required String voicePreset,
  }) async {
    final req = http.MultipartRequest('POST', Uri.parse('$_cleanBase/api/voice/converse'));
    req.fields['patient_id'] = patientId;
    req.fields['language'] = language;
    req.fields['voice_preset'] = voicePreset;
    req.files.add(await http.MultipartFile.fromPath('file', audioPath));
    final streamed = await req.send().timeout(const Duration(seconds: 75));
    final resp = await http.Response.fromStream(streamed);
    if (resp.statusCode != 200) {
      throw Exception('Voice AI error (${resp.statusCode}): ${resp.body}');
    }
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<Map<String, dynamic>> synthesizeVoice({
    required String text,
    required String language,
    required String voicePreset,
  }) async {
    final resp = await http
        .post(
          Uri.parse('$_cleanBase/api/voice/tts'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'text': text,
            'language': language,
            'voice_preset': voicePreset,
          }),
        )
        .timeout(const Duration(seconds: 35));
    if (resp.statusCode != 200) throw Exception('Voice synthesis failed');
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }
}
