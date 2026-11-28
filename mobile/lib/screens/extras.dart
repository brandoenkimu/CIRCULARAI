import 'dart:async';

import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/api.dart';
import '../core/format.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/common.dart';
import '../widgets/map.dart';

/// Open a page of the website (terms, privacy, certificate...) in the phone's browser.
Future<void> openSite(BuildContext context, String path) async {
  final base = Session.read(context).baseUrl.replaceAll(RegExp(r'/+$'), '');
  final ok = await launchUrl(Uri.parse('$base$path'), mode: LaunchMode.externalApplication);
  if (!ok && context.mounted) toast(context, 'Could not open the page.', error: true);
}

// ------------------------------------------------------------- ratings and disputes
/// Stars + comment for a finished job. kind: pickup | order | product.
Future<void> showReviewDialog(BuildContext context, String kind, int ref) async {
  final s = Session.read(context);
  Map<String, dynamic> info;
  try {
    info = await s.api.get('reviews/$kind/$ref/');
  } on ApiException catch (e) {
    if (context.mounted) toast(context, e.message, error: true);
    return;
  }
  if (!context.mounted) return;
  final other = info['other'] as Map<String, dynamic>;
  final mine = info['mine'] as Map<String, dynamic>?;
  var stars = (mine?['stars'] as int?) ?? 5;
  final comment = TextEditingController(text: (mine?['comment'] as String?) ?? '');
  final rating = other['rating'] as Map<String, dynamic>?;
  await showDialog<void>(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setS) => AlertDialog(
        title: Text(mine == null ? 'Rate ${other['name']}' : 'Your review'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          if (rating != null && rating['avg'] != null)
            Text('Average ${rating['avg']} from ${rating['n']} reviews', style: TextStyle(color: mutedOf(ctx))),
          const SizedBox(height: 10),
          Row(mainAxisAlignment: MainAxisAlignment.center, children: [
            for (var i = 1; i <= 5; i++)
              IconButton(
                onPressed: mine == null ? () => setS(() => stars = i) : null,
                icon: Icon(i <= stars ? Icons.star_rounded : Icons.star_outline_rounded, color: Brand.warn, size: 34),
              ),
          ]),
          TextField(
            controller: comment,
            enabled: mine == null,
            maxLength: 300,
            maxLines: 3,
            decoration: const InputDecoration(hintText: 'Say a few words (optional)'),
          ),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Close')),
          if (mine == null)
            FilledButton(
              onPressed: () async {
                try {
                  await s.api.post('reviews/$kind/$ref/', body: {'stars': stars, 'comment': comment.text.trim()});
                  if (ctx.mounted) Navigator.pop(ctx);
                  if (context.mounted) toast(context, 'Thanks for your review.');
                } on ApiException catch (e) {
                  if (ctx.mounted) toast(ctx, e.message, error: true);
                }
              },
              child: const Text('Send'),
            ),
        ],
      ),
    ),
  );
  comment.dispose();
}

Future<void> showDisputeDialog(BuildContext context, String kind, int ref) async {
  final s = Session.read(context);
  final reason = TextEditingController();
  final ok = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: const Text('Report a problem'),
      content: Column(mainAxisSize: MainAxisSize.min, children: [
        Text('The support team will look into it and reply.', style: TextStyle(color: mutedOf(ctx))),
        const SizedBox(height: 10),
        TextField(controller: reason, maxLength: 400, maxLines: 4, decoration: const InputDecoration(hintText: 'What went wrong?')),
      ]),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Send report')),
      ],
    ),
  );
  if (ok == true && context.mounted) {
    final r = await guard(context, () => s.api.post('disputes/$kind/$ref/', body: {'reason': reason.text.trim()}));
    if (r != null && context.mounted) toast(context, 'Your report was sent to the support team.');
  }
  reason.dispose();
}

/// Review + report buttons shown under a finished order, pickup or product order.
class AfterSaleButtons extends StatelessWidget {
  final String kind;
  final int refId;
  const AfterSaleButtons({required this.kind, required this.refId});

  @override
  Widget build(BuildContext context) => Row(children: [
        Expanded(
          child: OutlinedButton.icon(
            onPressed: () => showReviewDialog(context, kind, refId),
            icon: const Icon(Icons.star_outline_rounded),
            label: const Text('Rate'),
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: OutlinedButton.icon(
            onPressed: () => showDisputeDialog(context, kind, refId),
            icon: const Icon(Icons.flag_outlined),
            label: const Text('Report'),
          ),
        ),
      ]);
}

// ------------------------------------------------------------------------ receipt
class ReceiptScreen extends StatelessWidget {
  final int paymentId;
  const ReceiptScreen({required this.paymentId});

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Receipt')),
      body: SafeArea(
        child: Loader(
          load: () => s.api.get('payments/$paymentId/receipt/'),
          builder: (context, d, reload) {
            final r = d['receipt'] as Map<String, dynamic>;
            return ListView(padding: const EdgeInsets.all(16), children: [
              Panel(
                child: Column(children: [
                  const Icon(Icons.verified_rounded, color: Brand.ok, size: 48),
                  const SizedBox(height: 8),
                  const Text('Payment received', style: TextStyle(fontSize: 20, fontWeight: FontWeight.w800)),
                  const SizedBox(height: 4),
                  Text(kes(r['amount'] as num), style: const TextStyle(fontSize: 30, fontWeight: FontWeight.w900, color: Brand.teal)),
                  const Divider(height: 28),
                  KeyValue('For', r['what'] as String),
                  KeyValue('M-Pesa code', r['mpesa_code'] as String),
                  KeyValue('Phone', r['phone'] as String),
                  KeyValue('Paid by', r['payer'] as String),
                  KeyValue('Date', dateTime(r['paid_at'] as String?)),
                ]),
              ),
              const SizedBox(height: 10),
              Text('Keep this receipt. Take a screenshot to share it.', textAlign: TextAlign.center, style: TextStyle(color: mutedOf(context))),
            ]);
          },
        ),
      ),
    );
  }
}

// ------------------------------------------------------------------------- impact
class ImpactScreen extends StatelessWidget {
  const ImpactScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Our impact')),
      body: SafeArea(
        child: Loader(
          load: () => s.api.get('impact/'),
          builder: (context, d, reload) {
            final m = d['members'] as Map<String, dynamic>;
            return ListView(padding: const EdgeInsets.all(16), children: [
              Container(
                padding: const EdgeInsets.all(22),
                decoration: BoxDecoration(gradient: Brand.gradient, borderRadius: BorderRadius.circular(22)),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  const Text('Recovered on CircularAI', style: TextStyle(color: Color(0xCC03140F), fontWeight: FontWeight.w600)),
                  Text(kg(d['recovered_kg'] as num), style: const TextStyle(color: Color(0xFF03140F), fontSize: 38, fontWeight: FontWeight.w900)),
                  Text('${d['co2']} kg CO2 avoided · ${d['count']} deals', style: const TextStyle(color: Color(0xCC03140F))),
                ]),
              ),
              const SizedBox(height: 14),
              GridView.count(
                crossAxisCount: 3,
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                mainAxisSpacing: 10,
                crossAxisSpacing: 10,
                childAspectRatio: 1.1,
                children: [
                  StatTile(icon: Icons.recycling, value: '${m['generators']}', label: 'Generators'),
                  StatTile(icon: Icons.local_shipping_outlined, value: '${m['collectors']}', label: 'Collectors'),
                  StatTile(icon: Icons.factory_outlined, value: '${m['recyclers']}', label: 'Recyclers'),
                ],
              ),
              const Section('Your own certificate'),
              Panel(
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  Text('A signed certificate of the material you sold. Anyone can verify it.', style: TextStyle(color: mutedOf(context))),
                  const SizedBox(height: 12),
                  GradientButton(
                    label: 'Open my certificate',
                    icon: Icons.workspace_premium_outlined,
                    onPressed: () async {
                      final r = await guard(context, () => s.api.get('certificate/'));
                      if (r != null && context.mounted) await openSite(context, r['path'] as String);
                    },
                  ),
                ]),
              ),
            ]);
          },
        ),
      ),
    );
  }
}

// ------------------------------------------------------------------------- survey
class SurveyScreen extends StatefulWidget {
  const SurveyScreen({super.key});

  @override
  State<SurveyScreen> createState() => _SurveyScreenState();
}

class _SurveyScreenState extends State<SurveyScreen> {
  List<String> _items = [];
  List<Map<String, dynamic>> _tasks = [];
  final Map<int, int> _a = {};
  final Set<String> _done = {};
  final _comment = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _comment.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final s = Session.read(context);
    try {
      final r = await s.api.get('survey/');
      if (!mounted) return;
      setState(() {
        _items = (r['items'] as List<dynamic>).cast<String>();
        _tasks = (r['tasks'] as List<dynamic>).cast<Map<String, dynamic>>();
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _send() async {
    if (_a.length < 10) {
      toast(context, 'Please answer every question.', error: true);
      return;
    }
    final s = Session.of(context);
    setState(() => _busy = true);
    final r = await guard(context, () => s.api.post('survey/', body: {
          for (final e in _a.entries) 'q${e.key}': e.value,
          'tasks': _done.toList(),
          'comment': _comment.text.trim(),
        }));
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) {
      toast(context, 'Thank you. Your answers were saved.');
      Navigator.of(context).pop();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Usability survey')),
      body: SafeArea(
        child: _items.isEmpty
            ? (_error != null ? ErrorView(message: _error!, onRetry: _load) : const Center(child: CircularProgressIndicator()))
            : ListView(padding: const EdgeInsets.all(16), children: [
                Text('1 = strongly disagree, 5 = strongly agree', style: TextStyle(color: mutedOf(context))),
                const SizedBox(height: 10),
                for (var i = 0; i < _items.length; i++)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Panel(
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text('${i + 1}. ${_items[i]}', style: const TextStyle(fontWeight: FontWeight.w600)),
                        const SizedBox(height: 8),
                        Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
                          for (var v = 1; v <= 5; v++)
                            ChoiceChip(
                              label: Text('$v'),
                              selected: _a[i + 1] == v,
                              onSelected: (_) => setState(() => _a[i + 1] = v),
                            ),
                        ]),
                      ]),
                    ),
                  ),
                const Section('Which did you try?'),
                Wrap(spacing: 8, runSpacing: 8, children: [
                  for (final t in _tasks)
                    FilterChip(
                      label: Text(t['label'] as String),
                      selected: _done.contains(t['id']),
                      onSelected: (v) => setState(() => v ? _done.add(t['id'] as String) : _done.remove(t['id'] as String)),
                    ),
                ]),
                const SizedBox(height: 14),
                TextField(controller: _comment, maxLength: 600, maxLines: 4, decoration: const InputDecoration(labelText: 'Anything else? (optional)')),
                const SizedBox(height: 10),
                GradientButton(label: 'Submit', busy: _busy, onPressed: _send),
              ]),
      ),
    );
  }
}

// --------------------------------------------------------------------------- help
class HelpScreen extends StatelessWidget {
  const HelpScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Help centre')),
      body: SafeArea(
        child: Loader(
          load: () => s.api.get('help/'),
          builder: (context, d, reload) {
            final sections = (d['sections'] as List<dynamic>).cast<Map<String, dynamic>>();
            return ListView(padding: const EdgeInsets.all(16), children: [
              for (final sec in sections) ...[
                Section(sec['title'] as String),
                for (final it in (sec['items'] as List<dynamic>).cast<Map<String, dynamic>>())
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Card(
                      child: Theme(
                        data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
                        child: ExpansionTile(
                          title: Text(it['q'] as String, style: const TextStyle(fontWeight: FontWeight.w700)),
                          childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 14),
                          expandedCrossAxisAlignment: CrossAxisAlignment.start,
                          children: [Text(it['a'] as String)],
                        ),
                      ),
                    ),
                  ),
              ],
              const Section('Still stuck?'),
              Text('Open a ticket from Help and support and an agent will reply in chat.', style: TextStyle(color: mutedOf(context))),
              const SizedBox(height: 10),
              Row(children: [
                Expanded(child: OutlinedButton(onPressed: () => openSite(context, '/terms/'), child: const Text('Terms'))),
                const SizedBox(width: 10),
                Expanded(child: OutlinedButton(onPressed: () => openSite(context, '/privacy/'), child: const Text('Privacy'))),
                const SizedBox(width: 10),
                Expanded(child: OutlinedButton(onPressed: () => openSite(context, '/how-it-works/'), child: const Text('How it works'))),
              ]),
            ]);
          },
        ),
      ),
    );
  }
}

// ------------------------------------------------------------------ live tracking
/// Follow the collector on a map while the pickup is on its way.
class TrackScreen extends StatefulWidget {
  final int pickupId;
  const TrackScreen({required this.pickupId});

  @override
  State<TrackScreen> createState() => _TrackScreenState();
}

class _TrackScreenState extends State<TrackScreen> {
  Map<String, dynamic>? _d;
  String? _error;
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _fetch();
    _timer = Timer.periodic(const Duration(seconds: 6), (_) => _fetch());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _fetch() async {
    final s = Session.read(context);
    try {
      final r = await s.api.get('pickups/${widget.pickupId}/where/');
      if (mounted) setState(() {
        _d = r;
        _error = null;
      });
    } on ApiException catch (e) {
      if (mounted && _d == null) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final d = _d;
    return Scaffold(
      appBar: AppBar(title: const Text('Track pickup')),
      body: SafeArea(
        child: d == null
            ? (_error != null ? ErrorView(message: _error!, onRetry: _fetch) : const Center(child: CircularProgressIndicator()))
            : ListView(padding: const EdgeInsets.all(16), children: [
                Builder(builder: (context) {
                  final dest = d['dest'] as Map<String, dynamic>;
                  final dLat = (dest['lat'] as num).toDouble();
                  final dLon = (dest['lon'] as num).toDouble();
                  final live = d['live'] == true;
                  final cLat = (d['lat'] as num?)?.toDouble();
                  final cLon = (d['lon'] as num?)?.toDouble();
                  return AppMap(
                    height: 340,
                    centerLat: live && cLat != null ? (cLat + dLat) / 2 : dLat,
                    centerLon: live && cLon != null ? (cLon + dLon) / 2 : dLon,
                    zoom: live ? 13 : 14,
                    pins: [
                      MapPin(dLat, dLon, color: Brand.warn, icon: Icons.home_rounded),
                      if (live && cLat != null && cLon != null) MapPin(cLat, cLon, color: Brand.teal, icon: Icons.local_shipping),
                    ],
                  );
                }),
                const SizedBox(height: 14),
                Panel(
                  child: Column(children: [
                    KeyValue('Collector', (d['name'] as String).isEmpty ? 'Not assigned yet' : d['name'] as String),
                    KeyValue('Status', statusLabel(d['status'] as String)),
                    KeyValue('Live position', d['live'] == true ? 'Yes' : 'Not shared right now'),
                    if (d['dist'] != null) KeyValue('Distance to pickup', '${d['dist']} km', bold: true),
                  ]),
                ),
              ]),
      ),
    );
  }
}
