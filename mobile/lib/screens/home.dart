import 'dart:async';

import 'package:flutter/material.dart';

import '../core/config.dart';
import '../core/session.dart';
import '../widgets/update_prompt.dart';
import 'chat.dart';
import 'dashboard.dart';
import 'market.dart';
import 'more.dart';
import 'orders.dart';
import 'pickups.dart';
import 'scan.dart';
import 'social.dart';

class _Tab {
  final String label;
  final IconData icon;
  final IconData selected;
  final Widget Function() page;
  final String? badge; // 'chat' shows the unread message count
  const _Tab(this.label, this.icon, this.selected, this.page, {this.badge});
}

/// The signed-in app: a bottom bar whose tabs depend on the account type.
class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> with WidgetsBindingObserver {
  int _index = 0;
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _refresh();
      offerUpdate(context);
    });
    _timer = Timer.periodic(Config.unreadPoll, (_) => _refresh());
  }

  @override
  void dispose() {
    _timer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _refresh();
  }

  void _refresh() {
    if (!mounted) return;
    final s = Session.read(context);
    s.refreshCounts();
    s.beat();
  }

  List<_Tab> _tabs(Session s) {
    final chat = _Tab('Chat', Icons.chat_bubble_outline, Icons.chat_bubble, () => const ChatTab(), badge: 'chat');
    final social = _Tab('Social', Icons.groups_outlined, Icons.groups, () => const SocialTab());
    final more = _Tab('More', Icons.menu_rounded, Icons.menu_open_rounded, () => const MoreTab());
    final home = _Tab('Home', Icons.home_outlined, Icons.home_rounded, () => DashboardTab(onGo: _go));
    if (s.isCollector) {
      return [
        home,
        _Tab('Jobs', Icons.local_shipping_outlined, Icons.local_shipping, () => const JobsTab()),
        _Tab('Route', Icons.route_outlined, Icons.route, () => const RouteTab()),
        social,
        chat,
        more,
      ];
    }
    if (s.isGenerator) {
      return [
        home,
        _Tab('Scan', Icons.center_focus_strong_outlined, Icons.center_focus_strong, () => const ScanTab()),
        _Tab('Sell', Icons.sell_outlined, Icons.sell, () => const MyListingsTab()),
        social,
        chat,
        more,
      ];
    }
    return [
      home,
      _Tab('Market', Icons.storefront_outlined, Icons.storefront, () => const MarketTab()),
      _Tab('Orders', Icons.receipt_long_outlined, Icons.receipt_long, () => const OrdersTab()),
      social,
      chat,
      more,
    ];
  }

  void _go(int i) => setState(() => _index = i);

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    final tabs = _tabs(s);
    if (_index >= tabs.length) _index = 0;
    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: IndexedStack(
          index: _index,
          children: [
            for (var i = 0; i < tabs.length; i++)
              // build a tab the first time it is opened, then keep it alive
              _LazyTab(active: _index == i, build: tabs[i].page),
          ],
        ),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: _go,
        labelBehavior: NavigationDestinationLabelBehavior.onlyShowSelected, // six tabs fit better this way
        destinations: [
          for (final t in tabs)
            NavigationDestination(
              icon: _badge(t, s, Icon(t.icon)),
              selectedIcon: _badge(t, s, Icon(t.selected)),
              label: t.label,
            ),
        ],
      ),
    );
  }

  Widget _badge(_Tab t, Session s, Widget icon) {
    final n = t.badge == 'chat'
        ? s.unreadMessages
        : (t.label == 'More' ? s.unreadNotifications : 0);
    if (n <= 0) return icon;
    return Badge(label: Text(n > 99 ? '99+' : '$n'), child: icon);
  }
}

class _LazyTab extends StatefulWidget {
  final bool active;
  final Widget Function() build;
  const _LazyTab({required this.active, required this.build});

  @override
  State<_LazyTab> createState() => _LazyTabState();
}

class _LazyTabState extends State<_LazyTab> {
  Widget? _child;

  @override
  Widget build(BuildContext context) {
    if (widget.active && _child == null) _child = widget.build();
    return _child ?? const SizedBox.shrink();
  }
}

/// Title row used at the top of each tab.
class TabHeader extends StatelessWidget {
  final String title;
  final String? subtitle;
  final Widget? trailing;
  const TabHeader(this.title, {this.subtitle, this.trailing});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 14, 20, 6),
        child: Row(children: [
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(title, style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800)),
              if (subtitle != null)
                Text(subtitle!, style: TextStyle(color: Theme.of(context).hintColor)),
            ]),
          ),
          if (trailing != null) trailing!,
        ]),
      );
}
