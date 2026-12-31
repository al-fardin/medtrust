import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:speech_to_text/speech_to_text.dart';
import '../services/medtrust_api.dart';
import '../theme.dart';
import 'clinical_screens.dart';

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
  final List<Map<String, String>> _messages = [];

  final SpeechToText _stt = SpeechToText();
  final FlutterTts _tts = FlutterTts();

  bool _sttReady = false;
  bool _isListening = false;
  bool _isSpeaking = false;
  bool _sending = false;
  bool _autoSpeakReplies = true; // Auto-read voice replies aloud
  bool _liveVoiceMode = false; // Hands-free direct voice conversation mode
  String _liveTranscript = '';
  String _voiceStatus = '';

  late final AnimationController _pulseCtrl;

  @override
  void initState() {
    super.initState();
    _pulseCtrl = AnimationController(vsync: this, duration: const Duration(milliseconds: 1100))..repeat(reverse: true);
    _initVoiceEngines();
  }

  Future<void> _initVoiceEngines() async {
    try {
      await _tts.setSpeechRate(0.47);
      await _tts.setPitch(1.0);
      await _tts.setVolume(1.0);
      _tts.setStartHandler(() {
        if (mounted) setState(() => _isSpeaking = true);
      });
      _tts.setCompletionHandler(() {
        if (mounted) {
          setState(() => _isSpeaking = false);
          // In Live Voice Conversation Mode, seamlessly resume listening after AI finishes speaking!
          if (_liveVoiceMode && !_sending && !_isListening) {
            Future.delayed(const Duration(milliseconds: 450), () {
              if (mounted && _liveVoiceMode && !_sending && !_isSpeaking) {
                _startListening(autoSend: true);
              }
            });
          }
        }
      });
      _tts.setCancelHandler(() {
        if (mounted) setState(() => _isSpeaking = false);
      });
    } catch (_) {}
  }

  @override
  void dispose() {
    _pulseCtrl.dispose();
    _stt.stop();
    _tts.stop();
    _ctrl.dispose();
    _scrollCtrl.dispose();
    super.dispose();
  }

  String _cleanTextForSpeech(String raw) {
    return raw
        .replaceAll(RegExp(r'\*\*|\*|__|`|#+'), '')
        .replaceAll(RegExp(r'\[[^\]]+\]\([^\)]+\)'), '')
        .replaceAll(RegExp(r'^\s*[-•]\s*', multiLine: true), '')
        .replaceAll(RegExp(r'\s+'), ' ')
        .trim();
  }

  Future<void> _speakText(String text) async {
    final spoken = _cleanTextForSpeech(text);
    if (spoken.isEmpty) return;
    try {
      await _tts.stop();
      // Detect Bangla Unicode characters so Bangla replies always speak in bn-BD voice!
      final hasBangla = RegExp(r'[\u0980-\u09FF]').hasMatch(spoken);
      await _tts.setLanguage(hasBangla || widget.isBangla ? 'bn-BD' : 'en-US');
      await _tts.speak(spoken);
    } catch (_) {}
  }

  Future<void> _stopSpeaking() async {
    try {
      await _tts.stop();
    } catch (_) {}
    if (mounted) setState(() => _isSpeaking = false);
  }

  Future<void> _startListening({bool autoSend = true}) async {
    if (_sending) return;
    await _stopSpeaking();

    if (!_sttReady) {
      try {
        _sttReady = await _stt.initialize(
          onStatus: (status) {
            if (!mounted) return;
            if (status == 'done' || status == 'notListening') {
              final captured = _liveTranscript.trim();
              setState(() => _isListening = false);
              if (autoSend && captured.isNotEmpty && !_sending) {
                _liveTranscript = '';
                _ctrl.text = captured;
                _send(fromVoice: true);
              }
            }
          },
          onError: (err) {
            if (!mounted) return;
            setState(() {
              _isListening = false;
              _voiceStatus = widget.isBangla
                  ? 'মাইক্রোফোন শোনা যায়নি — আবার ট্যাপ করে বলুন'
                  : 'Could not hear audio — tap mic to speak again';
            });
          },
        );
      } catch (e) {
        if (mounted) {
          setState(() => _voiceStatus = 'Mic permission needed: $e');
        }
        return;
      }
    }

    if (!_sttReady) {
      if (mounted) {
        setState(() {
          _voiceStatus = widget.isBangla
              ? 'ফোনে Speech Recognition বা মাইক্রোফোন পারমিশন চালু নেই।'
              : 'Speech recognition or microphone permission not available on this device.';
        });
      }
      return;
    }

    setState(() {
      _isListening = true;
      _liveTranscript = '';
      _voiceStatus = widget.isBangla ? 'শুনছি... এখন বলুন' : 'Listening... speak now';
    });

    await _stt.listen(
      localeId: widget.isBangla ? 'bn_BD' : 'en_US',
      listenOptions: SpeechListenOptions(
        partialResults: true,
        cancelOnError: true,
        listenMode: ListenMode.dictation,
      ),
      pauseFor: const Duration(seconds: 3),
      listenFor: const Duration(seconds: 35),
      onResult: (res) {
        if (!mounted) return;
        setState(() {
          _liveTranscript = res.recognizedWords;
          _ctrl.text = res.recognizedWords;
        });
        if (res.finalResult && autoSend && res.recognizedWords.trim().isNotEmpty && !_sending) {
          final text = res.recognizedWords.trim();
          _liveTranscript = '';
          _stt.stop();
          setState(() => _isListening = false);
          _ctrl.text = text;
          _send(fromVoice: true);
        }
      },
    );
  }

  Future<void> _stopListeningAndSend() async {
    await _stt.stop();
    final captured = (_liveTranscript.isNotEmpty ? _liveTranscript : _ctrl.text).trim();
    setState(() {
      _isListening = false;
      _liveTranscript = '';
    });
    if (captured.isNotEmpty && !_sending) {
      _ctrl.text = captured;
      await _send(fromVoice: true);
    }
  }

  void _toggleLiveVoiceMode() {
    final next = !_liveVoiceMode;
    setState(() {
      _liveVoiceMode = next;
      _autoSpeakReplies = true;
      _voiceStatus = '';
    });
    if (next) {
      _startListening(autoSend: true);
    } else {
      _stt.stop();
      _stopSpeaking();
      setState(() => _isListening = false);
    }
  }

  void _scrollToBottom() {
    Future.delayed(const Duration(milliseconds: 120), () {
      if (_scrollCtrl.hasClients) {
        _scrollCtrl.animateTo(
          _scrollCtrl.position.maxScrollExtent,
          duration: const Duration(milliseconds: 250),
          curve: Curves.easeOut,
        );
      }
    });
  }

  Future<void> _send({bool fromVoice = false}) async {
    final text = _ctrl.text.trim();
    final pid = widget.activePatient?['id']?.toString();
    if (text.isEmpty || pid == null || _sending) return;
    _ctrl.clear();
    FocusScope.of(context).unfocus();
    setState(() {
      _messages.add({'role': 'user', 'text': text, 'voice': fromVoice ? '1' : '0'});
      _sending = true;
      _voiceStatus = widget.isBangla ? 'উত্তর তৈরি হচ্ছে...' : 'Thinking...';
    });
    _scrollToBottom();
    try {
      final resp = await widget.api.askCareAi(
        patientId: pid,
        message: text,
        language: widget.isBangla ? 'bn' : 'en',
      );
      final ans = resp['answer_markdown']?.toString() ?? resp['answer']?.toString() ?? 'Response received.';
      if (mounted) {
        setState(() {
          _messages.add({'role': 'ai', 'text': ans});
          _voiceStatus = '';
        });
        _scrollToBottom();
        if (_liveVoiceMode || (fromVoice && _autoSpeakReplies)) {
          await _speakText(ans);
        }
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _messages.add({'role': 'ai', 'text': 'Error: $e'});
          _voiceStatus = '';
        });
      }
    } finally {
      if (mounted) setState(() => _sending = false);
    }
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
                const Icon(Icons.record_voice_over_rounded, size: 40, color: MedTrustColors.violetLight),
                const SizedBox(height: 10),
                Text(
                  bn ? 'ভয়েস ও চ্যাট AI চালু করতে আগে একটি প্রোফাইল তৈরি করুন।' : 'Create a health profile first to unlock Voice & Text Care AI.',
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: MedTrustColors.textSecondary, height: 1.4),
                ),
                const SizedBox(height: 14),
                FilledButton(
                  onPressed: widget.onGoHome,
                  style: FilledButton.styleFrom(backgroundColor: MedTrustColors.violet),
                  child: Text(bn ? 'হোমে গিয়ে প্রোফাইল তৈরি করুন' : 'Go to Home & Create Profile'),
                ),
              ],
            ),
          ),
        ),
      );
    }

    return Column(
      children: [
        // Top Voice Controls Header
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
          child: Row(
            children: [
              Expanded(
                child: FilledButton.icon(
                  onPressed: _toggleLiveVoiceMode,
                  style: FilledButton.styleFrom(
                    backgroundColor: _liveVoiceMode ? MedTrustColors.rose : MedTrustColors.violet,
                    foregroundColor: Colors.white,
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
                    padding: const EdgeInsets.symmetric(vertical: 11, horizontal: 14),
                  ),
                  icon: Icon(_liveVoiceMode ? Icons.call_end_rounded : Icons.record_voice_over_rounded, size: 19),
                  label: Text(
                    _liveVoiceMode
                        ? (bn ? 'ভয়েস কল বন্ধ করুন' : 'End Voice Talk')
                        : (bn ? 'সরাসরি ভয়েসে কথা বলুন' : 'Direct Voice Talk'),
                    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w800),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              IconButton.filledTonal(
                tooltip: bn ? 'ভয়েস উত্তর চালু/বন্ধ' : 'Toggle Auto Voice Reply',
                onPressed: () {
                  setState(() => _autoSpeakReplies = !_autoSpeakReplies);
                  if (!_autoSpeakReplies) _stopSpeaking();
                },
                style: IconButton.styleFrom(
                  backgroundColor: _autoSpeakReplies
                      ? MedTrustColors.emerald.withValues(alpha: 0.22)
                      : Colors.white.withValues(alpha: 0.08),
                ),
                icon: Icon(
                  _autoSpeakReplies ? Icons.volume_up_rounded : Icons.volume_off_rounded,
                  color: _autoSpeakReplies ? MedTrustColors.emerald : MedTrustColors.textMuted,
                ),
              ),
            ],
          ),
        ),

        // Live Direct Voice Conversation Orb Panel
        if (_liveVoiceMode)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
            child: GlassCard(
              tint: (_isListening
                      ? MedTrustColors.violet
                      : _isSpeaking
                          ? MedTrustColors.emerald
                          : MedTrustColors.sky)
                  .withValues(alpha: 0.18),
              borderColor: (_isListening
                      ? MedTrustColors.violetLight
                      : _isSpeaking
                          ? MedTrustColors.emerald
                          : MedTrustColors.sky)
                  .withValues(alpha: 0.55),
              padding: const EdgeInsets.symmetric(vertical: 16, horizontal: 16),
              child: Column(
                children: [
                  AnimatedBuilder(
                    animation: _pulseCtrl,
                    builder: (_, __) {
                      final scale = (_isListening || _isSpeaking) ? 1.0 + (_pulseCtrl.value * 0.14) : 1.0;
                      return Transform.scale(
                        scale: scale,
                        child: GestureDetector(
                          onTap: () {
                            if (_isSpeaking) {
                              _stopSpeaking();
                              _startListening(autoSend: true);
                            } else if (_isListening) {
                              _stopListeningAndSend();
                            } else {
                              _startListening(autoSend: true);
                            }
                          },
                          child: Container(
                            width: 68,
                            height: 68,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              gradient: LinearGradient(
                                colors: _isSpeaking
                                    ? [MedTrustColors.emerald, const Color(0xFF059669)]
                                    : _isListening
                                        ? [MedTrustColors.violet, const Color(0xFF6D28D9)]
                                        : [MedTrustColors.sky, const Color(0xFF2563EB)],
                              ),
                              boxShadow: [
                                BoxShadow(
                                  color: (_isSpeaking ? MedTrustColors.emerald : MedTrustColors.violet)
                                      .withValues(alpha: 0.55),
                                  blurRadius: 24,
                                ),
                              ],
                            ),
                            child: Icon(
                              _isSpeaking
                                  ? Icons.graphic_eq_rounded
                                  : _isListening
                                      ? Icons.mic_rounded
                                      : Icons.mic_none_rounded,
                              color: Colors.white,
                              size: 32,
                            ),
                          ),
                        ),
                      );
                    },
                  ),
                  const SizedBox(height: 10),
                  Text(
                    _isSpeaking
                        ? (bn ? 'MedTrust AI উত্তর বলছে... (থামাতে ট্যাপ করুন)' : 'MedTrust AI is speaking... (tap to interrupt)')
                        : _sending
                            ? (bn ? 'আপনার ডেটা বিশ্লেষণ হচ্ছে...' : 'Analyzing your clinical records...')
                            : _isListening
                                ? (bn ? 'শুনছি... কথা বলুন (পাঠাতে ট্যাপ করুন)' : 'Listening... speak your question')
                                : (bn ? 'কথা বলতে মাইকে ট্যাপ করুন' : 'Tap the orb to speak'),
                    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: Colors.white),
                    textAlign: TextAlign.center,
                  ),
                  if (_liveTranscript.isNotEmpty) ...[
                    const SizedBox(height: 6),
                    Text(
                      '"$_liveTranscript"',
                      style: const TextStyle(fontSize: 12, color: MedTrustColors.violetLight, fontStyle: FontStyle.italic),
                      textAlign: TextAlign.center,
                    ),
                  ],
                ],
              ),
            ),
          ),

        if (_voiceStatus.isNotEmpty && !_liveVoiceMode)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 6),
            child: Text(_voiceStatus, style: const TextStyle(fontSize: 12, color: MedTrustColors.amber)),
          ),

        // Chat Feed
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
                        bn ? 'ভয়েস বা টেক্সটে জিজ্ঞেস করুন' : 'Speak or Type Your Health Question',
                        style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: Colors.white),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        bn
                            ? 'উপরের "সরাসরি ভয়েসে কথা বলুন" বাটনে ট্যাপ করে বাংলায় কথা বলুন — AI ভয়েসেই উত্তর দেবে! অথবা নিচের মাইক আইকনে ট্যাপ করে ভয়েস মেসেজ পাঠান।'
                            : 'Tap "Direct Voice Talk" above for hands-free voice conversation (you speak, AI replies by voice!), or tap the mic icon below to send a voice message.',
                        style: const TextStyle(color: MedTrustColors.textSecondary, fontSize: 13, height: 1.45),
                      ),
                    ],
                  ),
                );
              }
              final m = _messages[i];
              final isUser = m['role'] == 'user';
              return Align(
                alignment: isUser ? Alignment.centerRight : Alignment.centerLeft,
                child: Container(
                  margin: const EdgeInsets.only(bottom: 10),
                  padding: const EdgeInsets.all(13),
                  constraints: BoxConstraints(maxWidth: MediaQuery.of(ctx).size.width * 0.84),
                  decoration: BoxDecoration(
                    color: isUser
                        ? MedTrustColors.violet.withValues(alpha: 0.86)
                        : const Color(0xFF1A1030).withValues(alpha: 0.90),
                    borderRadius: BorderRadius.circular(18),
                    border: Border.all(color: Colors.white.withValues(alpha: 0.14)),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        m['text'] ?? '',
                        style: const TextStyle(color: Colors.white, fontSize: 13, height: 1.45),
                      ),
                      if (!isUser) ...[
                        const SizedBox(height: 8),
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            InkWell(
                              borderRadius: BorderRadius.circular(14),
                              onTap: () => _isSpeaking ? _stopSpeaking() : _speakText(m['text'] ?? ''),
                              child: Container(
                                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                                decoration: BoxDecoration(
                                  color: Colors.white.withValues(alpha: 0.10),
                                  borderRadius: BorderRadius.circular(14),
                                ),
                                child: Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    Icon(
                                      _isSpeaking ? Icons.stop_rounded : Icons.volume_up_rounded,
                                      size: 14,
                                      color: MedTrustColors.emerald,
                                    ),
                                    const SizedBox(width: 4),
                                    Text(
                                      _isSpeaking ? (bn ? 'থামান' : 'Stop') : (bn ? 'শুনুন' : 'Listen'),
                                      style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: MedTrustColors.emerald),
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
              );
            },
          ),
        ),

        // Input Bar + Voice Mic Button (safely lifted above floating bottom dock)
        Padding(
          padding: EdgeInsets.fromLTRB(14, 6, 14, 114 + sysBottom),
          child: Row(
            children: [
              IconButton.filled(
                tooltip: bn ? 'ভয়েসে বলুন' : 'Send Voice Message',
                onPressed: _sending
                    ? null
                    : () => _isListening ? _stopListeningAndSend() : _startListening(autoSend: true),
                style: IconButton.styleFrom(
                  backgroundColor: _isListening ? MedTrustColors.rose : Colors.white.withValues(alpha: 0.12),
                  minimumSize: const Size(48, 48),
                ),
                icon: Icon(
                  _isListening ? Icons.stop_rounded : Icons.mic_rounded,
                  color: Colors.white,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: TextField(
                  controller: _ctrl,
                  decoration: InputDecoration(
                    hintText: _isListening
                        ? (bn ? 'শুনছি...' : 'Listening...')
                        : (bn ? 'লিখুন বা মাইকে বলুন...' : 'Type or tap mic to speak...'),
                  ),
                  onSubmitted: (_) => _send(fromVoice: false),
                ),
              ),
              const SizedBox(width: 8),
              IconButton.filled(
                onPressed: _sending ? null : () => _send(fromVoice: false),
                style: IconButton.styleFrom(
                  backgroundColor: MedTrustColors.violet,
                  minimumSize: const Size(48, 48),
                ),
                icon: _sending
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
