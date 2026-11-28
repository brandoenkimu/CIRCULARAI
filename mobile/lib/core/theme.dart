import 'package:flutter/material.dart';

/// Same palette as the website: deep navy panels with a teal -> blue accent.
class Brand {
  static const teal = Color(0xFF17C3B2);
  static const blue = Color(0xFF2FA4E7);
  static const ok = Color(0xFF22C55E);
  static const warn = Color(0xFFF59E0B);
  static const bad = Color(0xFFEF4444);

  static const darkBg = Color(0xFF070D1F);
  static const darkPanel = Color(0xFF0E1A38);
  static const darkPanel2 = Color(0xFF13244B);
  static const darkText = Color(0xFFE8EEFC);
  static const darkMuted = Color(0xFF93A3C7);

  static const lightBg = Color(0xFFF3F6FC);
  static const lightPanel = Color(0xFFFFFFFF);
  static const lightText = Color(0xFF0B1330);
  static const lightMuted = Color(0xFF5B6B8F);

  static const gradient = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: [teal, blue],
  );
}

ThemeData buildTheme(Brightness b) {
  final dark = b == Brightness.dark;
  final bg = dark ? Brand.darkBg : Brand.lightBg;
  final panel = dark ? Brand.darkPanel : Brand.lightPanel;
  final text = dark ? Brand.darkText : Brand.lightText;
  final muted = dark ? Brand.darkMuted : Brand.lightMuted;
  final line = dark ? const Color(0x17FFFFFF) : const Color(0x1A0B1330);

  final scheme = ColorScheme.fromSeed(
    seedColor: Brand.teal,
    brightness: b,
  ).copyWith(
    primary: Brand.teal,
    onPrimary: const Color(0xFF03140F),
    secondary: Brand.blue,
    surface: panel,
    onSurface: text,
    error: Brand.bad,
  );

  final base = ThemeData(useMaterial3: true, colorScheme: scheme, brightness: b);
  return base.copyWith(
    scaffoldBackgroundColor: bg,
    textTheme: base.textTheme.apply(bodyColor: text, displayColor: text),
    appBarTheme: AppBarTheme(
      backgroundColor: bg,
      foregroundColor: text,
      elevation: 0,
      scrolledUnderElevation: 0,
      centerTitle: false,
      titleTextStyle: TextStyle(color: text, fontSize: 20, fontWeight: FontWeight.w700),
    ),
    cardTheme: CardThemeData(
      color: panel,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(18),
        side: BorderSide(color: line),
      ),
    ),
    dividerTheme: DividerThemeData(color: line, space: 1),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: dark ? Brand.darkPanel2 : const Color(0xFFEAF0FA),
      labelStyle: TextStyle(color: muted),
      hintStyle: TextStyle(color: muted),
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: BorderSide.none,
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: const BorderSide(color: Brand.teal, width: 1.5),
      ),
      errorBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: const BorderSide(color: Brand.bad),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: panel,
      indicatorColor: Brand.teal.withOpacity(0.18),
      labelTextStyle: WidgetStateProperty.all(
        TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: muted),
      ),
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: dark ? Brand.darkPanel2 : Brand.lightText,
      contentTextStyle: const TextStyle(color: Colors.white),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
    ),
    chipTheme: base.chipTheme.copyWith(
      side: BorderSide(color: line),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
    ),
  );
}

/// Muted text colour that follows the theme.
Color mutedOf(BuildContext context) =>
    Theme.of(context).brightness == Brightness.dark ? Brand.darkMuted : Brand.lightMuted;

Color lineOf(BuildContext context) => Theme.of(context).brightness == Brightness.dark
    ? const Color(0x17FFFFFF)
    : const Color(0x1A0B1330);
