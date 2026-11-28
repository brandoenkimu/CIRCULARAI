import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api.dart';
import 'config.dart';
import 'push.dart';

/// Who is signed in, where the server is and which theme is chosen.
/// The token lives in the phone's secure storage (Keychain / Keystore), never in plain preferences.
class Session extends ChangeNotifier {
  static const _store = FlutterSecureStorage();

  late final Api api = Api(this);

  String baseUrl = Config.defaultBase;
  String? token;
  Map<String, dynamic>? user;
  ThemeMode themeMode = ThemeMode.dark;
  bool ready = false;

  /// Unread counts shown on the bottom bar badges.
  int unreadMessages = 0;
  int unreadNotifications = 0;

  bool get signedIn => token != null && user != null;
  String get role => (user?['role'] as String?) ?? '';
  String get name => (user?['name'] as String?) ?? '';
  bool get isCollector => role == 'collector';
  bool get isGenerator => role == 'generator';
  bool get isBuyer => role == 'buyer' || role == 'manufacturer';

  /// Use inside build(): the widget rebuilds when the session changes.
  static Session of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<SessionScope>()!.notifier!;

  /// Use in initState, timers and callbacks: reads the session without subscribing.
  static Session read(BuildContext context) =>
      context.getInheritedWidgetOfExactType<SessionScope>()!.notifier!;

  /// Read saved sign-in, server address and theme when the app starts.
  Future<void> load() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      baseUrl = prefs.getString('base') ?? Config.defaultBase;
      final t = prefs.getString('theme');
      themeMode = t == 'light' ? ThemeMode.light : ThemeMode.dark;
      token = await _store.read(key: 'token');
    } catch (_) {
      token = null;
    }
    if (token != null) {
      try {
        final r = await api.get('me/');
        user = r['user'] as Map<String, dynamic>;
      } on ApiException catch (e) {
        // offline: keep the token and try again later; rejected: forget it
        if (e.status == 401) {
          token = null;
          await _store.delete(key: 'token');
        }
      }
    }
    ready = true;
    notifyListeners();
    PushService.register(this);
  }

  Future<void> setBase(String url) async {
    var v = url.trim();
    if (v.isEmpty) v = Config.defaultBase;
    if (!v.startsWith('http://') && !v.startsWith('https://')) v = 'https://$v';
    baseUrl = v.replaceAll(RegExp(r'/+$'), '');
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('base', baseUrl);
    notifyListeners();
  }

  Future<void> setTheme(ThemeMode m) async {
    themeMode = m;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('theme', m == ThemeMode.light ? 'light' : 'dark');
    notifyListeners();
  }

  Future<void> _accept(Map<String, dynamic> r) async {
    token = r['token'] as String;
    user = r['user'] as Map<String, dynamic>;
    await _store.write(key: 'token', value: token);
    notifyListeners();
    PushService.register(this);
  }

  Future<void> login(String ident, String password) async {
    final r = await api.post('auth/login/', body: {
      'ident': ident,
      'password': password,
      'device': 'CircularAI app',
    });
    await _accept(r);
  }

  Future<void> signup(Map<String, dynamic> form) async {
    final r = await api.post('auth/signup/', body: {...form, 'device': 'CircularAI app'});
    await _accept(r);
  }

  Future<void> refreshUser() async {
    final r = await api.get('me/');
    user = r['user'] as Map<String, dynamic>;
    notifyListeners();
  }

  /// Update the little red counters (messages, notifications).
  Future<void> refreshCounts() async {
    if (!signedIn) return;
    try {
      final r = await api.get('dashboard/');
      unreadMessages = (r['unread_messages'] as num?)?.toInt() ?? 0;
      unreadNotifications = (r['unread_notifications'] as num?)?.toInt() ?? 0;
      notifyListeners();
    } on ApiException {
      // counters are a nicety; ignore failures
    }
  }

  Future<void> logout() async {
    await PushService.unregister(this);
    try {
      await api.post('auth/logout/');
    } on ApiException {
      // still sign out locally
    }
    await expire();
  }

  /// Forget the token (signed out, deleted account, or the server rejected it).
  Future<void> expire() async {
    token = null;
    user = null;
    unreadMessages = 0;
    unreadNotifications = 0;
    await _store.delete(key: 'token');
    notifyListeners();
  }
}

class SessionScope extends InheritedNotifier<Session> {
  const SessionScope({super.key, required Session session, required super.child})
      : super(notifier: session);
}
