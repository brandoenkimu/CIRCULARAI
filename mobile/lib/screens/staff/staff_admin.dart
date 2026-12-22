import 'package:flutter/material.dart';

import '../../core/format.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../widgets/common.dart';
import 'staff_kit.dart';

// ------------------------------------------------------------------ overview
class AdminOverviewScreen extends StatelessWidget {
  const AdminOverviewScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return StaffPage(
      title: 'Overview',
      load: () => s.api.get('staff/overview/'),
      body: (context, d, reload) {
        final model = d['model'] as Map?;
        return [
          metricGrid([
            Metric('Users', '${d['users']}'),
            Metric('Open listings', '${d['open_listings']}'),
            Metric('Active pickups', '${d['pickups']}'),
            Metric('Open tickets', '${d['tickets']}'),
            Metric('Scans', '${d['scans']}'),
            Metric('Open errors', '${d['open_errors']}', color: num0(d['open_errors']) > 0 ? Brand.warn : Brand.ok),
          ]),
          const Section('Activity, last 12 hours'),
          Panel(
            child: MiniBars(((d['per_hour'] as List?) ?? const []).map((e) => num0(e)).toList(), height: 80),
          ),
          const Section('Active model'),
          Panel(
            child: Row(children: [
              Icon(Icons.psychology_outlined, color: Brand.teal),
              const SizedBox(width: 12),
              Expanded(
                child: Text(model == null ? 'No active model' : '${model['name']}',
                    style: const TextStyle(fontWeight: FontWeight.w700)),
              ),
              if (model != null) Pill('${(num0(model['val_acc']) * 100).toStringAsFixed(1)}% accuracy', color: Brand.ok),
            ]),
          ),
          const Section('Latest actions'),
          for (final a in rows(d['recent']))
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Panel(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('${a['action']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 2),
                  Text('${a['actor']} · ${when(a['time'])}', style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
                  if ('${a['detail']}'.isNotEmpty)
                    Text('${a['detail']}', style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
                ]),
              ),
            ),
        ];
      },
    );
  }
}

// ------------------------------------------------------------------ users
class AdminUsersScreen extends StatefulWidget {
  const AdminUsersScreen({super.key});

  @override
  State<AdminUsersScreen> createState() => _AdminUsersScreenState();
}

class _AdminUsersScreenState extends State<AdminUsersScreen> {
  String _q = '';
  String _role = '';
  int _key = 0;
  final _search = TextEditingController();

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Future<void> _invite() async {
    final s = ses(context);
    final name = TextEditingController();
    final email = TextEditingController();
    String role = 'support';
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setS) => AlertDialog(
          title: const Text('Invite staff'),
          content: Column(mainAxisSize: MainAxisSize.min, children: [
            TextField(controller: name, decoration: const InputDecoration(labelText: 'Full name')),
            const SizedBox(height: 10),
            TextField(
                controller: email,
                keyboardType: TextInputType.emailAddress,
                decoration: const InputDecoration(labelText: 'Work email')),
            const SizedBox(height: 10),
            ChoiceField(label: 'Role', value: role, options: [for (final r in Session.staffRoles.toList()..sort()) MapEntry(r, roleLabel(r))], onChanged: (v) => setS(() => role = v)),
          ]),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Send invite')),
          ],
        ),
      ),
    );
    if (ok == true && mounted) {
      final r = await guard(context,
          () => s.api.post('staff/users/invite/', body: {'name': name.text, 'email': email.text, 'role': role}));
      if (r != null && mounted) {
        toast(context, r['invited'] == true ? 'Invitation emailed.' : 'Account created, but the email could not be sent.');
        setState(() => _key++);
      }
    }
    name.dispose();
    email.dispose();
  }

  Future<void> _manage(Map<String, dynamic> u, List<String> roles) async {
    final s = ses(context);
    final pick = await pickOne(context, '${u['name']}', [
      MapEntry('toggle', u['active'] == true ? 'Suspend account' : 'Reinstate account'),
      const MapEntry('role', 'Change role'),
      const MapEntry('reset', 'Email a password reset link'),
    ]);
    if (pick == null || !mounted) return;
    Map<String, dynamic>? r;
    if (pick == 'toggle') {
      r = await guard(context, () => s.api.patch('staff/users/${u['id']}/', body: {'active': u['active'] != true}));
    } else if (pick == 'role') {
      final role = await pickOne(context, 'New role', [for (final x in roles) MapEntry(x, roleLabel(x))]);
      if (role == null || !mounted) return;
      if (!await confirm(context, 'Change role?', '${u['name']} will be signed out and become ${roleLabel(role)}.')) return;
      if (!mounted) return;
      r = await guard(context, () => s.api.patch('staff/users/${u['id']}/', body: {'role': role}));
    } else {
      r = await guard(context, () => s.api.post('staff/users/${u['id']}/reset/'));
      if (r != null && mounted) toast(context, r['sent'] == true ? 'Reset link emailed.' : 'Could not send the email.');
      return;
    }
    if (r != null && mounted) {
      toast(context, 'Updated.');
      setState(() => _key++);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Users'), actions: [exportAction(context, 'members')]),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _invite,
        icon: const Icon(Icons.person_add_alt_1),
        label: const Text('Invite staff'),
      ),
      body: SafeArea(
        child: Column(children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
            child: TextField(
              controller: _search,
              textInputAction: TextInputAction.search,
              onSubmitted: (v) => setState(() {
                _q = v.trim();
                _key++;
              }),
              decoration: InputDecoration(
                hintText: 'Search name, email or phone',
                prefixIcon: const Icon(Icons.search),
                suffixIcon: _q.isEmpty
                    ? null
                    : IconButton(
                        icon: const Icon(Icons.clear),
                        onPressed: () => setState(() {
                          _search.clear();
                          _q = '';
                          _key++;
                        }),
                      ),
              ),
            ),
          ),
          Expanded(
            child: Loader(
              key: ValueKey('$_key$_q$_role'),
              load: () => s.api.get('staff/users/', query: {if (_q.isNotEmpty) 'q': _q, if (_role.isNotEmpty) 'role': _role}),
              builder: (context, d, reload) {
                final roles = ((d['roles'] as List?) ?? const []).map((e) => '$e').toList();
                final items = rows(d['items']);
                return ListView(padding: const EdgeInsets.fromLTRB(16, 0, 16, 90), children: [
                  SizedBox(
                    height: 42,
                    child: ListView(scrollDirection: Axis.horizontal, children: [
                      Padding(
                        padding: const EdgeInsets.only(right: 8),
                        child: ChoiceChip(
                            label: const Text('All'),
                            selected: _role.isEmpty,
                            onSelected: (_) => setState(() => _role = '')),
                      ),
                      for (final r in roles)
                        Padding(
                          padding: const EdgeInsets.only(right: 8),
                          child: ChoiceChip(
                              label: Text(roleLabel(r)),
                              selected: _role == r,
                              onSelected: (_) => setState(() => _role = r)),
                        ),
                    ]),
                  ),
                  const SizedBox(height: 8),
                  if (items.isEmpty) const EmptyState(icon: Icons.group_outlined, title: 'No users found'),
                  MoreItems(
                    key: ValueKey('u$_key$_q$_role'),
                    first: items,
                    hasMore: d['has_more'] == true,
                    fetch: (p) => s.api.get('staff/users/', query: {if (_q.isNotEmpty) 'q': _q, if (_role.isNotEmpty) 'role': _role, 'page': '$p'}),
                    builder: (context, u) => Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Panel(
                        onTap: () => _manage(u, roles),
                        child: Row(children: [
                          Avatar('${u['name']}', size: 42),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                              Text('${u['name']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                              Text('${u['email']}',
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
                              if ('${u['app'] ?? ''}'.isNotEmpty)
                                Text('App: ${u['app']}', style: TextStyle(color: Brand.ok, fontSize: 12, fontWeight: FontWeight.w700)),
                            ]),
                          ),
                          Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                            Pill(roleLabel('${u['role']}')),
                            if (u['active'] != true) ...[const SizedBox(height: 4), const Pill('Suspended', color: Brand.bad)],
                          ]),
                        ]),
                      ),
                    ),
                  ),
                ]);
              },
            ),
          ),
        ]),
      ),
    );
  }
}

// ------------------------------------------------------------------ audit
class AuditScreen extends StatefulWidget {
  const AuditScreen({super.key});

  @override
  State<AuditScreen> createState() => _AuditScreenState();
}

class _AuditScreenState extends State<AuditScreen> {
  String _q = '';

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Audit log'), actions: [exportAction(context, 'audit')]),
      body: SafeArea(
        child: Column(children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
            child: TextField(
              textInputAction: TextInputAction.search,
              onSubmitted: (v) => setState(() => _q = v.trim()),
              decoration: const InputDecoration(hintText: 'Search action, person or detail', prefixIcon: Icon(Icons.search)),
            ),
          ),
          Expanded(
            child: Loader(
              key: ValueKey(_q),
              load: () => s.api.get('staff/audit/', query: {if (_q.isNotEmpty) 'q': _q}),
              builder: (context, d, reload) => ListView(padding: const EdgeInsets.fromLTRB(16, 0, 16, 24), children: [
                Panel(
                  child: Row(children: [
                    Icon(d['intact'] == true ? Icons.verified_user : Icons.gpp_bad,
                        color: d['intact'] == true ? Brand.ok : Brand.bad),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        d['intact'] == true
                            ? 'Chain intact · ${d['total']} entries'
                            : 'Chain broken at entry #${d['broken_at']}',
                        style: const TextStyle(fontWeight: FontWeight.w700),
                      ),
                    ),
                  ]),
                ),
                const SizedBox(height: 10),
                MoreItems(
                  key: ValueKey('a$_q'),
                  first: rows(d['items']),
                  hasMore: d['has_more'] == true,
                  fetch: (p) => s.api.get('staff/audit/', query: {if (_q.isNotEmpty) 'q': _q, 'page': '$p'}),
                  builder: (context, a) => Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Panel(
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text('${a['action']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                        const SizedBox(height: 2),
                        Text('${a['actor']} (${a['role']}) · ${when(a['time'])} · ${a['ip']}',
                            style: TextStyle(color: mutedOf(context), fontSize: 12)),
                        if ('${a['detail']}'.isNotEmpty)
                          Padding(
                            padding: const EdgeInsets.only(top: 4),
                            child: Text('${a['detail']}', style: const TextStyle(fontSize: 13)),
                          ),
                      ]),
                    ),
                  ),
                ),
              ]),
            ),
          ),
        ]),
      ),
    );
  }
}

// ------------------------------------------------------------------ errors
class ErrorsScreen extends StatelessWidget {
  const ErrorsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return StaffPage(
      title: 'Error log',
      actions: [exportAction(context, 'errors')],
      load: () => s.api.get('staff/errors/'),
      body: (context, d, reload) {
        final items = rows(d['items']);
        if (items.isEmpty) {
          return [const SizedBox(height: 80), const EmptyState(icon: Icons.check_circle_outline, title: 'No errors recorded')];
        }
        return [
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: Text(
              'The same failure on the same page is one row with a count. Tap a row for the full trace.',
              style: TextStyle(color: mutedOf(context), fontSize: 12.5),
            ),
          ),
          MoreItems(
            first: items,
            hasMore: d['has_more'] == true,
            fetch: (p) => s.api.get('staff/errors/', query: {'page': '$p'}),
            builder: (context, e) => Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Panel(
                onTap: () async {
                  await Navigator.of(context).push(MaterialPageRoute(builder: (_) => ErrorDetailScreen(id: (e['id'] as num).toInt())));
                  await reload();
                },
                child: Row(children: [
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('${e['kind']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                      const SizedBox(height: 2),
                      Text('${e['path']} · ×${e['count']} · ${when(e['last_seen'] ?? e['time'])}',
                          maxLines: 2, overflow: TextOverflow.ellipsis, style: TextStyle(color: mutedOf(context), fontSize: 12)),
                    ]),
                  ),
                  const SizedBox(width: 8),
                  Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                    if (e['severity'] == 'critical') ...[const Pill('Critical', color: Brand.bad), const SizedBox(height: 4)],
                    Pill('${e['status']}', color: stateColor('${e['status']}')),
                  ]),
                ]),
              ),
            ),
          ),
        ];
      },
    );
  }
}

/// One error. An alert about a failure opens this screen, so the developer lands on the exact problem.
class ErrorDetailScreen extends StatelessWidget {
  final int id;
  const ErrorDetailScreen({super.key, required this.id});

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return StaffPage(
      title: 'Error #$id',
      load: () => s.api.get('staff/errors/', query: {'id': '$id'}),
      body: (context, d, reload) {
        final items = rows(d['items']);
        if (items.isEmpty) {
          return [const SizedBox(height: 80), const EmptyState(icon: Icons.search_off, title: 'This error no longer exists')];
        }
        final e = items.first;
        return [
          Panel(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                Expanded(child: Text('${e['kind']}', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900))),
                if (e['severity'] == 'critical') const Pill('Critical', color: Brand.bad),
                const SizedBox(width: 6),
                Pill('${e['status']}', color: stateColor('${e['status']}')),
              ]),
              const SizedBox(height: 10),
              Text('Page: ${e['path']}'),
              Text('Happened ${e['count']} time${num0(e['count']) == 1 ? '' : 's'}'),
              Text('First seen ${dateTime('${e['time']}')}', style: TextStyle(color: mutedOf(context))),
              Text('Last seen ${dateTime('${e['last_seen']}')}', style: TextStyle(color: mutedOf(context))),
              if ('${e['user']}'.isNotEmpty) Text('First hit by ${e['user']}', style: TextStyle(color: mutedOf(context))),
            ]),
          ),
          const Section('Message'),
          Panel(child: SelectableText('${e['message']}')),
          const Section('Trace'),
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(color: Brand.skin.panel2, borderRadius: BorderRadius.circular(10)),
            child: SelectableText('${e['trace']}'.isEmpty ? 'No trace recorded.' : '${e['trace']}',
                style: const TextStyle(fontFamily: 'monospace', fontSize: 11)),
          ),
          const SizedBox(height: 14),
          FilledButton(
            onPressed: () async {
              final r = await guard(context, () => s.api.post('staff/errors/', body: {'id': e['id']}));
              if (r != null) await reload();
            },
            child: Text(e['status'] == 'open' ? 'Mark resolved' : 'Re-open'),
          ),
        ];
      },
    );
  }
}

// ------------------------------------------------------------------ health + system
class HealthScreen extends StatelessWidget {
  final bool system; // true: the admin "system" checklist; false: the live health board
  const HealthScreen({super.key, this.system = false});

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return StaffPage(
      title: system ? 'System settings' : 'System health',
      load: () => s.api.get(system ? 'staff/system/' : 'staff/health/'),
      body: (context, d, reload) => [
        for (final c in rows(d['checks']))
          Builder(builder: (context) {
            final state = system ? (c['ok'] == true ? 'ok' : 'warn') : '${c['state']}';
            final col = stateColor(state);
            return Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Panel(
                child: Row(children: [
                  Container(
                    width: 38,
                    height: 38,
                    decoration: BoxDecoration(color: col.withOpacity(0.14), shape: BoxShape.circle),
                    child: Icon(state == 'ok' ? Icons.check : (state == 'bad' ? Icons.close : Icons.priority_high), color: col),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('${c['name']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                      Text('${c['detail']}', style: TextStyle(color: mutedOf(context), fontSize: 13)),
                    ]),
                  ),
                ]),
              ),
            );
          }),
      ],
    );
  }
}

// ------------------------------------------------------------------ payments
class AdminPaymentsScreen extends StatelessWidget {
  const AdminPaymentsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return StaffPage(
      title: 'Payments',
      actions: [exportAction(context, 'ledger')],
      load: () => s.api.get('staff/payments/'),
      body: (context, d, reload) {
        Future<void> pay(Map<String, dynamic> o, bool b2c) async {
          Map<String, dynamic>? r;
          if (b2c) {
            if (!await confirm(context, 'Send M-Pesa payout?', '${money(o['amount'])} to ${o['name']} (${o['phone']})', action: 'Send')) return;
            if (!context.mounted) return;
            r = await guard(context, () => s.api.post('staff/payments/', body: {'user': o['user_id'], 'mode': 'b2c'}));
          } else {
            final ref = await askText(context, 'Record payout', 'M-Pesa transaction code', action: 'Record');
            if (ref == null || !context.mounted) return;
            r = await guard(context, () => s.api.post('staff/payments/', body: {'user': o['user_id'], 'reference': ref}));
          }
          if (r != null) {
            if (context.mounted) toast(context, '${r['message'] ?? 'Done.'}');
            await reload();
          }
        }

        return [
          metricGrid([
            Metric('Received', money(d['received'])),
            Metric('Owed to sellers', money(d['owed_total']), color: Brand.warn),
            Metric('Paid out', money(d['paid_total']), color: Brand.ok),
            Metric('Platform fees', money(d['fees'])),
          ]),
          const Section('Waiting to be paid'),
          if (rows(d['owed']).isEmpty) Text('Nobody is owed money right now.', style: TextStyle(color: mutedOf(context))),
          for (final o in rows(d['owed']))
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Panel(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    Expanded(child: Text('${o['name']}', style: const TextStyle(fontWeight: FontWeight.w700))),
                    Text(money(o['amount']), style: TextStyle(fontWeight: FontWeight.w900, color: Brand.teal)),
                  ]),
                  Text('${o['phone']} · ${o['count']} payments', style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
                  const SizedBox(height: 10),
                  Row(children: [
                    if (d['b2c'] == true)
                      Expanded(child: FilledButton(onPressed: () => pay(o, true), child: const Text('Pay with M-Pesa'))),
                    if (d['b2c'] == true) const SizedBox(width: 8),
                    Expanded(child: OutlinedButton(onPressed: () => pay(o, false), child: const Text('Record manual payout'))),
                  ]),
                ]),
              ),
            ),
          const Section('Recent transactions'),
          MoreItems(
            first: rows(d['recent']),
            hasMore: d['has_more'] == true,
            fetch: (p) => s.api.get('staff/payments/', query: {'page': '$p'}),
            itemsKey: 'recent',
            builder: (context, t) => Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Panel(
                child: Row(children: [
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('${nice('${t['kind']}')} · ${money(t['amount'])}', style: const TextStyle(fontWeight: FontWeight.w700)),
                      Text('${t['payer']} -> ${t['payee']} · ${when(t['time'])}',
                          style: TextStyle(color: mutedOf(context), fontSize: 12)),
                    ]),
                  ),
                  StatusPill('${t['status']}'),
                ]),
              ),
            ),
          ),
        ];
      },
    );
  }
}

// ------------------------------------------------------------------ firms
class AdminFirmsScreen extends StatelessWidget {
  const AdminFirmsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return StaffPage(
      title: 'Firms',
      load: () => s.api.get('staff/firms/'),
      body: (context, d, reload) {
        final items = rows(d['items']);
        if (items.isEmpty) return [const SizedBox(height: 80), const EmptyState(icon: Icons.factory_outlined, title: 'No firms yet')];
        return [
          for (final f in items)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Panel(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    Expanded(child: Text('${f['name']}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16))),
                    Pill(f['verified'] == true ? 'Verified' : 'Not verified', color: f['verified'] == true ? Brand.ok : Brand.warn),
                  ]),
                  Text('${f['owner']} · ${f['area']} · serves ${f['radius_km']} km',
                      style: TextStyle(color: mutedOf(context), fontSize: 13)),
                  if (((f['materials'] as List?) ?? const []).isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(top: 6),
                      child: Text((f['materials'] as List).join(', '), style: const TextStyle(fontSize: 13)),
                    ),
                  const SizedBox(height: 10),
                  OutlinedButton(
                    onPressed: () async {
                      final r = await guard(context,
                          () => s.api.post('staff/firms/', body: {'id': f['id'], 'action': f['verified'] == true ? 'unverify' : 'verify'}));
                      if (r != null) await reload();
                    },
                    child: Text(f['verified'] == true ? 'Remove verification' : 'Verify this firm'),
                  ),
                ]),
              ),
            ),
        ];
      },
    );
  }
}

// ------------------------------------------------------------------ dispatch
class DispatchScreen extends StatelessWidget {
  const DispatchScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return StaffPage(
      title: 'Dispatch',
      load: () => s.api.get('staff/dispatch/'),
      body: (context, d, reload) {
        Future<void> act(Map<String, dynamic> body) async {
          final r = await guard(context, () => s.api.post('staff/dispatch/', body: body));
          if (r != null) {
            if (context.mounted && '${r['message']}'.isNotEmpty) toast(context, '${r['message']}');
            await reload();
          }
        }

        final collectors = rows(d['collectors']);
        Future<void> assign(Map<String, dynamic> p) async {
          final pick = await pickOne(context, 'Assign pickup #${p['id']}', [
            const MapEntry('none', 'Unassign'),
            for (final c in collectors) MapEntry('${c['id']}', '${c['name']} · ${c['jobs']} jobs'),
          ]);
          if (pick == null) return;
          await act({'action': 'assign', 'pickup': p['id'], 'collector': pick == 'none' ? null : int.tryParse(pick)});
        }

        return [
          Row(children: [
            Expanded(child: FilledButton.icon(onPressed: () => act({'action': 'auto'}), icon: const Icon(Icons.auto_awesome), label: const Text('Auto-assign'))),
            const SizedBox(width: 10),
            Expanded(child: OutlinedButton.icon(onPressed: () => act({'action': 'replan'}), icon: const Icon(Icons.route), label: const Text('Re-plan routes'))),
          ]),
          const Section('Waiting for a collector'),
          if (rows(d['pending']).isEmpty) Text('Nothing is waiting.', style: TextStyle(color: mutedOf(context))),
          for (final p in rows(d['pending']))
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Panel(
                onTap: () => assign(p),
                child: Row(children: [
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('#${p['id']} ${p['label']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                      Text('${p['area']}${p['suggest'] != null ? ' · suggested: ${p['suggest']}' : ''}',
                          style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
                    ]),
                  ),
                  const Icon(Icons.person_add_alt),
                ]),
              ),
            ),
          const Section('On the road'),
          for (final p in rows(d['active']))
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Panel(
                onTap: () => assign(p),
                child: Row(children: [
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('#${p['id']} ${p['label']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                      Text('${p['collector']} · stop ${p['stop']}', style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
                    ]),
                  ),
                  StatusPill('${p['status']}'),
                ]),
              ),
            ),
          const Section('Collectors'),
          for (final c in collectors)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Panel(
                child: Row(children: [
                  Avatar('${c['name']}', size: 38, online: c['duty'] == true),
                  const SizedBox(width: 12),
                  Expanded(child: Text('${c['name']}', style: const TextStyle(fontWeight: FontWeight.w700))),
                  Text('${c['jobs']} jobs', style: TextStyle(color: mutedOf(context))),
                ]),
              ),
            ),
        ];
      },
    );
  }
}

// ------------------------------------------------------------------ models
class AdminModelsScreen extends StatelessWidget {
  const AdminModelsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return StaffPage(
      title: 'AI models',
      load: () => s.api.get('staff/models/'),
      body: (context, d, reload) => [
        Panel(
          child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Icon(Icons.info_outline, color: Brand.blue),
            const SizedBox(width: 12),
            Expanded(child: Text('${d['note']}', style: TextStyle(color: mutedOf(context), fontSize: 13))),
          ]),
        ),
        const SizedBox(height: 10),
        for (final m in rows(d['items']))
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Panel(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Expanded(child: Text('${m['name']}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16))),
                  if (m['active'] == true) const Pill('Active', color: Brand.ok) else StatusPill('${m['status']}'),
                ]),
                Text('${(num0(m['val_acc']) * 100).toStringAsFixed(1)}% accuracy · ${m['epochs']} epochs · ${when(m['created'])}',
                    style: TextStyle(color: mutedOf(context), fontSize: 13)),
                if (m['active'] != true && m['status'] == 'ready') ...[
                  const SizedBox(height: 10),
                  OutlinedButton(
                    onPressed: () async {
                      if (!await confirm(context, 'Use this model?', 'Scans will use ${m['name']} from now on.', action: 'Activate')) return;
                      if (!context.mounted) return;
                      final r = await guard(context, () => s.api.post('staff/models/', body: {'id': m['id']}));
                      if (r != null) await reload();
                    },
                    child: const Text('Make active'),
                  ),
                ],
              ]),
            ),
          ),
      ],
    );
  }
}


// ------------------------------------------------------------------ send an update
/// Admin writes a platform update. It reaches the notification list, web push, WhatsApp (for people who
/// turned it on) and the phone alert of everyone chosen.
class AnnounceScreen extends StatefulWidget {
  const AnnounceScreen({super.key});

  @override
  State<AnnounceScreen> createState() => _AnnounceScreenState();
}

class _AnnounceScreenState extends State<AnnounceScreen> {
  final _title = TextEditingController();
  final _body = TextEditingController();
  final _link = TextEditingController();
  String _who = 'all';
  bool _busy = false;
  int _key = 0;

  @override
  void dispose() {
    _title.dispose();
    _body.dispose();
    _link.dispose();
    super.dispose();
  }

  Future<void> _send(List<MapEntry<String, String>> audiences) async {
    final s = ses(context);
    final who = audiences.firstWhere((e) => e.key == _who, orElse: () => audiences.first).value;
    final ok = await confirm(context, 'Send update?', 'Send "${_title.text.trim()}" to $who now? This cannot be undone.', action: 'Send');
    if (!ok || !mounted) return;
    setState(() => _busy = true);
    final r = await guard(
        context,
        () => s.api.post('staff/announce/',
            body: {'title': _title.text, 'body': _body.text, 'link': _link.text.trim(), 'audience': _who}));
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) {
      toast(context, 'Sent to ${r['sent']} people.');
      _title.clear();
      _body.clear();
      _link.clear();
      setState(() => _key++);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Send an update')),
      body: SafeArea(
        child: Loader(
          key: ValueKey(_key),
          load: () => s.api.get('staff/announce/'),
          builder: (context, d, reload) {
            final audiences = <MapEntry<String, String>>[
              const MapEntry('all', 'Everyone'),
              for (final r in (d['roles'] as List? ?? const [])) MapEntry('${(r as Map)['value']}', '${r['label']}s only'),
            ];
            final items = (d['items'] as List? ?? const []).cast<Map>();
            return ListView(physics: const AlwaysScrollableScrollPhysics(), padding: const EdgeInsets.fromLTRB(16, 8, 16, 30), children: [
              Panel(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  ChoiceField(label: 'Send to', value: _who, options: audiences, onChanged: (v) => setState(() => _who = v)),
                  const SizedBox(height: 12),
                  TextField(controller: _title, maxLength: 120, decoration: const InputDecoration(labelText: 'Title', hintText: 'New feature: live tracking')),
                  const SizedBox(height: 4),
                  TextField(controller: _body, maxLength: 300, minLines: 3, maxLines: 5, decoration: const InputDecoration(labelText: 'Message')),
                  const SizedBox(height: 4),
                  TextField(controller: _link, decoration: const InputDecoration(labelText: 'Page to open (optional)', hintText: '/marketplace/')),
                  const SizedBox(height: 14),
                  FilledButton.icon(
                    onPressed: _busy ? null : () => _send(audiences),
                    icon: _busy ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.campaign_outlined),
                    label: const Text('Send update'),
                  ),
                ]),
              ),
              const Section('Recently sent'),
              if (items.isEmpty) Text('Nothing sent yet.', style: TextStyle(color: mutedOf(context))),
              for (final a in items)
                Panel(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('${a['text']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                    const SizedBox(height: 2),
                    Text('${a['by']} · ${dateTime(a['at'] as String?)}', style: TextStyle(color: mutedOf(context), fontSize: 12)),
                  ]),
                ),
            ]);
          },
        ),
      ),
    );
  }
}
