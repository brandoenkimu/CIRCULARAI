/// Where the app finds the CircularAI server.
///
/// Android emulator -> your computer:   http://10.0.2.2:8000
/// Real phone on the same Wi-Fi:        http://<your computer's LAN IP>:8000
/// Live site:                           https://<your-app>.vercel.app
///
/// You can also change it inside the app (Sign in screen -> Server, or More -> Settings).
/// Or build with:  flutter run --dart-define=API_BASE=https://your-app.vercel.app
class Config {
  static const String defaultBase = String.fromEnvironment(
    'API_BASE',
    defaultValue: 'http://10.0.2.2:8000',
  );

  /// This build's version. Keep it equal to `version:` in pubspec.yaml (the part before the +).
  /// The server compares it with the newest version to offer an update, and shows it on the member list.
  static const String appVersion = '1.0.0';

  /// How often open chats and payments ask the server for news.
  static const Duration chatPoll = Duration(seconds: 3);
  static const Duration payPoll = Duration(seconds: 3);
  static const Duration unreadPoll = Duration(seconds: 20);
}

/// Logo shared with the website (same drawing). CUT is replaced by the background colour.
const String logoSvg =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#17c3b2"/><stop offset="1" stop-color="#2fa4e7"/></linearGradient></defs><g fill="none" stroke="url(#g)" stroke-width="8" stroke-linecap="round"><path d="M16.77 44.27 A46 46 0 0 1 103.23 44.27"/><path d="M16.77 44.27 A46 46 0 0 1 103.23 44.27" transform="rotate(180 60 60)"/></g><g fill="url(#g)"><polygon points="106.65,53.67 110.75,41.53 95.71,47.01"/><polygon points="106.65,53.67 110.75,41.53 95.71,47.01" transform="rotate(180 60 60)"/></g><path d="M42 80 C36 55 52 34 82 33 C84 62 68 82 42 80Z" fill="url(#g)"/><g stroke="CUT" stroke-width="2.4" stroke-linecap="round" fill="none"><path d="M42 80 L74 40"/><path d="M52 68 L52 56M60 58 L72 58M66 50 L66 44"/></g></svg>';
