import 'dart:ui';
import 'package:flutter/material.dart';

/// Obsidian-Plum VisionOS Liquid Glass Design Tokens for MedTrust Native App
class MedTrustColors {
  static const bgDeep = Color(0xFF090512);
  static const bgMid = Color(0xFF170D2C);
  static const bgPlum = Color(0xFF2B174E);

  static const violet = Color(0xFF8B5CF6);
  static const violetLight = Color(0xFFC4B5FD);
  static const sky = Color(0xFF60A5FA);
  static const emerald = Color(0xFF4ADE80);
  static const amber = Color(0xFFFBBF24);
  static const rose = Color(0xFFFB7185);

  static const textPrimary = Color(0xFFF8F5FF);
  static const textSecondary = Color(0xFFC9BDDC);
  static const textMuted = Color(0xFF9889B2);
}

ThemeData buildMedTrustTheme() {
  return ThemeData(
    useMaterial3: true,
    brightness: Brightness.dark,
    scaffoldBackgroundColor: MedTrustColors.bgDeep,
    colorScheme: const ColorScheme.dark(
      primary: MedTrustColors.violet,
      secondary: MedTrustColors.sky,
      surface: Color(0xFF160D29),
      error: MedTrustColors.rose,
    ),
    fontFamily: 'Roboto',
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.black.withValues(alpha: 0.28),
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(18),
        borderSide: BorderSide(color: Colors.white.withValues(alpha: 0.14)),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(18),
        borderSide: BorderSide(color: Colors.white.withValues(alpha: 0.14)),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(18),
        borderSide: const BorderSide(color: MedTrustColors.violet, width: 1.5),
      ),
      hintStyle: const TextStyle(color: MedTrustColors.textMuted, fontSize: 13),
    ),
  );
}

class ObsidianGlassScaffold extends StatelessWidget {
  final Widget child;
  const ObsidianGlassScaffold({super.key, required this.child});

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: const BoxDecoration(
        gradient: RadialGradient(
          center: Alignment(-0.4, -0.7),
          radius: 1.35,
          colors: [
            MedTrustColors.bgPlum,
            MedTrustColors.bgMid,
            MedTrustColors.bgDeep,
          ],
        ),
      ),
      child: child,
    );
  }
}

class GlassCard extends StatelessWidget {
  final Widget child;
  final EdgeInsetsGeometry padding;
  final Color? tint;
  final Color? borderColor;
  final double radius;

  const GlassCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(16),
    this.tint,
    this.borderColor,
    this.radius = 24,
  });

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(radius),
      child: BackdropFilter(
        filter: ImageFilter.blur(sigmaX: 18, sigmaY: 18),
        child: Container(
          padding: padding,
          decoration: BoxDecoration(
            color: tint ?? const Color(0xFF150C26).withValues(alpha: 0.62),
            borderRadius: BorderRadius.circular(radius),
            border: Border.all(
              color: borderColor ?? Colors.white.withValues(alpha: 0.13),
              width: 1,
            ),
            boxShadow: [
              BoxShadow(
                color: Colors.black.withValues(alpha: 0.28),
                blurRadius: 24,
                offset: const Offset(0, 12),
              ),
            ],
          ),
          child: child,
        ),
      ),
    );
  }
}
