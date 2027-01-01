import 'dart:async';
import 'package:flutter/material.dart';
import '../theme.dart';

class MedTrustSplashScreen extends StatefulWidget {
  final VoidCallback onFinished;
  const MedTrustSplashScreen({super.key, required this.onFinished});

  @override
  State<MedTrustSplashScreen> createState() => _MedTrustSplashScreenState();
}

class _MedTrustSplashScreenState extends State<MedTrustSplashScreen> with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl;
  late final Animation<double> _logoScale;
  late final Animation<double> _logoOpacity;
  late final Animation<double> _poweredOpacity;
  late final Animation<Offset> _poweredSlide;
  Timer? _doneTimer;

  @override
  void initState() {
    super.initState();
    _ctrl = AnimationController(vsync: this, duration: const Duration(milliseconds: 2200));

    // Phase 1 (0.0s - 1.0s): Smooth Doctor Cat APC logo + MedTrust title entrance
    _logoOpacity = CurvedAnimation(
      parent: _ctrl,
      curve: const Interval(0.0, 0.42, curve: Curves.easeOut),
    );
    _logoScale = Tween<double>(begin: 0.78, end: 1.0).animate(
      CurvedAnimation(parent: _ctrl, curve: const Interval(0.0, 0.48, curve: Curves.easeOutBack)),
    );

    // Phase 2 (1.0s - 1.75s): "Powered by APC" sleek reveal
    _poweredOpacity = CurvedAnimation(
      parent: _ctrl,
      curve: const Interval(0.45, 0.80, curve: Curves.easeOut),
    );
    _poweredSlide = Tween<Offset>(begin: const Offset(0, 0.35), end: Offset.zero).animate(
      CurvedAnimation(parent: _ctrl, curve: const Interval(0.45, 0.82, curve: Curves.easeOutCubic)),
    );

    _ctrl.forward();
    // Total splash duration ~2.7 seconds (crisp, memorable, never slow)
    _doneTimer = Timer(const Duration(milliseconds: 2700), () {
      if (mounted) widget.onFinished();
    });
  }

  @override
  void dispose() {
    _doneTimer?.cancel();
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ObsidianGlassScaffold(
      child: Scaffold(
        backgroundColor: Colors.transparent,
        body: SafeArea(
          child: Center(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 28),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  const Spacer(flex: 3),
                  FadeTransition(
                    opacity: _logoOpacity,
                    child: ScaleTransition(
                      scale: _logoScale,
                      child: Column(
                        children: [
                          Container(
                            width: 132,
                            height: 132,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              border: Border.all(
                                color: MedTrustColors.violetLight.withValues(alpha: 0.75),
                                width: 2.2,
                              ),
                              boxShadow: [
                                BoxShadow(
                                  color: MedTrustColors.violet.withValues(alpha: 0.58),
                                  blurRadius: 42,
                                  spreadRadius: 6,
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
                          const SizedBox(height: 22),
                          const Text(
                            'MedTrust',
                            style: TextStyle(
                              fontSize: 32,
                              fontWeight: FontWeight.w900,
                              color: Colors.white,
                              letterSpacing: -0.6,
                            ),
                          ),
                          const SizedBox(height: 6),
                          const Text(
                            'Smart Healthcare & Medication Companion',
                            textAlign: TextAlign.center,
                            style: TextStyle(
                              fontSize: 12.5,
                              color: MedTrustColors.textSecondary,
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const Spacer(flex: 3),
                  FadeTransition(
                    opacity: _poweredOpacity,
                    child: SlideTransition(
                      position: _poweredSlide,
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 10),
                        decoration: BoxDecoration(
                          color: Colors.white.withValues(alpha: 0.07),
                          borderRadius: BorderRadius.circular(24),
                          border: Border.all(color: MedTrustColors.violetLight.withValues(alpha: 0.30)),
                        ),
                        child: const Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(Icons.verified_rounded, size: 15, color: MedTrustColors.emerald),
                                SizedBox(width: 6),
                                Text(
                                  'Powered by APC',
                                  style: TextStyle(
                                    fontSize: 13.5,
                                    fontWeight: FontWeight.w800,
                                    letterSpacing: 0.5,
                                    color: Colors.white,
                                  ),
                                ),
                              ],
                            ),
                            SizedBox(height: 2),
                            Text(
                              'Anirban Public Welfare Council',
                              style: TextStyle(
                                fontSize: 10.5,
                                color: MedTrustColors.violetLight,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(height: 28),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
