import 'dart:math' as math;
import 'dart:ui';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'screens/clinical_screens.dart';
import 'screens/compare_screen.dart';
import 'services/medtrust_api.dart';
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

class _MedTrustShellState extends State<MedTrustShell> {
  static const String defaultBackendUrl = 'https://medtrust-api-llvz.onrender.com';

  int _tabIndex = 0; // 0 = Compare Meds (instant standalone), 1 = Home, 2 = Routine, 3 = Safety, 4 = Ask AI
  bool _isBangla = false;
  final MedTrustApiClient _api = MedTrustApiClient(baseUrl: defaultBackendUrl);
  List<Map<String, dynamic>> _patients = [];
  Map<String, dynamic>? _activePatient;
  List<String> _providers = [];

  @override
  void initState() {
    super.initState();
    _loadPrefs();
  }

  Future<void> _loadPrefs() async {
    final prefs = await SharedPreferences.getInstance();
    final savedUrl = prefs.getString('medtrust_server_url');
    final effectiveUrl = (savedUrl == null || savedUrl.trim().isEmpty) ? defaultBackendUrl : savedUrl.trim();
    final savedBn = prefs.getBool('medtrust_bn') ?? false;
    setState(() {
      _api.baseUrl = effectiveUrl;
      _isBangla = savedBn;
    });
    if (effectiveUrl.isNotEmpty) {
      await _syncServer();
    }
  }

  Future<void> _syncServer() async {
    if (!_api.hasServer) return;
    try {
      final health = await _api.checkHealth();
      final list = await _api.listPatients();
      if (mounted) {
        setState(() {
          _providers = List<String>.from(health['llm_providers'] as List? ?? []);
          _patients = list;
          _activePatient = list.isNotEmpty ? list.first : null;
        });
      }
    } catch (_) {}
  }

  Future<void> _openSettingsSheet() async {
    final urlCtrl = TextEditingController(text: _api.baseUrl);
    String? statusMsg;
    bool testing = false;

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
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text(
                'MedTrust Server & Preferences',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: Colors.white),
              ),
              const SizedBox(height: 6),
              const Text(
                'Live MedEx Brand Comparison works standalone even without a server. Enter your Render / Railway / Local Wi-Fi MedTrust backend URL to unlock full AI RAG features.',
                style: TextStyle(fontSize: 12, color: MedTrustColors.textSecondary, height: 1.4),
              ),
              const SizedBox(height: 14),
              TextField(
                controller: urlCtrl,
                decoration: const InputDecoration(
                  labelText: 'Backend API URL',
                  hintText: 'https://medtrust-api.onrender.com',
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
                                    ? 'Connected! Active LLM failover: ${provs.isEmpty ? "Deterministic" : provs.toUpperCase()}'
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
                          setState(() => _api.baseUrl = cleaned);
                        }
                        await _syncServer();
                        if (ctx.mounted) Navigator.pop(ctx);
                      },
                      child: const Text('Save'),
                    ),
                  ),
                ],
              ),
            ],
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
        title: Text(_isBangla ? 'নতুন প্রোফাইল তৈরি করুন' : 'Create Health Profile'),
        content: StatefulBuilder(
          builder: (ctx, setModal) => Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: nameCtrl, decoration: const InputDecoration(hintText: 'Full Name')),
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
              await _syncServer();
              if (mounted) setState(() => _activePatient = created);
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
    return ListView(
      padding: EdgeInsets.fromLTRB(16, 8, 16, 132 + sysBottom),
      children: [
        GlassCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: MedTrustColors.violet.withValues(alpha: 0.25),
                      borderRadius: BorderRadius.circular(16),
                    ),
                    child: const Icon(Icons.health_and_safety_rounded, color: MedTrustColors.violetLight, size: 28),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          bn ? 'MedTrust হেলথ কম্প্যানিয়ন' : 'MedTrust Health Companion',
                          style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: Colors.white),
                        ),
                        Text(
                          _api.hasServer
                              ? 'Cloud AI Connected (${_providers.isEmpty ? "Deterministic" : _providers.join(" → ").toUpperCase()})'
                              : 'Standalone Native MedEx Engine Active',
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
                    onPressed: () => setState(() => _tabIndex = 0),
                    style: FilledButton.styleFrom(backgroundColor: MedTrustColors.violet),
                    icon: const Icon(Icons.compare_arrows_rounded, size: 18),
                    label: Text(bn ? 'ওষুধ যাচাই (MedEx)' : 'Compare Meds'),
                  ),
                  OutlinedButton.icon(
                    onPressed: _openSettingsSheet,
                    icon: const Icon(Icons.cloud_outlined, size: 18),
                    label: Text(bn ? 'সার্ভার সেটিংস' : 'Server Setup'),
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
                  bn ? 'পরিবারের প্রোফাইল' : 'Health Profiles',
                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: Colors.white),
                ),
              ),
              TextButton.icon(
                onPressed: _showCreateProfileDialog,
                icon: const Icon(Icons.person_add_alt_1_rounded, size: 18),
                label: Text(bn ? 'নতুন প্রোফাইল' : 'New Profile'),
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
                    bn ? 'কোনো প্রোফাইল নেই। শুরু করতে আপনার নিজের প্রোফাইল তৈরি করুন।' : 'No health profiles yet. Create your first profile to track prescriptions, daily schedules & safety audits.',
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
                  onTap: () => setState(() => _activePatient = p),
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
    final pages = [
      CompareScreen(api: _api, isBangla: _isBangla),
      _buildHomeTab(),
      RoutineAndAuditScreen(
        api: _api,
        activePatient: _activePatient,
        isBangla: _isBangla,
        showAuditMode: false,
        onOpenSettings: _openSettingsSheet,
        onProfileChanged: _syncServer,
      ),
      RoutineAndAuditScreen(
        api: _api,
        activePatient: _activePatient,
        isBangla: _isBangla,
        showAuditMode: true,
        onOpenSettings: _openSettingsSheet,
        onProfileChanged: _syncServer,
      ),
      CareAiScreen(
        api: _api,
        activePatient: _activePatient,
        isBangla: _isBangla,
        onOpenSettings: _openSettingsSheet,
      ),
    ];

    final navItems = [
      (Icons.compare_arrows_rounded, _isBangla ? 'যাচাই' : 'Compare'),
      (Icons.home_rounded, _isBangla ? 'হোম' : 'Home'),
      (Icons.schedule_rounded, _isBangla ? 'রুটিন' : 'Routine'),
      (Icons.verified_user_rounded, _isBangla ? 'সেফটি' : 'Safety'),
      (Icons.chat_bubble_rounded, _isBangla ? 'এআই' : 'Ask AI'),
    ];

    return ObsidianGlassScaffold(
      child: Scaffold(
        backgroundColor: Colors.transparent,
        extendBody: true,
        appBar: AppBar(
          backgroundColor: Colors.transparent,
          elevation: 0,
          title: const Row(
            children: [
              Icon(Icons.shield_rounded, color: MedTrustColors.violetLight, size: 22),
              SizedBox(width: 8),
              Text('MedTrust', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 19, color: Colors.white)),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () async {
                final next = !_isBangla;
                setState(() => _isBangla = next);
                final prefs = await SharedPreferences.getInstance();
                await prefs.setBool('medtrust_bn', next);
              },
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
                decoration: BoxDecoration(
                  color: MedTrustColors.violet.withValues(alpha: 0.25),
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: MedTrustColors.violetLight.withValues(alpha: 0.45)),
                ),
                child: Text(
                  _isBangla ? 'বাংলা' : 'EN',
                  style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w700),
                ),
              ),
            ),
            IconButton(
              onPressed: _openSettingsSheet,
              icon: const Icon(Icons.tune_rounded, color: MedTrustColors.violetLight),
            ),
          ],
        ),
        body: IndexedStack(index: _tabIndex, children: pages),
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
                        final active = _tabIndex == i;
                        return InkWell(
                          borderRadius: BorderRadius.circular(24),
                          onTap: () => setState(() => _tabIndex = i),
                          child: Padding(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                            child: Column(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(
                                  navItems[i].$1,
                                  size: 22,
                                  color: active ? MedTrustColors.violetLight : MedTrustColors.textMuted,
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
