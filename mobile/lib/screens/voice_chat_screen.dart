import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/material.dart';
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';
import '../services/medtrust_api.dart';
import '../theme.dart';
import 'clinical_screens.dart';

class _ChatEntry {
  final String role; // 'user' | 'ai'
  final String text;
  final List<String> nextSteps;
  final String urgency;
  final String? audioBase64;
  final bool fromVoice;

  _ChatEntry({
    required this.role,
    required this.text,
    this.nextSteps = const [],
    this.urgency = 'green',
    this.audioBase64,
    this.fromVoice = false,
  });
}

class VoiceCareAiScreen extends StatefulWidget {
  final MedTrustApiClient api;
  final Map<String, dynamic>? activePatient;
  final bool isBangla;
  final VoidCallback onOpenSettings;
  final VoidCallback onGoHome;

  const VoiceCareAiScreen({
    super.key,
    required this.api,
    required this.activePatient,
    required this.isBangla,
    required this.onOpenSettings,
    required this.onGoHome,
  });

  @override
  State<VoiceCareAiScreen> createState() => _VoiceCareAiScreenState();
}

class _VoiceCareAiScreenState extends State<VoiceCareAiScreen> with SingleTickerProviderStateMixin {
  final _ctrl = TextEditingController();
  final _scrollCtrl = ScrollController();
  final AudioRecorder _recorder = AudioRecorder();
  final AudioPlayer _player = AudioPlayer();

  final List<_ChatEntry> _messages = [];
  bool _recording = false;
  bool _thinking = false;
  bool _speaking = false;
  bool _liveVoiceOverlay = false;
  bool _autoHandsFree = false;
  String _voicePreset = 'nabanita'; // nabanita | pradeep | nova
  String _lastHeard = '';
  String _lastSpoken = '';
  String? _statusErr;
  int _recordSeconds = 0;
  Timer? _recTimer;
  String? _currentRecPath;

  late final AnimationController _orbCtrl;

  @override
  void initState() {
    super.initState();
    _orbCtrl = AnimationController(vsync: this, duration: const Duration(milliseconds: 1200))
      ..repeat(reverse: true);
    _configureAudioOutput();
    _player.onPlayerComplete.listen((_) {
      if (!mounted) return;
      setState(() => _speaking = false);
      // In Live Voice Overlay with Auto-Listen enabled, seamlessly resume listening like Gemini Live!
      if (_liveVoiceOverlay && _autoHandsFree && !_recording && !_thinking) {
        Future.delayed(const Duration(milliseconds: 550), () {
          if (mounted && _liveVoiceOverlay && _autoHandsFree && !_recording && !_thinking && !_speaking) {
            _startRecording();
          }
        });
      }
    });
    _loadHistory();
  }

  @override
  void didUpdateWidget(covariant VoiceCareAiScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.activePatient?['id'] != widget.activePatient?['id']) {
      _messages.clear();
      _loadHistory();
    }
  }

  @override
  void dispose() {
    _recTimer?.cancel();
    _orbCtrl.dispose();
    _recorder.dispose();
    _player.dispose();
    _ctrl.dispose();
    _scrollCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadHistory() async {
    final pid = widget.activePatient?['id']?.toString();
    if (!widget.api.hasServer || pid == null) return;
    try {
      final rows = await widget.api.getChatHistory(pid);
      if (!mounted || rows.isEmpty) return;
      final loaded = <_ChatEntry>[];
      for (final r in rows) {
        final role = r['role'] == 'user' ? 'user' : 'ai';
        final structured = r['structured_json'] as Map<String, dynamic>?;
        final text = (structured?['plain_summary'] ?? r['content'] ?? '').toString().trim();
        if (text.isEmpty) continue;
        loaded.add(_ChatEntry(
          role: role,
          text: text,
          urgency: (structured?['urgency'] ?? 'green').toString(),
          nextSteps: List<String>.from(structured?['next_steps'] as List? ?? []),
        ));
      }
      setState(() {
        _messages
          ..clear()
          ..addAll(loaded);
      });
      _scrollToBottom();
    } catch (_) {}
  }

  void _scrollToBottom() {
    Future.delayed(const Duration(milliseconds: 120), () {
      if (_scrollCtrl.hasClients) {
        _scrollCtrl.animateTo(
          _scrollCtrl.position.maxScrollExtent,
          duration: const Duration(milliseconds: 260),
          curve: Curves.easeOut,
        );
      }
    });
  }

  Future<void> _configureAudioOutput() async {
    try {
      await _player.setAudioContext(
        AudioContext(
          android: const AudioContextAndroid(
            isSpeakerphoneOn: true,
            stayAwake: true,
            contentType: AndroidContentType.speech,
            usageType: AndroidUsageType.media,
            audioFocus: AndroidAudioFocus.gainTransient,
          ),
        ),
      );
      await _player.setVolume(1.0);
    } catch (_) {}
  }

  Future<void> _stopAudio() async {
    try {
      await _player.stop();
    } catch (_) {}
    if (mounted) setState(() => _speaking = false);
  }

  Future<void> _playBase64Mp3(String b64) async {
    if (b64.isEmpty) return;
    try {
      await _player.stop();
      final bytes = base64Decode(b64);
      final dir = await getTemporaryDirectory();
      final outFile = File('${dir.path}/medtrust_reply_${DateTime.now().millisecondsSinceEpoch}.mp3');
      await outFile.writeAsBytes(bytes, flush: true);
      await _configureAudioOutput();
      await Future.delayed(const Duration(milliseconds: 180));
      if (mounted) setState(() => _speaking = true);
      await _player.play(DeviceFileSource(outFile.path));
    } catch (e) {
      if (mounted) {
        setState(() {
          _speaking = false;
          _statusErr = 'Audio playback error: $e';
        });
      }
    }
  }

  Future<void> _speakExistingMessage(_ChatEntry entry) async {
    if (_speaking) {
      await _stopAudio();
      return;
    }
    if (entry.audioBase64 != null && entry.audioBase64!.isNotEmpty) {
      await _playBase64Mp3(entry.audioBase64!);
      return;
    }
    setState(() => _statusErr = null);
    try {
      final hasBn = RegExp(r'[\u0980-\u09FF]').hasMatch(entry.text);
      final tts = await widget.api.synthesizeVoice(
        text: entry.text,
        language: hasBn || widget.isBangla ? 'bn' : 'en',
        voicePreset: _voicePreset,
      );
      final b64 = (tts['audio_base64'] ?? '').toString();
      if (b64.isNotEmpty) {
        await _playBase64Mp3(b64);
      }
    } catch (e) {
      if (mounted) setState(() => _statusErr = 'Could not generate voice: $e');
    }
  }

  Future<void> _startRecording() async {
    if (_thinking || _recording) return;
    await _stopAudio();
    try {
      final hasPerm = await _recorder.hasPermission();
      if (!hasPerm) {
        setState(() {
          _statusErr = widget.isBangla
              ? 'মাইক্রোফোন পারমিশন দিন (Settings থেকে Allow করুন)।'
              : 'Microphone permission is required to talk.';
        });
        return;
      }
      final dir = await getTemporaryDirectory();
      // Use universal uncompressed 16kHz mono PCM WAV — 100% reliable on every Android device & Whisper!
      final path = '${dir.path}/medtrust_voice_${DateTime.now().millisecondsSinceEpoch}.wav';
      await _recorder.start(
        const RecordConfig(
          encoder: AudioEncoder.wav,
          sampleRate: 16000,
          numChannels: 1,
        ),
        path: path,
      );
      _recTimer?.cancel();
      setState(() {
        _currentRecPath = path;
        _recording = true;
        _recordSeconds = 0;
        _statusErr = null;
      });
      _recTimer = Timer.periodic(const Duration(seconds: 1), (_) {
        if (!mounted) return;
        setState(() => _recordSeconds++);
        if (_recordSeconds >= 45) {
          _stopRecordingAndSend();
        }
      });
    } catch (e) {
      if (mounted) setState(() => _statusErr = 'Mic error: $e');
    }
  }

  Future<void> _stopRecordingAndSend() async {
    if (!_recording) return;
    _recTimer?.cancel();
    final pid = widget.activePatient?['id']?.toString() ?? 'guest';
    String? savedPath;
    try {
      savedPath = await _recorder.stop();
    } catch (_) {
      savedPath = _currentRecPath;
    }
    if (!mounted) return;
    setState(() => _recording = false);

    if (savedPath == null || !File(savedPath).existsSync()) {
      setState(() => _statusErr = widget.isBangla
          ? 'অডিও ফাইল সেভ হয়নি — মাইক্রোফোন পারমিশন চেক করে আবার বলুন।'
          : 'Audio file was not captured — check microphone permission and try again.');
      return;
    }
    final byteLen = await File(savedPath).length();
    if (byteLen < 1200) {
      setState(() {
        _statusErr = widget.isBangla
            ? 'কথা খুব ছোট ছিল — অন্তত ১–২ সেকেন্ড পরিষ্কার করে বলুন।'
            : 'Recording was too short — please speak clearly for at least 1–2 seconds.';
      });
      return;
    }

    setState(() {
      _thinking = true;
      _statusErr = null;
    });

    try {
      final resp = await widget.api.voiceConverse(
        patientId: pid,
        audioPath: savedPath,
        language: widget.isBangla ? 'bn' : 'en',
        voicePreset: _voicePreset,
      );
      final transcript = (resp['transcript'] ?? '').toString().trim();
      final replyText = (resp['reply_text'] ?? '').toString().trim();
      final b64 = (resp['audio_base64'] ?? '').toString();
      final nextSteps = List<String>.from(resp['next_steps'] as List? ?? []);
      final urgency = (resp['urgency'] ?? 'green').toString();

      if (mounted) {
        setState(() {
          _thinking = false;
          _lastHeard = transcript;
          _lastSpoken = replyText;
          if (transcript.isNotEmpty) {
            _messages.add(_ChatEntry(role: 'user', text: transcript, fromVoice: true));
          }
          _messages.add(_ChatEntry(
            role: 'ai',
            text: replyText.isNotEmpty ? replyText : 'Done.',
            nextSteps: nextSteps,
            urgency: urgency,
            audioBase64: b64,
            fromVoice: true,
          ));
        });
        _scrollToBottom();
        if (b64.isNotEmpty) {
          await _playBase64Mp3(b64);
        }
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _thinking = false;
          _statusErr = widget.isBangla
              ? 'ভয়েস প্রসেস করতে সমস্যা হয়েছে — আবার চেষ্টা করুন। ($e)'
              : 'Voice conversation failed — please try again. ($e)';
        });
      }
    }
  }

  Future<void> _sendTextMessage() async {
    final text = _ctrl.text.trim();
    final pid = widget.activePatient?['id']?.toString();
    if (text.isEmpty || _thinking) return;
    if (pid == null) {
      setState(() {
        _statusErr = widget.isBangla
            ? 'টেক্সট চ্যাটের জন্য Home থেকে একটি প্রোফাইল তৈরি করুন, অথবা উপরে Live Voice Talk ব্যবহার করুন!'
            : 'Create a profile in Home for saved text chat, or tap Live Voice Talk above right now!';
      });
      return;
    }
    _ctrl.clear();
    FocusScope.of(context).unfocus();
    setState(() {
      _messages.add(_ChatEntry(role: 'user', text: text));
      _thinking = true;
      _statusErr = null;
    });
    _scrollToBottom();
    try {
      final resp = await widget.api.askCareAi(
        patientId: pid,
        message: text,
        language: widget.isBangla ? 'bn' : 'en',
      );
      // Properly unpack structured JSON response (never raw Map.toString()!)
      final answerObj = resp['answer'];
      String cleanReply = '';
      List<String> steps = [];
      String urgency = 'green';
      if (answerObj is Map) {
        cleanReply = (answerObj['plain_summary'] ?? '').toString().trim();
        steps = List<String>.from(answerObj['next_steps'] as List? ?? []);
        urgency = (answerObj['urgency'] ?? 'green').toString();
      } else if (answerObj is String) {
        cleanReply = answerObj.trim();
      }
      if (cleanReply.isEmpty) {
        cleanReply = 'Could not generate a response right now.';
      }
      if (mounted) {
        setState(() {
          _thinking = false;
          _messages.add(_ChatEntry(
            role: 'ai',
            text: cleanReply,
            nextSteps: steps,
            urgency: urgency,
          ));
        });
        _scrollToBottom();
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _thinking = false;
          _statusErr = 'Chat error: $e';
        });
      }
    }
  }

  Widget _buildVoicePresetBar() {
    final presets = [
      ('nabanita', 'নবনীতা (বাংলা)'),
      ('pradeep', 'প্রদীপ (বাংলা)'),
      ('nova', 'Nova (EN)'),
    ];
    return Wrap(
      spacing: 6,
      runSpacing: 6,
      alignment: WrapAlignment.center,
      children: presets.map((p) {
        final active = _voicePreset == p.$1;
        return ChoiceChip(
          label: Text(
            p.$2,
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
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
          onSelected: (_) => setState(() => _voicePreset = p.$1),
        );
      }).toList(),
    );
  }

  Widget _buildLiveVoiceStudio(bool bn, double sysBottom) {
    final Color orbColor = _recording
        ? MedTrustColors.rose
        : _thinking
            ? MedTrustColors.sky
            : _speaking
                ? MedTrustColors.emerald
                : MedTrustColors.violet;

    final String statusTitle = _recording
        ? (bn ? 'শুনছি... কথা শেষ হলে ট্যাপ করুন (0:${_recordSeconds.toString().padLeft(2, '0')})' : 'Listening... tap orb when done (0:${_recordSeconds.toString().padLeft(2, '0')})')
        : _thinking
            ? (bn ? 'আপনার কথা বুঝে উত্তর তৈরি করছি...' : 'Understanding & preparing response...')
            : _speaking
                ? (bn ? 'MedTrust বলছে... (থামাতে ট্যাপ করুন)' : 'MedTrust is speaking... (tap to interrupt)')
                : (bn ? 'কথা বলতে নিচের গোল বাটনে ট্যাপ করুন' : 'Tap the orb to start talking');

    return ListView(
      padding: EdgeInsets.fromLTRB(18, 6, 18, 134 + sysBottom),
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                bn ? 'MedTrust লাইভ ভয়েস' : 'MedTrust Live Voice',
                style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800, color: Colors.white),
              ),
            ),
            TextButton.icon(
              onPressed: () {
                _stopAudio();
                if (_recording) _recorder.stop();
                setState(() {
                  _recording = false;
                  _liveVoiceOverlay = false;
                });
              },
              icon: const Icon(Icons.chat_bubble_outline_rounded, size: 17),
              label: Text(bn ? 'টেক্সট চ্যাট' : 'Text Chat'),
            ),
          ],
        ),
        const SizedBox(height: 6),
        _buildVoicePresetBar(),
        const SizedBox(height: 22),

        // Gemini Live / ChatGPT Voice Style Animated Multi-Ring Glowing Orb
        Center(
          child: AnimatedBuilder(
            animation: _orbCtrl,
            builder: (_, __) {
              final activeAnim = _recording || _thinking || _speaking;
              final pulse = activeAnim ? _orbCtrl.value : 0.15;
              return GestureDetector(
                onTap: () {
                  if (_recording) {
                    _stopRecordingAndSend();
                  } else if (_speaking) {
                    _stopAudio();
                    _startRecording();
                  } else if (!_thinking) {
                    _startRecording();
                  }
                },
                child: SizedBox(
                  width: 210,
                  height: 210,
                  child: Stack(
                    alignment: Alignment.center,
                    children: [
                      // Outer breathing aura
                      Container(
                        width: 175 + (pulse * 32),
                        height: 175 + (pulse * 32),
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: orbColor.withValues(alpha: 0.12 + pulse * 0.10),
                        ),
                      ),
                      // Mid halo ring
                      Container(
                        width: 145 + (pulse * 18),
                        height: 145 + (pulse * 18),
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          border: Border.all(color: orbColor.withValues(alpha: 0.45), width: 1.5),
                          color: orbColor.withValues(alpha: 0.18),
                        ),
                      ),
                      // Core glowing orb
                      Container(
                        width: 118,
                        height: 118,
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          gradient: RadialGradient(
                            colors: [
                              Colors.white.withValues(alpha: 0.92),
                              orbColor,
                              orbColor.withValues(alpha: 0.72),
                            ],
                            stops: const [0.0, 0.48, 1.0],
                          ),
                          boxShadow: [
                            BoxShadow(
                              color: orbColor.withValues(alpha: 0.65),
                              blurRadius: 34,
                              spreadRadius: 4,
                            ),
                          ],
                        ),
                        child: Icon(
                          _recording
                              ? Icons.stop_rounded
                              : _thinking
                                  ? Icons.auto_awesome_rounded
                                  : _speaking
                                      ? Icons.graphic_eq_rounded
                                      : Icons.mic_rounded,
                          size: 46,
                          color: Colors.white,
                        ),
                      ),
                    ],
                  ),
                ),
              );
            },
          ),
        ),
        const SizedBox(height: 14),
        Text(
          statusTitle,
          textAlign: TextAlign.center,
          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: Colors.white),
        ),
        const SizedBox(height: 8),
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Switch(
              value: _autoHandsFree,
              activeThumbColor: MedTrustColors.emerald,
              onChanged: (v) => setState(() => _autoHandsFree = v),
            ),
            Text(
              bn ? 'অটো হ্যান্ডস-ফ্রি কনভারসেশন' : 'Auto hands-free next turn',
              style: const TextStyle(fontSize: 12, color: MedTrustColors.textSecondary),
            ),
          ],
        ),
        if (_statusErr != null) ...[
          const SizedBox(height: 10),
          GlassCard(
            tint: MedTrustColors.rose.withValues(alpha: 0.16),
            borderColor: MedTrustColors.rose.withValues(alpha: 0.5),
            padding: const EdgeInsets.all(12),
            child: Text(_statusErr!, style: const TextStyle(color: Colors.white, fontSize: 12)),
          ),
        ],
        if (_lastHeard.isNotEmpty) ...[
          const SizedBox(height: 14),
          GlassCard(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  bn ? 'আপনি বলেছেন:' : 'You said:',
                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: MedTrustColors.violetLight),
                ),
                const SizedBox(height: 4),
                Text(_lastHeard, style: const TextStyle(fontSize: 13, color: Colors.white, height: 1.4)),
              ],
            ),
          ),
        ],
        if (_lastSpoken.isNotEmpty) ...[
          const SizedBox(height: 10),
          GlassCard(
            tint: MedTrustColors.emerald.withValues(alpha: 0.12),
            borderColor: MedTrustColors.emerald.withValues(alpha: 0.35),
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  bn ? 'MedTrust উত্তর:' : 'MedTrust replied:',
                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: MedTrustColors.emerald),
                ),
                const SizedBox(height: 4),
                Text(_lastSpoken, style: const TextStyle(fontSize: 14, color: Colors.white, height: 1.5)),
              ],
            ),
          ),
        ],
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

    if (_liveVoiceOverlay) {
      return _buildLiveVoiceStudio(bn, sysBottom);
    }

    return Column(
      children: [
        // Top Launch Bar for GPT/Gemini-Live style Voice Mode
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
          child: Row(
            children: [
              Expanded(
                child: FilledButton.icon(
                  onPressed: () {
                    setState(() => _liveVoiceOverlay = true);
                    _startRecording();
                  },
                  style: FilledButton.styleFrom(
                    backgroundColor: MedTrustColors.violet,
                    foregroundColor: Colors.white,
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
                    padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 16),
                  ),
                  icon: const Icon(Icons.graphic_eq_rounded, size: 20),
                  label: Text(
                    bn ? 'সরাসরি ভয়েসে কথা বলুন (Live)' : 'Start Live Voice Talk',
                    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w800),
                  ),
                ),
              ),
              if (_speaking) ...[
                const SizedBox(width: 8),
                IconButton.filled(
                  onPressed: _stopAudio,
                  style: IconButton.styleFrom(backgroundColor: MedTrustColors.rose),
                  icon: const Icon(Icons.stop_rounded, color: Colors.white),
                ),
              ],
            ],
          ),
        ),

        if (_statusErr != null)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 6),
            child: Text(_statusErr!, style: const TextStyle(fontSize: 12, color: MedTrustColors.amber)),
          ),

        // Chat History List
        Expanded(
          child: ListView.builder(
            controller: _scrollCtrl,
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 12),
            itemCount: _messages.isEmpty ? 1 : _messages.length,
            itemBuilder: (ctx, i) {
              if (_messages.isEmpty) {
                return GlassCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        bn ? 'বাংলা বা English-এ সরাসরি কথা বলুন' : 'Talk Naturally in Bangla or English',
                        style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: Colors.white),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        bn
                            ? 'উপরের "সরাসরি ভয়েসে কথা বলুন" বাটনে ট্যাপ করে একদম মানুষের মতো কথা বলুন — বাংলা কথা নিখুঁত বুঝবে এবং বাস্তব বাংলা কণ্ঠেই উত্তর দেবে!'
                            : 'Tap "Start Live Voice Talk" above for real human-like voice conversation powered by Whisper Bangla/English recognition and Neural Voice replies.',
                        style: const TextStyle(color: MedTrustColors.textSecondary, fontSize: 13, height: 1.5),
                      ),
                      const SizedBox(height: 12),
                      _buildVoicePresetBar(),
                    ],
                  ),
                );
              }
              final m = _messages[i];
              final isUser = m.role == 'user';
              return Align(
                alignment: isUser ? Alignment.centerRight : Alignment.centerLeft,
                child: Container(
                  margin: const EdgeInsets.only(bottom: 10),
                  padding: const EdgeInsets.all(14),
                  constraints: BoxConstraints(maxWidth: MediaQuery.of(ctx).size.width * 0.85),
                  decoration: BoxDecoration(
                    color: isUser
                        ? MedTrustColors.violet.withValues(alpha: 0.88)
                        : const Color(0xFF1A1030).withValues(alpha: 0.92),
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(
                      color: !isUser && m.urgency == 'red'
                          ? MedTrustColors.rose.withValues(alpha: 0.65)
                          : Colors.white.withValues(alpha: 0.14),
                    ),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        m.text,
                        style: const TextStyle(color: Colors.white, fontSize: 14, height: 1.5),
                      ),
                      if (!isUser && m.nextSteps.isNotEmpty) ...[
                        const SizedBox(height: 8),
                        for (final step in m.nextSteps.take(3))
                          Padding(
                            padding: const EdgeInsets.only(bottom: 3),
                            child: Text(
                              '• $step',
                              style: const TextStyle(fontSize: 12, color: MedTrustColors.violetLight, height: 1.4),
                            ),
                          ),
                      ],
                      if (!isUser) ...[
                        const SizedBox(height: 8),
                        InkWell(
                          borderRadius: BorderRadius.circular(14),
                          onTap: () => _speakExistingMessage(m),
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                            decoration: BoxDecoration(
                              color: Colors.white.withValues(alpha: 0.10),
                              borderRadius: BorderRadius.circular(14),
                            ),
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(
                                  _speaking ? Icons.stop_rounded : Icons.volume_up_rounded,
                                  size: 15,
                                  color: MedTrustColors.emerald,
                                ),
                                const SizedBox(width: 5),
                                Text(
                                  _speaking ? (bn ? 'থামান' : 'Stop') : (bn ? 'ভয়েসে শুনুন' : 'Listen'),
                                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: MedTrustColors.emerald),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
              );
            },
          ),
        ),

        // Bottom Text + Real Whisper Voice Input Bar
        Padding(
          padding: EdgeInsets.fromLTRB(14, 6, 14, 114 + sysBottom),
          child: Row(
            children: [
              IconButton.filled(
                tooltip: _recording ? 'Stop & Send Voice' : 'Record Voice Message',
                onPressed: _thinking
                    ? null
                    : () => _recording ? _stopRecordingAndSend() : _startRecording(),
                style: IconButton.styleFrom(
                  backgroundColor: _recording ? MedTrustColors.rose : Colors.white.withValues(alpha: 0.12),
                  minimumSize: const Size(48, 48),
                ),
                icon: Icon(
                  _recording ? Icons.stop_rounded : Icons.mic_rounded,
                  color: Colors.white,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: TextField(
                  controller: _ctrl,
                  decoration: InputDecoration(
                    hintText: _recording
                        ? (bn ? 'রেকর্ড হচ্ছে (0:${_recordSeconds.toString().padLeft(2, '0')}) — পাঠাতে স্টপ চাপুন' : 'Recording (0:${_recordSeconds.toString().padLeft(2, '0')}) — tap stop to send')
                        : (bn ? 'বাংলা বা English-এ লিখুন...' : 'Ask in Bangla or English...'),
                  ),
                  onSubmitted: (_) => _sendTextMessage(),
                ),
              ),
              const SizedBox(width: 8),
              IconButton.filled(
                onPressed: _thinking ? null : _sendTextMessage,
                style: IconButton.styleFrom(
                  backgroundColor: MedTrustColors.violet,
                  minimumSize: const Size(48, 48),
                ),
                icon: _thinking
                    ? const SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                      )
                    : const Icon(Icons.send_rounded, color: Colors.white),
              ),
            ],
          ),
        ),
      ],
    );
  }
}
