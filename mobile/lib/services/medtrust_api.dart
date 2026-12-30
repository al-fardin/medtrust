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
            .timeout(const Duration(seconds: 12));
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
        .timeout(const Duration(seconds: 10));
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

  Future<Map<String, dynamic>> addQuickPrescription({
    required String patientId,
    required String doctorName,
    required String brandName,
    required String strength,
    required String frequency,
    required String mealRelation,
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
            'record_mode': 'active_current',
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
        .timeout(const Duration(seconds: 10));
    if (resp.statusCode != 200) throw Exception('Could not add prescription');
    final created = Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
    final meds = List<Map<String, dynamic>>.from(created['medications'] as List? ?? []);
    // Auto-verify manually typed medicine
    await http
        .post(
          Uri.parse('$_cleanBase/api/prescriptions/${created['id']}/verify'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'record_mode': 'active_current',
            'medications': meds
                .map((m) => {
                      'id': m['id'],
                      'brand_name': m['brand_name'],
                      'strength_label': m['strength_label'],
                      'frequency_pattern': m['frequency_pattern'],
                      'meal_relation': m['meal_relation'],
                      'med_course_type': m['med_course_type'],
                      'status': 'active',
                    })
                .toList(),
          }),
        )
        .timeout(const Duration(seconds: 10));
    return created;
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
        .timeout(const Duration(seconds: 50));
    if (resp.statusCode != 200) throw Exception('Care AI request failed');
    return Map<String, dynamic>.from(jsonDecode(resp.body) as Map);
  }
}
