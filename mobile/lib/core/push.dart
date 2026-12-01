import 'dart:io';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';

import '../firebase_options.dart';
import 'api.dart';
import 'session.dart';

/// Phone push notifications through Firebase Cloud Messaging.
/// Everything here is optional: without Firebase set up the app works and simply has no push.
class PushService {
  static bool _ready = false;
  static String? _token;
  static void Function(String title, String body, String url)? onForeground;

  /// The person tapped a phone notification (app in the background).
  static void Function(String url, String title)? onOpened;

  /// A notification that started the app from closed; the app opens it once the person is signed in.
  static Map<String, String>? pendingOpen;

  /// Call once at start-up.
  static Future<void> init() async {
    try {
      final options = DefaultFirebaseOptions.currentPlatform;
      if (options == null) return; // Firebase not configured yet
      await Firebase.initializeApp(options: options);
      _ready = true;
      FirebaseMessaging.onMessage.listen((m) {
        final n = m.notification;
        if (n != null) onForeground?.call(n.title ?? '', n.body ?? '', '${m.data['url'] ?? ''}');
      });
      FirebaseMessaging.onMessageOpenedApp.listen((m) {
        onOpened?.call('${m.data['url'] ?? ''}', m.notification?.title ?? '');
      });
      final first = await FirebaseMessaging.instance.getInitialMessage();
      if (first != null) {
        pendingOpen = {'url': '${first.data['url'] ?? ''}', 'title': first.notification?.title ?? ''};
      }
    } catch (_) {
      _ready = false;
    }
  }

  /// After sign-in: ask permission, then give the server this phone's token.
  static Future<void> register(Session session) async {
    if (!_ready || !session.signedIn) return;
    try {
      final fm = FirebaseMessaging.instance;
      final perm = await fm.requestPermission();
      if (perm.authorizationStatus == AuthorizationStatus.denied) return;
      _token = await fm.getToken();
      if (_token != null) await _send(session, _token!);
      fm.onTokenRefresh.listen((t) {
        _token = t;
        if (session.signedIn) _send(session, t);
      });
    } catch (_) {
      // push is a nicety; never block the app
    }
  }

  static Future<void> _send(Session s, String token) async {
    try {
      await s.api.post('devices/', body: {'token': token, 'platform': Platform.isIOS ? 'ios' : 'android'});
    } on ApiException {
      // try again next start
    }
  }

  /// Before sign-out: stop sending this phone notifications for the account.
  static Future<void> unregister(Session session) async {
    final t = _token;
    if (!_ready || t == null) return;
    try {
      await session.api.post('devices/', body: {'token': t, 'remove': true});
    } on ApiException {
      // ignore
    }
  }
}
