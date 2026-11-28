import 'package:flutter/material.dart';

import 'core/push.dart';
import 'core/session.dart';
import 'core/theme.dart';
import 'screens/auth.dart';
import 'screens/home.dart';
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
          theme: buildTheme(Brightness.light),
          darkTheme: buildTheme(Brightness.dark),
          themeMode: session.themeMode,
          home: !session.ready
              ? const _Splash()
              : (session.signedIn ? const HomeShell() : const WelcomeScreen()),
        ),
      ),
    );
  }
}

class _Splash extends StatelessWidget {
  const _Splash();

  @override
  Widget build(BuildContext context) => const Scaffold(
        body: Center(child: Wordmark(size: 30)),
      );
}
