import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:url_launcher/url_launcher.dart';

class AppUpdateInfo {
  final bool hasUpdate;
  final String currentVersion;
  final String latestVersion;
  final String downloadUrl;
  final String releaseNotes;

  const AppUpdateInfo({
    required this.hasUpdate,
    required this.currentVersion,
    required this.latestVersion,
    required this.downloadUrl,
    required this.releaseNotes,
  });
}

class AppUpdateService {
  static const String currentVersion = '1.1.0';
  static const String defaultApkUrl =
      'https://github.com/al-fardin/medtrust/releases/latest/download/medtrust-app.apk';

  static List<int> _parseSemver(String raw) {
    final cleaned = raw.trim().replaceFirst(RegExp(r'^[vV]'), '').split('+').first.split('-').first;
    final parts = cleaned.split('.');
    return [
      parts.isNotEmpty ? (int.tryParse(parts[0]) ?? 0) : 0,
      parts.length > 1 ? (int.tryParse(parts[1]) ?? 0) : 0,
      parts.length > 2 ? (int.tryParse(parts[2]) ?? 0) : 0,
    ];
  }

  static bool isNewerVersion(String latest, String current) {
    final l = _parseSemver(latest);
    final c = _parseSemver(current);
    for (var i = 0; i < 3; i++) {
      if (l[i] > c[i]) return true;
      if (l[i] < c[i]) return false;
    }
    return false;
  }

  static Future<AppUpdateInfo?> checkForUpdate({String? backendBaseUrl}) async {
    // Source 1: GitHub Releases Latest API (always up-to-date even if backend sleeps)
    try {
      final resp = await http
          .get(
            Uri.parse('https://api.github.com/repos/al-fardin/medtrust/releases/latest'),
            headers: {'Accept': 'application/vnd.github+json'},
          )
          .timeout(const Duration(seconds: 7));
      if (resp.statusCode == 200) {
        final data = jsonDecode(resp.body) as Map<String, dynamic>;
        final tag = (data['tag_name'] ?? '').toString();
        final body = (data['body'] ?? '').toString().trim();
        var apkUrl = defaultApkUrl;
        final assets = data['assets'] as List? ?? [];
        for (final a in assets) {
          if (a is Map && (a['name'] ?? '').toString().endsWith('.apk')) {
            apkUrl = (a['browser_download_url'] ?? defaultApkUrl).toString();
            break;
          }
        }
        if (tag.isNotEmpty) {
          return AppUpdateInfo(
            hasUpdate: isNewerVersion(tag, currentVersion),
            currentVersion: currentVersion,
            latestVersion: tag.replaceFirst(RegExp(r'^[vV]'), ''),
            downloadUrl: apkUrl,
            releaseNotes: body.isNotEmpty ? body : 'New improvements & clinical safety updates.',
          );
        }
      }
    } catch (_) {}

    // Source 2: MedTrust Cloud Backend /api/app/version fallback
    if (backendBaseUrl != null && backendBaseUrl.trim().isNotEmpty) {
      try {
        final base = backendBaseUrl.trim().replaceAll(RegExp(r'/+$'), '');
        final resp = await http.get(Uri.parse('$base/api/app/version')).timeout(const Duration(seconds: 10));
        if (resp.statusCode == 200) {
          final data = jsonDecode(resp.body) as Map<String, dynamic>;
          final latest = (data['latest_version'] ?? currentVersion).toString();
          return AppUpdateInfo(
            hasUpdate: isNewerVersion(latest, currentVersion),
            currentVersion: currentVersion,
            latestVersion: latest,
            downloadUrl: (data['download_url'] ?? defaultApkUrl).toString(),
            releaseNotes: (data['release_notes'] ?? '').toString(),
          );
        }
      } catch (_) {}
    }
    return null;
  }

  static Future<bool> launchApkDownload(String url) async {
    final uri = Uri.tryParse(url);
    if (uri == null) return false;
    return launchUrl(uri, mode: LaunchMode.externalApplication);
  }
}
