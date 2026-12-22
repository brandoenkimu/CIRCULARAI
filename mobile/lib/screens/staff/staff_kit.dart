import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/session.dart';
import '../../core/theme.dart';
import '../../widgets/common.dart';

/// Small helpers shared by all staff screens.

Session ses(BuildContext c) => Session.read(c);

void open(BuildContext c, Widget page) =>
    Navigator.of(c).push(MaterialPageRoute(builder: (_) => page));

String nice(String s) => s.isEmpty ? s : s[0].toUpperCase() + s.substring(1).replaceAll('_', ' ');

double num0(dynamic v) => v is num ? v.toDouble() : (double.tryParse('$v') ?? 0);

String money(dynamic v) {
  final n = num0(v).round();
  final s = n.abs().toString();
  final b = StringBuffer();
  for (var i = 0; i < s.length; i++) {
    if (i > 0 && (s.length - i) % 3 == 0) b.write(',');
    b.write(s[i]);
  }
  return 'KES ${n < 0 ? '-' : ''}$b';
}

List<Map<String, dynamic>> rows(dynamic v) =>
    ((v as List?) ?? const []).map((e) => Map<String, dynamic>.from(e as Map)).toList();

String when(dynamic iso) {
  final s = iso?.toString() ?? '';
  if (s.length < 16) return s;
  return '${s.substring(0, 10)} ${s.substring(11, 16)}';
}

Color stateColor(String s) {
  switch (s) {
    case 'ok':
    case 'paid':
    case 'active':
    case 'hired':
    case 'solved':
    case 'resolved':
      return Brand.ok;
    case 'bad':
    case 'suspended':
    case 'rejected':
    case 'exited':
      return Brand.bad;
    case 'warn':
    case 'draft':
    case 'pending':
    case 'open':
    case 'approved':
      return Brand.warn;
    default:
      return Brand.blue;
  }
}

/// A standard staff page: app bar, pull-to-refresh data and an optional action button.
class StaffPage extends StatelessWidget {
  final String title;
  final Future<Map<String, dynamic>> Function() load;
  final List<Widget> Function(BuildContext context, Map<String, dynamic> d, Future<void> Function() reload) body;
  final Widget? fab;
  final List<Widget>? actions;
  const StaffPage({super.key, required this.title, required this.load, required this.body, this.fab, this.actions});

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text(title), actions: actions),
        floatingActionButton: fab,
        body: SafeArea(
          child: Loader(
            load: load,
            builder: (context, d, reload) => ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 90),
              children: body(context, d, reload),
            ),
          ),
        ),
      );
}

/// Ask for one line of text. Returns null when cancelled.
Future<String?> askText(BuildContext context, String title, String label,
    {String initial = '', TextInputType? keyboard, String action = 'Save', bool multiline = false}) async {
  final c = TextEditingController(text: initial);
  final r = await showDialog<String>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(title),
      content: TextField(
        controller: c,
        autofocus: true,
        keyboardType: keyboard,
        minLines: multiline ? 3 : 1,
        maxLines: multiline ? 6 : 1,
        decoration: InputDecoration(labelText: label),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(ctx, c.text.trim()), child: Text(action)),
      ],
    ),
  );
  c.dispose();
  return r;
}

Future<bool> confirm(BuildContext context, String title, String text, {String action = 'Yes'}) async {
  final r = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(title),
      content: Text(text),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(action)),
      ],
    ),
  );
  return r == true;
}

/// Pick one option from a list in a bottom sheet.
Future<String?> pickOne(BuildContext context, String title, List<MapEntry<String, String>> options) {
  return showModalBottomSheet<String>(
    context: context,
    showDragHandle: true,
    builder: (ctx) => SafeArea(
      child: ListView(shrinkWrap: true, padding: const EdgeInsets.fromLTRB(16, 0, 16, 16), children: [
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Text(title, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
        ),
        for (final o in options)
          ListTile(title: Text(o.value), onTap: () => Navigator.pop(ctx, o.key)),
      ]),
    ),
  );
}

/// A compact label / value block used for headline numbers.
class Metric extends StatelessWidget {
  final String label;
  final String value;
  final Color? color;
  const Metric(this.label, this.value, {super.key, this.color});

  @override
  Widget build(BuildContext context) => Panel(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(value, style: TextStyle(fontSize: 22, fontWeight: FontWeight.w900, color: color)),
          const SizedBox(height: 2),
          Text(label, style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
        ]),
      );
}

/// Metrics in a two-column grid.
Widget metricGrid(List<Metric> items) => GridView.count(
      crossAxisCount: 2,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      mainAxisSpacing: 10,
      crossAxisSpacing: 10,
      childAspectRatio: 1.9,
      children: items,
    );

/// Horizontal bars for "name -> value" lists (materials by kg, areas by kg...).
class BarList extends StatelessWidget {
  final List<Map<String, dynamic>> items;
  final String nameKey;
  final String valueKey;
  final String unit;
  const BarList({super.key, required this.items, this.nameKey = 'name', this.valueKey = 'kg', this.unit = ' kg'});

  @override
  Widget build(BuildContext context) {
    var top = 0.0;
    for (final i in items) {
      final v = num0(i[valueKey]);
      if (v > top) top = v;
    }
    if (top <= 0) top = 1;
    return Column(children: [
      for (final i in items)
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 5),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Expanded(child: Text('${i[nameKey]}', style: const TextStyle(fontWeight: FontWeight.w600))),
              Text('${num0(i[valueKey]).toStringAsFixed(num0(i[valueKey]) % 1 == 0 ? 0 : 1)}$unit',
                  style: TextStyle(color: mutedOf(context), fontSize: 13)),
            ]),
            const SizedBox(height: 4),
            ClipRRect(
              borderRadius: BorderRadius.circular(6),
              child: TweenAnimationBuilder<double>(
                tween: Tween<double>(begin: 0, end: num0(i[valueKey]) / top),
                duration: const Duration(milliseconds: 700),
                curve: Curves.easeOutCubic,
                builder: (context, v, _) => LinearProgressIndicator(
                  value: v,
                  minHeight: 9,
                  color: Brand.teal,
                  backgroundColor: Brand.teal.withOpacity(0.12),
                ),
              ),
            ),
          ]),
        ),
    ]);
  }
}

/// Tiny column chart for a list of numbers (activity per hour, revenue per day).
class MiniBars extends StatelessWidget {
  final List<double> values;
  final double height;
  const MiniBars(this.values, {super.key, this.height = 70});

  @override
  Widget build(BuildContext context) {
    var top = 0.0;
    for (final v in values) {
      if (v > top) top = v;
    }
    if (top <= 0) top = 1;
    return SizedBox(
      height: height,
      child: Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
        for (final v in values)
          Expanded(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 1.5),
              child: TweenAnimationBuilder<double>(
                tween: Tween<double>(begin: 0, end: v / top),
                duration: const Duration(milliseconds: 600),
                builder: (context, f, _) => Container(
                  height: 4 + (height - 4) * f,
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                        begin: Alignment.bottomCenter, end: Alignment.topCenter, colors: [Brand.teal, Brand.blue]),
                    borderRadius: BorderRadius.circular(4),
                  ),
                ),
              ),
            ),
          ),
      ]),
    );
  }
}

/// Show any JSON value as readable cards (used where the server's shape is open-ended).
class DataTree extends StatelessWidget {
  final dynamic data;
  const DataTree(this.data, {super.key});

  String _pretty(dynamic v) {
    if (v is double) return v.toStringAsFixed(v % 1 == 0 ? 0 : 2);
    if (v is List) return v.map(_pretty).join(', ');
    if (v is Map) return v.entries.map((e) => '${e.key}: ${_pretty(e.value)}').join(' · ');
    return '$v';
  }

  @override
  Widget build(BuildContext context) {
    final d = data;
    if (d is List) {
      if (d.isEmpty) return Text('Nothing to show.', style: TextStyle(color: mutedOf(context)));
      return Column(children: [
        for (final e in d)
          Padding(padding: const EdgeInsets.only(bottom: 8), child: Panel(child: _entry(context, e))),
      ]);
    }
    if (d is Map) return Panel(child: _entry(context, d));
    return Text(_pretty(d));
  }

  Widget _entry(BuildContext context, dynamic e) {
    if (e is Map) {
      return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        for (final kv in e.entries)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 3),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              SizedBox(
                width: 110,
                child: Text('${kv.key}'.replaceAll('_', ' '), style: TextStyle(color: mutedOf(context), fontSize: 13)),
              ),
              Expanded(child: Text(_pretty(kv.value), style: const TextStyle(fontWeight: FontWeight.w600))),
            ]),
          ),
      ]);
    }
    return Text(_pretty(e));
  }
}

/// Month switcher ('2026-11') used by attendance and payroll.
class MonthBar extends StatelessWidget {
  final String month;
  final void Function(String month) onChange;
  const MonthBar({super.key, required this.month, required this.onChange});

  String _shift(int by) {
    final p = month.split('-');
    var y = int.tryParse(p[0]) ?? DateTime.now().year;
    var m = (int.tryParse(p.length > 1 ? p[1] : '1') ?? 1) + by;
    while (m < 1) {
      m += 12;
      y -= 1;
    }
    while (m > 12) {
      m -= 12;
      y += 1;
    }
    return '$y-${m < 10 ? '0$m' : '$m'}';
  }

  @override
  Widget build(BuildContext context) => Row(mainAxisAlignment: MainAxisAlignment.center, children: [
        IconButton(onPressed: () => onChange(_shift(-1)), icon: const Icon(Icons.chevron_left)),
        Text(month, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
        IconButton(onPressed: () => onChange(_shift(1)), icon: const Icon(Icons.chevron_right)),
      ]);
}

/// A label + value field that opens a list to choose from. Replaces dropdowns, whose label can collide with the value.
class ChoiceField extends StatelessWidget {
  final String label;
  final String value; // the selected key
  final List<MapEntry<String, String>> options; // key -> text shown
  final void Function(String key) onChanged;
  const ChoiceField({super.key, required this.label, required this.value, required this.options, required this.onChanged});

  @override
  Widget build(BuildContext context) {
    var shown = value;
    for (final o in options) {
      if (o.key == value) shown = o.value;
    }
    return InkWell(
      borderRadius: BorderRadius.circular(14),
      onTap: () async {
        final k = await pickOne(context, label, options);
        if (k != null) onChanged(k);
      },
      child: Container(
        padding: const EdgeInsets.fromLTRB(16, 10, 12, 10),
        decoration: BoxDecoration(color: Brand.skin.panel2, borderRadius: BorderRadius.circular(14)),
        child: Row(children: [
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
              Text(label, style: TextStyle(color: mutedOf(context), fontSize: 12)),
              const SizedBox(height: 3),
              Text(shown, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
            ]),
          ),
          Icon(Icons.keyboard_arrow_down, color: mutedOf(context)),
        ]),
      ),
    );
  }
}


/// A list that grows a page at a time. [first] is page 1 (already loaded); when [fetch] is given, "Load more"
/// asks the server for the next page, otherwise it just reveals more of [first] ([per] at a time).
class MoreItems extends StatefulWidget {
  final List<Map<String, dynamic>> first;
  final bool hasMore;
  final Future<Map<String, dynamic>> Function(int page)? fetch;
  final String itemsKey;
  final int per;
  final Widget Function(BuildContext context, Map<String, dynamic> item) builder;
  const MoreItems({
    super.key,
    required this.first,
    required this.builder,
    this.hasMore = false,
    this.fetch,
    this.itemsKey = 'items',
    this.per = 10,
  });

  @override
  State<MoreItems> createState() => _MoreItemsState();
}

class _MoreItemsState extends State<MoreItems> {
  late List<Map<String, dynamic>> _all = List.of(widget.first);
  late bool _more = widget.fetch != null ? widget.hasMore : false;
  int _page = 1;
  int _shown = 0;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _shown = widget.fetch != null ? _all.length : widget.per;
  }

  Future<void> _next() async {
    if (widget.fetch == null) {
      setState(() => _shown += widget.per);
      return;
    }
    setState(() => _busy = true);
    try {
      final r = await widget.fetch!(_page + 1);
      _page += 1;
      _all.addAll(rows(r[widget.itemsKey]));
      _more = r['has_more'] == true;
      _shown = _all.length;
    } catch (_) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Could not load more. Check your connection.')));
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final visible = widget.fetch != null ? _all : _all.take(_shown).toList();
    final more = widget.fetch != null ? _more : _shown < _all.length;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      for (final it in visible) widget.builder(context, it),
      if (visible.isNotEmpty)
        Padding(
          padding: const EdgeInsets.only(top: 4, bottom: 8),
          child: Text(
            more ? 'Showing ${visible.length}${widget.fetch == null ? ' of ${_all.length}' : ''}' : 'Showing all ${visible.length}',
            textAlign: TextAlign.center,
            style: TextStyle(color: mutedOf(context), fontSize: 12),
          ),
        ),
      if (more)
        Center(
          child: OutlinedButton.icon(
            onPressed: _busy ? null : _next,
            icon: _busy
                ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.expand_more),
            label: Text(_busy ? 'Loading' : 'Load more'),
          ),
        ),
    ]);
  }
}

/// App bar button: choose Excel, PDF or CSV; the server makes a branded report and the phone opens the download.
Widget exportAction(BuildContext context, String key) => PopupMenuButton<String>(
      icon: const Icon(Icons.download_outlined),
      tooltip: 'Download report',
      onSelected: (fmt) async {
        final s = ses(context);
        final messenger = ScaffoldMessenger.of(context);
        try {
          final r = await s.api.post('staff/export-link/', body: {'key': key, 'fmt': fmt});
          final ok = await launchUrl(Uri.parse('${r['url']}'), mode: LaunchMode.externalApplication);
          if (!ok) messenger.showSnackBar(const SnackBar(content: Text('Could not open the download.')));
        } catch (e) {
          messenger.showSnackBar(SnackBar(content: Text('Could not prepare the report: $e')));
        }
      },
      itemBuilder: (_) => const [
        PopupMenuItem(value: 'xlsx', child: Text('Excel (.xlsx)')),
        PopupMenuItem(value: 'pdf', child: Text('PDF (print-ready)')),
        PopupMenuItem(value: 'csv', child: Text('CSV (plain data)')),
      ],
    );
