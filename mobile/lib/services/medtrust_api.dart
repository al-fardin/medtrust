import 'dart:convert';
import 'package:http/http.dart' as http;
import 'medex_service.dart';

class UnauthorizedException implements Exception {
  final String message;
  const UnauthorizedException([this.message = 'Session expired. Please sign in again.']);
  @override
  String toString() => message;
}

class MedTrustApiClient {
  String baseUrl;
  String? authToken;

  MedTrustApiClient({this.baseUrl = '', this.authToken});

  bool get hasServer => baseUrl.trim().isNotEmpty;
  bool get isAuthenticated => authToken != null && authToken!.trim().isNotEmpty;

  String get _cleanBase => baseUrl.trim().replaceAll(RegExp(r'/+$'), '');

  Map<String, String> get authHeaders => {
        if (isAuthenticated) 'Authorization': 'Bearer ${authToken!.trim()}',
      };

  Map<String, String> get _jsonHeaders => {
        'Content-Type': 'application/json',
        ...authHeaders,
      };

  String fullFileUrl(String? rawUrl) {
    if (rawUrl == null || rawUrl.trim().isEmpty) return '';
    if (rawUrl.startsWith('http://') || rawUrl.startsWith('https://')) return rawUrl;
    return '$_cleanBase$rawUrl';
  }

  void _throwIfAuthError(http.Response resp) {
    if (resp.statusCode == 401) {
      String detail = 'Session expired. Please sign in again.';
      try {
        final j = jsonDecode(resp.body);
        if (j is Map && j['detail'] != null) detail = j['detail'].toString();
      } catch (_) {}
      throw UnauthorizedException(detail);
    }
  }

  String _extractError(http.Response resp, String fallback) {
    try {
      final j = jsonDecode(resp.body);
      if (j is Map && j['detail'] != null) return j['detail'].toString();
    } catch (_) {}
    return '$fallback (HTTP ${resp.statusCode})';
  }

  // ---- AUTHENTICATION (MULTI-USER ISOLATION) ----
  Future<Map<String, dynamic>> registerAccount({
    required String fullName,
    required String identifier,
    required String password,
    int age = 28,
    String sex = 'male',
    String preferredLanguage = 'bn',
  }) async {
    final resp = await http
        .post(
          Uri.parse('$_cleanBase/api/auth/register'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'full_name': fullName,
            'identifier': identifier,
            'password': password,
            'age': age,
            'sex': sex,
            'preferred_language': preferredLanguage,
          }),
        )
        .timeout(const Duration(seconds: 45));
    if (resp.statusCode != 200) {
      throw Exception(_extractError(resp, 'Registration failed'));
    }
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<Map<String, dynamic>> loginAccount({
    required String identifier,
    required String password,
  }) async {
    final resp = await http
        .post(
          Uri.parse('$_cleanBase/api/auth/login'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'identifier': identifier,
            'password': password,
          }),
        )
        .timeout(const Duration(seconds: 45));
    if (resp.statusCode != 200) {
      throw Exception(_extractError(resp, 'Sign in failed'));
    }
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<Map<String, dynamic>> fetchMe() async {
    final resp = await http
        .get(Uri.parse('$_cleanBase/api/auth/me'), headers: authHeaders)
        .timeout(const Duration(seconds: 45));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) {
      throw Exception(_extractError(resp, 'Could not load account'));
    }
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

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
              headers: _jsonHeaders,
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

  // ---- PROFILES ----
  Future<List<Map<String, dynamic>>> listPatients() async {
    if (!hasServer) return [];
    final resp = await http
        .get(Uri.parse('$_cleanBase/api/patients'), headers: authHeaders)
        .timeout(const Duration(seconds: 45));
    _throwIfAuthError(resp);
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
          headers: _jsonHeaders,
          body: jsonEncode({
            'name': name,
            'age': age,
            'sex': sex,
            'preferred_language': lang,
          }),
        )
        .timeout(const Duration(seconds: 35));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception(_extractError(resp, 'Could not create profile'));
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<void> deletePatient(String patientId) async {
    final resp = await http
        .delete(Uri.parse('$_cleanBase/api/patients/$patientId'), headers: authHeaders)
        .timeout(const Duration(seconds: 30));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception(_extractError(resp, 'Could not delete profile'));
  }

  Future<Map<String, dynamic>> getSchedule(String patientId) async {
    final resp = await http
        .get(Uri.parse('$_cleanBase/api/schedule/$patientId'), headers: authHeaders)
        .timeout(const Duration(seconds: 45));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not load schedule');
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<Map<String, dynamic>> runAudit(String patientId) async {
    final resp = await http
        .post(Uri.parse('$_cleanBase/api/audit/$patientId/run'), headers: authHeaders)
        .timeout(const Duration(seconds: 45));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not run safety audit');
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  // ---- SMART PRESCRIPTIONS (LIST, VISION OCR UPLOAD, VERIFY, MANUAL, DELETE) ----
  Future<List<Map<String, dynamic>>> listPrescriptions(String patientId) async {
    final resp = await http
        .get(
          Uri.parse('$_cleanBase/api/prescriptions?patient_id=${Uri.encodeComponent(patientId)}'),
          headers: authHeaders,
        )
        .timeout(const Duration(seconds: 45));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not load prescriptions');
    return List<Map<String, dynamic>>.from(jsonDecode(resp.body) as List);
  }

  Future<Map<String, dynamic>> uploadPrescriptionPhoto({
    required String patientId,
    required String filePath,
  }) async {
    final req = http.MultipartRequest('POST', Uri.parse('$_cleanBase/api/prescriptions/extract'));
    req.headers.addAll(authHeaders);
    req.fields['patient_id'] = patientId;
    req.files.add(await http.MultipartFile.fromPath('file', filePath));
    final streamed = await req.send().timeout(const Duration(seconds: 65));
    final resp = await http.Response.fromStream(streamed);
    _throwIfAuthError(resp);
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
          headers: _jsonHeaders,
          body: jsonEncode({
            'doctor_name': doctorName,
            'record_mode': recordMode,
            'medications': medications,
          }),
        )
        .timeout(const Duration(seconds: 35));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not verify prescription');
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<void> deletePrescription(String rxId) async {
    final resp = await http
        .delete(Uri.parse('$_cleanBase/api/prescriptions/$rxId'), headers: authHeaders)
        .timeout(const Duration(seconds: 30));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not delete prescription');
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
          headers: _jsonHeaders,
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
    _throwIfAuthError(resp);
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

  // ---- SMART LAB REPORTS (LIST, VISION OCR UPLOAD, VERIFY, MANUAL, DELETE) ----
  Future<List<Map<String, dynamic>>> listLabs(String patientId) async {
    final resp = await http
        .get(
          Uri.parse('$_cleanBase/api/labs?patient_id=${Uri.encodeComponent(patientId)}'),
          headers: authHeaders,
        )
        .timeout(const Duration(seconds: 45));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not load lab reports');
    return List<Map<String, dynamic>>.from(jsonDecode(resp.body) as List);
  }

  Future<Map<String, dynamic>> uploadLabPhoto({
    required String patientId,
    required String filePath,
  }) async {
    final req = http.MultipartRequest('POST', Uri.parse('$_cleanBase/api/labs/extract'));
    req.headers.addAll(authHeaders);
    req.fields['patient_id'] = patientId;
    req.files.add(await http.MultipartFile.fromPath('file', filePath));
    final streamed = await req.send().timeout(const Duration(seconds: 65));
    final resp = await http.Response.fromStream(streamed);
    _throwIfAuthError(resp);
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
          headers: _jsonHeaders,
          body: jsonEncode({
            'lab_name': labName,
            'biomarkers': biomarkers,
          }),
        )
        .timeout(const Duration(seconds: 35));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not verify lab report');
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<void> deleteLab(String reportId) async {
    final resp = await http
        .delete(Uri.parse('$_cleanBase/api/labs/$reportId'), headers: authHeaders)
        .timeout(const Duration(seconds: 30));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not delete lab report');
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
          headers: _jsonHeaders,
          body: jsonEncode({
            'patient_id': patientId,
            'lab_name': labName.isEmpty ? 'Diagnostic Center' : labName,
            'report_date': today,
            'report_type': reportType,
            'biomarkers': biomarkers,
          }),
        )
        .timeout(const Duration(seconds: 35));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not save lab report');
    final created = Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
    return verifyLab(
      reportId: created['id'].toString(),
      labName: labName.isEmpty ? 'Diagnostic Center' : labName,
      biomarkers: biomarkers,
    );
  }

  // ---- PROFILE-WISE DOCUMENT GALLERY ----
  Future<List<Map<String, dynamic>>> listDocuments(String patientId, {String? docType}) async {
    final query = StringBuffer('patient_id=${Uri.encodeComponent(patientId)}');
    if (docType != null && docType.isNotEmpty && docType != 'all') {
      query.write('&doc_type=${Uri.encodeComponent(docType)}');
    }
    final resp = await http
        .get(Uri.parse('$_cleanBase/api/documents?$query'), headers: authHeaders)
        .timeout(const Duration(seconds: 45));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not load document gallery');
    return List<Map<String, dynamic>>.from(jsonDecode(resp.body) as List);
  }

  Future<Map<String, dynamic>> uploadGalleryDocument({
    required String patientId,
    required String filePath,
    required String docType,
    required String title,
    String notes = '',
  }) async {
    final req = http.MultipartRequest('POST', Uri.parse('$_cleanBase/api/documents/upload'));
    req.headers.addAll(authHeaders);
    req.fields['patient_id'] = patientId;
    req.fields['doc_type'] = docType;
    req.fields['title'] = title;
    req.fields['notes'] = notes;
    req.files.add(await http.MultipartFile.fromPath('file', filePath));
    final streamed = await req.send().timeout(const Duration(seconds: 65));
    final resp = await http.Response.fromStream(streamed);
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) {
      throw Exception(_extractError(resp, 'Document upload failed'));
    }
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<void> deleteGalleryDocument(String docId) async {
    final resp = await http
        .delete(Uri.parse('$_cleanBase/api/documents/$docId'), headers: authHeaders)
        .timeout(const Duration(seconds: 30));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not delete document');
  }

  // ---- AI CHAT SESSIONS, HISTORY, NEW & CLEAR ----
  Future<List<Map<String, dynamic>>> listChatSessions(String patientId) async {
    final resp = await http
        .get(Uri.parse('$_cleanBase/api/chat/$patientId/sessions'), headers: authHeaders)
        .timeout(const Duration(seconds: 30));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) return [];
    return List<Map<String, dynamic>>.from(jsonDecode(resp.body) as List);
  }

  Future<Map<String, dynamic>> createChatSession(String patientId, {String title = 'New Conversation'}) async {
    final resp = await http
        .post(
          Uri.parse('$_cleanBase/api/chat/$patientId/sessions'),
          headers: _jsonHeaders,
          body: jsonEncode({'title': title}),
        )
        .timeout(const Duration(seconds: 30));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not start new chat');
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<List<Map<String, dynamic>>> getSessionMessages(String patientId, String sessionId) async {
    final resp = await http
        .get(
          Uri.parse('$_cleanBase/api/chat/$patientId/sessions/$sessionId/messages'),
          headers: authHeaders,
        )
        .timeout(const Duration(seconds: 30));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) return [];
    return List<Map<String, dynamic>>.from(jsonDecode(resp.body) as List);
  }

  Future<void> clearChatSession(String patientId, String sessionId) async {
    final resp = await http
        .post(
          Uri.parse('$_cleanBase/api/chat/$patientId/sessions/$sessionId/clear'),
          headers: authHeaders,
        )
        .timeout(const Duration(seconds: 30));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not clear chat');
  }

  Future<void> deleteChatSession(String patientId, String sessionId) async {
    final resp = await http
        .delete(
          Uri.parse('$_cleanBase/api/chat/$patientId/sessions/$sessionId'),
          headers: authHeaders,
        )
        .timeout(const Duration(seconds: 30));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not delete chat session');
  }

  Future<void> clearAllChatHistory(String patientId) async {
    final resp = await http
        .delete(Uri.parse('$_cleanBase/api/chat/$patientId/history'), headers: authHeaders)
        .timeout(const Duration(seconds: 30));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Could not clear all chat history');
  }

  Future<Map<String, dynamic>> askCareAi({
    required String patientId,
    required String message,
    required String language,
    String? sessionId,
  }) async {
    final resp = await http
        .post(
          Uri.parse('$_cleanBase/api/chat'),
          headers: _jsonHeaders,
          body: jsonEncode({
            'patient_id': patientId,
            'message': message,
            'language': language,
            if (sessionId != null && sessionId.isNotEmpty) 'session_id': sessionId,
          }),
        )
        .timeout(const Duration(seconds: 55));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) throw Exception('Care AI request failed');
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }

  Future<List<Map<String, dynamic>>> getChatHistory(String patientId) async {
    final resp = await http
        .get(Uri.parse('$_cleanBase/api/chat/$patientId/history'), headers: authHeaders)
        .timeout(const Duration(seconds: 30));
    _throwIfAuthError(resp);
    if (resp.statusCode != 200) return [];
    return List<Map<String, dynamic>>.from(jsonDecode(resp.body) as List);
  }

  Future<Map<String, dynamic>> voiceConverse({
    required String patientId,
    required String audioPath,
    required String language,
    required String voicePreset,
    String? sessionId,
  }) async {
    final req = http.MultipartRequest('POST', Uri.parse('$_cleanBase/api/voice/converse'));
    req.headers.addAll(authHeaders);
    req.fields['patient_id'] = patientId;
    req.fields['language'] = language;
    req.fields['voice_preset'] = voicePreset;
    if (sessionId != null && sessionId.isNotEmpty) {
      req.fields['session_id'] = sessionId;
    }
    req.files.add(await http.MultipartFile.fromPath('file', audioPath));
    final streamed = await req.send().timeout(const Duration(seconds: 75));
    final resp = await http.Response.fromStream(streamed);
    _throwIfAuthError(resp);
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
          headers: _jsonHeaders,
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
