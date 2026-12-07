import 'dart:async';

import 'package:app_links/app_links.dart';
import 'package:flutter/material.dart';

import 'core/api.dart' show ApiException;
import 'core/links.dart';
import 'core/push.dart';
import 'core/session.dart';
import 'core/theme.dart';
import 'screens/auth.dart' show SocialOnboardScreen;
import 'screens/landing.dart';
import 'screens/more.dart' show NotificationsScreen;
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
  final GlobalKey<NavigatorState> _nav = GlobalKey<NavigatorState>();
  StreamSubscription<Uri>? _links;
  String _lastCode = '';

  @override
  void initState() {
    super.initState();
    session.load();
    // a notification that arrives while the app is open: refresh the badges and show a small banner
    // (like a chat app) with a button that opens the page it is about
    PushService.onForeground = (title, body, url) {
      session.refreshCounts();
      final m = _messenger.currentState;
      if (m == null) return;
      final kind = kindOf(url);
      m.hideCurrentSnackBar();
      m.showSnackBar(SnackBar(
        behavior: SnackBarBehavior.floating,
        duration: const Duration(seconds: 5),
        content: Row(children: [
          Icon(kindIcon(kind), color: kindColor(kind)),
          const SizedBox(width: 12),
          Expanded(
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(title, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w800)),
              if (body.isNotEmpty) Text(body, maxLines: 2, overflow: TextOverflow.ellipsis),
            ]),
          ),
        ]),
        action: url.isEmpty ? null : SnackBarAction(label: 'OPEN', onPressed: () => _open(url, title)),
      ));
    };
    // tapped from the phone's notification shade
    PushService.onOpened = _open;
    session.addListener(_openPending);
    // Google / Facebook sign-in comes back as circularai://auth?code=...
    _links = AppLinks().uriLinkStream.listen(_onLink);
  }

  Future<void> _onLink(Uri uri) async {
    if (uri.scheme != 'circularai' || uri.host != 'auth') return;
    final m = _messenger.currentState;
    final error = uri.queryParameters['error'];
    final code = uri.queryParameters['code'];
    if (error != null && error.isNotEmpty) {
      m?.showSnackBar(SnackBar(content: Text(error)));
      return;
    }
    if (code == null || code == _lastCode) return;
    _lastCode = code;
    for (var i = 0; i < 100 && !session.ready; i++) {
      await Future<void>.delayed(const Duration(milliseconds: 100));
    }
    try {
      final pending = await session.socialFinish(code);
      final nav = _nav.currentState;
      if (pending == null) {
        nav?.popUntil((r) => r.isFirst);
      } else {
        final p = Map<String, dynamic>.from(pending['pending'] as Map);
        nav?.push(MaterialPageRoute(
          builder: (_) => SocialOnboardScreen(
            ticket: pending['ticket'] as String,
            name: p['name'] as String? ?? '',
            email: p['email'] as String? ?? '',
          ),
        ));
      }
    } on ApiException catch (e) {
      m?.showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  /// Go to the page a notification points to; a plain update opens the notification list.
  void _open(String url, String title) {
    final ctx = _nav.currentContext;
    if (ctx == null || !session.signedIn) return;
    if (url.isEmpty || !openLink(ctx, url: url, title: title)) {
      Navigator.of(ctx).push(MaterialPageRoute(builder: (_) => const NotificationsScreen()));
    }
  }

  void _openPending() {
    final p = PushService.pendingOpen;
    if (p == null || !session.ready || !session.signedIn) return;
    PushService.pendingOpen = null;
    WidgetsBinding.instance.addPostFrameCallback((_) => _open(p['url'] ?? '', p['title'] ?? ''));
  }

  @override
  void dispose() {
    _links?.cancel();
    session.removeListener(_openPending);
    super.dispose();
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
          navigatorKey: _nav,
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
