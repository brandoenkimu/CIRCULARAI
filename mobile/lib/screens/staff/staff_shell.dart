import 'dart:async';

import 'package:flutter/material.dart';

import '../../core/config.dart';
import '../../core/format.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../widgets/appearance.dart';
import '../../widgets/common.dart';
import '../../widgets/profile_header.dart';
import '../../widgets/update_prompt.dart';
import '../chat.dart';
import '../more.dart';
import '../social.dart';
import 'staff_admin.dart';
import 'staff_hr.dart';
import 'staff_kit.dart';
import 'staff_ops.dart';

class _Tool {
  final String title;
  final String text;
  final IconData icon;
  final String group;
  final Widget Function() page;
  const _Tool(this.title, this.text, this.icon, this.group, this.page);
}

/// Every staff screen, keyed by the names the server sends in `tools`.
final Map<String, _Tool> _tools = {
  'overview': _Tool('Overview', 'Numbers and latest actions', Icons.dashboard_outlined, 'Administration', () => const AdminOverviewScreen()),
  'users': _Tool('Users', 'Invite, suspend, change roles', Icons.group_outlined, 'Administration', () => const AdminUsersScreen()),
  'announce': _Tool('Send an update', 'Notify everyone or one role', Icons.campaign_outlined, 'Administration', () => const AnnounceScreen()),
  'payments': _Tool('Payments', 'Payouts and transactions', Icons.account_balance_wallet_outlined, 'Administration', () => const AdminPaymentsScreen()),
  'firms': _Tool('Firms', 'Verify manufacturers', Icons.factory_outlined, 'Administration', () => const AdminFirmsScreen()),
  'dispatch': _Tool('Dispatch', 'Assign pickups to collectors', Icons.local_shipping_outlined, 'Administration', () => const DispatchScreen()),
  'audit': _Tool('Audit log', 'Tamper-evident history', Icons.fact_check_outlined, 'Administration', () => const AuditScreen()),
  'system': _Tool('System settings', 'What is configured', Icons.settings_suggest_outlined, 'Administration', () => const HealthScreen(system: true)),
  'models': _Tool('AI models', 'Choose the active model', Icons.psychology_outlined, 'Administration', () => const AdminModelsScreen()),
  'hr_people': _Tool('People', 'Staff records and pay', Icons.badge_outlined, 'HR', () => const HrPeopleScreen()),
  'hr_attendance': _Tool('Attendance', 'Clock-ins by month', Icons.event_available_outlined, 'HR', () => const HrAttendanceScreen()),
  'hr_payroll': _Tool('Payroll', 'Approve and pay payslips', Icons.payments_outlined, 'HR', () => const HrPayrollScreen()),
  'hr_jobs': _Tool('Jobs', 'Open positions', Icons.work_outline, 'HR', () => const HrJobsScreen()),
  'hr_applications': _Tool('Applications', 'Review and hire', Icons.inbox_outlined, 'HR', () => const HrApplicationsScreen()),
  'tickets': _Tool('Tickets', 'Help requests', Icons.support_agent, 'Support', () => const StaffTicketsScreen()),
  'disputes': _Tool('Disputes', 'Resolve reports', Icons.balance, 'Support', () => const StaffDisputesScreen()),
  'adoption': _Tool('Adoption', 'Installs, active users, first scans', Icons.rocket_launch_outlined, 'Data', () => const AdoptionScreen()),
  'analytics': _Tool('Analytics', 'Material, areas, trends', Icons.insights_outlined, 'Data', () => const AnalyticsScreen()),
  'warehouse': _Tool('Warehouse', 'Pivot tables', Icons.table_chart_outlined, 'Data', () => const WarehouseScreen()),
  'mining': _Tool('Data mining', 'Clusters, rules, anomalies', Icons.hub_outlined, 'Data', () => const MiningScreen()),
  'model_eval': _Tool('Model evaluation', 'Accuracy and confusion', Icons.science_outlined, 'Data', () => const ModelEvalScreen()),
  'surveys': _Tool('Surveys', 'Usability results', Icons.poll_outlined, 'Data', () => const SurveysScreen()),
  'errors': _Tool('Error log', 'Crashes and failures', Icons.bug_report_outlined, 'Engineering', () => const ErrorsScreen()),
  'social': _Tool('CircularAI page', 'Official posts and approvals', Icons.verified_outlined, 'Social', () => const SocialProfileScreen(official: true)),
  'community': _Tool('Community posts', 'See member posts and remove rule breakers', Icons.groups_outlined, 'Social', () => const CommunityScreen()),
  'health': _Tool('System health', 'Live checks', Icons.monitor_heart_outlined, 'Engineering', () => const HealthScreen()),
};

const List<String> _groupOrder = ['Administration', 'HR', 'Support', 'Data', 'Engineering', 'Social'];

/// The signed-in app for staff: Home (clock + tools), Chat and Account.
class StaffShell extends StatefulWidget {
  const StaffShell({super.key});

  @override
  State<StaffShell> createState() => _StaffShellState();
}

class _StaffShellState extends State<StaffShell> with WidgetsBindingObserver {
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

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    final pages = <Widget>[const _StaffHome(), const ChatTab(), const _StaffAccount()];
    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: AnimatedSwitcher(
          duration: const Duration(milliseconds: 220),
          child: KeyedSubtree(key: ValueKey(_index), child: pages[_index]),
        ),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: [
          const NavigationDestination(icon: Icon(Icons.dashboard_outlined), selectedIcon: Icon(Icons.dashboard), label: 'Work'),
          NavigationDestination(
            icon: Badge(isLabelVisible: s.unreadMessages > 0, label: Text('${s.unreadMessages}'), child: const Icon(Icons.chat_bubble_outline)),
            selectedIcon: const Icon(Icons.chat_bubble),
            label: 'Chat',
          ),
          const NavigationDestination(icon: Icon(Icons.person_outline), selectedIcon: Icon(Icons.person), label: 'Account'),
        ],
      ),
    );
  }
}

// ------------------------------------------------------------------ home
class _StaffHome extends StatefulWidget {
  const _StaffHome();

  @override
  State<_StaffHome> createState() => _StaffHomeState();
}

class _StaffHomeState extends State<_StaffHome> {
  int _key = 0;
  bool _busy = false;

  Future<void> _clock() async {
    final s = ses(context);
    setState(() => _busy = true);
    final r = await guard(context, () => s.api.post('staff/clock/'));
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) {
      toast(context, '${r['message']}');
      setState(() => _key++);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    final first = s.name.split(' ').first;
    return Column(children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(20, 14, 20, 6),
        child: Row(children: [
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('Hello, $first', style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w900)),
              Text(roleLabel(s.role), style: TextStyle(color: mutedOf(context))),
            ]),
          ),
          IconButton(
            onPressed: () => open(context, const NotificationsScreen()),
            icon: Badge(
              isLabelVisible: s.unreadNotifications > 0,
              label: Text('${s.unreadNotifications}'),
              child: const Icon(Icons.notifications_none_rounded),
            ),
          ),
        ]),
      ),
      Expanded(
        child: Loader(
          key: ValueKey(_key),
          load: () => s.api.get('staff/portal/'),
          builder: (context, d, reload) {
            final today = d['today'] as Map?;
            final keys = ((d['tools'] as List?) ?? const []).map((e) => '$e').toList();
            if (keys.isNotEmpty) s.tools = keys;
            final profile = (d['profile'] as Map?) ?? const {};
            final clockedIn = today != null && today['clock_out'] == null;
            final done = today != null && today['clock_out'] != null;
            final groups = <String, List<_Tool>>{};
            for (final k in keys) {
              final t = _tools[k];
              if (t != null) groups.putIfAbsent(t.group, () => []).add(t);
            }
            return ListView(physics: const AlwaysScrollableScrollPhysics(), padding: const EdgeInsets.fromLTRB(16, 8, 16, 24), children: [
              Container(
                padding: const EdgeInsets.all(18),
                decoration: BoxDecoration(
                  gradient: clockedIn ? Brand.gradient : null,
                  color: clockedIn ? null : Brand.skin.panel,
                  borderRadius: BorderRadius.circular(24),
                  border: Border.all(color: lineOf(context)),
                ),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    Icon(clockedIn ? Icons.timer_outlined : Icons.schedule,
                        color: clockedIn ? Brand.onAccent : Brand.teal),
                    const SizedBox(width: 8),
                    Text(
                      clockedIn ? 'You are clocked in' : (done ? 'Done for today' : 'Not clocked in yet'),
                      style: TextStyle(fontWeight: FontWeight.w800, fontSize: 16, color: clockedIn ? Brand.onAccent : null),
                    ),
                  ]),
                  const SizedBox(height: 4),
                  Text(
                    today == null
                        ? 'Clock in to start your day.'
                        : 'Since ${when(today['clock_in']).substring(11)}${done ? ' · ${today['hours']} h worked' : ''}',
                    style: TextStyle(color: clockedIn ? Brand.onAccent.withOpacity(0.85) : mutedOf(context)),
                  ),
                  const SizedBox(height: 14),
                  Row(children: [
                    Expanded(
                      child: FilledButton.icon(
                        style: FilledButton.styleFrom(
                          backgroundColor: clockedIn ? Colors.black.withOpacity(0.28) : Brand.teal,
                          foregroundColor: clockedIn ? Colors.white : Brand.onAccent,
                          minimumSize: const Size.fromHeight(46),
                        ),
                        onPressed: (_busy || done) ? null : _clock,
                        icon: Icon(clockedIn ? Icons.logout : Icons.login),
                        label: Text(clockedIn ? 'Clock out' : 'Clock in'),
                      ),
                    ),
                  ]),
                ]),
              ),
              const SizedBox(height: 12),
              metricGrid([
                Metric('Hours this month', '${d['month_hours']}'),
                Metric('Late days', '${d['late_days']}', color: num0(d['late_days']) > 0 ? Brand.warn : null),
              ]),
              const Section('My work'),
              MenuRow(Icons.receipt_long_outlined, 'My payslips', () => open(context, const MyPayslipsScreen()),
                  subtitle: '${profile['job_title'] ?? ''} · ${profile['employee_no'] ?? ''}'),
              for (final g in _groupOrder)
                if (groups.containsKey(g)) ...[
                  Section(g),
                  for (final t in groups[g]!) MenuRow(t.icon, t.title, () => open(context, t.page()), subtitle: t.text),
                ],
            ]);
          },
        ),
      ),
    ]);
  }
}

// ------------------------------------------------------------------ account
class _StaffAccount extends StatelessWidget {
  const _StaffAccount();

  Future<void> _password(BuildContext context) async {
    final s = Session.read(context);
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
      if (r != null && context.mounted) toast(context, 'Password changed.');
    }
    cur.dispose();
    next.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return ListView(padding: const EdgeInsets.fromLTRB(16, 16, 16, 24), children: [
      ProfileHeader(badges: const [HeaderBadge(Icons.verified_user, 'Staff'), HeaderBadge(Icons.timer_outlined, '12 h session')]),
      const SizedBox(height: 16),
      Panel(child: const AppearancePicker()),
      const Section('Security'),
      MenuRow(Icons.lock_outline, 'Change password', () => _password(context)),
      const SizedBox(height: 8),
      OutlinedButton.icon(
        style: OutlinedButton.styleFrom(
          foregroundColor: Brand.bad,
          minimumSize: const Size.fromHeight(50),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        ),
        onPressed: () async {
          if (await confirm(context, 'Sign out?', 'Your staff session on this phone will end.', action: 'Sign out')) {
            await s.logout();
          }
        },
        icon: const Icon(Icons.logout),
        label: const Text('Sign out'),
      ),
    ]);
  }
}
