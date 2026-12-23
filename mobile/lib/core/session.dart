import 'dart:convert';
import 'dart:io' show Platform;
import 'dart:math';

import 'package:crypto/crypto.dart';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';

import 'api.dart';
import 'config.dart';
import 'push.dart';
import 'theme.dart';

/// Who is signed in, where the server is and which theme is chosen.
/// The token lives in the phone's secure storage (Keychain / Keystore), never in plain preferences.
class Session extends ChangeNotifier {
  static const _store = FlutterSecureStorage();

  late final Api api = Api(this);

  String baseUrl = Config.defaultBase;
  String? token;
  Map<String, dynamic>? user;
  String skinId = 'navy';
  String accentId = 'teal';
  bool ready = false;

  /// Unread counts shown on the bottom bar badges.
  int unreadMessages = 0;
  int unreadNotifications = 0;

  /// Answer of the last app/ping call: whether a newer version exists ({update, required, latest, url, notes}).
  Future<Map<String, dynamic>?>? appInfo;
  bool updateAsked = false;

  /// Tell the server this member has the app (platform + version) and ask whether an update is available.
  /// Never throws: a failed ping must not get in the way of using the app.
  void pingApp() {
    if (token == null) return;
    _lastBeat = DateTime.now();
    appInfo = () async {
      try {
        return await api.post('app/ping/', body: {
          'platform': Platform.isIOS ? 'ios' : 'android',
          'version': Config.appVersion,
        });
      } catch (_) {
        return null;
      }
    }();
  }

  DateTime? _lastBeat;

  /// Tells the server "this app is open right now". Called when the app opens, comes back to the front and on a
  /// timer, but at most once every 4 minutes so it never uses noticeable data. Never throws.
  void beat() {
    if (token == null || user == null) return;
    final now = DateTime.now();
    if (_lastBeat != null && now.difference(_lastBeat!) < const Duration(minutes: 4)) return;
    _lastBeat = now;
    () async {
      try {
        await api.post('app/ping/', body: {'platform': Platform.isIOS ? 'ios' : 'android', 'version': Config.appVersion});
      } catch (_) {}
    }();
  }

  bool get signedIn => token != null && user != null;
  String get role => (user?['role'] as String?) ?? '';
  String get name => (user?['name'] as String?) ?? '';
  static const staffRoles = {'support', 'developer', 'maintenance', 'analyst', 'hr', 'admin'};
  bool get isStaff => staffRoles.contains(role);

  /// Screens this staff member may open (sent by the server after sign-in).
  List<String> tools = [];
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
      skinId = prefs.getString('skin') ?? (t == 'light' ? 'white' : 'navy');
      accentId = prefs.getString('accent') ?? 'teal';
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
    if (user != null) pingApp();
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

  Skin get skin => skinById(skinId);
  Accent get accent => accentById(accentId);

  Future<void> setLook({String? skin, String? accent}) async {
    if (skin != null) skinId = skin;
    if (accent != null) accentId = accent;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('skin', skinId);
    await prefs.setString('accent', accentId);
    notifyListeners();
  }

  Future<void> _accept(Map<String, dynamic> r) async {
    token = r['token'] as String;
    user = r['user'] as Map<String, dynamic>;
    await _store.write(key: 'token', value: token);
    notifyListeners();
    PushService.register(this);
    updateAsked = false;
    pingApp();
  }

  Future<void> login(String ident, String password) async {
    final r = await api.post('auth/login/', body: {
      'ident': ident,
      'password': password,
      'device': 'CircularAI app',
    });
    await _accept(r);
  }

  /// Step 1 of staff sign-in: password. The server emails a 6-digit code and returns a challenge id.
  Future<Map<String, dynamic>> staffStart(String email, String password) =>
      api.post('staff/auth/login/', body: {'ident': email, 'password': password});

  Future<Map<String, dynamic>> staffResend(String challenge) =>
      api.post('staff/auth/resend/', body: {'challenge': challenge});

  /// Step 2: the emailed code. On success the staff token (valid 12 hours) is stored.
  Future<void> staffFinish(String challenge, String code) async {
    final r = await api.post('staff/auth/verify/', body: {
      'challenge': challenge,
      'code': code,
      'device': 'CircularAI staff app',
    });
    tools = ((r['tools'] as List?) ?? const []).map((e) => e.toString()).toList();
    await _accept(r);
  }

  Future<void> signup(Map<String, dynamic> form) async {
    final r = await api.post('auth/signup/', body: {...form, 'device': 'CircularAI app'});
    await _accept(r);
  }

  /// Email a password-reset link. The server answers the same whether or not the address exists.
  Future<void> forgotPassword(String email) =>
      api.post('auth/forgot/', body: {'email': email.trim()});

  /// Google / Facebook: open the provider in the phone's browser. The secret verifier stays on the phone;
  /// only its hash goes to the server, so a code intercepted on the way back is useless to anyone else.
  Future<void> socialStart(String provider) async {
    final rnd = Random.secure();
    final verifier = base64Url
        .encode(List<int>.generate(32, (_) => rnd.nextInt(256)))
        .replaceAll('=', '');
    await _store.write(key: 'social_verifier', value: verifier);
    final challenge = sha256.convert(utf8.encode(verifier)).toString();
    final uri = Uri.parse('$baseUrl/auth/app/$provider/').replace(queryParameters: {'challenge': challenge});
    final ok = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!ok) throw ApiException('Could not open your browser.');
  }

  /// The browser came back with a one-time code. Returns null when the user is now signed in,
  /// or the server reply (with a `ticket`) when it is a new person who still has to pick an account type.
  Future<Map<String, dynamic>?> socialFinish(String code) async {
    final verifier = await _store.read(key: 'social_verifier');
    if (verifier == null) throw ApiException('Sign-in expired. Please try again.');
    final r = await api.post('auth/social/exchange/', body: {'code': code, 'verifier': verifier});
    await _store.delete(key: 'social_verifier');
    if (r['token'] != null) {
      await _accept(r);
      return null;
    }
    return r;
  }

  Future<void> socialComplete(String ticket, String role, String area) async {
    final r = await api.post('auth/social/complete/',
        body: {'ticket': ticket, 'role': role, 'area': area, 'terms': true});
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
      if (isStaff) {
        // staff tokens are not accepted by the member dashboard, so count from the shared endpoints
        final n = await api.get('notifications/');
        final c = await api.get('chat/');
        unreadNotifications =
            ((n['items'] as List?) ?? const []).where((e) => (e as Map)['read'] != true).length;
        unreadMessages = ((c['items'] as List?) ?? const [])
            .fold<int>(0, (a, e) => a + (((e as Map)['unread'] as num?)?.toInt() ?? 0));
        notifyListeners();
        return;
      }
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
    tools = [];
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
