import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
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
  List<Map<String, dynamic>> _sessions = [];
  String? _activeSessionId;
  String _activeSessionTitle = '';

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
      if (_liveVoiceOverlay && _autoHandsFree && !_recording && !_thinking) {
        Future.delayed(const Duration(milliseconds: 550), () {
          if (mounted && _liveVoiceOverlay && _autoHandsFree && !_recording && !_thinking && !_speaking) {
            _startRecording();
          }
        });
      }
    });
    _loadSessionsAndLatest();
  }

  @override
  void didUpdateWidget(covariant VoiceCareAiScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.activePatient?['id'] != widget.activePatient?['id'] ||
        oldWidget.api.authToken != widget.api.authToken) {
      setState(() {
        _messages.clear();
        _sessions = [];
        _activeSessionId = null;
        _activeSessionTitle = '';
        _lastHeard = '';
        _lastSpoken = '';
        _statusErr = null;
      });
      _loadSessionsAndLatest();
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

  Future<void> _loadSessionsAndLatest() async {
    final pid = widget.activePatient?['id']?.toString();
    if (!widget.api.hasServer || pid == null) return;
    try {
      final list = await widget.api.listChatSessions(pid);
      if (!mounted) return;
      setState(() => _sessions = list);
      if (list.isNotEmpty) {
        final latest = list.first;
        await _openSession(latest['id'].toString(), (latest['title'] ?? '').toString());
      }
    } catch (_) {}
  }

  Future<void> _refreshSessionsOnly() async {
    final pid = widget.activePatient?['id']?.toString();
    if (!widget.api.hasServer || pid == null) return;
    try {
      final list = await widget.api.listChatSessions(pid);
      if (mounted) setState(() => _sessions = list);
    } catch (_) {}
  }

  Future<void> _openSession(String sessionId, String title) async {
    final pid = widget.activePatient?['id']?.toString();
    if (!widget.api.hasServer || pid == null) return;
    try {
      final rows = await widget.api.getSessionMessages(pid, sessionId);
      if (!mounted) return;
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
          fromVoice: r['is_voice'] == true,
        ));
      }
      setState(() {
        _activeSessionId = sessionId;
        _activeSessionTitle = title;
        _lastHeard = '';
        _lastSpoken = '';
        _statusErr = null;
        _messages
          ..clear()
          ..addAll(loaded);
      });
      _scrollToBottom();
    } catch (_) {}
  }

  Future<void> _startNewChat() async {
    await _stopAudio();
    final pid = widget.activePatient?['id']?.toString();
    setState(() {
      _activeSessionId = null;
      _activeSessionTitle = '';
      _messages.clear();
      _lastHeard = '';
      _lastSpoken = '';
      _statusErr = null;
    });
    if (pid != null && widget.api.hasServer) {
      try {
        final ses = await widget.api.createChatSession(
          pid,
          title: widget.isBangla ? 'নতুন চ্যাট' : 'New Conversation',
        );
        if (mounted) {
          setState(() {
            _activeSessionId = ses['id']?.toString();
            _activeSessionTitle = (ses['title'] ?? '').toString();
          });
          await _refreshSessionsOnly();
        }
      } catch (_) {}
    }
  }

  Future<void> _confirmClearCurrentChat() async {
    if (_messages.isEmpty && _activeSessionId == null) return;
    final bn = widget.isBangla;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: const Color(0xFF1A0F30),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22)),
        title: Text(bn ? 'বর্তমান চ্যাট মুছে ফেলবেন?' : 'Clear Current Chat?'),
        content: Text(
          bn
              ? 'এই চ্যাটের মেসেজগুলো মুছে যাবে। আপনার অন্যান্য পুরোনো চ্যাট হিস্ট্রি নিরাপদ থাকবে।'
              : 'Messages in this conversation will be cleared. Your other saved chats in History remain safe.',
          style: const TextStyle(color: MedTrustColors.textSecondary, fontSize: 13),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(bn ? 'বাতিল' : 'Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: MedTrustColors.rose),
            onPressed: () => Navigator.pop(ctx, true),
            child: Text(bn ? 'ক্লিয়ার করুন' : 'Clear Chat'),
          ),
        ],
      ),
    );
    if (ok != true) return;

    await _stopAudio();
    final pid = widget.activePatient?['id']?.toString();
    final sid = _activeSessionId;
    if (pid != null && sid != null && widget.api.hasServer) {
      try {
        await widget.api.clearChatSession(pid, sid);
      } catch (_) {}
    }
    if (mounted) {
      setState(() {
        _messages.clear();
        _activeSessionTitle = '';
        _lastHeard = '';
        _lastSpoken = '';
        _statusErr = null;
      });
      await _refreshSessionsOnly();
    }
  }

  Future<void> _openHistorySheet() async {
    final pid = widget.activePatient?['id']?.toString();
    if (pid == null) return;
    await _refreshSessionsOnly();
    if (!mounted) return;
    final bn = widget.isBangla;

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: const Color(0xFF140B24),
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheet) => DraggableScrollableSheet(
          initialChildSize: 0.65,
          minChildSize: 0.4,
          maxChildSize: 0.9,
          expand: false,
          builder: (_, scroll) => Padding(
            padding: const EdgeInsets.fromLTRB(18, 16, 18, 22),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Center(
                  child: Container(
                    width: 42,
                    height: 4,
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.22),
                      borderRadius: BorderRadius.circular(10),
                    ),
                  ),
                ),
                const SizedBox(height: 14),
                Row(
                  children: [
                    const Icon(Icons.history_rounded, color: MedTrustColors.violetLight),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            bn ? 'আগের চ্যাট হিস্ট্রি' : 'Previous Chat History',
                            style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: Colors.white),
                          ),
                          Text(
                            '${widget.activePatient?['name'] ?? ''} • ${_sessions.length} ${bn ? "টি চ্যাট" : "chats"}',
                            style: const TextStyle(fontSize: 11, color: MedTrustColors.textMuted),
                          ),
                        ],
                      ),
                    ),
                    FilledButton.icon(
                      onPressed: () {
                        Navigator.pop(ctx);
                        _startNewChat();
                      },
                      style: FilledButton.styleFrom(
                        backgroundColor: MedTrustColors.violet,
                        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                      ),
                      icon: const Icon(Icons.add_rounded, size: 17),
                      label: Text(bn ? 'নতুন' : 'New', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800)),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Expanded(
                  child: _sessions.isEmpty
                      ? Center(
                          child: Text(
                            bn ? 'এখনো কোনো আগের চ্যাট হিস্ট্রি নেই।' : 'No saved chat history for this profile yet.',
                            style: const TextStyle(color: MedTrustColors.textSecondary, fontSize: 13),
                          ),
                        )
                      : ListView.separated(
                          controller: scroll,
                          itemCount: _sessions.length,
                          separatorBuilder: (_, __) => const SizedBox(height: 8),
                          itemBuilder: (_, i) {
                            final s = _sessions[i];
                            final sid = s['id'].toString();
                            final title = (s['title'] ?? 'Conversation').toString();
                            final preview = (s['preview'] ?? '').toString();
                            final count = s['message_count'] ?? 0;
                            final updated = (s['updated_at'] ?? '').toString();
                            final shortDate = updated.length >= 16 ? updated.substring(0, 16).replaceAll('T', ' ') : updated;
                            final isSelected = sid == _activeSessionId;

                            return InkWell(
                              borderRadius: BorderRadius.circular(18),
                              onTap: () {
                                Navigator.pop(ctx);
                                _openSession(sid, title);
                              },
                              child: Container(
                                padding: const EdgeInsets.all(13),
                                decoration: BoxDecoration(
                                  color: isSelected
                                      ? MedTrustColors.violet.withValues(alpha: 0.24)
                                      : Colors.white.withValues(alpha: 0.06),
                                  borderRadius: BorderRadius.circular(18),
                                  border: Border.all(
                                    color: isSelected ? MedTrustColors.violetLight : Colors.white.withValues(alpha: 0.10),
                                  ),
                                ),
                                child: Row(
                                  children: [
                                    Container(
                                      padding: const EdgeInsets.all(9),
                                      decoration: BoxDecoration(
                                        color: MedTrustColors.violet.withValues(alpha: 0.22),
                                        borderRadius: BorderRadius.circular(12),
                                      ),
                                      child: Icon(
                                        isSelected ? Icons.chat_rounded : Icons.chat_bubble_outline_rounded,
                                        size: 18,
                                        color: MedTrustColors.violetLight,
                                      ),
                                    ),
                                    const SizedBox(width: 10),
                                    Expanded(
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          Text(
                                            title,
                                            maxLines: 1,
                                            overflow: TextOverflow.ellipsis,
                                            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: Colors.white),
                                          ),
                                          if (preview.isNotEmpty) ...[
                                            const SizedBox(height: 2),
                                            Text(
                                              preview,
                                              maxLines: 1,
                                              overflow: TextOverflow.ellipsis,
                                              style: const TextStyle(fontSize: 11, color: MedTrustColors.textSecondary),
                                            ),
                                          ],
                                          const SizedBox(height: 3),
                                          Text(
                                            '$count ${bn ? "মেসেজ" : "msgs"}${shortDate.isNotEmpty ? " • $shortDate" : ""}',
                                            style: const TextStyle(fontSize: 10, color: MedTrustColors.textMuted),
                                          ),
                                        ],
                                      ),
                                    ),
                                    IconButton(
                                      tooltip: bn ? 'মুছুন' : 'Delete',
                                      onPressed: () async {
                                        await widget.api.deleteChatSession(pid, sid);
                                        final updatedList = await widget.api.listChatSessions(pid);
                                        if (mounted) {
                                          setState(() {
                                            _sessions = updatedList;
                                            if (_activeSessionId == sid) {
                                              _activeSessionId = null;
                                              _activeSessionTitle = '';
                                              _messages.clear();
                                            }
                                          });
                                        }
                                        if (ctx.mounted) setSheet(() {});
                                      },
                                      icon: const Icon(Icons.delete_outline_rounded, size: 19, color: MedTrustColors.rose),
                                    ),
                                  ],
                                ),
                              ),
                            );
                          },
                        ),
                ),
                if (_sessions.isNotEmpty) ...[
                  const SizedBox(height: 10),
                  OutlinedButton.icon(
                    style: OutlinedButton.styleFrom(
                      foregroundColor: MedTrustColors.rose,
                      side: BorderSide(color: MedTrustColors.rose.withValues(alpha: 0.5)),
                    ),
                    onPressed: () async {
                      final ok = await showDialog<bool>(
                        context: ctx,
                        builder: (dCtx) => AlertDialog(
                          backgroundColor: const Color(0xFF1A0F30),
                          title: Text(bn ? 'সব চ্যাট হিস্ট্রি মুছবেন?' : 'Clear All History?'),
                          content: Text(
                            bn
                                ? 'এই প্রোফাইলের সব আগের চ্যাট স্থায়ীভাবে মুছে যাবে।'
                                : 'All previous conversations for this profile will be permanently deleted.',
                            style: const TextStyle(color: MedTrustColors.textSecondary),
                          ),
                          actions: [
                            TextButton(onPressed: () => Navigator.pop(dCtx, false), child: Text(bn ? 'বাতিল' : 'Cancel')),
                            FilledButton(
                              style: FilledButton.styleFrom(backgroundColor: MedTrustColors.rose),
                              onPressed: () => Navigator.pop(dCtx, true),
                              child: Text(bn ? 'সব মুছুন' : 'Delete All'),
                            ),
                          ],
                        ),
                      );
                      if (ok == true) {
                        await widget.api.clearAllChatHistory(pid);
                        if (mounted) {
                          setState(() {
                            _sessions = [];
                            _activeSessionId = null;
                            _activeSessionTitle = '';
                            _messages.clear();
                          });
                        }
                        if (ctx.mounted) Navigator.pop(ctx);
                      }
                    },
                    icon: const Icon(Icons.delete_sweep_rounded, size: 18),
                    label: Text(bn ? 'সব চ্যাট হিস্ট্রি ক্লিয়ার করুন' : 'Clear All Chat History'),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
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
        sessionId: _activeSessionId,
      );
      final transcript = (resp['transcript'] ?? '').toString().trim();
      final replyText = (resp['reply_text'] ?? '').toString().trim();
      final b64 = (resp['audio_base64'] ?? '').toString();
      final nextSteps = List<String>.from(resp['next_steps'] as List? ?? []);
      final urgency = (resp['urgency'] ?? 'green').toString();
      final returnedSid = (resp['session_id'] ?? '').toString();
      final returnedTitle = (resp['session_title'] ?? '').toString();

      if (mounted) {
        setState(() {
          _thinking = false;
          _lastHeard = transcript;
          _lastSpoken = replyText;
          if (returnedSid.isNotEmpty) _activeSessionId = returnedSid;
          if (returnedTitle.isNotEmpty) _activeSessionTitle = returnedTitle;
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
        _refreshSessionsOnly();
        if (b64.isNotEmpty) {
          await _playBase64Mp3(b64);
        }
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _thinking = false;
          _statusErr = widget.isBangla
              ? 'ভয়েস প্রসেস করতে সমস্যা হয়েছে — অনুগ্রহ করে আবার চেষ্টা করুন।'
              : 'Could not process voice right now — please try again.';
        });
      }
    }
  }

  Future<void> _sendTextMessage([String? presetText]) async {
    final text = (presetText ?? _ctrl.text).trim();
    final pid = widget.activePatient?['id']?.toString();
    if (text.isEmpty || _thinking) return;
    if (pid == null) {
      setState(() {
        _statusErr = widget.isBangla
            ? 'টেক্সট চ্যাটের জন্য Home থেকে একটি প্রোফাইল তৈরি করুন।'
            : 'Select or create a profile in Home for saved text chat.';
      });
      return;
    }
    if (presetText == null) _ctrl.clear();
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
        sessionId: _activeSessionId,
      );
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
      final returnedSid = (resp['session_id'] ?? '').toString();
      final returnedTitle = (resp['session_title'] ?? '').toString();
      if (mounted) {
        setState(() {
          _thinking = false;
          if (returnedSid.isNotEmpty) _activeSessionId = returnedSid;
          if (returnedTitle.isNotEmpty) _activeSessionTitle = returnedTitle;
          _messages.add(_ChatEntry(
            role: 'ai',
            text: cleanReply,
            nextSteps: steps,
            urgency: urgency,
          ));
        });
        _scrollToBottom();
        _refreshSessionsOnly();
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

  Widget _buildSessionActionBar(bool bn) {
    final titleDisplay = _activeSessionTitle.isNotEmpty
        ? _activeSessionTitle
        : (bn ? 'নতুন চ্যাট' : 'New Chat');
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 2, 16, 6),
      child: Row(
        children: [
          Expanded(
            child: GestureDetector(
              onTap: _openHistorySheet,
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: 0.07),
                  borderRadius: BorderRadius.circular(18),
                  border: Border.all(color: Colors.white.withValues(alpha: 0.12)),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.history_rounded, size: 16, color: MedTrustColors.violetLight),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        titleDisplay,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Colors.white),
                      ),
                    ),
                    if (_sessions.isNotEmpty) ...[
                      const SizedBox(width: 4),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                        decoration: BoxDecoration(
                          color: MedTrustColors.violet.withValues(alpha: 0.45),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Text(
                          '${_sessions.length}',
                          style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: Colors.white),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(width: 6),
          // + New Chat button
          InkWell(
            borderRadius: BorderRadius.circular(16),
            onTap: _startNewChat,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 8),
              decoration: BoxDecoration(
                color: MedTrustColors.emerald.withValues(alpha: 0.18),
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: MedTrustColors.emerald.withValues(alpha: 0.5)),
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.add_comment_rounded, size: 15, color: MedTrustColors.emerald),
                  const SizedBox(width: 4),
                  Text(
                    bn ? 'নতুন' : 'New',
                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: MedTrustColors.emerald),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(width: 6),
          // Clear Chat button
          InkWell(
            borderRadius: BorderRadius.circular(16),
            onTap: _confirmClearCurrentChat,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              decoration: BoxDecoration(
                color: MedTrustColors.rose.withValues(alpha: 0.14),
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: MedTrustColors.rose.withValues(alpha: 0.4)),
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.cleaning_services_rounded, size: 15, color: MedTrustColors.rose),
                  const SizedBox(width: 4),
                  Text(
                    bn ? 'ক্লিয়ার' : 'Clear',
                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: MedTrustColors.rose),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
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
            IconButton(
              tooltip: bn ? 'হিস্ট্রি' : 'History',
              onPressed: _openHistorySheet,
              icon: const Icon(Icons.history_rounded, color: MedTrustColors.violetLight),
            ),
            IconButton(
              tooltip: bn ? 'নতুন চ্যাট' : 'New Chat',
              onPressed: _startNewChat,
              icon: const Icon(Icons.add_comment_rounded, color: MedTrustColors.emerald),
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
              label: Text(bn ? 'চ্যাট' : 'Chat'),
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
                      Container(
                        width: 175 + (pulse * 32),
                        height: 175 + (pulse * 32),
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: orbColor.withValues(alpha: 0.12 + pulse * 0.10),
                        ),
                      ),
                      Container(
                        width: 145 + (pulse * 18),
                        height: 145 + (pulse * 18),
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          border: Border.all(color: orbColor.withValues(alpha: 0.45), width: 1.5),
                          color: orbColor.withValues(alpha: 0.18),
                        ),
                      ),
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
        // New Chat / Clear Chat / Previous History Bar
        _buildSessionActionBar(bn),

        // Top Launch Bar for GPT/Gemini-Live style Voice Mode
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 2, 16, 8),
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
                    padding: const EdgeInsets.symmetric(vertical: 11, horizontal: 16),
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
                final suggestions = bn
                    ? [
                        (Icons.medication_outlined, 'সেকলো ২০-এর মতো বেক্সিমকোর কোন ওষুধ আছে?'),
                        (Icons.local_hospital_outlined, 'ময়মনসিংহ বিভাগে সেরা ৫ জন মেডিসিন স্পেশালিস্টের নাম বলো'),
                        (Icons.verified_user_outlined, 'আমার বর্তমান ওষুধগুলো কি একসাথে খাওয়া নিরাপদ?'),
                        (Icons.schedule_rounded, 'গ্যাস্ট্রিকের ওষুধ খাওয়ার সঠিক সময় কখন?'),
                      ]
                    : [
                        (Icons.medication_outlined, 'What is the Beximco equivalent of Seclo 20mg?'),
                        (Icons.local_hospital_outlined, 'Top 5 Medicine Specialists in Mymensingh'),
                        (Icons.verified_user_outlined, 'Are my active medicines safe to take together?'),
                        (Icons.schedule_rounded, 'When is the best time to take gastric medicine?'),
                      ];
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    GlassCard(
                      padding: const EdgeInsets.all(18),
                      child: Column(
                        children: [
                          Container(
                            width: 62,
                            height: 62,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              border: Border.all(color: MedTrustColors.violetLight.withValues(alpha: 0.65), width: 1.6),
                              boxShadow: [
                                BoxShadow(color: MedTrustColors.violet.withValues(alpha: 0.35), blurRadius: 18),
                              ],
                            ),
                            child: ClipOval(
                              child: Image.asset('assets/icon/medtrust_logo.png', fit: BoxFit.cover),
                            ),
                          ),
                          const SizedBox(height: 12),
                          Text(
                            bn ? 'MedTrust হেলথ অ্যাসিস্ট্যান্ট' : 'MedTrust Care Assistant',
                            textAlign: TextAlign.center,
                            style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: Colors.white),
                          ),
                          const SizedBox(height: 6),
                          Text(
                            bn
                                ? 'ওষুধের বিকল্প (কোম্পানি ও পাওয়ার অনুযায়ী), শহরের সেরা স্পেশালিস্ট ডাক্তার, প্রেসক্রিপশন বা রিপোর্ট — যেকোনো প্রশ্ন বাংলা বা ইংরেজিতে লিখুন অথবা সরাসরি ভয়েসে জিজ্ঞেস করুন।'
                                : 'Ask about same-generic medicine alternatives by company, top specialist doctors by city, or your prescriptions & labs — by voice or text.',
                            textAlign: TextAlign.center,
                            style: const TextStyle(color: MedTrustColors.textSecondary, fontSize: 12.5, height: 1.5),
                          ),
                          const SizedBox(height: 14),
                          _buildVoicePresetBar(),
                        ],
                      ),
                    ),
                    const SizedBox(height: 12),
                    Text(
                      bn ? 'দ্রুত জিজ্ঞেস করে দেখুন' : 'Try Asking',
                      style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w800, color: MedTrustColors.textMuted),
                    ),
                    const SizedBox(height: 8),
                    for (final item in suggestions)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: InkWell(
                          borderRadius: BorderRadius.circular(18),
                          onTap: () => _sendTextMessage(item.$2),
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                            decoration: BoxDecoration(
                              color: Colors.white.withValues(alpha: 0.06),
                              borderRadius: BorderRadius.circular(18),
                              border: Border.all(color: Colors.white.withValues(alpha: 0.12)),
                            ),
                            child: Row(
                              children: [
                                Icon(item.$1, size: 18, color: MedTrustColors.violetLight),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: Text(
                                    item.$2,
                                    style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: Colors.white),
                                  ),
                                ),
                                const Icon(Icons.arrow_forward_ios_rounded, size: 13, color: MedTrustColors.textMuted),
                              ],
                            ),
                          ),
                        ),
                      ),
                  ],
                );
              }
              final m = _messages[i];
              final isUser = m.role == 'user';
              return Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: Row(
                  mainAxisAlignment: isUser ? MainAxisAlignment.end : MainAxisAlignment.start,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (!isUser) ...[
                      Container(
                        width: 30,
                        height: 30,
                        margin: const EdgeInsets.only(right: 8, top: 2),
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          border: Border.all(color: MedTrustColors.violetLight.withValues(alpha: 0.55)),
                        ),
                        child: ClipOval(
                          child: Image.asset('assets/icon/medtrust_logo.png', fit: BoxFit.cover),
                        ),
                      ),
                    ],
                    Flexible(
                      child: Container(
                        padding: const EdgeInsets.all(14),
                        constraints: BoxConstraints(maxWidth: MediaQuery.of(ctx).size.width * 0.80),
                        decoration: BoxDecoration(
                          gradient: isUser
                              ? const LinearGradient(
                                  begin: Alignment.topLeft,
                                  end: Alignment.bottomRight,
                                  colors: [Color(0xFF7C3AED), Color(0xFF5B21B6)],
                                )
                              : null,
                          color: isUser ? null : const Color(0xFF1A1030).withValues(alpha: 0.94),
                          borderRadius: BorderRadius.only(
                            topLeft: const Radius.circular(20),
                            topRight: const Radius.circular(20),
                            bottomLeft: Radius.circular(isUser ? 20 : 6),
                            bottomRight: Radius.circular(isUser ? 6 : 20),
                          ),
                          border: Border.all(
                            color: !isUser && m.urgency == 'red'
                                ? MedTrustColors.rose.withValues(alpha: 0.70)
                                : Colors.white.withValues(alpha: isUser ? 0.22 : 0.13),
                          ),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            if (m.fromVoice)
                              Padding(
                                padding: const EdgeInsets.only(bottom: 5),
                                child: Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    Icon(
                                      Icons.graphic_eq_rounded,
                                      size: 12,
                                      color: isUser ? Colors.white70 : MedTrustColors.emerald,
                                    ),
                                    const SizedBox(width: 4),
                                    Text(
                                      bn ? 'ভয়েস' : 'Voice',
                                      style: TextStyle(
                                        fontSize: 10,
                                        fontWeight: FontWeight.w700,
                                        color: isUser ? Colors.white70 : MedTrustColors.emerald,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            SelectableText(
                              m.text,
                              style: const TextStyle(color: Colors.white, fontSize: 14, height: 1.55),
                            ),
                            if (!isUser && m.nextSteps.isNotEmpty) ...[
                              const SizedBox(height: 9),
                              Container(
                                padding: const EdgeInsets.all(10),
                                decoration: BoxDecoration(
                                  color: Colors.white.withValues(alpha: 0.05),
                                  borderRadius: BorderRadius.circular(12),
                                ),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    for (final step in m.nextSteps.take(3))
                                      Padding(
                                        padding: const EdgeInsets.only(bottom: 3),
                                        child: Text(
                                          '• $step',
                                          style: const TextStyle(fontSize: 12, color: MedTrustColors.violetLight, height: 1.4),
                                        ),
                                      ),
                                  ],
                                ),
                              ),
                            ],
                            if (!isUser) ...[
                              const SizedBox(height: 9),
                              Wrap(
                                spacing: 8,
                                children: [
                                  InkWell(
                                    borderRadius: BorderRadius.circular(14),
                                    onTap: () => _speakExistingMessage(m),
                                    child: Container(
                                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                                      decoration: BoxDecoration(
                                        color: MedTrustColors.emerald.withValues(alpha: 0.14),
                                        borderRadius: BorderRadius.circular(14),
                                        border: Border.all(color: MedTrustColors.emerald.withValues(alpha: 0.35)),
                                      ),
                                      child: Row(
                                        mainAxisSize: MainAxisSize.min,
                                        children: [
                                          Icon(
                                            _speaking ? Icons.stop_rounded : Icons.volume_up_rounded,
                                            size: 14,
                                            color: MedTrustColors.emerald,
                                          ),
                                          const SizedBox(width: 5),
                                          Text(
                                            _speaking ? (bn ? 'থামান' : 'Stop') : (bn ? 'শুনুন' : 'Listen'),
                                            style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: MedTrustColors.emerald),
                                          ),
                                        ],
                                      ),
                                    ),
                                  ),
                                  InkWell(
                                    borderRadius: BorderRadius.circular(14),
                                    onTap: () {
                                      Clipboard.setData(ClipboardData(text: m.text));
                                      ScaffoldMessenger.of(context).showSnackBar(
                                        SnackBar(
                                          duration: const Duration(seconds: 1),
                                          content: Text(bn ? 'কপি করা হয়েছে' : 'Copied to clipboard'),
                                        ),
                                      );
                                    },
                                    child: Container(
                                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                                      decoration: BoxDecoration(
                                        color: Colors.white.withValues(alpha: 0.08),
                                        borderRadius: BorderRadius.circular(14),
                                      ),
                                      child: Row(
                                        mainAxisSize: MainAxisSize.min,
                                        children: [
                                          const Icon(Icons.copy_rounded, size: 13, color: MedTrustColors.textSecondary),
                                          const SizedBox(width: 4),
                                          Text(
                                            bn ? 'কপি' : 'Copy',
                                            style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: MedTrustColors.textSecondary),
                                          ),
                                        ],
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              );
            },
          ),
        ),

        if (_thinking)
          Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                const SizedBox(width: 14, height: 14, child: CircularProgressIndicator(strokeWidth: 2, color: MedTrustColors.violetLight)),
                const SizedBox(width: 8),
                Text(
                  bn ? 'MedTrust চিন্তা করছে...' : 'MedTrust is thinking...',
                  style: const TextStyle(fontSize: 12, color: MedTrustColors.violetLight),
                ),
              ],
            ),
          ),

        // Text + Quick Voice Composer Bar (stays cleanly above floating bottom dock)
        Padding(
          padding: EdgeInsets.fromLTRB(14, 4, 14, 102 + sysBottom),
          child: Row(
            children: [
              GestureDetector(
                onTap: () {
                  if (_recording) {
                    _stopRecordingAndSend();
                  } else {
                    _startRecording();
                  }
                },
                child: Container(
                  width: 48,
                  height: 48,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    color: _recording ? MedTrustColors.rose : MedTrustColors.emerald.withValues(alpha: 0.22),
                    border: Border.all(color: _recording ? Colors.white : MedTrustColors.emerald),
                  ),
                  child: Icon(
                    _recording ? Icons.stop_rounded : Icons.mic_rounded,
                    color: _recording ? Colors.white : MedTrustColors.emerald,
                    size: 22,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: TextField(
                  controller: _ctrl,
                  onSubmitted: (_) => _sendTextMessage(),
                  decoration: InputDecoration(
                    hintText: _recording
                        ? (bn ? 'শুনছি... (0:${_recordSeconds.toString().padLeft(2, '0')})' : 'Listening... (0:${_recordSeconds.toString().padLeft(2, '0')})')
                        : (bn ? 'লিখুন অথবা মাইকে কথা বলুন...' : 'Type or tap mic to speak...'),
                    contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              IconButton.filled(
                onPressed: _thinking ? null : _sendTextMessage,
                style: IconButton.styleFrom(
                  backgroundColor: MedTrustColors.violet,
                  minimumSize: const Size(48, 48),
                ),
                icon: const Icon(Icons.send_rounded, color: Colors.white, size: 20),
              ),
            ],
          ),
        ),
      ],
    );
  }
}
