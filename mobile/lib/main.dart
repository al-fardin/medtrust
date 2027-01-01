import 'dart:convert';
import 'dart:math' as math;
import 'dart:ui';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'screens/auth_screen.dart';
import 'screens/clinical_screens.dart';
import 'screens/compare_screen.dart';
import 'screens/scan_records_screen.dart';
import 'screens/voice_chat_screen.dart';
import 'services/medtrust_api.dart';
import 'services/update_service.dart';
import 'theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
  SystemChrome.setSystemUIOverlayStyle(
    const SystemUiOverlayStyle(
      statusBarColor: Colors.transparent,
      statusBarIconBrightness: Brightness.light,
      systemNavigationBarColor: Colors.transparent,
      systemNavigationBarIconBrightness: Brightness.light,
      systemNavigationBarContrastEnforced: false,
    ),
  );
  runApp(const MedTrustApp());
}

class MedTrustApp extends StatelessWidget {
  const MedTrustApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'MedTrust',
      debugShowCheckedModeBanner: false,
      theme: buildMedTrustTheme(),
      home: const MedTrustShell(),
    );
  }
}

class MedTrustShell extends StatefulWidget {
  const MedTrustShell({super.key});

  @override
  State<MedTrustShell> createState() => _MedTrustShellState();
}

class _MedTrustShellState extends State<MedTrustShell> with WidgetsBindingObserver {
  static const String defaultBackendUrl = 'https://medtrust-api-llvz.onrender.com';

  // 0 = Compare (Public, no login needed), 1 = Scan & Gallery, 2 = Home, 3 = Routine & Safety, 4 = Voice AI Chat
  int _tabIndex = 0;
  int _refreshNonce = 0;
  bool _isBangla = false;
  bool _booting = true;

  final MedTrustApiClient _api = MedTrustApiClient(baseUrl: defaultBackendUrl);
  Map<String, dynamic>? _currentUser;
  List<Map<String, dynamic>> _patients = [];
  Map<String, dynamic>? _activePatient;
  List<String> _providers = [];
  AppUpdateInfo? _pendingUpdate;
  DateTime? _lastUpdateCheck;
  bool _updateDialogShown = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _loadPrefsAndSession();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _checkUpdatesSilently();
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      final now = DateTime.now();
      if (_lastUpdateCheck == null || now.difference(_lastUpdateCheck!).inMinutes >= 5) {
        _checkUpdatesSilently();
      }
    }
  }

  Future<void> _loadPrefsAndSession() async {
    final prefs = await SharedPreferences.getInstance();
    final savedUrl = prefs.getString('medtrust_server_url');
    final effectiveUrl = (savedUrl == null || savedUrl.trim().isEmpty) ? defaultBackendUrl : savedUrl.trim();
    final savedBn = prefs.getBool('medtrust_bn') ?? false;
    final savedToken = prefs.getString('medtrust_auth_token');
    final savedUserRaw = prefs.getString('medtrust_user_json');
    final savedPatsRaw = prefs.getString('medtrust_patients_json');
    final savedPatId = prefs.getString('medtrust_active_patient_id');

    Map<String, dynamic>? cachedUser;
    if (savedUserRaw != null && savedUserRaw.isNotEmpty) {
      try {
        cachedUser = Map<String, dynamic>.from(jsonDecode(savedUserRaw) as Map);
      } catch (_) {}
    }
    List<Map<String, dynamic>> cachedPats = [];
    if (savedPatsRaw != null && savedPatsRaw.isNotEmpty) {
      try {
        cachedPats = List<Map<String, dynamic>>.from(
          (jsonDecode(savedPatsRaw) as List).map((e) => Map<String, dynamic>.from(e as Map)),
        );
      } catch (_) {}
    }
    Map<String, dynamic>? cachedActive;
    if (cachedPats.isNotEmpty) {
      cachedActive = (savedPatId != null && cachedPats.any((p) => p['id'] == savedPatId))
          ? cachedPats.firstWhere((p) => p['id'] == savedPatId)
          : cachedPats.first;
    }

    if (mounted) {
      setState(() {
        _api.baseUrl = effectiveUrl;
        _api.authToken = savedToken;
        _isBangla = savedBn;
        _currentUser = cachedUser;
        _patients = cachedPats;
        _activePatient = cachedActive;
        _tabIndex = (savedToken != null && savedToken.isNotEmpty) ? 2 : 0;
        _booting = false;
      });
    }

    if (savedToken != null && savedToken.isNotEmpty && effectiveUrl.isNotEmpty) {
      await _syncServer(preferredPatientId: savedPatId);
    }
  }

  Future<void> _onAuthenticated({
    required String token,
    required Map<String, dynamic> user,
    required List<Map<String, dynamic>> patients,
    int? targetTabIndex,
  }) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('medtrust_auth_token', token);
    await prefs.setString('medtrust_user_json', jsonEncode(user));
    await prefs.setString('medtrust_patients_json', jsonEncode(patients));
    final firstPat = patients.isNotEmpty ? patients.first : null;
    if (firstPat != null) {
      await prefs.setString('medtrust_active_patient_id', firstPat['id'].toString());
    }
    if (mounted) {
      setState(() {
        _api.authToken = token;
        _currentUser = user;
        _patients = patients;
        _activePatient = firstPat;
        _tabIndex = targetTabIndex ?? 2;
        _refreshNonce++;
      });
    }
    await _syncServer(preferredPatientId: firstPat?['id']?.toString());
  }

  Future<void> _openAuthGate({int? targetTabIndex, String? featureLabel}) async {
    await Navigator.of(context).push<void>(
      MaterialPageRoute(
        fullscreenDialog: true,
        builder: (routeCtx) => StatefulBuilder(
          builder: (routeCtx, setRoute) => AuthScreen(
            api: _api,
            isBangla: _isBangla,
            lockedFeatureLabel: featureLabel,
            onClose: () => Navigator.of(routeCtx).pop(),
            onToggleLanguage: () async {
              final next = !_isBangla;
              setState(() => _isBangla = next);
              setRoute(() {});
              final prefs = await SharedPreferences.getInstance();
              await prefs.setBool('medtrust_bn', next);
            },
            onAuthenticated: ({required token, required user, required patients}) async {
              Navigator.of(routeCtx).pop();
              await _onAuthenticated(
                token: token,
                user: user,
                patients: patients,
                targetTabIndex: targetTabIndex,
              );
            },
          ),
        ),
      ),
    );
  }

  void _onSelectTab(int index) {
    // Tab 0 (Medicine Compare) is 100% open without login/signup!
    // Every other feature (Scan & Gallery, Home/Profiles, Care/Safety, Voice AI) strictly requires an account.
    if (index != 0 && !_api.isAuthenticated) {
      final labels = _isBangla
          ? ['যাচাই', 'প্রেসক্রিপশন স্ক্যান ও গ্যালারি', 'প্রোফাইল ও হোম', 'সেফটি ও রুটিন', 'ভয়েস AI চ্যাট']
          : ['Compare', 'Scan & Document Gallery', 'Health Profiles', 'Routine & Safety', 'Voice AI Assistant'];
      _openAuthGate(targetTabIndex: index, featureLabel: labels[index]);
      return;
    }
    setState(() => _tabIndex = index);
  }

  Future<void> _logout() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('medtrust_auth_token');
    await prefs.remove('medtrust_user_json');
    await prefs.remove('medtrust_patients_json');
    await prefs.remove('medtrust_active_patient_id');
    if (mounted) {
      setState(() {
        _api.authToken = null;
        _currentUser = null;
        _patients = [];
        _activePatient = null;
        _tabIndex = 0; // Return cleanly to public Compare Medicines tab
        _refreshNonce++;
      });
    }
  }

  Future<void> _selectActivePatient(Map<String, dynamic> patient) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('medtrust_active_patient_id', patient['id'].toString());
    if (mounted) {
      setState(() {
        _activePatient = patient;
        _refreshNonce++;
      });
    }
  }

  Future<void> _checkUpdatesSilently({bool showUpToDateToast = false}) async {
    _lastUpdateCheck = DateTime.now();
    final info = await AppUpdateService.checkForUpdate(backendBaseUrl: _api.baseUrl);
    if (!mounted) return;
    if (info != null && info.hasUpdate) {
      setState(() => _pendingUpdate = info);
      if (!_updateDialogShown || showUpToDateToast) {
        _updateDialogShown = true;
        _showUpdateDialog(info);
      }
    } else if (showUpToDateToast) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            _isBangla
                ? 'আপনি সর্বশেষ ভার্সন (v${AppUpdateService.currentVersion}) ব্যবহার করছেন!'
                : 'You are already on the latest version (v${AppUpdateService.currentVersion})!',
          ),
        ),
      );
    }
  }

  Future<void> _showUpdateDialog(AppUpdateInfo info) async {
    bool downloading = false;
    double progress = 0.0;
    String progressLabel = '';
    String? errMsg;

    await showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlg) => AlertDialog(
          backgroundColor: const Color(0xFF1A0F30),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
          title: Row(
            children: [
              const Icon(Icons.system_update_rounded, color: MedTrustColors.emerald),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  _isBangla ? 'নতুন আপডেট এসেছে!' : 'New Update Ready!',
                  style: const TextStyle(fontWeight: FontWeight.w800, color: Colors.white),
                ),
              ),
            ],
          ),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  children: [
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                      decoration: BoxDecoration(
                        color: MedTrustColors.emerald.withValues(alpha: 0.16),
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: Text(
                        'v${info.currentVersion}  →  v${info.latestVersion}',
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: MedTrustColors.emerald),
                      ),
                    ),
                    if (info.fileSizeMb != null)
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: BoxDecoration(
                          color: MedTrustColors.sky.withValues(alpha: 0.16),
                          borderRadius: BorderRadius.circular(14),
                        ),
                        child: Text(
                          '${info.fileSizeMb!.toStringAsFixed(1)} MB',
                          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: MedTrustColors.sky),
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 10),
                Text(
                  info.releaseNotes,
                  style: const TextStyle(fontSize: 13, color: MedTrustColors.textSecondary, height: 1.45),
                ),
                if (downloading) ...[
                  const SizedBox(height: 14),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(10),
                    child: LinearProgressIndicator(
                      value: progress > 0 ? progress : null,
                      minHeight: 8,
                      backgroundColor: Colors.white.withValues(alpha: 0.12),
                      color: MedTrustColors.emerald,
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    progressLabel.isEmpty
                        ? (_isBangla ? 'আপডেট ডাউনলোড হচ্ছে...' : 'Downloading update...')
                        : progressLabel,
                    style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: MedTrustColors.emerald),
                  ),
                ],
                if (errMsg != null) ...[
                  const SizedBox(height: 10),
                  Text(errMsg!, style: const TextStyle(fontSize: 12, color: MedTrustColors.amber)),
                ],
              ],
            ),
          ),
          actions: [
            if (!downloading)
              TextButton(
                onPressed: () => Navigator.pop(ctx),
                child: Text(_isBangla ? 'পরে করব' : 'Later'),
              ),
            if (errMsg != null)
              OutlinedButton(
                onPressed: () {
                  Navigator.pop(ctx);
                  AppUpdateService.launchApkDownload(info.downloadUrl);
                },
                child: Text(_isBangla ? 'ব্রাউজারে নামান' : 'Open Browser'),
              ),
            FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: MedTrustColors.violet),
              onPressed: downloading
                  ? null
                  : () async {
                      setDlg(() {
                        downloading = true;
                        errMsg = null;
                        progress = 0.0;
                      });
                      try {
                        await AppUpdateService.downloadAndInstallInApp(
                          url: info.downloadUrl,
                          onProgress: (rec, tot) {
                            if (!ctx.mounted) return;
                            setDlg(() {
                              progress = tot > 0 ? (rec / tot).clamp(0.0, 1.0) : 0.0;
                              final recMb = (rec / (1024 * 1024)).toStringAsFixed(1);
                              final totMb = tot > 0 ? (tot / (1024 * 1024)).toStringAsFixed(1) : '?';
                              final pct = tot > 0 ? '${(progress * 100).round()}%' : '';
                              progressLabel = '$pct ($recMb / $totMb MB)';
                            });
                          },
                        );
                        if (ctx.mounted) Navigator.pop(ctx);
                      } catch (e) {
                        if (ctx.mounted) {
                          setDlg(() {
                            downloading = false;
                            errMsg = _isBangla
                                ? 'ইন-অ্যাপ ইনস্টল শুরু করা যায়নি ($e)। "ব্রাউজারে নামান" ট্যাপ করুন।'
                                : 'Could not launch installer directly ($e). Tap "Open Browser".';
                          });
                        }
                      }
                    },
              icon: const Icon(Icons.download_rounded, size: 18),
              label: Text(
                downloading
                    ? (_isBangla ? 'ডাউনলোড হচ্ছে...' : 'Downloading...')
                    : (_isBangla ? 'অ্যাপের ভেতরেই আপডেট করুন' : 'Download & Update'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _syncServer({String? preferredPatientId}) async {
    if (!_api.hasServer || !_api.isAuthenticated) return;
    try {
      final health = await _api.checkHealth();
      final me = await _api.fetchMe();
      final user = Map<String, dynamic>.from(me['user'] as Map? ?? {});
      final list = List<Map<String, dynamic>>.from(
        (me['patients'] as List? ?? []).map((e) => Map<String, dynamic>.from(e as Map)),
      );

      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('medtrust_user_json', jsonEncode(user));
      await prefs.setString('medtrust_patients_json', jsonEncode(list));

      if (mounted) {
        setState(() {
          _providers = List<String>.from(health['llm_providers'] as List? ?? []);
          _currentUser = user;
          _patients = list;
          final targetId = preferredPatientId ?? _activePatient?['id']?.toString();
          if (targetId != null && list.any((p) => p['id'] == targetId)) {
            _activePatient = list.firstWhere((p) => p['id'] == targetId);
          } else {
            _activePatient = list.isNotEmpty ? list.first : null;
          }
        });
      }
    } on UnauthorizedException {
      await _logout();
    } catch (_) {}
  }

  Future<void> _showProfileSwitcherSheet() async {
    final bn = _isBangla;
    await showModalBottomSheet<void>(
      context: context,
      backgroundColor: const Color(0xFF140B24),
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
      builder: (ctx) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 18, 20, 26),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    bn ? 'প্রোফাইল পরিবর্তন করুন' : 'Switch Health Profile',
                    style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: Colors.white),
                  ),
                ),
                TextButton.icon(
                  onPressed: () {
                    Navigator.pop(ctx);
                    _showCreateProfileDialog();
                  },
                  icon: const Icon(Icons.person_add_alt_1_rounded, size: 18),
                  label: Text(bn ? 'নতুন' : 'Add'),
                ),
              ],
            ),
            const SizedBox(height: 10),
            for (final p in _patients)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: ListTile(
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(18),
                    side: BorderSide(
                      color: _activePatient?['id'] == p['id']
                          ? MedTrustColors.violetLight
                          : Colors.white.withValues(alpha: 0.12),
                    ),
                  ),
                  tileColor: _activePatient?['id'] == p['id']
                      ? MedTrustColors.violet.withValues(alpha: 0.24)
                      : Colors.white.withValues(alpha: 0.05),
                  leading: CircleAvatar(
                    backgroundColor: MedTrustColors.violet,
                    child: Text(
                      (p['name']?.toString() ?? 'P')[0].toUpperCase(),
                      style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w800),
                    ),
                  ),
                  title: Text(p['name']?.toString() ?? '', style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700)),
                  subtitle: Text('Age ${p['age'] ?? '—'} • ${p['sex'] ?? ''}', style: const TextStyle(color: MedTrustColors.textSecondary, fontSize: 12)),
                  trailing: _activePatient?['id'] == p['id']
                      ? const Icon(Icons.check_circle_rounded, color: MedTrustColors.emerald)
                      : null,
                  onTap: () {
                    Navigator.pop(ctx);
                    _selectActivePatient(p);
                  },
                ),
              ),
          ],
        ),
      ),
    );
  }

  Future<void> _openSettingsSheet() async {
    final urlCtrl = TextEditingController(text: _api.baseUrl);
    String? statusMsg;
    bool testing = false;
    final bn = _isBangla;

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: const Color(0xFF140B24),
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(28)),
      ),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheet) => Padding(
          padding: EdgeInsets.fromLTRB(20, 20, 20, MediaQuery.of(ctx).viewInsets.bottom + 24),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    const Expanded(
                      child: Text(
                        'Account, Server & Updates',
                        style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: Colors.white),
                      ),
                    ),
                    Text(
                      'v${AppUpdateService.currentVersion}',
                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: MedTrustColors.violetLight),
                    ),
                  ],
                ),
                const SizedBox(height: 12),

                // Signed-In Account Card + Sign Out Button
                if (_currentUser != null)
                  Container(
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.06),
                      borderRadius: BorderRadius.circular(18),
                      border: Border.all(color: Colors.white.withValues(alpha: 0.12)),
                    ),
                    child: Row(
                      children: [
                        CircleAvatar(
                          backgroundColor: MedTrustColors.violet,
                          child: Text(
                            (_currentUser!['full_name']?.toString() ?? 'U')[0].toUpperCase(),
                            style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w800),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                _currentUser!['full_name']?.toString() ?? '',
                                style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w800, color: Colors.white),
                              ),
                              Text(
                                _currentUser!['identifier']?.toString() ?? '',
                                style: const TextStyle(fontSize: 12, color: MedTrustColors.textSecondary),
                              ),
                            ],
                          ),
                        ),
                        OutlinedButton.icon(
                          style: OutlinedButton.styleFrom(
                            foregroundColor: MedTrustColors.rose,
                            side: BorderSide(color: MedTrustColors.rose.withValues(alpha: 0.55)),
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                          ),
                          onPressed: () async {
                            Navigator.pop(ctx);
                            await _logout();
                          },
                          icon: const Icon(Icons.logout_rounded, size: 16),
                          label: Text(bn ? 'লগআউট' : 'Sign Out', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                        ),
                      ],
                    ),
                  ),

                const SizedBox(height: 14),
                TextField(
                  controller: urlCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Backend API URL',
                    hintText: 'https://medtrust-api-llvz.onrender.com',
                  ),
                  keyboardType: TextInputType.url,
                ),
                if (statusMsg != null) ...[
                  const SizedBox(height: 10),
                  Text(statusMsg!, style: const TextStyle(fontSize: 12, color: MedTrustColors.emerald)),
                ],
                const SizedBox(height: 14),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton(
                        onPressed: testing
                            ? null
                            : () async {
                                setSheet(() => testing = true);
                                try {
                                  final tmp = MedTrustApiClient(baseUrl: urlCtrl.text.trim());
                                  final h = await tmp.checkHealth();
                                  final provs = (h['llm_providers'] as List? ?? []).join(', ');
                                  setSheet(() => statusMsg = h['ok'] == true
                                      ? 'Connected! AI Failover: ${provs.isEmpty ? "Deterministic" : provs.toUpperCase()}'
                                      : h['message']?.toString());
                                } catch (e) {
                                  setSheet(() => statusMsg = 'Connection failed: $e');
                                } finally {
                                  setSheet(() => testing = false);
                                }
                              },
                        child: const Text('Test'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: FilledButton(
                        style: FilledButton.styleFrom(backgroundColor: MedTrustColors.violet),
                        onPressed: () async {
                          final prefs = await SharedPreferences.getInstance();
                          final cleaned = urlCtrl.text.trim();
                          await prefs.setString('medtrust_server_url', cleaned);
                          if (mounted) {
                            setState(() => _api.baseUrl = cleaned.isEmpty ? defaultBackendUrl : cleaned);
                          }
                          await _syncServer();
                          if (ctx.mounted) Navigator.pop(ctx);
                        },
                        child: const Text('Save'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                OutlinedButton.icon(
                  onPressed: () {
                    Navigator.pop(ctx);
                    _checkUpdatesSilently(showUpToDateToast: true);
                  },
                  icon: const Icon(Icons.system_update_rounded, size: 18, color: MedTrustColors.emerald),
                  label: Text(bn ? 'নতুন আপডেট চেক করুন' : 'Check for App Updates'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _showCreateProfileDialog() async {
    final nameCtrl = TextEditingController();
    final ageCtrl = TextEditingController();
    var sex = 'male';

    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: const Color(0xFF1A0F30),
        title: Text(_isBangla ? 'নতুন ফ্যামিলি প্রোফাইল' : 'Add Health Profile'),
        content: StatefulBuilder(
          builder: (ctx, setModal) => Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: nameCtrl, decoration: const InputDecoration(hintText: 'Full Name (e.g., Mom, Dad)')),
              const SizedBox(height: 10),
              TextField(controller: ageCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(hintText: 'Age (years)')),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                initialValue: sex,
                dropdownColor: const Color(0xFF1A0F30),
                items: const [
                  DropdownMenuItem(value: 'male', child: Text('Male')),
                  DropdownMenuItem(value: 'female', child: Text('Female')),
                  DropdownMenuItem(value: 'other', child: Text('Other')),
                ],
                onChanged: (v) => setModal(() => sex = v ?? 'male'),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          FilledButton(
            onPressed: () async {
              if (nameCtrl.text.trim().isEmpty) return;
              final created = await _api.createPatient(
                name: nameCtrl.text.trim(),
                age: int.tryParse(ageCtrl.text.trim()) ?? 30,
                sex: sex,
                lang: _isBangla ? 'bn' : 'en',
              );
              await _syncServer(preferredPatientId: created['id']?.toString());
              await _selectActivePatient(created);
              if (ctx.mounted) Navigator.pop(ctx);
            },
            child: const Text('Create'),
          ),
        ],
      ),
    );
  }

  Widget _buildHomeTab() {
    final bn = _isBangla;
    final sysBottom = math.max(
      MediaQuery.viewPaddingOf(context).bottom,
      MediaQuery.paddingOf(context).bottom,
    );
    final userName = _currentUser?['full_name']?.toString() ?? 'Member';

    return ListView(
      padding: EdgeInsets.fromLTRB(16, 8, 16, 134 + sysBottom),
      children: [
        if (_pendingUpdate != null && _pendingUpdate!.hasUpdate) ...[
          GestureDetector(
            onTap: () => _showUpdateDialog(_pendingUpdate!),
            child: GlassCard(
              tint: MedTrustColors.emerald.withValues(alpha: 0.18),
              borderColor: MedTrustColors.emerald.withValues(alpha: 0.55),
              padding: const EdgeInsets.all(14),
              child: Row(
                children: [
                  const Icon(Icons.system_update_rounded, color: MedTrustColors.emerald, size: 26),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      bn
                          ? 'নতুন আপডেট v${_pendingUpdate!.latestVersion} পাওয়া গেছে! আপডেট করতে ট্যাপ করুন।'
                          : 'Update v${_pendingUpdate!.latestVersion} available! Tap to install.',
                      style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: Colors.white),
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
        ],
        GlassCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Container(
                    width: 48,
                    height: 48,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      border: Border.all(color: MedTrustColors.violetLight.withValues(alpha: 0.55), width: 1.5),
                    ),
                    child: ClipOval(
                      child: Image.asset('assets/icon/medtrust_logo.png', fit: BoxFit.cover),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          bn ? 'স্বাগতম, $userName' : 'Welcome, $userName',
                          style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: Colors.white),
                        ),
                        Text(
                          _providers.isNotEmpty
                              ? 'Private Vault • Cloud AI (${_providers.first.toUpperCase()})'
                              : 'Private Medical Vault • Supabase Sync',
                          style: const TextStyle(fontSize: 11, color: MedTrustColors.emerald),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 14),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  FilledButton.icon(
                    onPressed: () => setState(() => _tabIndex = 1),
                    style: FilledButton.styleFrom(backgroundColor: MedTrustColors.violet),
                    icon: const Icon(Icons.document_scanner_rounded, size: 17),
                    label: Text(bn ? 'স্ক্যান ও গ্যালারি' : 'Scan & Gallery'),
                  ),
                  FilledButton.icon(
                    onPressed: () => setState(() => _tabIndex = 4),
                    style: FilledButton.styleFrom(backgroundColor: const Color(0xFF059669)),
                    icon: const Icon(Icons.record_voice_over_rounded, size: 17),
                    label: Text(bn ? 'ভয়েস AI কথা বলুন' : 'Voice AI Talk'),
                  ),
                  OutlinedButton.icon(
                    onPressed: () => setState(() => _tabIndex = 0),
                    icon: const Icon(Icons.compare_arrows_rounded, size: 17),
                    label: Text(bn ? 'ওষুধ যাচাই' : 'Compare Meds'),
                  ),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        if (!_api.hasServer)
          CloudNoticeCard(onOpenSettings: _openSettingsSheet, isBangla: bn)
        else ...[
          Row(
            children: [
              Expanded(
                child: Text(
                  bn ? 'আপনার প্রোফাইলসমূহ (আলাদা ডকুমেন্ট ও চ্যাট)' : 'Your Health Profiles (Isolated Vaults)',
                  style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: Colors.white),
                ),
              ),
              TextButton.icon(
                onPressed: _showCreateProfileDialog,
                icon: const Icon(Icons.person_add_alt_1_rounded, size: 18),
                label: Text(bn ? 'নতুন' : 'Add'),
              ),
            ],
          ),
          const SizedBox(height: 6),
          if (_patients.isEmpty)
            GlassCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    bn
                        ? 'কোনো প্রোফাইল নেই। শুরু করতে আপনার নিজের প্রোফাইল তৈরি করুন।'
                        : 'No health profiles yet. Create your first profile to scan prescriptions, labs & chat with Voice AI.',
                    style: const TextStyle(color: MedTrustColors.textSecondary, height: 1.4),
                  ),
                  const SizedBox(height: 12),
                  FilledButton(
                    onPressed: _showCreateProfileDialog,
                    style: FilledButton.styleFrom(backgroundColor: MedTrustColors.violet),
                    child: Text(bn ? 'প্রোফাইল তৈরি করুন' : 'Create My Profile'),
                  ),
                ],
              ),
            )
          else
            for (final p in _patients)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: GestureDetector(
                  onTap: () => _selectActivePatient(p),
                  child: GlassCard(
                    borderColor: _activePatient?['id'] == p['id']
                        ? MedTrustColors.violetLight
                        : Colors.white.withValues(alpha: 0.12),
                    child: Row(
                      children: [
                        CircleAvatar(
                          backgroundColor: MedTrustColors.violet,
                          child: Text(
                            (p['name']?.toString() ?? 'P')[0].toUpperCase(),
                            style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w800),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(p['name']?.toString() ?? '', style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: Colors.white)),
                              Text('Age ${p['age'] ?? '—'} • ${p['sex'] ?? ''}', style: const TextStyle(fontSize: 12, color: MedTrustColors.textSecondary)),
                            ],
                          ),
                        ),
                        if (_activePatient?['id'] == p['id'])
                          const Icon(Icons.check_circle_rounded, color: MedTrustColors.emerald),
                      ],
                    ),
                  ),
                ),
              ),
        ],
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    if (_booting) {
      return const ObsidianGlassScaffold(
        child: Scaffold(
          backgroundColor: Colors.transparent,
          body: Center(child: CircularProgressIndicator(color: MedTrustColors.violetLight)),
        ),
      );
    }

    final isAuthed = _api.isAuthenticated;
    final effectiveTab = isAuthed ? _tabIndex : 0;

    final pages = [
      CompareScreen(api: _api, isBangla: _isBangla),
      if (isAuthed)
        ScanRecordsScreen(
          api: _api,
          activePatient: _activePatient,
          isBangla: _isBangla,
          onOpenSettings: _openSettingsSheet,
          onGoHome: () => _onSelectTab(2),
          onRecordsUpdated: () => setState(() => _refreshNonce++),
          onSwitchProfile: _showProfileSwitcherSheet,
        )
      else
        const SizedBox.shrink(),
      if (isAuthed) _buildHomeTab() else const SizedBox.shrink(),
      if (isAuthed)
        RoutineAndSafetyHub(
          api: _api,
          activePatient: _activePatient,
          isBangla: _isBangla,
          refreshNonce: _refreshNonce,
          onOpenSettings: _openSettingsSheet,
          onGoHome: () => _onSelectTab(2),
          onGoScan: () => _onSelectTab(1),
        )
      else
        const SizedBox.shrink(),
      if (isAuthed)
        VoiceCareAiScreen(
          api: _api,
          activePatient: _activePatient,
          isBangla: _isBangla,
          onOpenSettings: _openSettingsSheet,
          onGoHome: () => _onSelectTab(2),
        )
      else
        const SizedBox.shrink(),
    ];

    final navItems = [
      (Icons.compare_arrows_rounded, _isBangla ? 'যাচাই' : 'Compare'),
      (Icons.document_scanner_rounded, _isBangla ? 'স্ক্যান' : 'Scan'),
      (Icons.home_rounded, _isBangla ? 'হোম' : 'Home'),
      (Icons.verified_user_rounded, _isBangla ? 'সেফটি' : 'Care'),
      (Icons.record_voice_over_rounded, _isBangla ? 'ভয়েস AI' : 'Voice AI'),
    ];

    final activeName = isAuthed ? (_activePatient?['name']?.toString() ?? '') : '';

    return ObsidianGlassScaffold(
      child: Scaffold(
        backgroundColor: Colors.transparent,
        extendBody: true,
        appBar: AppBar(
          backgroundColor: Colors.transparent,
          elevation: 0,
          title: Row(
            children: [
              ClipOval(
                child: Image.asset('assets/icon/medtrust_logo.png', width: 28, height: 28, fit: BoxFit.cover),
              ),
              const SizedBox(width: 8),
              const Text('MedTrust', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 18, color: Colors.white)),
              if (activeName.isNotEmpty) ...[
                const SizedBox(width: 8),
                Flexible(
                  child: GestureDetector(
                    onTap: _showProfileSwitcherSheet,
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                      decoration: BoxDecoration(
                        color: Colors.white.withValues(alpha: 0.10),
                        borderRadius: BorderRadius.circular(14),
                        border: Border.all(color: Colors.white.withValues(alpha: 0.16)),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Flexible(
                            child: Text(
                              activeName,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: MedTrustColors.violetLight),
                            ),
                          ),
                          const Icon(Icons.keyboard_arrow_down_rounded, size: 15, color: MedTrustColors.violetLight),
                        ],
                      ),
                    ),
                  ),
                ),
              ],
            ],
          ),
          actions: [
            if (_pendingUpdate != null && _pendingUpdate!.hasUpdate)
              IconButton(
                tooltip: 'Update Available',
                onPressed: () => _showUpdateDialog(_pendingUpdate!),
                icon: const Icon(Icons.system_update_rounded, color: MedTrustColors.emerald),
              ),
            if (!isAuthed)
              Padding(
                padding: const EdgeInsets.only(right: 4),
                child: FilledButton.icon(
                  onPressed: () => _openAuthGate(targetTabIndex: 2),
                  style: FilledButton.styleFrom(
                    backgroundColor: MedTrustColors.violet,
                    foregroundColor: Colors.white,
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                    minimumSize: const Size(0, 32),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
                  ),
                  icon: const Icon(Icons.login_rounded, size: 15),
                  label: Text(
                    _isBangla ? 'লগইন' : 'Sign In',
                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800),
                  ),
                ),
              ),
            TextButton(
              onPressed: () async {
                final next = !_isBangla;
                setState(() => _isBangla = next);
                final prefs = await SharedPreferences.getInstance();
                await prefs.setBool('medtrust_bn', next);
              },
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(
                  color: MedTrustColors.violet.withValues(alpha: 0.25),
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: MedTrustColors.violetLight.withValues(alpha: 0.45)),
                ),
                child: Text(
                  _isBangla ? 'বাংলা' : 'EN',
                  style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w700),
                ),
              ),
            ),
            if (isAuthed)
              IconButton(
                tooltip: 'Account & Settings',
                onPressed: _openSettingsSheet,
                icon: const Icon(Icons.account_circle_outlined, color: MedTrustColors.violetLight),
              ),
          ],
        ),
        body: IndexedStack(index: effectiveTab, children: pages),
        bottomNavigationBar: Builder(
          builder: (ctx) {
            final sysBottom = math.max(
              MediaQuery.viewPaddingOf(ctx).bottom,
              MediaQuery.paddingOf(ctx).bottom,
            );
            return Padding(
              padding: EdgeInsets.fromLTRB(14, 0, 14, sysBottom + 18),
              child: ClipRRect(
                borderRadius: BorderRadius.circular(32),
                child: BackdropFilter(
                  filter: ImageFilter.blur(sigmaX: 22, sigmaY: 22),
                  child: Container(
                    height: 66,
                    decoration: BoxDecoration(
                      color: const Color(0xFF140A24).withValues(alpha: 0.92),
                      borderRadius: BorderRadius.circular(32),
                      border: Border.all(color: Colors.white.withValues(alpha: 0.18)),
                      boxShadow: [
                        BoxShadow(
                          color: Colors.black.withValues(alpha: 0.45),
                          blurRadius: 20,
                          offset: const Offset(0, 8),
                        ),
                      ],
                    ),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceAround,
                      children: List.generate(navItems.length, (i) {
                        final active = effectiveTab == i;
                        final locked = !isAuthed && i != 0;
                        return InkWell(
                          borderRadius: BorderRadius.circular(24),
                          onTap: () => _onSelectTab(i),
                          child: Padding(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                            child: Column(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Stack(
                                  clipBehavior: Clip.none,
                                  children: [
                                    Icon(
                                      navItems[i].$1,
                                      size: 22,
                                      color: active ? MedTrustColors.violetLight : MedTrustColors.textMuted,
                                    ),
                                    if (locked)
                                      const Positioned(
                                        right: -5,
                                        top: -3,
                                        child: Icon(
                                          Icons.lock_rounded,
                                          size: 11,
                                          color: MedTrustColors.amber,
                                        ),
                                      ),
                                  ],
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  navItems[i].$2,
                                  style: TextStyle(
                                    fontSize: 10,
                                    fontWeight: active ? FontWeight.w800 : FontWeight.w500,
                                    color: active ? Colors.white : MedTrustColors.textMuted,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        );
                      }),
                    ),
                  ),
                ),
              ),
            );
          },
        ),
      ),
    );
  }
}
