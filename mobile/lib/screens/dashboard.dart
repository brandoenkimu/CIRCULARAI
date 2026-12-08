import 'package:flutter/material.dart';

import '../core/format.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/common.dart';
import '../widgets/forecast_chart.dart';
import '../widgets/profile_header.dart';
import 'market.dart';
import 'more.dart';
import 'pickups.dart';

/// Home tab: greeting and the numbers that matter for the signed-in role.
class DashboardTab extends StatelessWidget {
  /// Switch the bottom bar to another tab.
  final void Function(int index) onGo;
  const DashboardTab({required this.onGo});

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    final first = s.name.split(' ').first;
    return Column(children: [
      Expanded(
        child: Loader(
          load: () => s.api.get('dashboard/'),
          builder: (context, d, reload) {
            final wallet = (d['wallet'] as Map<String, dynamic>?) ?? <String, dynamic>{};
            final tiles = <Widget>[];
            if (s.isGenerator) {
              tiles.addAll([
                StatTile(icon: Icons.sell_outlined, value: '${d['open_listings'] ?? 0}', label: 'Open listings', onTap: () => onGo(2)),
                StatTile(icon: Icons.local_shipping_outlined, value: '${d['pickups_active'] ?? 0}', label: 'Active pickups',
                    onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const PickupsScreen()))),
                StatTile(icon: Icons.center_focus_strong_outlined, value: '${d['scans'] ?? 0}', label: 'Scans', onTap: () => onGo(1)),
                StatTile(icon: Icons.account_balance_wallet_outlined, value: kes((wallet['owed'] ?? 0) as num), label: 'Owed to you',
                    onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const WalletScreen()))),
              ]);
            } else if (s.isCollector) {
              tiles.addAll([
                StatTile(icon: Icons.local_shipping_outlined, value: '${d['jobs_today'] ?? 0}', label: 'Jobs in progress', onTap: () => onGo(1)),
                StatTile(icon: Icons.check_circle_outline, value: '${d['delivered'] ?? 0}', label: 'Delivered'),
                StatTile(icon: Icons.account_balance_wallet_outlined, value: kes((wallet['owed'] ?? 0) as num), label: 'Owed to you',
                    onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const WalletScreen()))),
                StatTile(icon: Icons.payments_outlined, value: kes((wallet['paid'] ?? 0) as num), label: 'Paid out'),
              ]);
            } else {
              tiles.addAll([
                StatTile(icon: Icons.hourglass_top, value: '${d['orders_pending'] ?? 0}', label: 'Awaiting payment', onTap: () => onGo(2)),
                StatTile(icon: Icons.receipt_long_outlined, value: '${d['orders_total'] ?? 0}', label: 'All orders', onTap: () => onGo(2)),
                StatTile(icon: Icons.center_focus_strong_outlined, value: '${d['scans'] ?? 0}', label: 'Scans'),
                StatTile(icon: Icons.chat_bubble_outline, value: '${d['unread_messages'] ?? 0}', label: 'Unread messages', onTap: () => onGo(3)),
              ]);
            }
            final photo = s.isCollector
                ? 'assets/photos/metal_8.jpg'
                : (s.isGenerator ? 'assets/photos/plastic_14.jpg' : (s.role == 'manufacturer' ? 'assets/photos/glass_5.jpg' : 'assets/photos/paper_11.jpg'));
            return ListView(padding: const EdgeInsets.fromLTRB(16, 12, 16, 24), children: [
              FadeSlide(
                child: PhotoBanner(
                  asset: photo,
                  title: 'Hello, $first',
                  subtitle: '${roleLabel(s.role)} · ${s.user?['area'] ?? ''}',
                  footer: Wrap(spacing: 8, children: [
                    HeaderBadge(Icons.account_balance_wallet_outlined, kes((wallet['owed'] ?? 0) as num)),
                    HeaderBadge(Icons.center_focus_strong_outlined, '${d['scans'] ?? 0} scans'),
                  ]),
                ),
              ),
              const SizedBox(height: 14),
              if (!(s.user?['email_verified'] as bool? ?? true)) const _VerifyBanner(),
              GridView.count(
                crossAxisCount: 2,
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                mainAxisSpacing: 12,
                crossAxisSpacing: 12,
                childAspectRatio: 1.35,
                children: [for (var i = 0; i < tiles.length; i++) FadeSlide(index: i, child: tiles[i])],
              ),
              if (d['outlook'] is Map) OutlookCard(outlook: Map<String, dynamic>.from(d['outlook'] as Map)),
              const Section('Quick actions'),
              _Quick(icon: Icons.storefront_outlined, title: 'Marketplace', text: 'Browse recovered material for sale',
                  onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const MarketScreen()))),
              const SizedBox(height: 10),
              _Quick(icon: Icons.shopping_bag_outlined, title: 'Shop', text: 'Products made by verified firms',
                  onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ShopScreen()))),
              const SizedBox(height: 10),
              _Quick(icon: Icons.support_agent, title: 'Get help', text: 'Open a ticket and chat with support',
                  onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const SupportScreen()))),
            ]);
          },
        ),
      ),
    ]);
  }
}

class _Quick extends StatelessWidget {
  final IconData icon;
  final String title;
  final String text;
  final VoidCallback onTap;
  const _Quick({required this.icon, required this.title, required this.text, required this.onTap});

  @override
  Widget build(BuildContext context) => Panel(
        onTap: onTap,
        child: Row(children: [
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(color: Brand.teal.withOpacity(0.14), borderRadius: BorderRadius.circular(12)),
            child: Icon(icon, color: Brand.teal),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(title, style: const TextStyle(fontWeight: FontWeight.w700)),
              Text(text, style: TextStyle(color: mutedOf(context), fontSize: 13)),
            ]),
          ),
          Icon(Icons.chevron_right, color: mutedOf(context)),
        ]),
      );
}

class _VerifyBanner extends StatefulWidget {
  const _VerifyBanner();

  @override
  State<_VerifyBanner> createState() => _VerifyBannerState();
}

class _VerifyBannerState extends State<_VerifyBanner> {
  bool _busy = false;

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: Brand.warn.withOpacity(0.14),
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: Brand.warn.withOpacity(0.4)),
        ),
        child: Row(children: [
          const Icon(Icons.mark_email_unread_outlined, color: Brand.warn),
          const SizedBox(width: 12),
          const Expanded(child: Text('Confirm your email to pay for orders. Check your inbox.')),
          TextButton(
            onPressed: _busy
                ? null
                : () async {
                    setState(() => _busy = true);
                    final ok = await guard(context, () => s.api.post('auth/verify-resend/'));
                    if (!mounted) return;
                    setState(() => _busy = false);
                    if (ok != null) {
                      toast(context, 'Link sent. Open it, then pull down to refresh.');
                      await s.refreshUser();
                    }
                  },
            child: const Text('Resend'),
          ),
        ]),
      ),
    );
  }
}
