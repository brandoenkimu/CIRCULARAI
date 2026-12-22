import 'package:flutter/material.dart';

import '../core/api.dart';
import '../core/format.dart';
import '../core/links.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/appearance.dart';
import '../widgets/common.dart';
import '../widgets/profile_header.dart';
import 'auth.dart';
import 'chat.dart';
import 'extras.dart';
import 'firms.dart';
import 'home.dart';
import 'market.dart';
import 'orders.dart';
import 'pickups.dart';

/// "More" tab: profile card and links to everything else.
class MoreTab extends StatelessWidget {
  const MoreTab({super.key});

  void _push(BuildContext c, Widget w) => Navigator.of(c).push(MaterialPageRoute(builder: (_) => w));

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Column(children: [
      const TabHeader('Profile'),
      Expanded(
        child: ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 28), children: [
          GestureDetector(
            onTap: () => _push(context, const ProfileScreen()),
            child: ProfileHeader(
              badges: [
                HeaderBadge(Icons.place_outlined, '${s.user?['area'] ?? 'Kenya'}'),
                HeaderBadge(s.user?['email_verified'] == true ? Icons.verified : Icons.mail_outline,
                    s.user?['email_verified'] == true ? 'Email confirmed' : 'Confirm email'),
              ],
              trailing: Icon(Icons.edit_outlined, color: Brand.onAccent),
            ),
          ),
          const Section('My activity'),
          _Item(Icons.account_balance_wallet_outlined, 'Wallet', 'Earnings, payouts and fees', () => _push(context, const WalletScreen())),
          _Item(Icons.notifications_none, 'Notifications', 'Orders, pickups and messages', () async {
            await Navigator.of(context).push(MaterialPageRoute(builder: (_) => const NotificationsScreen()));
            if (context.mounted) Session.of(context).refreshCounts();
          }, badge: s.unreadNotifications),
          const Section('Explore'),
          _Item(Icons.storefront_outlined, 'Marketplace', 'Browse recovered material', () => _push(context, const MarketScreen())),
          _Item(Icons.shopping_bag_outlined, 'Shop', 'Products from verified firms', () => _push(context, const ShopScreen())),
          if (s.isGenerator) _Item(Icons.local_shipping_outlined, 'My pickups', 'Track your collections', () => _push(context, const PickupsScreen())),
          if (s.isGenerator || s.isCollector) _Item(Icons.receipt_long_outlined, 'Orders', 'Sales of your material', () => _push(context, const OrdersScreen())),
          if (s.isBuyer) _Item(Icons.inventory_2_outlined, 'Product orders', 'Things you bought from firms', () => _push(context, const ProductOrdersScreen())),
          _Item(Icons.factory_outlined, 'Firms', 'Verified manufacturers near you', () => _push(context, const FirmsScreen())),
          if (s.role == 'manufacturer') _Item(Icons.business_outlined, 'My firm', 'Products, range and incoming orders', () => _push(context, const MyFirmScreen())),
          _Item(Icons.eco_outlined, 'My impact', 'Waste diverted and your certificate', () => _push(context, const ImpactScreen())),
          const Section('Help'),
          _Item(Icons.help_outline, 'Help centre', 'Answers to common questions', () => _push(context, const HelpScreen())),
          _Item(Icons.rate_review_outlined, 'Usability survey', 'Tell us how the app feels', () => _push(context, const SurveyScreen())),
          _Item(Icons.support_agent, 'Help and support', 'Open a ticket and chat with us', () => _push(context, const SupportScreen())),
          const Section('Preferences'),
          _Item(Icons.palette_outlined, 'Appearance', 'Background and accent colour', () {
            showModalBottomSheet<void>(
              context: context,
              showDragHandle: true,
              isScrollControlled: true,
              builder: (_) => const SafeArea(
                child: Padding(padding: EdgeInsets.fromLTRB(20, 0, 20, 24), child: AppearancePicker()),
              ),
            );
          }),
          _Item(Icons.settings_outlined, 'Settings', 'Theme, server, password, privacy', () => _push(context, const SettingsScreen())),
          const SizedBox(height: 10),
          OutlinedButton.icon(
            style: OutlinedButton.styleFrom(
              foregroundColor: Brand.bad,
              minimumSize: const Size.fromHeight(50),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
            ),
            onPressed: () async {
              final ok = await showDialog<bool>(
                context: context,
                builder: (ctx) => AlertDialog(
                  title: const Text('Sign out?'),
                  actions: [
                    TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Stay')),
                    FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Sign out')),
                  ],
                ),
              );
              if (ok == true) await s.logout();
            },
            icon: const Icon(Icons.logout),
            label: const Text('Sign out'),
          ),
        ]),
      ),
    ]);
  }
}

class _Item extends StatelessWidget {
  final IconData icon;
  final String title;
  final String text;
  final VoidCallback onTap;
  final int badge;
  const _Item(this.icon, this.title, this.text, this.onTap, {this.badge = 0});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: Panel(
          onTap: onTap,
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
          child: Row(children: [
            Container(
              width: 42,
              height: 42,
              decoration: BoxDecoration(color: Brand.teal.withOpacity(0.14), borderRadius: BorderRadius.circular(12)),
              child: Icon(icon, color: Brand.teal),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(title, style: const TextStyle(fontWeight: FontWeight.w700)),
                Text(text, style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
              ]),
            ),
            if (badge > 0) Badge(label: Text('$badge')),
            const SizedBox(width: 6),
            Icon(Icons.chevron_right, color: mutedOf(context)),
          ]),
        ),
      );
}

// ------------------------------------------------------------------------ wallet
class WalletScreen extends StatelessWidget {
  const WalletScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Wallet')),
      body: SafeArea(
        child: Loader(
          load: () => s.api.get('wallet/'),
          builder: (context, d, reload) {
            final bal = d['balance'] as Map<String, dynamic>;
            final items = ((d['items'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
            final tariff = d['tariff'] as Map<String, dynamic>;
            return ListView(padding: const EdgeInsets.all(16), children: [
              Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(gradient: Brand.gradient, borderRadius: BorderRadius.circular(22)),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  const Text('Owed to you', style: TextStyle(color: Color(0xCC03140F), fontWeight: FontWeight.w600)),
                  const SizedBox(height: 4),
                  Text(kes(bal['owed'] as num),
                      style: const TextStyle(color: Color(0xFF03140F), fontSize: 34, fontWeight: FontWeight.w900)),
                  const SizedBox(height: 10),
                  Text('Paid out so far: ${kes(bal['paid'] as num)}',
                      style: const TextStyle(color: Color(0xCC03140F))),
                ]),
              ),
              const SizedBox(height: 10),
              Text(
                'Payouts are sent to your M-Pesa number by the platform. Platform fee ${(d['fee_percent'] as num).toStringAsFixed(0)}%. '
                'Collection tariff: KES ${tariff['BASE']} + ${tariff['PER_KG']}/kg + ${tariff['PER_KM']}/km.',
                style: TextStyle(color: mutedOf(context), fontSize: 12.5),
              ),
              const Section('Activity'),
              if (items.isEmpty)
                const EmptyState(icon: Icons.account_balance_wallet_outlined, title: 'No activity yet'),
              for (final t in items)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Panel(
                    padding: const EdgeInsets.all(14),
                    child: Row(children: [
                      Expanded(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(t['kind_label'] as String, style: const TextStyle(fontWeight: FontWeight.w700)),
                          Text(
                            [shortTime(t['created'] as String?), if ((t['reference'] as String).isNotEmpty) t['reference']].join(' · '),
                            style: TextStyle(color: mutedOf(context), fontSize: 12.5),
                          ),
                        ]),
                      ),
                      Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                        Text(kes(t['amount'] as num), style: const TextStyle(fontWeight: FontWeight.w800)),
                        const SizedBox(height: 4),
                        StatusPill(t['status'] as String),
                      ]),
                    ]),
                  ),
                ),
            ]);
          },
        ),
      ),
    );
  }
}

// ------------------------------------------------------------------ notifications
class NotificationsScreen extends StatefulWidget {
  const NotificationsScreen({super.key});

  @override
  State<NotificationsScreen> createState() => _NotificationsScreenState();
}

class _NotificationsScreenState extends State<NotificationsScreen> {
  int _key = 0;
  String _filter = 'all'; // all, unread, or a kind such as error / report / signup

  static const _labels = {
    'error': 'Errors',
    'report': 'Reports',
    'signup': 'Sign-ups',
    'message': 'Messages',
    'order': 'Orders',
    'pickup': 'Pickups',
    'payment': 'Payments',
    'social': 'Social',
    'ticket': 'Tickets',
    'dispute': 'Disputes',
  };

  String _day(String? iso) {
    final d = DateTime.tryParse(iso ?? '')?.toLocal();
    if (d == null) return '';
    final now = DateTime.now();
    final t = DateTime(now.year, now.month, now.day);
    final that = DateTime(d.year, d.month, d.day);
    final diff = t.difference(that).inDays;
    if (diff == 0) return 'Today';
    if (diff == 1) return 'Yesterday';
    return shortTime(iso);
  }

  Future<void> _open(Map<String, dynamic> n) async {
    final s = Session.of(context);
    final url = (n['url'] as String?) ?? '';
    final kind = (n['kind'] as String?) ?? kindOf(url);
    if (n['read'] != true) {
      setState(() => n['read'] = true);
      try {
        await s.api.post('notifications/read/', body: {'id': n['id']});
        s.refreshCounts();
      } on ApiException {
        // the dot comes back on the next refresh; opening still works
      }
    }
    if (!mounted) return;
    final went = url.isNotEmpty && openLink(context, url: url, title: (n['title'] as String?) ?? '');
    if (!went) _showDetail(n, kind);
  }

  void _showDetail(Map<String, dynamic> n, String kind) {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (ctx) => Padding(
        padding: const EdgeInsets.fromLTRB(22, 4, 22, 28),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            CircleAvatar(radius: 22, backgroundColor: kindColor(kind).withOpacity(.18), child: Icon(kindIcon(kind), color: kindColor(kind))),
            const SizedBox(width: 12),
            Expanded(child: Text(kind == 'system' ? 'Platform update' : 'Notification', style: TextStyle(color: mutedOf(ctx), fontWeight: FontWeight.w700))),
            Text(dateTime(n['created'] as String?), style: TextStyle(color: mutedOf(ctx), fontSize: 12)),
          ]),
          const SizedBox(height: 14),
          Text(n['title'] as String, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w900)),
          const SizedBox(height: 8),
          Text(n['body'] as String, style: const TextStyle(fontSize: 15, height: 1.45)),
        ]),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Notifications'),
        actions: [
          TextButton(
            onPressed: () async {
              final r = await guard(context, () => s.api.post('notifications/read/'));
              if (r != null && context.mounted) {
                s.refreshCounts();
                setState(() => _key++);
                toast(context, 'All marked as read.');
              }
            },
            child: const Text('Mark all read'),
          ),
        ],
      ),
      body: SafeArea(
        child: Loader(
          key: ValueKey(_key),
          every: const Duration(seconds: 20),
          load: () => s.api.get('notifications/'),
          builder: (context, d, reload) {
            final all = ((d['items'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
            if (all.isEmpty) {
              return ListView(physics: const AlwaysScrollableScrollPhysics(), children: const [
                SizedBox(height: 80),
                EmptyState(icon: Icons.notifications_none, title: 'Nothing new', text: 'Messages, orders, pickups and platform updates show up here.'),
              ]);
            }
            String kindFor(Map<String, dynamic> n) => (n['kind'] as String?) ?? kindOf((n['url'] as String?) ?? '');
            final counts = <String, int>{};
            var unread = 0;
            for (final n in all) {
              counts[kindFor(n)] = (counts[kindFor(n)] ?? 0) + 1;
              if (n['read'] != true) unread++;
            }
            final filter = (_filter == 'all' || _filter == 'unread' || counts.containsKey(_filter)) ? _filter : 'all';
            final items = all.where((n) => filter == 'all' || (filter == 'unread' ? n['read'] != true : kindFor(n) == filter)).toList();
            final chips = <MapEntry<String, String>>[
              const MapEntry('all', 'All'),
              MapEntry('unread', 'Unread $unread'),
              for (final e in _labels.entries)
                if ((counts[e.key] ?? 0) > 0) MapEntry(e.key, '${e.value} ${counts[e.key]}'),
            ];
            final rows = <Widget>[
              SizedBox(
                height: 52,
                child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.fromLTRB(16, 10, 16, 6), children: [
                  for (final c in chips)
                    Padding(
                      padding: const EdgeInsets.only(right: 8),
                      child: ChoiceChip(label: Text(c.value), selected: filter == c.key, onSelected: (_) => setState(() => _filter = c.key)),
                    ),
                ]),
              ),
              if (items.isEmpty)
                const Padding(
                  padding: EdgeInsets.only(top: 60),
                  child: EmptyState(icon: Icons.filter_list_off, title: 'Nothing in this filter'),
                ),
            ];
            String last = '';
            for (final n in items) {
              final day = _day(n['created'] as String?);
              if (day != last) {
                last = day;
                rows.add(Padding(
                  padding: const EdgeInsets.fromLTRB(20, 14, 20, 6),
                  child: Text(day.toUpperCase(), style: TextStyle(color: mutedOf(context), fontSize: 11, fontWeight: FontWeight.w800, letterSpacing: 1)),
                ));
              }
              rows.add(_NoteRow(n: n, onTap: () => _open(n)));
            }
            return ListView(physics: const AlwaysScrollableScrollPhysics(), padding: const EdgeInsets.only(bottom: 24), children: rows);
          },
        ),
      ),
    );
  }
}

/// One row, laid out like a chat list: round icon, title and time on one line, preview below, green dot when unread.
class _NoteRow extends StatelessWidget {
  final Map<String, dynamic> n;
  final VoidCallback onTap;
  const _NoteRow({required this.n, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final url = (n['url'] as String?) ?? '';
    final kind = (n['kind'] as String?) ?? kindOf(url);
    final unread = n['read'] != true;
    final color = kindColor(kind);
    return InkWell(
      onTap: onTap,
      child: Container(
        color: unread ? color.withOpacity(.07) : null,
        padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          CircleAvatar(radius: 24, backgroundColor: color.withOpacity(.18), child: Icon(kindIcon(kind), color: color, size: 24)),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                Expanded(
                  child: Text(n['title'] as String,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 15.5, fontWeight: unread ? FontWeight.w900 : FontWeight.w700)),
                ),
                const SizedBox(width: 8),
                Text(shortTime(n['created'] as String?),
                    style: TextStyle(fontSize: 11.5, color: unread ? const Color(0xFF25D366) : mutedOf(context), fontWeight: unread ? FontWeight.w800 : FontWeight.w500)),
              ]),
              const SizedBox(height: 2),
              Row(children: [
                if (kind == 'system')
                  Container(
                    margin: const EdgeInsets.only(right: 6),
                    padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 1),
                    decoration: BoxDecoration(color: const Color(0xFFF5B300), borderRadius: BorderRadius.circular(99)),
                    child: const Text('UPDATE', style: TextStyle(color: Colors.black, fontSize: 9.5, fontWeight: FontWeight.w900, letterSpacing: .5)),
                  ),
                Expanded(
                  child: Text((n['body'] as String?)?.isNotEmpty == true ? n['body'] as String : kindAction(kind),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(color: unread ? null : mutedOf(context), height: 1.3)),
                ),
                if (unread)
                  Container(
                    margin: const EdgeInsets.only(left: 8),
                    width: 11,
                    height: 11,
                    decoration: const BoxDecoration(color: Color(0xFF25D366), shape: BoxShape.circle),
                  ),
              ]),
              if (url.isNotEmpty && kind != 'system')
                Padding(
                  padding: const EdgeInsets.only(top: 3),
                  child: Text('${kindAction(kind)}  ›', style: TextStyle(color: Brand.teal, fontSize: 12, fontWeight: FontWeight.w700)),
                ),
            ]),
          ),
        ]),
      ),
    );
  }
}

// -------------------------------------------------------------------------- shop
class ShopScreen extends StatelessWidget {
  const ShopScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Shop')),
      body: SafeArea(
        child: Loader(
          load: () => s.api.get('products/'),
          builder: (context, d, reload) {
            final items = ((d['items'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
            if (items.isEmpty) {
              return ListView(children: const [
                SizedBox(height: 80),
                EmptyState(icon: Icons.shopping_bag_outlined, title: 'No products yet', text: 'Verified firms will list products made from recycled material.'),
              ]);
            }
            return GridView.builder(
              padding: const EdgeInsets.all(16),
              gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                crossAxisCount: 2,
                mainAxisSpacing: 12,
                crossAxisSpacing: 12,
                childAspectRatio: 0.78,
              ),
              itemCount: items.length,
              itemBuilder: (context, i) {
                final p = items[i];
                return Panel(
                  padding: EdgeInsets.zero,
                  onTap: () => Navigator.of(context)
                      .push(MaterialPageRoute(builder: (_) => ProductScreen(product: p))),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Expanded(child: NetImage(p['photo'] as String?, radius: 0)),
                    Padding(
                      padding: const EdgeInsets.all(12),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text(p['name'] as String, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w800)),
                        Text((p['firm'] as Map<String, dynamic>)['name'] as String,
                            maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(color: mutedOf(context), fontSize: 12)),
                        const SizedBox(height: 4),
                        Text(kes(p['price'] as num), style:  TextStyle(fontWeight: FontWeight.w800, color: Brand.teal)),
                      ]),
                    ),
                  ]),
                );
              },
            );
          },
        ),
      ),
    );
  }
}

class ProductScreen extends StatefulWidget {
  final Map<String, dynamic> product;
  const ProductScreen({required this.product});

  @override
  State<ProductScreen> createState() => _ProductScreenState();
}

class _ProductScreenState extends State<ProductScreen> {
  int _qty = 1;
  bool _deliver = false;
  bool _busy = false;

  Future<void> _order({bool far = false}) async {
    final s = Session.of(context);
    final p = widget.product;
    setState(() => _busy = true);
    try {
      final r = await s.api.post('products/${p['id']}/buy/', body: {'qty': _qty, 'deliver': _deliver, 'far': far});
      if (!mounted) return;
      Navigator.of(context).pushReplacement(
          MaterialPageRoute(builder: (_) => ProductOrderScreen(order: r['order'] as Map<String, dynamic>)));
    } on ApiException catch (e) {
      if (!mounted) return;
      if (e.code == 'far') {
        final go = await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: const Text('Far from this firm'),
            content: Text(e.message),
            actions: [
              TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
              FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Order anyway')),
            ],
          ),
        );
        if (go == true && mounted) await _order(far: true);
      } else {
        toast(context, e.message, error: true);
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final p = widget.product;
    final stock = p['stock'] as int;
    final firm = p['firm'] as Map<String, dynamic>;
    return Scaffold(
      appBar: AppBar(title: Text(p['name'] as String)),
      body: SafeArea(
        child: ListView(padding: const EdgeInsets.all(16), children: [
          NetImage(p['photo'] as String?, height: 220),
          const SizedBox(height: 14),
          Text(p['name'] as String, style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800)),
          Text('${firm['name']} · ${firm['area']}', style: TextStyle(color: mutedOf(context))),
          const SizedBox(height: 8),
          if ((p['about'] as String).isNotEmpty) Text(p['about'] as String),
          const SizedBox(height: 14),
          Text(kes(p['price'] as num), style:  TextStyle(fontSize: 26, fontWeight: FontWeight.w900, color: Brand.teal)),
          Text('$stock in stock', style: TextStyle(color: mutedOf(context))),
          const SizedBox(height: 14),
          if (stock > 0)
            Panel(
              child: Column(children: [
                Row(children: [
                  const Text('Quantity', style: TextStyle(fontWeight: FontWeight.w700)),
                  const Spacer(),
                  IconButton(onPressed: _qty > 1 ? () => setState(() => _qty--) : null, icon: const Icon(Icons.remove_circle_outline)),
                  Text('$_qty', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
                  IconButton(onPressed: _qty < stock ? () => setState(() => _qty++) : null, icon: const Icon(Icons.add_circle_outline)),
                ]),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Deliver to me'),
                  subtitle: const Text('A collector brings it for a small fee'),
                  value: _deliver,
                  onChanged: (v) => setState(() => _deliver = v),
                ),
              ]),
            ),
          const SizedBox(height: 16),
          GradientButton(
            label: stock > 0 ? 'Order ${kes((p['price'] as num) * _qty)}' : 'Out of stock',
            busy: _busy,
            onPressed: stock > 0 ? _order : null,
          ),
        ]),
      ),
    );
  }
}

// ----------------------------------------------------------------------- support
class SupportScreen extends StatefulWidget {
  const SupportScreen({super.key});

  @override
  State<SupportScreen> createState() => _SupportScreenState();
}

class _SupportScreenState extends State<SupportScreen> {
  final _subject = TextEditingController();
  bool _busy = false;
  int _key = 0;

  @override
  void dispose() {
    _subject.dispose();
    super.dispose();
  }

  Future<void> _open() async {
    final s = Session.of(context);
    setState(() => _busy = true);
    final r = await guard(context, () => s.api.post('tickets/', body: {'subject': _subject.text.trim()}));
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) {
      _subject.clear();
      setState(() => _key++);
      toast(context, 'Ticket opened. An agent will reply in chat.');
      final cid = r['conversation'];
      if (cid is int) {
        Navigator.of(context).push(MaterialPageRoute(builder: (_) => ChatRoomScreen(id: cid, name: 'Support')));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Help and support')),
      body: SafeArea(
        child: ListView(padding: const EdgeInsets.all(16), children: [
          Panel(
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              const Text('What do you need help with?', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 16)),
              const SizedBox(height: 10),
              TextField(
                controller: _subject,
                maxLength: 120,
                decoration: const InputDecoration(hintText: 'For example: my pickup is late'),
              ),
              const SizedBox(height: 6),
              GradientButton(label: 'Open a ticket', busy: _busy, onPressed: _open),
            ]),
          ),
          const Section('Your tickets'),
          SizedBox(
            height: 320,
            child: Loader(
              key: ValueKey(_key),
              load: () => s.api.get('tickets/'),
              builder: (context, d, reload) {
                final items = ((d['items'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
                if (items.isEmpty) {
                  return ListView(children: const [
                    EmptyState(icon: Icons.support_agent, title: 'No tickets', text: 'Open one above and we will reply in chat.'),
                  ]);
                }
                return ListView.separated(
                  itemCount: items.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 10),
                  itemBuilder: (_, i) => Panel(
                    child: Row(children: [
                      Expanded(child: Text('#${items[i]['id']} ${items[i]['subject']}', style: const TextStyle(fontWeight: FontWeight.w700))),
                      StatusPill(items[i]['status'] as String),
                    ]),
                  ),
                );
              },
            ),
          ),
        ]),
      ),
    );
  }
}

// ----------------------------------------------------------------------- profile
class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key});

  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  late final TextEditingController _name;
  late final TextEditingController _phone;
  late String _area;
  late bool _sms;
  late bool _wa;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    final u = Session.read(context).user ?? <String, dynamic>{};
    _name = TextEditingController(text: u['name'] as String? ?? '');
    _phone = TextEditingController(text: u['phone'] as String? ?? '');
    _area = u['area'] as String? ?? kAreas.first;
    if (!kAreas.contains(_area)) _area = kAreas.first;
    _sms = u['sms_alerts'] as bool? ?? true;
    _wa = u['whatsapp_alerts'] as bool? ?? false;
  }

  @override
  void dispose() {
    _name.dispose();
    _phone.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final s = Session.of(context);
    setState(() => _busy = true);
    final r = await guard(context, () => s.api.patch('me/', body: {
          'name': _name.text.trim(),
          'phone': _phone.text.trim(),
          'area': _area,
          'sms_alerts': _sms,
          'whatsapp_alerts': _wa,
        }));
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) {
      await s.refreshUser();
      if (mounted) toast(context, 'Profile saved.');
    }
  }

  @override
  Widget build(BuildContext context) {
    final u = Session.of(context).user ?? <String, dynamic>{};
    return Scaffold(
      appBar: AppBar(title: const Text('Profile')),
      body: SafeArea(
        child: ListView(padding: const EdgeInsets.all(16), children: [
          ProfileHeader(badges: [
            HeaderBadge(u['email_verified'] == true ? Icons.verified : Icons.mail_outline,
                u['email_verified'] == true ? 'Email confirmed' : 'Email not confirmed'),
          ]),
          const SizedBox(height: 20),
          TextField(controller: _name, textCapitalization: TextCapitalization.words, decoration: const InputDecoration(labelText: 'Full name')),
          const SizedBox(height: 12),
          TextField(controller: _phone, keyboardType: TextInputType.phone, decoration: const InputDecoration(labelText: 'Phone (M-Pesa number)')),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            value: _area,
            decoration: const InputDecoration(labelText: 'Area'),
            items: [for (final a in kAreas) DropdownMenuItem(value: a, child: Text(a))],
            onChanged: (v) => setState(() => _area = v ?? _area),
          ),
          SwitchListTile(contentPadding: EdgeInsets.zero, title: const Text('SMS alerts'), value: _sms, onChanged: (v) => setState(() => _sms = v)),
          SwitchListTile(contentPadding: EdgeInsets.zero, title: const Text('WhatsApp alerts'), value: _wa, onChanged: (v) => setState(() => _wa = v)),
          const SizedBox(height: 10),
          GradientButton(label: 'Save changes', busy: _busy, onPressed: _save),
        ]),
      ),
    );
  }
}

// ---------------------------------------------------------------------- settings
class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key});

  Future<void> _password(BuildContext context) async {
    final s = Session.of(context);
    final cur = TextEditingController();
    final next = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Change password'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(controller: cur, obscureText: true, decoration: const InputDecoration(labelText: 'Current password')),
          const SizedBox(height: 10),
          TextField(controller: next, obscureText: true, decoration: const InputDecoration(labelText: 'New password')),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Change')),
        ],
      ),
    );
    if (ok == true && context.mounted) {
      final r = await guard(context, () => s.api.post('auth/password/', body: {'current': cur.text, 'new': next.text}));
      if (r != null && context.mounted) toast(context, 'Password changed. Other phones were signed out.');
    }
    cur.dispose();
    next.dispose();
  }

  Future<void> _delete(BuildContext context) async {
    final s = Session.of(context);
    final pw = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete your account?'),
        content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('Your personal details are removed. Money records are kept without your name, as the law requires. '
              'You cannot delete while money is still owed to you.'),
          const SizedBox(height: 12),
          TextField(controller: pw, obscureText: true, decoration: const InputDecoration(labelText: 'Enter your password')),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Brand.bad),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (ok == true && context.mounted) {
      final r = await guard(context, () => s.api.post('me/delete/', body: {'password': pw.text}));
      if (r != null) await s.expire();
    }
    pw.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Settings')),
      body: SafeArea(
        child: ListView(padding: const EdgeInsets.all(16), children: [
          Panel(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const AppearancePicker(),
            ]),
          ),
          const SizedBox(height: 12),
          _Item(Icons.lock_outline, 'Change password', 'Signs out your other phones', () => _password(context)),
          const Section('Privacy'),
          Text('You can see and remove the data we hold about you. Messages you sent are cleared when you delete your account.',
              style: TextStyle(color: mutedOf(context), fontSize: 13)),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            style: OutlinedButton.styleFrom(
              foregroundColor: Brand.bad,
              minimumSize: const Size.fromHeight(50),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
            ),
            onPressed: () => _delete(context),
            icon: const Icon(Icons.delete_forever_outlined),
            label: const Text('Delete my account'),
          ),
          const SizedBox(height: 24),
          Center(child: Text('CircularAI 1.0', style: TextStyle(color: mutedOf(context), fontSize: 12))),
        ]),
      ),
    );
  }
}
