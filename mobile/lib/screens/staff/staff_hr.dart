import 'package:flutter/material.dart';

import '../../core/format.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../widgets/common.dart';
import 'staff_kit.dart';

String _monthNow() {
  final n = DateTime.now();
  return '${n.year}-${n.month < 10 ? '0${n.month}' : '${n.month}'}';
}

String _period(dynamic iso) {
  final s = '$iso';
  return s.length >= 7 ? s.substring(0, 7) : s;
}

// ------------------------------------------------------------------ people
class HrPeopleScreen extends StatefulWidget {
  const HrPeopleScreen({super.key});

  @override
  State<HrPeopleScreen> createState() => _HrPeopleScreenState();
}

class _HrPeopleScreenState extends State<HrPeopleScreen> {
  int _key = 0;

  Future<void> _add() async {
    final s = ses(context);
    final name = TextEditingController();
    final email = TextEditingController();
    final title = TextEditingController();
    final salary = TextEditingController();
    String role = 'support';
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setS) => AlertDialog(
          title: const Text('Add a staff member'),
          content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              TextField(controller: name, decoration: const InputDecoration(labelText: 'Full name')),
              const SizedBox(height: 10),
              TextField(controller: email, keyboardType: TextInputType.emailAddress, decoration: const InputDecoration(labelText: 'Work email')),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                value: role,
                decoration: const InputDecoration(labelText: 'Role'),
                items: [for (final r in Session.staffRoles.toList()..sort()) DropdownMenuItem(value: r, child: Text(roleLabel(r)))],
                onChanged: (v) => setS(() => role = v ?? role),
              ),
              const SizedBox(height: 10),
              TextField(controller: title, decoration: const InputDecoration(labelText: 'Job title')),
              const SizedBox(height: 10),
              TextField(controller: salary, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Monthly salary (KES)')),
            ]),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Add')),
          ],
        ),
      ),
    );
    if (ok == true && mounted) {
      final r = await guard(
          context,
          () => s.api.post('staff/hr/people/', body: {
                'name': name.text,
                'email': email.text,
                'role': role,
                'job_title': title.text,
                'monthly_salary': salary.text.isEmpty ? '0' : salary.text,
              }));
      if (r != null && mounted) {
        toast(context, r['invited'] == true ? 'Added. An invitation was emailed.' : 'Added, but the email could not be sent.');
        setState(() => _key++);
      }
    }
    name.dispose();
    email.dispose();
    title.dispose();
    salary.dispose();
  }

  Future<void> _edit(Map<String, dynamic> p) async {
    final s = ses(context);
    final title = TextEditingController(text: '${p['job_title']}');
    final dept = TextEditingController(text: '${p['department']}');
    final phone = TextEditingController(text: '${p['pay_phone']}');
    final salary = TextEditingController(text: num0(p['monthly_salary']).toStringAsFixed(0));
    String status = '${p['status']}';
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setS) => AlertDialog(
          title: Text('${p['name']}'),
          content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              TextField(controller: title, decoration: const InputDecoration(labelText: 'Job title')),
              const SizedBox(height: 10),
              TextField(controller: dept, decoration: const InputDecoration(labelText: 'Department')),
              const SizedBox(height: 10),
              TextField(controller: phone, keyboardType: TextInputType.phone, decoration: const InputDecoration(labelText: 'Pay phone (M-Pesa)')),
              const SizedBox(height: 10),
              TextField(controller: salary, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Monthly salary (KES)')),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                value: status,
                decoration: const InputDecoration(labelText: 'Status'),
                items: const [
                  DropdownMenuItem(value: 'active', child: Text('Active')),
                  DropdownMenuItem(value: 'suspended', child: Text('Suspended')),
                  DropdownMenuItem(value: 'exited', child: Text('Exited')),
                ],
                onChanged: (v) => setS(() => status = v ?? status),
              ),
            ]),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
          ],
        ),
      ),
    );
    if (ok == true && mounted) {
      final r = await guard(
          context,
          () => s.api.patch('staff/hr/people/${p['id']}/', body: {
                'job_title': title.text,
                'department': dept.text,
                'pay_phone': phone.text,
                'monthly_salary': salary.text,
                'status': status,
              }));
      if (r != null && mounted) {
        toast(context, 'Saved.');
        setState(() => _key++);
      }
    }
    title.dispose();
    dept.dispose();
    phone.dispose();
    salary.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return Scaffold(
      appBar: AppBar(title: const Text('People')),
      floatingActionButton: FloatingActionButton.extended(
          onPressed: _add, icon: const Icon(Icons.person_add_alt_1), label: const Text('Add staff')),
      body: SafeArea(
        child: Loader(
          key: ValueKey(_key),
          load: () => s.api.get('staff/hr/people/'),
          builder: (context, d, reload) => ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 90), children: [
            for (final p in rows(d['items']))
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Panel(
                  onTap: () => _edit(p),
                  child: Row(children: [
                    Avatar('${p['name']}', size: 44),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text('${p['name']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                        Text('${p['job_title']} · ${p['employee_no']}', style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
                        Text(money(p['monthly_salary']), style: TextStyle(color: Brand.teal, fontWeight: FontWeight.w700, fontSize: 13)),
                      ]),
                    ),
                    Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                      Pill(roleLabel('${p['role']}')),
                      const SizedBox(height: 4),
                      Pill(nice('${p['status']}'), color: stateColor('${p['status']}')),
                    ]),
                  ]),
                ),
              ),
          ]),
        ),
      ),
    );
  }
}

// ------------------------------------------------------------------ attendance
class HrAttendanceScreen extends StatefulWidget {
  const HrAttendanceScreen({super.key});

  @override
  State<HrAttendanceScreen> createState() => _HrAttendanceScreenState();
}

class _HrAttendanceScreenState extends State<HrAttendanceScreen> {
  String _month = _monthNow();

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Attendance')),
      body: SafeArea(
        child: Column(children: [
          MonthBar(month: _month, onChange: (m) => setState(() => _month = m)),
          Expanded(
            child: Loader(
              key: ValueKey(_month),
              load: () => s.api.get('staff/hr/attendance/', query: {'month': _month}),
              builder: (context, d, reload) {
                final summary = rows(d['summary']);
                final recent = rows(d['recent']);
                return ListView(padding: const EdgeInsets.fromLTRB(16, 0, 16, 24), children: [
                  const Section('Month summary'),
                  if (summary.isEmpty) Text('No attendance this month.', style: TextStyle(color: mutedOf(context))),
                  for (final a in summary)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Panel(
                        child: Row(children: [
                          Expanded(
                            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                              Text('${a['name']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                              Text(roleLabel('${a['role']}'), style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
                            ]),
                          ),
                          Text('${a['days']} days · ${a['hours']} h', style: const TextStyle(fontWeight: FontWeight.w700)),
                          if (num0(a['late']) > 0) ...[const SizedBox(width: 8), Pill('${a['late']} late', color: Brand.warn)],
                        ]),
                      ),
                    ),
                  const Section('Latest clock-ins'),
                  for (final r in recent)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 6),
                      child: Panel(
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                        child: Row(children: [
                          Expanded(child: Text('${r['name']}', style: const TextStyle(fontWeight: FontWeight.w600))),
                          Text('${r['day']} · ${when(r['clock_in']).substring(11)} - ${r['clock_out'] == null ? '...' : when(r['clock_out']).substring(11)}',
                              style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
                        ]),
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

// ------------------------------------------------------------------ payroll
class HrPayrollScreen extends StatefulWidget {
  const HrPayrollScreen({super.key});

  @override
  State<HrPayrollScreen> createState() => _HrPayrollScreenState();
}

class _HrPayrollScreenState extends State<HrPayrollScreen> {
  String _month = _monthNow();
  int _key = 0;

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Payroll')),
      body: SafeArea(
        child: Column(children: [
          MonthBar(month: _month, onChange: (m) => setState(() => _month = m)),
          Expanded(
            child: Loader(
              key: ValueKey('$_month$_key'),
              load: () => s.api.get('staff/hr/payroll/', query: {'month': _month}),
              builder: (context, d, reload) {
                final items = rows(d['items']);
                return ListView(padding: const EdgeInsets.fromLTRB(16, 0, 16, 24), children: [
                  metricGrid([
                    Metric('Payslips', '${d['count']}'),
                    Metric('Net total', money(d['net_total']), color: Brand.teal),
                  ]),
                  const SizedBox(height: 10),
                  OutlinedButton.icon(
                    onPressed: () async {
                      final r = await guard(context, () => s.api.post('staff/hr/payroll/', body: {'month': _month}));
                      if (r != null && context.mounted) {
                        toast(context, 'Draft payslips created for $_month.');
                        setState(() => _key++);
                      }
                    },
                    icon: const Icon(Icons.playlist_add),
                    label: const Text('Create draft payslips'),
                  ),
                  const SizedBox(height: 8),
                  for (final p in items)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Panel(
                        onTap: () async {
                          await Navigator.of(context).push(MaterialPageRoute(builder: (_) => PayslipScreen(id: p['id'] as int, hr: true)));
                          if (mounted) setState(() => _key++);
                        },
                        child: Row(children: [
                          Expanded(
                            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                              Text('${p['name']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                              Text(roleLabel('${p['role']}'), style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
                            ]),
                          ),
                          Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                            Text(money(p['net']), style: const TextStyle(fontWeight: FontWeight.w800)),
                            Pill(nice('${p['status']}'), color: stateColor('${p['status']}')),
                          ]),
                        ]),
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

/// One payslip. HR sees approve / pay / edit; staff see their own read-only copy.
class PayslipScreen extends StatefulWidget {
  final int id;
  final bool hr;
  const PayslipScreen({super.key, required this.id, this.hr = false});

  @override
  State<PayslipScreen> createState() => _PayslipScreenState();
}

class _PayslipScreenState extends State<PayslipScreen> {
  int _key = 0;

  Future<void> _post(Map<String, dynamic> body) async {
    final s = ses(context);
    final r = await guard(context, () => s.api.post('staff/hr/payslips/${widget.id}/', body: body));
    if (r != null && mounted) setState(() => _key++);
  }

  Future<void> _edit(Map<String, dynamic> p) async {
    final s = ses(context);
    final fields = ['basic', 'allowances', 'paye', 'nssf', 'shif', 'housing_levy', 'other_deductions'];
    final cs = {for (final k in fields) k: TextEditingController(text: num0(p[k]).toStringAsFixed(0))};
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Edit draft payslip'),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            for (final k in fields)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: TextField(
                  controller: cs[k],
                  keyboardType: TextInputType.number,
                  decoration: InputDecoration(labelText: k.replaceAll('_', ' ')),
                ),
              ),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
        ],
      ),
    );
    if (ok == true && mounted) {
      final r = await guard(context,
          () => s.api.patch('staff/hr/payslips/${widget.id}/', body: {for (final k in fields) k: cs[k]!.text}));
      if (r != null && mounted) setState(() => _key++);
    }
    for (final c in cs.values) {
      c.dispose();
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Payslip')),
      body: SafeArea(
        child: Loader(
          key: ValueKey(_key),
          load: () => widget.hr ? s.api.get('staff/hr/payslips/${widget.id}/') : s.api.get('staff/payslips/${widget.id}/'),
          builder: (context, d, reload) {
            final p = Map<String, dynamic>.from(d['payslip'] as Map);
            final own = d['own'] == true;
            final status = '${p['status']}';
            return ListView(padding: const EdgeInsets.all(16), children: [
              Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(gradient: Brand.gradient, borderRadius: BorderRadius.circular(22)),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('${p['name']} · ${_period(p['period'])}', style: TextStyle(color: Brand.onAccent, fontWeight: FontWeight.w700)),
                  const SizedBox(height: 6),
                  Text(money(p['net']), style: TextStyle(color: Brand.onAccent, fontSize: 34, fontWeight: FontWeight.w900)),
                  Text('Net pay', style: TextStyle(color: Brand.onAccent.withOpacity(0.8))),
                ]),
              ),
              const SizedBox(height: 14),
              Panel(
                child: Column(children: [
                  KeyValue('Status', nice(status)),
                  KeyValue('Basic', money(p['basic'])),
                  KeyValue('Allowances', money(p['allowances'])),
                  KeyValue('Gross', money(p['gross']), bold: true),
                  const Divider(),
                  KeyValue('PAYE', money(p['paye'])),
                  KeyValue('NSSF', money(p['nssf'])),
                  KeyValue('SHIF', money(p['shif'])),
                  KeyValue('Housing levy', money(p['housing_levy'])),
                  KeyValue('Other deductions', money(p['other_deductions'])),
                  KeyValue('Total deductions', money(p['deductions']), bold: true),
                  if ('${p['reference']}'.isNotEmpty) KeyValue('Payment reference', '${p['reference']}'),
                ]),
              ),
              if (widget.hr && !own) ...[
                const SizedBox(height: 14),
                if (status == 'draft') ...[
                  OutlinedButton(onPressed: () => _edit(p), child: const Text('Edit amounts')),
                  const SizedBox(height: 8),
                  FilledButton(onPressed: () => _post({'action': 'approve'}), child: const Text('Approve payslip')),
                ],
                if (status == 'approved')
                  FilledButton(
                    onPressed: () async {
                      final ref = await askText(context, 'Mark as paid', 'M-Pesa or bank reference', action: 'Mark paid');
                      if (ref != null) await _post({'action': 'pay', 'reference': ref});
                    },
                    child: const Text('Mark as paid'),
                  ),
              ],
              if (widget.hr && own)
                Padding(
                  padding: const EdgeInsets.only(top: 12),
                  child: Text('You cannot approve, pay or edit your own payslip.', style: TextStyle(color: mutedOf(context))),
                ),
            ]);
          },
        ),
      ),
    );
  }
}

/// A staff member's own payslips.
class MyPayslipsScreen extends StatelessWidget {
  const MyPayslipsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return StaffPage(
      title: 'My payslips',
      load: () => s.api.get('staff/payslips/'),
      body: (context, d, reload) {
        final items = rows(d['items']);
        if (items.isEmpty) return [const SizedBox(height: 80), const EmptyState(icon: Icons.receipt_long_outlined, title: 'No payslips yet')];
        return [
          for (final p in items)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Panel(
                onTap: () => open(context, PayslipScreen(id: p['id'] as int)),
                child: Row(children: [
                  Expanded(child: Text(_period(p['period']), style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16))),
                  Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                    Text(money(p['net']), style: TextStyle(fontWeight: FontWeight.w800, color: Brand.teal)),
                    Pill(nice('${p['status']}'), color: stateColor('${p['status']}')),
                  ]),
                ]),
              ),
            ),
        ];
      },
    );
  }
}

// ------------------------------------------------------------------ jobs
class HrJobsScreen extends StatefulWidget {
  const HrJobsScreen({super.key});

  @override
  State<HrJobsScreen> createState() => _HrJobsScreenState();
}

class _HrJobsScreenState extends State<HrJobsScreen> {
  int _key = 0;

  Future<void> _new() async {
    final s = ses(context);
    final title = TextEditingController();
    final dept = TextEditingController();
    final desc = TextEditingController();
    String role = 'support';
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setS) => AlertDialog(
          title: const Text('Post a job'),
          content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              TextField(controller: title, decoration: const InputDecoration(labelText: 'Job title')),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                value: role,
                decoration: const InputDecoration(labelText: 'System role'),
                items: [for (final r in Session.staffRoles.toList()..sort()) DropdownMenuItem(value: r, child: Text(roleLabel(r)))],
                onChanged: (v) => setS(() => role = v ?? role),
              ),
              const SizedBox(height: 10),
              TextField(controller: dept, decoration: const InputDecoration(labelText: 'Department')),
              const SizedBox(height: 10),
              TextField(controller: desc, minLines: 3, maxLines: 6, decoration: const InputDecoration(labelText: 'Description')),
            ]),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Post')),
          ],
        ),
      ),
    );
    if (ok == true && mounted) {
      final r = await guard(
          context,
          () => s.api.post('staff/hr/jobs/', body: {'title': title.text, 'role': role, 'department': dept.text, 'description': desc.text}));
      if (r != null && mounted) setState(() => _key++);
    }
    title.dispose();
    dept.dispose();
    desc.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Jobs')),
      floatingActionButton: FloatingActionButton.extended(onPressed: _new, icon: const Icon(Icons.add), label: const Text('Post a job')),
      body: SafeArea(
        child: Loader(
          key: ValueKey(_key),
          load: () => s.api.get('staff/hr/jobs/'),
          builder: (context, d, reload) {
            final items = rows(d['items']);
            return ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 90), children: [
              if (items.isEmpty) const EmptyState(icon: Icons.work_outline, title: 'No jobs posted'),
              for (final j in items)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Panel(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Row(children: [
                        Expanded(child: Text('${j['title']}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16))),
                        Pill(nice('${j['status']}'), color: j['status'] == 'open' ? Brand.ok : Brand.warn),
                      ]),
                      Text('${j['department']} · ${roleLabel('${j['role']}')} · ${j['applications'] ?? 0} applications',
                          style: TextStyle(color: mutedOf(context), fontSize: 13)),
                      if (j['status'] == 'open')
                        Align(
                          alignment: Alignment.centerRight,
                          child: TextButton(
                            onPressed: () async {
                              final r = await guard(context, () => s.api.post('staff/hr/jobs/', body: {'close': j['id']}));
                              if (r != null && mounted) setState(() => _key++);
                            },
                            child: const Text('Close job'),
                          ),
                        ),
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

// ------------------------------------------------------------------ applications
class HrApplicationsScreen extends StatefulWidget {
  const HrApplicationsScreen({super.key});

  @override
  State<HrApplicationsScreen> createState() => _HrApplicationsScreenState();
}

class _HrApplicationsScreenState extends State<HrApplicationsScreen> {
  String _status = '';
  int _key = 0;

  Future<void> _manage(Map<String, dynamic> a, List<String> statuses) async {
    final s = ses(context);
    final pick = await pickOne(context, '${a['name']} · ${a['job']}', [
      for (final x in statuses)
        if (x != 'hired') MapEntry(x, 'Mark as ${nice(x)}'),
      const MapEntry('hire', 'Hire and send invitation'),
    ]);
    if (pick == null || !mounted) return;
    if (pick == 'hire' && !await confirm(context, 'Hire ${a['name']}?', 'A staff account is created and an invitation is emailed.', action: 'Hire')) return;
    if (!mounted) return;
    final r = await guard(context, () => s.api.post('staff/hr/applications/', body: {'id': a['id'], 'action': pick}));
    if (r != null && mounted) setState(() => _key++);
  }

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Applications')),
      body: SafeArea(
        child: Loader(
          key: ValueKey('$_status$_key'),
          load: () => s.api.get('staff/hr/applications/', query: {if (_status.isNotEmpty) 'status': _status}),
          builder: (context, d, reload) {
            final statuses = ((d['statuses'] as List?) ?? const []).map((e) => '$e').toList();
            final items = rows(d['items']);
            return ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 24), children: [
              SizedBox(
                height: 42,
                child: ListView(scrollDirection: Axis.horizontal, children: [
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(label: const Text('All'), selected: _status.isEmpty, onSelected: (_) => setState(() => _status = '')),
                  ),
                  for (final x in statuses)
                    Padding(
                      padding: const EdgeInsets.only(right: 8),
                      child: ChoiceChip(label: Text(nice(x)), selected: _status == x, onSelected: (_) => setState(() => _status = x)),
                    ),
                ]),
              ),
              const SizedBox(height: 8),
              if (items.isEmpty) const EmptyState(icon: Icons.inbox_outlined, title: 'No applications'),
              for (final a in items)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Panel(
                    onTap: () => _manage(a, statuses),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Row(children: [
                        Expanded(child: Text('${a['name']}', style: const TextStyle(fontWeight: FontWeight.w800))),
                        Pill(nice('${a['status']}'), color: stateColor('${a['status']}')),
                      ]),
                      Text('${a['job']} · ${a['email']}', style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
                      if ('${a['cover_letter']}'.isNotEmpty)
                        Padding(
                          padding: const EdgeInsets.only(top: 6),
                          child: Text('${a['cover_letter']}', maxLines: 3, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 13)),
                        ),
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
