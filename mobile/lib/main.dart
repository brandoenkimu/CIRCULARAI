import 'package:flutter/material.dart';

import 'core/push.dart';
import 'core/session.dart';
import 'core/theme.dart';
import 'screens/landing.dart';
import 'screens/home.dart';
import 'screens/staff/staff_shell.dart';
import 'widgets/common.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await PushService.init();
  runApp(const CircularApp());
}

class CircularApp extends StatefulWidget {
  const CircularApp({super.key});

  @override
  State<CircularApp> createState() => _CircularAppState();
}

class _CircularAppState extends State<CircularApp> {
  final Session session = Session();
  final GlobalKey<ScaffoldMessengerState> _messenger = GlobalKey<ScaffoldMessengerState>();

  @override
  void initState() {
    super.initState();
    session.load();
    // a notification that arrives while the app is open: refresh the badges and show it
    PushService.onForeground = (title, body) {
      session.refreshCounts();
      final m = _messenger.currentState;
      if (m == null) return;
      m.hideCurrentSnackBar();
      m.showSnackBar(SnackBar(content: Text(body.isEmpty ? title : '$title: $body')));
    };
  }

  @override
  Widget build(BuildContext context) {
    return SessionScope(
      session: session,
      child: ListenableBuilder(
        listenable: session,
        builder: (context, _) => MaterialApp(
          title: 'CircularAI',
          debugShowCheckedModeBanner: false,
          scaffoldMessengerKey: _messenger,
          theme: _look(session),
          home: !session.ready
              ? const _Splash()
              : (session.signedIn ? (session.isStaff ? const StaffShell() : const HomeShell()) : const LandingScreen()),
        ),
      ),
    );
  }
}

String _lastLook = '';

ThemeData _look(Session s) {
  final t = buildTheme(s.skin, s.accent);
  final key = '${s.skinId}/${s.accentId}';
  if (key != _lastLook) {
    // colours read straight from Brand need one extra repaint after a change
    if (_lastLook.isNotEmpty) {
      WidgetsBinding.instance.addPostFrameCallback((_) => repaintEverything());
    }
    _lastLook = key;
  }
  return t;
}

class _Splash extends StatelessWidget {
  const _Splash();

  @override
  Widget build(BuildContext context) => Scaffold(
        body: Center(
          child: TweenAnimationBuilder<double>(
            tween: Tween<double>(begin: 0.6, end: 1),
            duration: const Duration(milliseconds: 900),
            curve: Curves.elasticOut,
            builder: (context, v, child) => Opacity(
              opacity: v.clamp(0.0, 1.0),
              child: Transform.scale(scale: v, child: child),
            ),
            child: const Wordmark(size: 30),
          ),
        ),
      );
}
