import 'package:flutter/material.dart';

import '../screens/chat.dart';
import '../screens/market.dart';
import '../screens/more.dart';
import '../screens/orders.dart';
import '../screens/pickups.dart';
import '../screens/social.dart';
import '../screens/staff/staff_admin.dart';
import '../screens/staff/staff_hr.dart';
import '../screens/staff/staff_ops.dart';

/// What a notification is about, worked out from the website page it points to.
/// Same rules as `kind_of` on the server, so the app and the website agree.
String kindOf(String url) {
  const rules = <String, String>{
    '/chat/': 'message',
    '/product-orders/': 'order',
    '/orders/': 'order',
    '/marketplace/': 'order',
    '/pickups/': 'pickup',
    '/wallet/': 'payment',
    '/payments/': 'payment',
    '/tickets/': 'ticket',
    '/console/disputes/': 'dispute',
    '/console/errors/': 'error',
    '/django-admin/social/report/': 'report',
    '/console/users/': 'signup',
    '/social/': 'social',
    '/hr/': 'staff',
    '/staff/': 'staff',
    '/console/': 'admin',
  };
  for (final e in rules.entries) {
    if (url.startsWith(e.key)) return e.value;
  }
  return 'system';
}

IconData kindIcon(String kind) => switch (kind) {
      'message' => Icons.chat_bubble_rounded,
      'order' => Icons.receipt_long_rounded,
      'pickup' => Icons.local_shipping_rounded,
      'payment' => Icons.account_balance_wallet_rounded,
      'ticket' => Icons.support_agent_rounded,
      'dispute' => Icons.balance_rounded,
      'error' => Icons.bug_report_rounded,
      'report' => Icons.flag_rounded,
      'signup' => Icons.person_add_alt_1_rounded,
      'social' => Icons.groups_rounded,
      'staff' || 'admin' => Icons.admin_panel_settings_rounded,
      _ => Icons.campaign_rounded,
    };

Color kindColor(String kind) => switch (kind) {
      'message' => const Color(0xFF25D366), // WhatsApp green
      'order' => const Color(0xFF2FA4E7),
      'pickup' => const Color(0xFF17C3B2),
      'payment' => const Color(0xFFF5B300),
      'ticket' || 'dispute' || 'error' => const Color(0xFFFF6B6B),
      'report' => const Color(0xFFF5B300),
      'signup' => const Color(0xFF17C3B2),
      'social' => const Color(0xFFE05CA8),
      'staff' || 'admin' => const Color(0xFF8B7CF6),
      _ => const Color(0xFFF5B300),
    };

String kindAction(String kind) => switch (kind) {
      'message' => 'Open conversation',
      'order' => 'View order',
      'pickup' => 'View pickups',
      'payment' => 'Open wallet',
      'ticket' => 'Open support',
      'dispute' => 'Open disputes',
      'error' => 'View the error',
      'report' => 'Review reports',
      'signup' => 'View members',
      'social' => 'View on Social',
      _ => 'Open',
    };

/// Open the screen a notification points to. Returns false when there is nowhere to go
/// (a plain system update), so the caller can show the full text instead.
bool openLink(BuildContext context, {required String url, String title = ''}) {
  Widget? page;
  int? idOf(RegExp r) {
    final m = r.firstMatch(url);
    return m == null ? null : int.tryParse(m.group(1)!);
  }

  final chat = idOf(RegExp(r'^/chat/(\d+)/'));
  final order = idOf(RegExp(r'^/orders/(\d+)/'));
  final listing = idOf(RegExp(r'^/marketplace/(\d+)/'));
  final slip = idOf(RegExp(r'^/staff/payslips/(\d+)/'));
  final post = idOf(RegExp(r'^/social/post/(\d+)/'));
  final person = idOf(RegExp(r'^/social/u/(\d+)/'));
  final failure = idOf(RegExp(r'^/console/errors/(\d+)/'));
  if (chat != null) {
    page = ChatRoomScreen(id: chat, name: title.isEmpty ? 'Chat' : title);
  } else if (order != null) {
    page = OrderDetailScreen(id: order);
  } else if (listing != null) {
    page = ListingDetailScreen(id: listing);
  } else if (slip != null) {
    page = PayslipScreen(id: slip);
  } else if (post != null) {
    page = PostScreen(id: post); // the post with its comments
  } else if (person != null) {
    page = SocialProfileScreen(uid: person);
  } else if (failure != null) {
    page = ErrorDetailScreen(id: failure); // the exact error the alert is about
  } else if (url.startsWith('/console/errors/')) {
    page = const ErrorsScreen();
  } else if (url.startsWith('/django-admin/social/report/')) {
    page = const CommunityScreen();
  } else if (url.startsWith('/console/users/')) {
    page = const AdminUsersScreen();
  } else if (url.startsWith('/product-orders/')) {
    page = const ProductOrdersScreen();
  } else if (url.startsWith('/orders/')) {
    page = const OrdersScreen();
  } else if (url.startsWith('/pickups/')) {
    page = const PickupsScreen();
  } else if (url.startsWith('/wallet/') || url.startsWith('/payments/')) {
    page = const WalletScreen();
  } else if (url.startsWith('/tickets/')) {
    page = const SupportScreen();
  } else if (url.startsWith('/console/disputes/')) {
    page = const StaffDisputesScreen();
  } else if (url.startsWith('/social/circularai/')) {
    page = const SocialProfileScreen(official: true);
  } else if (url.startsWith('/hr/applications/')) {
    page = const HrApplicationsScreen();
  }
  if (page == null) return false;
  Navigator.of(context).push(MaterialPageRoute(builder: (_) => page!));
  return true;
}
