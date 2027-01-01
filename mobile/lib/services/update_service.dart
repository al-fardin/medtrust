import 'dart:convert';
import 'dart:io';
import 'package:http/http.dart' as http;
import 'package:open_filex/open_filex.dart';
import 'package:path_provider/path_provider.dart';
import 'package:url_launcher/url_launcher.dart';

class AppUpdateInfo {
  final bool hasUpdate;
  final String currentVersion;
  final String latestVersion;
  final String downloadUrl;
  final String releaseNotes;
  final double? fileSizeMb;

  const AppUpdateInfo({
    required this.hasUpdate,
    required this.currentVersion,
    required this.latestVersion,
    required this.downloadUrl,
    required this.releaseNotes,
    this.fileSizeMb,
  });
}

class AppUpdateService {
  static const String currentVersion = '1.4.2';
  static const String defaultFastApkUrl =
      'https://github.com/al-fardin/medtrust/releases/latest/download/medtrust-app-arm64.apk';
  static const String defaultUniversalApkUrl =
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
    // Source 1: GitHub Releases Latest API (fast CDN < 0.5s, independent of Render sleep)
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
        final assets = data['assets'] as List? ?? [];

        // Prefer compact arm64 APK (~20MB, 60% smaller) for 99% of modern Android devices, fallback to universal
        Map<dynamic, dynamic>? arm64Asset;
        Map<dynamic, dynamic>? universalAsset;
        for (final a in assets) {
          if (a is! Map) continue;
          final name = (a['name'] ?? '').toString().toLowerCase();
          if (name.contains('arm64') && name.endsWith('.apk')) {
            arm64Asset = a;
          } else if (name.endsWith('.apk')) {
            universalAsset = a;
          }
        }
        final chosen = arm64Asset ?? universalAsset;
        final apkUrl = (chosen?['browser_download_url'] ?? defaultFastApkUrl).toString();
        final rawSize = chosen?['size'];
        final sizeMb = rawSize is num ? rawSize.toDouble() / (1024 * 1024) : null;

        if (tag.isNotEmpty) {
          return AppUpdateInfo(
            hasUpdate: isNewerVersion(tag, currentVersion),
            currentVersion: currentVersion,
            latestVersion: tag.replaceFirst(RegExp(r'^[vV]'), ''),
            downloadUrl: apkUrl,
            releaseNotes: body.isNotEmpty ? body : 'New improvements & clinical safety updates.',
            fileSizeMb: sizeMb,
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
            downloadUrl: (data['download_url'] ?? defaultUniversalApkUrl).toString(),
            releaseNotes: (data['release_notes'] ?? '').toString(),
          );
        }
      } catch (_) {}
    }
    return null;
  }

  /// Downloads the APK directly inside the app with live byte progress and triggers Android's native installer.
  static Future<String> downloadAndInstallInApp({
    required String url,
    required void Function(int receivedBytes, int totalBytes) onProgress,
  }) async {
    final client = http.Client();
    try {
      final request = http.Request('GET', Uri.parse(url));
      final response = await client.send(request).timeout(const Duration(seconds: 30));
      if (response.statusCode != 200) {
        throw Exception('Download failed (HTTP ${response.statusCode})');
      }
      final total = response.contentLength ?? 0;
      final dir = await getTemporaryDirectory();
      final apkFile = File('${dir.path}/medtrust-update.apk');
      if (apkFile.existsSync()) {
        await apkFile.delete();
      }
      final sink = apkFile.openWrite();
      var received = 0;
      await for (final chunk in response.stream) {
        sink.add(chunk);
        received += chunk.length;
        onProgress(received, total);
      }
      await sink.flush();
      await sink.close();

      final result = await OpenFilex.open(
        apkFile.path,
        type: 'application/vnd.android.package-archive',
      );
      if (result.type != ResultType.done) {
        throw Exception(result.message);
      }
      return apkFile.path;
    } finally {
      client.close();
    }
  }

  static Future<bool> launchApkDownload(String url) async {
    final uri = Uri.tryParse(url);
    if (uri == null) return false;
    return launchUrl(uri, mode: LaunchMode.externalApplication);
  }
}
