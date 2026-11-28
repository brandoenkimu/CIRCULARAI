import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';

import '../core/api.dart';
import '../core/config.dart';
import '../core/format.dart';
import '../core/theme.dart';

/// '#rrggbb' for an SVG string.
String hexOf(Color c) {
  final v = c.value & 0xFFFFFF;
  return '#${v.toRadixString(16).padLeft(6, '0')}';
}

/// The CircularAI mark, drawn from the same SVG as the website.
class Logo extends StatelessWidget {
  final double size;
  const Logo({this.size = 40});

  @override
  Widget build(BuildContext context) {
    return SvgPicture.string(
      logoSvg
          .replaceAll('CUT', hexOf(Brand.skin.bg))
          .replaceAll('#17c3b2', hexOf(Brand.teal))
          .replaceAll('#2fa4e7', hexOf(Brand.blue)),
      width: size,
      height: size,
    );
  }
}

class Wordmark extends StatelessWidget {
  final double size;
  const Wordmark({this.size = 22});

  @override
  Widget build(BuildContext context) {
    return Row(mainAxisSize: MainAxisSize.min, children: [
      Logo(size: size + 10),
      const SizedBox(width: 8),
      Text.rich(TextSpan(children: [
        TextSpan(text: 'Circular', style: TextStyle(fontSize: size, fontWeight: FontWeight.w800)),
        TextSpan(
          text: 'AI',
          style: TextStyle(fontSize: size, fontWeight: FontWeight.w800, color: Brand.teal),
        ),
      ])),
    ]);
  }
}

void toast(BuildContext context, String message, {bool error = false}) {
  final m = ScaffoldMessenger.of(context);
  m.hideCurrentSnackBar();
  m.showSnackBar(SnackBar(
    content: Row(children: [
      Icon(error ? Icons.error_outline : Icons.check_circle_outline,
          color: error ? Brand.bad : Brand.ok, size: 20),
      const SizedBox(width: 10),
      Expanded(child: Text(message)),
    ]),
  ));
}

/// Main call-to-action button with the brand gradient and a built-in busy state.
class GradientButton extends StatelessWidget {
  final String label;
  final VoidCallback? onPressed;
  final bool busy;
  final IconData? icon;
  const GradientButton({required this.label, this.onPressed, this.busy = false, this.icon});

  @override
  Widget build(BuildContext context) {
    final enabled = onPressed != null && !busy;
    return Opacity(
      opacity: enabled || busy ? 1 : 0.5,
      child: Container(
        height: 52,
        decoration: BoxDecoration(
          gradient: Brand.gradient,
          borderRadius: BorderRadius.circular(16),
          boxShadow: [BoxShadow(color: Brand.teal.withOpacity(0.25), blurRadius: 18, offset: const Offset(0, 8))],
        ),
        child: Material(
          color: Colors.transparent,
          child: InkWell(
            borderRadius: BorderRadius.circular(16),
            onTap: enabled ? onPressed : null,
            child: Center(
              child: busy
                  ? const SizedBox(
                      width: 22,
                      height: 22,
                      child: CircularProgressIndicator(strokeWidth: 2.5, color: Color(0xFF03140F)),
                    )
                  : Row(mainAxisSize: MainAxisSize.min, children: [
                      if (icon != null) ...[Icon(icon, color: const Color(0xFF03140F), size: 20), const SizedBox(width: 8)],
                      Text(label,
                          style: const TextStyle(
                              color: Color(0xFF03140F), fontSize: 16, fontWeight: FontWeight.w800)),
                    ]),
            ),
          ),
        ),
      ),
    );
  }
}

class Pill extends StatelessWidget {
  final String text;
  final Color? color;
  const Pill(this.text, {this.color});

  @override
  Widget build(BuildContext context) {
    final c = color ?? Brand.teal;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(color: c.withOpacity(0.14), borderRadius: BorderRadius.circular(20)),
      child: Text(text, style: TextStyle(color: c, fontSize: 12, fontWeight: FontWeight.w700)),
    );
  }
}

Color statusColor(String s) {
  switch (s) {
    case 'open':
    case 'paid':
    case 'success':
    case 'delivered':
    case 'solved':
      return Brand.ok;
    case 'pending':
    case 'requested':
    case 'reserved':
    case 'owed':
    case 'scheduled':
      return Brand.warn;
    case 'failed':
    case 'cancelled':
      return Brand.bad;
    default:
      return Brand.blue;
  }
}

class StatusPill extends StatelessWidget {
  final String status;
  const StatusPill(this.status);

  @override
  Widget build(BuildContext context) => Pill(statusLabel(status), color: statusColor(status));
}

class Section extends StatelessWidget {
  final String title;
  final Widget? trailing;
  const Section(this.title, {this.trailing});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(4, 22, 4, 10),
        child: Row(children: [
          Expanded(child: Text(title, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800))),
          if (trailing != null) trailing!,
        ]),
      );
}

class EmptyState extends StatelessWidget {
  final IconData icon;
  final String title;
  final String? text;
  final Widget? action;
  const EmptyState({required this.icon, required this.title, this.text, this.action});

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Container(
              width: 72,
              height: 72,
              decoration: BoxDecoration(color: Brand.teal.withOpacity(0.12), shape: BoxShape.circle),
              child: Icon(icon, color: Brand.teal, size: 34),
            ),
            const SizedBox(height: 16),
            Text(title, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800), textAlign: TextAlign.center),
            if (text != null) ...[
              const SizedBox(height: 6),
              Text(text!, style: TextStyle(color: mutedOf(context)), textAlign: TextAlign.center),
            ],
            if (action != null) ...[const SizedBox(height: 18), action!],
          ]),
        ),
      );
}

class ErrorView extends StatelessWidget {
  final String message;
  final VoidCallback onRetry;
  const ErrorView({required this.message, required this.onRetry});

  @override
  Widget build(BuildContext context) => EmptyState(
        icon: Icons.cloud_off_rounded,
        title: 'Could not load',
        text: message,
        action: OutlinedButton.icon(
          onPressed: onRetry,
          icon: const Icon(Icons.refresh),
          label: const Text('Try again'),
        ),
      );
}

/// Loads data once, shows a spinner, an error with Retry, and supports pull-to-refresh.
class Loader extends StatefulWidget {
  final Future<Map<String, dynamic>> Function() load;
  final Widget Function(BuildContext context, Map<String, dynamic> data, Future<void> Function() reload) builder;
  final Duration? every; // optional silent refresh
  const Loader({super.key, required this.load, required this.builder, this.every});

  @override
  State<Loader> createState() => _LoaderState();
}

class _LoaderState extends State<Loader> {
  Map<String, dynamic>? _data;
  String? _error;
  bool _busy = true;

  @override
  void initState() {
    super.initState();
    _fetch();
    if (widget.every != null) _tick();
  }

  Future<void> _tick() async {
    while (mounted) {
      await Future<void>.delayed(widget.every!);
      if (!mounted) return;
      await _fetch(silent: true);
    }
  }

  Future<void> _fetch({bool silent = false}) async {
    if (!silent && mounted) setState(() => _busy = true);
    try {
      final d = await widget.load();
      if (!mounted) return;
      setState(() {
        _data = d;
        _error = null;
        _busy = false;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      if (silent && _data != null) return;
      setState(() {
        _error = e.message;
        _busy = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_busy && _data == null) return const Center(child: CircularProgressIndicator());
    if (_data == null) return ErrorView(message: _error ?? 'Unknown error', onRetry: _fetch);
    return RefreshIndicator(
      color: Brand.teal,
      onRefresh: () => _fetch(silent: true),
      child: widget.builder(context, _data!, () => _fetch(silent: true)),
    );
  }
}

/// A rounded panel used everywhere for list rows.
class Panel extends StatelessWidget {
  final Widget child;
  final EdgeInsetsGeometry padding;
  final VoidCallback? onTap;
  const Panel({required this.child, this.padding = const EdgeInsets.all(16), this.onTap});

  @override
  Widget build(BuildContext context) => Card(
        clipBehavior: Clip.antiAlias,
        child: InkWell(onTap: onTap, child: Padding(padding: padding, child: child)),
      );
}

class StatTile extends StatelessWidget {
  final IconData icon;
  final String value;
  final String label;
  final VoidCallback? onTap;
  const StatTile({required this.icon, required this.value, required this.label, this.onTap});

  @override
  Widget build(BuildContext context) => Panel(
        onTap: onTap,
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(icon, color: Brand.teal),
          const SizedBox(height: 10),
          Text(value, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
          const SizedBox(height: 2),
          Text(label, style: TextStyle(color: mutedOf(context), fontSize: 13)),
        ]),
      );
}

class KeyValue extends StatelessWidget {
  final String k;
  final String v;
  final bool bold;
  const KeyValue(this.k, this.v, {this.bold = false});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 5),
        child: Row(children: [
          Expanded(child: Text(k, style: TextStyle(color: mutedOf(context)))),
          Text(v, style: TextStyle(fontWeight: bold ? FontWeight.w800 : FontWeight.w600)),
        ]),
      );
}

/// Photo from the server, with a tidy placeholder when there is none or it fails to load.
class NetImage extends StatelessWidget {
  final String? url;
  final double? height;
  final double radius;
  const NetImage(this.url, {this.height, this.radius = 14});

  @override
  Widget build(BuildContext context) {
    final placeholder = Container(
      height: height,
      decoration: BoxDecoration(
        color: Brand.teal.withOpacity(0.10),
        borderRadius: BorderRadius.circular(radius),
      ),
      child:  Center(child: Icon(Icons.recycling, color: Brand.teal, size: 36)),
    );
    if (url == null || url!.isEmpty) return placeholder;
    return ClipRRect(
      borderRadius: BorderRadius.circular(radius),
      child: Image.network(
        url!,
        height: height,
        width: double.infinity,
        fit: BoxFit.cover,
        errorBuilder: (_, __, ___) => placeholder,
        loadingBuilder: (c, child, p) => p == null ? child : SizedBox(height: height, child: const Center(child: CircularProgressIndicator(strokeWidth: 2))),
      ),
    );
  }
}

/// Run an API call with a busy state and a toast on failure.
Future<T?> guard<T>(BuildContext context, Future<T> Function() run) async {
  try {
    return await run();
  } on ApiException catch (e) {
    if (context.mounted) toast(context, e.message, error: true);
    return null;
  }
}

/// Initials in a circle (chat lists).
class Avatar extends StatelessWidget {
  final String name;
  final bool online;
  final double size;
  const Avatar(this.name, {this.online = false, this.size = 46});

  @override
  Widget build(BuildContext context) {
    final parts = name.trim().split(RegExp(r'\s+'));
    final initials = parts.isEmpty || parts.first.isEmpty
        ? '?'
        : (parts.first[0] + (parts.length > 1 ? parts.last[0] : '')).toUpperCase();
    return Stack(clipBehavior: Clip.none, children: [
      Container(
        width: size,
        height: size,
        alignment: Alignment.center,
        decoration:  BoxDecoration(gradient: Brand.gradient, shape: BoxShape.circle),
        child: Text(initials,
            style: TextStyle(color: const Color(0xFF03140F), fontWeight: FontWeight.w800, fontSize: size * 0.36)),
      ),
      if (online)
        Positioned(
          right: -1,
          bottom: -1,
          child: Container(
            width: size * 0.3,
            height: size * 0.3,
            decoration: BoxDecoration(
              color: Brand.ok,
              shape: BoxShape.circle,
              border: Border.all(color: Theme.of(context).scaffoldBackgroundColor, width: 2),
            ),
          ),
        ),
    ]);
  }
}

/// Fades and slides its child in; [index] staggers a list of items.
class FadeSlide extends StatelessWidget {
  final Widget child;
  final int index;
  const FadeSlide({super.key, required this.child, this.index = 0});

  @override
  Widget build(BuildContext context) {
    final step = index > 8 ? 8 : index;
    return TweenAnimationBuilder<double>(
      tween: Tween<double>(begin: 0, end: 1),
      duration: Duration(milliseconds: 380 + 70 * step),
      curve: Curves.easeOutCubic,
      child: child,
      builder: (context, v, c) => Opacity(
        opacity: v,
        child: Transform.translate(offset: Offset(0, 18 * (1 - v)), child: c),
      ),
    );
  }
}

/// A photo banner with a dark gradient and text on top, used at the top of the home tabs.
class PhotoBanner extends StatelessWidget {
  final String asset;
  final String title;
  final String subtitle;
  final Widget? footer;
  const PhotoBanner({super.key, required this.asset, required this.title, required this.subtitle, this.footer});

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(26),
      child: SizedBox(
        height: footer == null ? 150 : 178,
        child: Stack(fit: StackFit.expand, children: [
          Image.asset(asset, fit: BoxFit.cover, errorBuilder: (_, __, ___) => Container(color: Brand.skin.panel2)),
          const DecoratedBox(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [Color(0x33050A18), Color(0xEE050A18)],
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(18),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.end, children: [
              Text(title, style: const TextStyle(color: Colors.white, fontSize: 26, fontWeight: FontWeight.w900)),
              const SizedBox(height: 2),
              Text(subtitle, style: const TextStyle(color: Color(0xFFD5DEF3), fontSize: 14)),
              if (footer != null) ...[const SizedBox(height: 10), footer!],
            ]),
          ),
        ]),
      ),
    );
  }
}
