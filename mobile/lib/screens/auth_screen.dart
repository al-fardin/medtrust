import 'package:flutter/material.dart';
import '../services/medtrust_api.dart';
import '../theme.dart';

class AuthScreen extends StatefulWidget {
  final MedTrustApiClient api;
  final bool isBangla;
  final VoidCallback onToggleLanguage;
  final String? lockedFeatureLabel;
  final VoidCallback? onClose;
  final void Function({
    required String token,
    required Map<String, dynamic> user,
    required List<Map<String, dynamic>> patients,
  }) onAuthenticated;

  const AuthScreen({
    super.key,
    required this.api,
    required this.isBangla,
    required this.onToggleLanguage,
    this.lockedFeatureLabel,
    this.onClose,
    required this.onAuthenticated,
  });

  @override
  State<AuthScreen> createState() => _AuthScreenState();
}

class _AuthScreenState extends State<AuthScreen> {
  bool _isRegister = false;
  bool _busy = false;
  bool _obscurePassword = true;
  String? _error;

  final _nameCtrl = TextEditingController();
  final _identifierCtrl = TextEditingController();
  final _passwordCtrl = TextEditingController();
  final _ageCtrl = TextEditingController(text: '28');
  String _sex = 'male';

  @override
  void dispose() {
    _nameCtrl.dispose();
    _identifierCtrl.dispose();
    _passwordCtrl.dispose();
    _ageCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    FocusScope.of(context).unfocus();
    final bn = widget.isBangla;
    final ident = _identifierCtrl.text.trim();
    final pass = _passwordCtrl.text;

    if (_isRegister && _nameCtrl.text.trim().length < 2) {
      setState(() => _error = bn ? 'অনুগ্রহ করে আপনার পূর্ণ নাম লিখুন।' : 'Please enter your full name.');
      return;
    }
    if (ident.length < 4) {
      setState(() => _error = bn ? 'সঠিক ইমেইল বা ফোন নম্বর দিন।' : 'Please enter a valid email or phone number.');
      return;
    }
    if (_isRegister && pass.length < 6) {
      setState(() => _error = bn ? 'পাসওয়ার্ড অন্তত ৬ অক্ষরের হতে হবে।' : 'Password must be at least 6 characters.');
      return;
    }
    if (!_isRegister && pass.isEmpty) {
      setState(() => _error = bn ? 'পাসওয়ার্ড দিন।' : 'Please enter your password.');
      return;
    }

    setState(() {
      _busy = true;
      _error = null;
    });

    try {
      final Map<String, dynamic> data;
      if (_isRegister) {
        data = await widget.api.registerAccount(
          fullName: _nameCtrl.text.trim(),
          identifier: ident,
          password: pass,
          age: int.tryParse(_ageCtrl.text.trim()) ?? 28,
          sex: _sex,
          preferredLanguage: bn ? 'bn' : 'en',
        );
      } else {
        data = await widget.api.loginAccount(
          identifier: ident,
          password: pass,
        );
      }

      final token = (data['token'] ?? '').toString();
      final user = Map<String, dynamic>.from(data['user'] as Map? ?? {});
      final patients = List<Map<String, dynamic>>.from(
        (data['patients'] as List? ?? []).map((e) => Map<String, dynamic>.from(e as Map)),
      );
      if (token.isEmpty) {
        throw Exception('No session token returned.');
      }
      widget.onAuthenticated(token: token, user: user, patients: patients);
    } catch (e) {
      if (mounted) {
        final raw = e.toString().replaceFirst('Exception: ', '');
        setState(() {
          _error = raw;
        });
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final bn = widget.isBangla;
    return ObsidianGlassScaffold(
      child: Scaffold(
        backgroundColor: Colors.transparent,
        body: SafeArea(
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.fromLTRB(20, 14, 20, 28),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 440),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        if (widget.onClose != null)
                          TextButton.icon(
                            onPressed: _busy ? null : widget.onClose,
                            icon: const Icon(Icons.arrow_back_rounded, size: 18, color: Colors.white),
                            label: Text(
                              bn ? 'ওষুধ যাচাইয়ে ফিরুন' : 'Back to Compare',
                              style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w700),
                            ),
                          )
                        else
                          const SizedBox.shrink(),
                        TextButton(
                          onPressed: widget.onToggleLanguage,
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                            decoration: BoxDecoration(
                              color: MedTrustColors.violet.withValues(alpha: 0.25),
                              borderRadius: BorderRadius.circular(20),
                              border: Border.all(color: MedTrustColors.violetLight.withValues(alpha: 0.45)),
                            ),
                            child: Text(
                              bn ? 'বাংলা' : 'EN',
                              style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w700),
                            ),
                          ),
                        ),
                      ],
                    ),
                    if (widget.lockedFeatureLabel != null && widget.lockedFeatureLabel!.isNotEmpty) ...[
                      const SizedBox(height: 6),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                        decoration: BoxDecoration(
                          color: MedTrustColors.amber.withValues(alpha: 0.14),
                          borderRadius: BorderRadius.circular(16),
                          border: Border.all(color: MedTrustColors.amber.withValues(alpha: 0.45)),
                        ),
                        child: Row(
                          children: [
                            const Icon(Icons.lock_outline_rounded, size: 18, color: MedTrustColors.amber),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                bn
                                    ? '${widget.lockedFeatureLabel} ব্যবহার করতে অ্যাকাউন্ট লগইন বা তৈরি করা আবশ্যক।'
                                    : 'An account is required to access ${widget.lockedFeatureLabel}.',
                                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Colors.white),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                    const SizedBox(height: 8),

                    // Brand Hero Emblem (Official Doctor Cat APC Logo)
                    Center(
                      child: Container(
                        width: 96,
                        height: 96,
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          border: Border.all(color: MedTrustColors.violetLight.withValues(alpha: 0.65), width: 2),
                          boxShadow: [
                            BoxShadow(
                              color: MedTrustColors.violet.withValues(alpha: 0.55),
                              blurRadius: 28,
                              spreadRadius: 2,
                            ),
                          ],
                        ),
                        child: ClipOval(
                          child: Image.asset(
                            'assets/icon/medtrust_logo.png',
                            fit: BoxFit.cover,
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(height: 16),
                    const Text(
                      'MedTrust',
                      textAlign: TextAlign.center,
                      style: TextStyle(fontSize: 30, fontWeight: FontWeight.w900, color: Colors.white, letterSpacing: -0.6),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      bn
                          ? 'আপনার ব্যক্তিগত মেডিকেল ভল্ট, প্রেসক্রিপশন স্ক্যানার ও ভয়েস AI'
                          : 'Your Private Medical Vault, Smart Scanner & Voice AI',
                      textAlign: TextAlign.center,
                      style: const TextStyle(fontSize: 13, color: MedTrustColors.textSecondary, height: 1.4),
                    ),
                    const SizedBox(height: 22),

                    // Auth Card
                    GlassCard(
                      padding: const EdgeInsets.all(20),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          // Sign In / Create Account Segmented Switch
                          Container(
                            padding: const EdgeInsets.all(4),
                            decoration: BoxDecoration(
                              color: Colors.black.withValues(alpha: 0.30),
                              borderRadius: BorderRadius.circular(26),
                              border: Border.all(color: Colors.white.withValues(alpha: 0.12)),
                            ),
                            child: Row(
                              children: [
                                Expanded(
                                  child: GestureDetector(
                                    onTap: _busy ? null : () => setState(() { _isRegister = false; _error = null; }),
                                    child: Container(
                                      padding: const EdgeInsets.symmetric(vertical: 11),
                                      decoration: BoxDecoration(
                                        color: !_isRegister ? MedTrustColors.violet : Colors.transparent,
                                        borderRadius: BorderRadius.circular(22),
                                      ),
                                      child: Text(
                                        bn ? 'লগইন করুন' : 'Sign In',
                                        textAlign: TextAlign.center,
                                        style: TextStyle(
                                          fontWeight: FontWeight.w800,
                                          fontSize: 13,
                                          color: !_isRegister ? Colors.white : MedTrustColors.textMuted,
                                        ),
                                      ),
                                    ),
                                  ),
                                ),
                                Expanded(
                                  child: GestureDetector(
                                    onTap: _busy ? null : () => setState(() { _isRegister = true; _error = null; }),
                                    child: Container(
                                      padding: const EdgeInsets.symmetric(vertical: 11),
                                      decoration: BoxDecoration(
                                        color: _isRegister ? MedTrustColors.violet : Colors.transparent,
                                        borderRadius: BorderRadius.circular(22),
                                      ),
                                      child: Text(
                                        bn ? 'নতুন অ্যাকাউন্ট' : 'Create Account',
                                        textAlign: TextAlign.center,
                                        style: TextStyle(
                                          fontWeight: FontWeight.w800,
                                          fontSize: 13,
                                          color: _isRegister ? Colors.white : MedTrustColors.textMuted,
                                        ),
                                      ),
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(height: 18),

                          if (_isRegister) ...[
                            TextField(
                              controller: _nameCtrl,
                              textCapitalization: TextCapitalization.words,
                              decoration: InputDecoration(
                                prefixIcon: const Icon(Icons.person_outline_rounded, size: 20),
                                hintText: bn ? 'আপনার পূর্ণ নাম' : 'Full Name',
                              ),
                            ),
                            const SizedBox(height: 12),
                          ],

                          TextField(
                            controller: _identifierCtrl,
                            keyboardType: TextInputType.emailAddress,
                            decoration: InputDecoration(
                              prefixIcon: const Icon(Icons.alternate_email_rounded, size: 20),
                              hintText: bn ? 'ইমেইল বা ফোন নম্বর' : 'Email or Phone Number',
                            ),
                          ),
                          const SizedBox(height: 12),

                          TextField(
                            controller: _passwordCtrl,
                            obscureText: _obscurePassword,
                            onSubmitted: (_) => _busy ? null : _submit(),
                            decoration: InputDecoration(
                              prefixIcon: const Icon(Icons.lock_outline_rounded, size: 20),
                              hintText: bn ? 'পাসওয়ার্ড (কমপক্ষে ৬ অক্ষর)' : 'Password (min 6 characters)',
                              suffixIcon: IconButton(
                                onPressed: () => setState(() => _obscurePassword = !_obscurePassword),
                                icon: Icon(
                                  _obscurePassword ? Icons.visibility_off_outlined : Icons.visibility_outlined,
                                  size: 19,
                                  color: MedTrustColors.textMuted,
                                ),
                              ),
                            ),
                          ),

                          if (_isRegister) ...[
                            const SizedBox(height: 12),
                            Row(
                              children: [
                                Expanded(
                                  flex: 2,
                                  child: TextField(
                                    controller: _ageCtrl,
                                    keyboardType: TextInputType.number,
                                    decoration: InputDecoration(
                                      prefixIcon: const Icon(Icons.cake_outlined, size: 18),
                                      hintText: bn ? 'বয়স' : 'Age',
                                    ),
                                  ),
                                ),
                                const SizedBox(width: 10),
                                Expanded(
                                  flex: 3,
                                  child: DropdownButtonFormField<String>(
                                    initialValue: _sex,
                                    dropdownColor: const Color(0xFF1A0F30),
                                    decoration: InputDecoration(
                                      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
                                      hintText: bn ? 'লিঙ্গ' : 'Gender',
                                    ),
                                    items: [
                                      DropdownMenuItem(value: 'male', child: Text(bn ? 'পুরুষ (Male)' : 'Male')),
                                      DropdownMenuItem(value: 'female', child: Text(bn ? 'নারী (Female)' : 'Female')),
                                      DropdownMenuItem(value: 'other', child: Text(bn ? 'অন্যান্য' : 'Other')),
                                    ],
                                    onChanged: (v) => setState(() => _sex = v ?? 'male'),
                                  ),
                                ),
                              ],
                            ),
                          ],

                          if (_error != null) ...[
                            const SizedBox(height: 14),
                            Container(
                              padding: const EdgeInsets.all(12),
                              decoration: BoxDecoration(
                                color: MedTrustColors.rose.withValues(alpha: 0.16),
                                borderRadius: BorderRadius.circular(14),
                                border: Border.all(color: MedTrustColors.rose.withValues(alpha: 0.45)),
                              ),
                              child: Row(
                                children: [
                                  const Icon(Icons.error_outline_rounded, color: MedTrustColors.rose, size: 18),
                                  const SizedBox(width: 8),
                                  Expanded(
                                    child: Text(
                                      _error!,
                                      style: const TextStyle(color: Colors.white, fontSize: 12, height: 1.35),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],

                          const SizedBox(height: 18),
                          FilledButton(
                            onPressed: _busy ? null : _submit,
                            style: FilledButton.styleFrom(
                              backgroundColor: MedTrustColors.violet,
                              foregroundColor: Colors.white,
                              minimumSize: const Size.fromHeight(52),
                              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
                            ),
                            child: _busy
                                ? const SizedBox(
                                    width: 22,
                                    height: 22,
                                    child: CircularProgressIndicator(strokeWidth: 2.4, color: Colors.white),
                                  )
                                : Text(
                                    _isRegister
                                        ? (bn ? 'অ্যাকাউন্ট তৈরি করে শুরু করুন' : 'Create Account & Continue')
                                        : (bn ? 'লগইন করুন' : 'Sign In'),
                                    style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800),
                                  ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 16),

                    Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        const Icon(Icons.verified_user_outlined, size: 15, color: MedTrustColors.emerald),
                        const SizedBox(width: 6),
                        Flexible(
                          child: Text(
                            bn
                                ? 'প্রতিটি অ্যাকাউন্টের প্রেসক্রিপশন, গ্যালারি ও চ্যাট সম্পূর্ণ আলাদা ও সুরক্ষিত।'
                                : 'Each account has strictly private profiles, document gallery & chat history.',
                            textAlign: TextAlign.center,
                            style: const TextStyle(fontSize: 11, color: MedTrustColors.textMuted),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
