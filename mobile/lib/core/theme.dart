import 'package:flutter/material.dart';

/// A background style (the website calls these "skins").
class Skin {
  final String id;
  final String name;
  final bool dark;
  final Color bg;
  final Color panel;
  final Color panel2;
  final Color text;
  final Color muted;
  const Skin(this.id, this.name, this.dark, this.bg, this.panel, this.panel2, this.text, this.muted);
}

/// A highlight colour pair (the website calls these "accents").
class Accent {
  final String id;
  final String name;
  final Color a;
  final Color b;
  const Accent(this.id, this.name, this.a, this.b);
}

const List<Skin> kSkins = [
  Skin('navy', 'Navy', true, Color(0xFF070D1F), Color(0xFF0E1A38), Color(0xFF13244B), Color(0xFFE8EEFC), Color(0xFF93A3C7)),
  Skin('midnight', 'Midnight', true, Color(0xFF04060C), Color(0xFF0A0F1C), Color(0xFF111A2E), Color(0xFFE6EBF7), Color(0xFF8A97B5)),
  Skin('emerald', 'Emerald', true, Color(0xFF04130F), Color(0xFF0A2019), Color(0xFF103127), Color(0xFFE5F6EF), Color(0xFF8DB5A5)),
  Skin('purple', 'Purple', true, Color(0xFF0D0820), Color(0xFF170F34), Color(0xFF221749), Color(0xFFEEE8FD), Color(0xFFA698CC)),
  Skin('crimson', 'Crimson', true, Color(0xFF14070B), Color(0xFF220E15), Color(0xFF33141F), Color(0xFFFBE9EC), Color(0xFFC9969F)),
  Skin('carbon', 'Carbon', true, Color(0xFF0A0A0B), Color(0xFF151517), Color(0xFF202024), Color(0xFFEDEDEF), Color(0xFF9A9AA3)),
  Skin('white', 'White', false, Color(0xFFF3F6FC), Color(0xFFFFFFFF), Color(0xFFEAF0FA), Color(0xFF0B1330), Color(0xFF5B6B8F)),
];

const List<Accent> kAccents = [
  Accent('teal', 'Teal', Color(0xFF17C3B2), Color(0xFF2FA4E7)),
  Accent('gold', 'Gold', Color(0xFFF5B83D), Color(0xFFF08A24)),
  Accent('blue', 'Blue', Color(0xFF3B82F6), Color(0xFF22D3EE)),
  Accent('green', 'Green', Color(0xFF22C55E), Color(0xFF84CC16)),
  Accent('purple', 'Purple', Color(0xFF8B5CF6), Color(0xFFD946EF)),
  Accent('red', 'Red', Color(0xFFEF4444), Color(0xFFF97316)),
  Accent('orange', 'Orange', Color(0xFFF97316), Color(0xFFFACC15)),
  Accent('pink', 'Pink', Color(0xFFEC4899), Color(0xFFA855F7)),
];

Skin skinById(String? id) => kSkins.firstWhere((s) => s.id == id, orElse: () => kSkins.first);
Accent accentById(String? id) => kAccents.firstWhere((a) => a.id == id, orElse: () => kAccents.first);

/// Colours used everywhere in the app. The accent and the skin can be changed at run time
/// (More -> Settings -> Appearance), so these are variables, not constants.
class Brand {
  // accent (changes with the chosen accent)
  static Color teal = kAccents.first.a;
  static Color blue = kAccents.first.b;

  // fixed status colours
  static const ok = Color(0xFF22C55E);
  static const warn = Color(0xFFF59E0B);
  static const bad = Color(0xFFEF4444);

  // current skin
  static Skin skin = kSkins.first;

  static LinearGradient get gradient => LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [teal, blue],
      );

  /// Text colour that is readable on top of the accent.
  static Color get onAccent =>
      teal.computeLuminance() > 0.35 ? const Color(0xFF06130F) : Colors.white;

  static void apply(Skin s, Accent a) {
    skin = s;
    teal = a.a;
    blue = a.b;
  }
}

ThemeData buildTheme(Skin skin, Accent accent) {
  Brand.apply(skin, accent);
  final dark = skin.dark;
  final b = dark ? Brightness.dark : Brightness.light;
  final line = dark ? const Color(0x17FFFFFF) : const Color(0x1A0B1330);

  final scheme = ColorScheme.fromSeed(seedColor: accent.a, brightness: b).copyWith(
    primary: accent.a,
    onPrimary: Brand.onAccent,
    secondary: accent.b,
    surface: skin.panel,
    onSurface: skin.text,
    error: Brand.bad,
  );

  final base = ThemeData(useMaterial3: true, colorScheme: scheme, brightness: b);
  return base.copyWith(
    scaffoldBackgroundColor: skin.bg,
    textTheme: base.textTheme.apply(bodyColor: skin.text, displayColor: skin.text),
    appBarTheme: AppBarTheme(
      backgroundColor: skin.bg,
      foregroundColor: skin.text,
      elevation: 0,
      scrolledUnderElevation: 0,
      centerTitle: false,
      titleTextStyle: TextStyle(color: skin.text, fontSize: 20, fontWeight: FontWeight.w800),
    ),
    cardTheme: CardThemeData(
      color: skin.panel,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
        side: BorderSide(color: line),
      ),
    ),
    dividerTheme: DividerThemeData(color: line, space: 1),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: skin.panel2,
      labelStyle: TextStyle(color: skin.muted),
      hintStyle: TextStyle(color: skin.muted),
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: BorderSide.none,
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: BorderSide(color: accent.a, width: 1.5),
      ),
      errorBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: const BorderSide(color: Brand.bad),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: skin.panel,
      indicatorColor: accent.a.withOpacity(0.18),
      height: 68,
      labelTextStyle: WidgetStateProperty.all(
        TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: skin.muted),
      ),
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: dark ? skin.panel2 : skin.text,
      contentTextStyle: const TextStyle(color: Colors.white),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
    ),
    chipTheme: base.chipTheme.copyWith(
      side: BorderSide(color: line),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
    ),
    pageTransitionsTheme: const PageTransitionsTheme(builders: {
      TargetPlatform.android: ZoomPageTransitionsBuilder(),
      TargetPlatform.iOS: CupertinoPageTransitionsBuilder(),
    }),
  );
}

/// Muted text colour that follows the skin.
Color mutedOf(BuildContext context) => Brand.skin.muted;

Color lineOf(BuildContext context) =>
    Brand.skin.dark ? const Color(0x17FFFFFF) : const Color(0x1A0B1330);

/// Re-run build() on every widget so colours read from [Brand] are refreshed without losing screens.
void repaintEverything() {
  void visit(Element e) {
    e.markNeedsBuild();
    e.visitChildren(visit);
  }

  final root = WidgetsBinding.instance.rootElement;
  if (root != null) visit(root);
}
