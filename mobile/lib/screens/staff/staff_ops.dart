import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../../widgets/common.dart';
import '../../widgets/forecast_chart.dart';
import 'staff_kit.dart';

// ------------------------------------------------------------------ adoption
class AdoptionScreen extends StatefulWidget {
  const AdoptionScreen({super.key});

  @override
  State<AdoptionScreen> createState() => _AdoptionScreenState();
}

class _AdoptionScreenState extends State<AdoptionScreen> {
  int _key = 0;

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Adoption'), actions: [exportAction(context, 'adoption')]),
      body: SafeArea(
        child: Loader(
          key: ValueKey(_key),
          load: () => s.api.get('staff/adoption/'),
          builder: (context, d, reload) {
            final funnel = rows(d['funnel']);
            final remind = (d['to_remind'] as Map?) ?? const {};
            final toSend = num0(remind['install']).round() + num0(remind['scan']).round();
            return ListView(physics: const AlwaysScrollableScrollPhysics(), padding: const EdgeInsets.fromLTRB(16, 8, 16, 90), children: [
              metricGrid([
                Metric('Members', '${d['members']}'),
                Metric('This week', '+${d['signups_7d']}'),
                Metric('Installed the app', '${d['installed']} (${d['installed_pct']}%)', color: Brand.ok),
                Metric('Active this week', '${d['active_7d']} (${d['active_7d_pct']}%)'),
                Metric('Scanned once', '${d['scanned']} (${d['scanned_pct']}%)'),
                Metric('Listed an item', '${d['listed']} (${d['listed_pct']}%)'),
              ]),
              const Section('Where members installed'),
              Panel(
                child: Text('Android ${d['android']}  ·  iPhone ${d['ios']}  ·  Web app ${d['web_app']}  ·  Not installed ${d['not_installed']}'),
              ),
              const Section('From sign-up to first listing'),
              Panel(child: BarList(items: [for (final f in funnel) {'name': f['label'], 'n': f['n']}], valueKey: 'n', unit: '')),
              const Section('Sign-ups, last 30 days'),
              Panel(child: MiniBars(rows(d['daily']).map((e) => num0(e['n'])).toList(), height: 80)),
              const SizedBox(height: 14),
              Text(
                'An install is counted when the member opens the app after signing in. Members who joined 2+ days ago without the app (or a first scan) get one reminder a week, up to three, in the app and as a phone push.',
                style: TextStyle(color: mutedOf(context), fontSize: 12.5),
              ),
              if (s.role == 'admin') ...[
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: toSend == 0
                      ? null
                      : () async {
                          final r = await guard(context, () => s.api.post('staff/adoption/'));
                          if (r != null && context.mounted) {
                            final sent = (r['sent'] as Map?) ?? const {};
                            toast(context, 'Sent: ${sent['install']} install reminders, ${sent['scan']} first-scan reminders.');
                            setState(() => _key++);
                          }
                        },
                  child: Text('Send reminders now ($toSend)'),
                ),
              ],
            ]);
          },
        ),
      ),
    );
  }
}

// ------------------------------------------------------------------ tickets
class StaffTicketsScreen extends StatelessWidget {
  const StaffTicketsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return StaffPage(
      title: 'Support tickets',
      load: () => s.api.get('staff/tickets/'),
      body: (context, d, reload) {
        final items = rows(d['items']);
        if (items.isEmpty) return [const SizedBox(height: 80), const EmptyState(icon: Icons.support_agent, title: 'No tickets')];
        return [
          for (final t in items)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Panel(
                onTap: () async {
                  final pick = await pickOne(context, '#${t['id']} ${t['subject']}', const [
                    MapEntry('open', 'Open'),
                    MapEntry('pending', 'Pending'),
                    MapEntry('solved', 'Solved'),
                  ]);
                  if (pick == null || !context.mounted) return;
                  final r = await guard(context, () => s.api.post('staff/tickets/', body: {'id': t['id'], 'status': pick}));
                  if (r != null) await reload();
                },
                child: Row(children: [
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('${t['subject']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                      Text('${(t['user'] as Map?)?['name'] ?? ''} · ${when(t['created'])}${'${t['agent']}'.isEmpty ? '' : ' · ${t['agent']}'}',
                          style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
                    ]),
                  ),
                  Pill(nice('${t['status']}'), color: stateColor('${t['status']}')),
                ]),
              ),
            ),
        ];
      },
    );
  }
}

// ------------------------------------------------------------------ disputes
class StaffDisputesScreen extends StatelessWidget {
  const StaffDisputesScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return StaffPage(
      title: 'Disputes',
      load: () => s.api.get('staff/disputes/'),
      body: (context, d, reload) {
        final items = rows(d['items']);
        if (items.isEmpty) return [const SizedBox(height: 80), const EmptyState(icon: Icons.balance, title: 'No disputes')];
        return [
          for (final x in items)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Panel(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    Expanded(child: Text('${nice('${x['kind']}')} · ${x['ref']}', style: const TextStyle(fontWeight: FontWeight.w800))),
                    Pill(nice('${x['status']}'), color: stateColor('${x['status']}')),
                  ]),
                  const SizedBox(height: 4),
                  Text('Raised by ${(x['raised_by'] as Map?)?['name'] ?? '?'}'
                      '${x['against'] == null ? '' : ' against ${(x['against'] as Map)['name']}'}',
                      style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
                  const SizedBox(height: 6),
                  Text('${x['reason']}'),
                  if ('${x['resolution']}'.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(top: 6),
                      child: Text('Resolution: ${x['resolution']}', style: TextStyle(color: Brand.ok)),
                    ),
                  if (x['status'] != 'resolved')
                    Align(
                      alignment: Alignment.centerRight,
                      child: TextButton(
                        onPressed: () async {
                          final text = await askText(context, 'Resolve dispute', 'What was decided?', action: 'Resolve', multiline: true);
                          if (text == null || !context.mounted) return;
                          final r = await guard(context, () => s.api.post('staff/disputes/', body: {'id': x['id'], 'resolution': text}));
                          if (r != null) await reload();
                        },
                        child: const Text('Resolve'),
                      ),
                    ),
                ]),
              ),
            ),
        ];
      },
    );
  }
}

// ------------------------------------------------------------------ analytics
class AnalyticsScreen extends StatelessWidget {
  const AnalyticsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return StaffPage(
      title: 'Analytics',
      actions: [exportAction(context, 'analytics')],
      load: () => s.api.get('staff/analytics/'),
      body: (context, d, reload) {
        final daily = rows(d['daily']);
        return [
          const Section('Material listed (kg)'),
          Panel(child: BarList(items: rows(d['materials']))),
          const Section('By area (kg)'),
          Panel(child: BarList(items: rows(d['areas']))),
          const Section('Paid orders per day'),
          Panel(
            child: daily.isEmpty
                ? Text('No paid orders yet.', style: TextStyle(color: mutedOf(context)))
                : Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    MiniBars(daily.map((e) => num0(e['value'])).toList(), height: 90),
                    const SizedBox(height: 6),
                    Text('${daily.first['day']} to ${daily.last['day']}', style: TextStyle(color: mutedOf(context), fontSize: 12)),
                  ]),
          ),
          const Section('Forecast: kg listed per month'),
          _ForecastPanel(Map<String, dynamic>.from(d['forecast'] as Map)),
          const Section('Next month by material'),
          Panel(child: _NextList(rows(d['next_by_material']))),
          const Section('Next month by area'),
          Panel(child: _NextList(rows(d['next_by_area']))),
        ];
      },
    );
  }
}

class _ForecastPanel extends StatelessWidget {
  final Map<String, dynamic> f;
  const _ForecastPanel(this.f);

  @override
  Widget build(BuildContext context) {
    final bt = f['backtest'] is Map ? Map<String, dynamic>.from(f['backtest'] as Map) : null;
    final muted = mutedOf(context);
    return Panel(
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Wrap(spacing: 8, runSpacing: 6, children: [
          _chip(context, f['seasonal'] == true ? 'trend + seasonal index' : 'linear trend'),
          _chip(context, 'confidence: ${f['confidence'] ?? 'thin'}'),
          if (bt != null && bt['mape'] != null)
            _chip(context, 'backtest error ${bt['mape']}% (naive ${bt['naive_mape']}%)',
                color: bt['beats_naive'] == true ? Brand.ok : Brand.warn),
        ]),
        const SizedBox(height: 10),
        ForecastChart(
          history: (f['history'] as List?) ?? const [],
          forecast: (f['forecast'] as List?) ?? const [],
          lower: (f['lower'] as List?) ?? const [],
          upper: (f['upper'] as List?) ?? const [],
        ),
        const SizedBox(height: 6),
        Text('Solid: listed kg. Dashed: forecast. Shaded: 80% range.', style: TextStyle(color: muted, fontSize: 11.5)),
        if ('${f['note'] ?? ''}'.isNotEmpty) ...[
          const SizedBox(height: 4),
          Text('${f['note']}', style: TextStyle(color: muted, fontSize: 11.5)),
        ],
      ]),
    );
  }

  Widget _chip(BuildContext context, String t, {Color? color}) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
        decoration: BoxDecoration(
          color: (color ?? mutedOf(context)).withValues(alpha: 0.16),
          borderRadius: BorderRadius.circular(10),
        ),
        child: Text(t, style: TextStyle(fontSize: 11.5, color: color ?? mutedOf(context))),
      );
}

class _NextList extends StatelessWidget {
  final List<Map<String, dynamic>> items;
  const _NextList(this.items);

  @override
  Widget build(BuildContext context) {
    if (items.isEmpty) return Text('Not enough history yet.', style: TextStyle(color: mutedOf(context)));
    return Column(children: [
      for (final r in items)
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 4),
          child: Row(children: [
            Expanded(child: Text('${r['name']}')),
            Text('${num0(r['next']).round()} kg', style: const TextStyle(fontWeight: FontWeight.w800)),
            const SizedBox(width: 6),
            Text('(${num0(r['low']).round()} to ${num0(r['high']).round()})',
                style: TextStyle(color: mutedOf(context), fontSize: 11.5)),
            const SizedBox(width: 6),
            Text('${r['confidence']}', style: TextStyle(color: mutedOf(context), fontSize: 11.5)),
          ]),
        ),
    ]);
  }
}

// ------------------------------------------------------------------ warehouse
class WarehouseScreen extends StatefulWidget {
  const WarehouseScreen({super.key});

  @override
  State<WarehouseScreen> createState() => _WarehouseScreenState();
}

class _WarehouseScreenState extends State<WarehouseScreen> {
  String _rows = 'material';
  String _cols = 'area';
  String _measure = 'kg';
  int _key = 0;

  Widget _drop(String label, String value, List<String> options, void Function(String) on) => ChoiceField(
        label: label,
        value: value,
        options: [for (final o in options) MapEntry(o, o.replaceAll('_', ' '))],
        onChanged: on,
      );

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Data warehouse')),
      body: SafeArea(
        child: Loader(
          key: ValueKey('$_rows$_cols$_measure$_key'),
          load: () => s.api.get('staff/warehouse/', query: {'rows': _rows, 'cols': _cols, 'measure': _measure}),
          builder: (context, d, reload) {
            final dims = ((d['dims'] as List?) ?? const ['material', 'area']).map((e) => '$e').toList();
            final measures = ((d['measures'] as List?) ?? const ['kg']).map((e) => '$e').toList();
            final cols = ((d['cols'] as List?) ?? const []).map((e) => '$e').toList();
            final rws = ((d['rows'] as List?) ?? const []).map((e) => '$e').toList();
            final table = (d['table'] as List?) ?? const [];
            return ListView(padding: const EdgeInsets.all(16), children: [
              Panel(
                child: Row(children: [
                  Icon(Icons.storage_outlined, color: Brand.teal),
                  const SizedBox(width: 12),
                  Expanded(child: Text('${d['facts']} facts loaded', style: const TextStyle(fontWeight: FontWeight.w700))),
                  OutlinedButton(
                    onPressed: () async {
                      final r = await guard(context, () => s.api.post('staff/warehouse/'));
                      if (r != null && mounted) {
                        toast(context, 'Warehouse refreshed.');
                        setState(() => _key++);
                      }
                    },
                    child: const Text('Run ETL'),
                  ),
                ]),
              ),
              const SizedBox(height: 12),
              _drop('Rows', _rows, dims, (v) => setState(() => _rows = v)),
              const SizedBox(height: 10),
              _drop('Columns', _cols, dims, (v) => setState(() => _cols = v)),
              const SizedBox(height: 10),
              _drop('Measure', _measure, measures, (v) => setState(() => _measure = v)),
              const SizedBox(height: 14),
              if (rws.isEmpty)
                const EmptyState(icon: Icons.grid_on, title: 'No data yet', text: 'Press Run ETL to load facts.')
              else
                _Pivot(rows: rws, cols: cols, table: table),
            ]);
          },
        ),
      ),
    );
  }
}

// ------------------------------------------------------------------ mining
class MiningScreen extends StatefulWidget {
  const MiningScreen({super.key});

  @override
  State<MiningScreen> createState() => _MiningScreenState();
}

class _MiningScreenState extends State<MiningScreen> {
  int _k = 3;

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Data mining'), actions: [exportAction(context, 'mining')]),
      body: SafeArea(
        child: Loader(
          key: ValueKey(_k),
          load: () => s.api.get('staff/mining/', query: {'k': '$_k'}),
          builder: (context, d, reload) => ListView(padding: const EdgeInsets.all(16), children: [
            Panel(
              child: Row(children: [
                const Expanded(child: Text('Number of clusters', style: TextStyle(fontWeight: FontWeight.w700))),
                for (final k in [2, 3, 4, 5, 6])
                  Padding(
                    padding: const EdgeInsets.only(left: 6),
                    child: ChoiceChip(label: Text('$k'), selected: _k == k, onSelected: (_) => setState(() => _k = k)),
                  ),
              ]),
            ),
            const Section('Clusters (k-means)'),
            DataTree(d['clusters']),
            const Section('Association rules'),
            _MiningList(d['rules']),
            const Section('Anomalies'),
            _MiningList(d['anomalies']),
          ]),
        ),
      ),
    );
  }
}

// ------------------------------------------------------------------ model evaluation
class ModelEvalScreen extends StatelessWidget {
  const ModelEvalScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return StaffPage(
      title: 'Model evaluation',
      load: () => s.api.get('staff/model-eval/'),
      body: (context, d, reload) {
        if (d['model'] == null) {
          return [const SizedBox(height: 80), const EmptyState(icon: Icons.psychology_outlined, title: 'No active model')];
        }
        final acc = num0(d['accuracy']);
        final target = num0(d['target']);
        final labels = ((d['labels'] as List?) ?? const []).map((e) => '$e').toList();
        final matrix = (d['confusion'] as List?) ?? const [];
        var top = 1.0;
        for (final r in matrix) {
          for (final v in (r as List)) {
            if (num0(v) > top) top = num0(v);
          }
        }
        return [
          Panel(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('${d['model']}', style: TextStyle(color: mutedOf(context))),
              const SizedBox(height: 4),
              Row(children: [
                Text('${(acc * 100).toStringAsFixed(1)}%', style: const TextStyle(fontSize: 34, fontWeight: FontWeight.w900)),
                const SizedBox(width: 12),
                Pill(acc >= target ? 'Meets target' : 'Below target', color: acc >= target ? Brand.ok : Brand.warn),
              ]),
              Text('Target ${(target * 100).toStringAsFixed(0)}%', style: TextStyle(color: mutedOf(context), fontSize: 13)),
            ]),
          ),
          const Section('Per class'),
          Card(
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: DataTable(
                columnSpacing: 20,
                columns: const [
                  DataColumn(label: Text('Class')),
                  DataColumn(label: Text('Prec.'), numeric: true),
                  DataColumn(label: Text('Recall'), numeric: true),
                  DataColumn(label: Text('F1'), numeric: true),
                  DataColumn(label: Text('n'), numeric: true),
                ],
                rows: [
                  for (final c in rows(d['classes']))
                    DataRow(cells: [
                      DataCell(Text('${c['name']}', style: const TextStyle(fontWeight: FontWeight.w700))),
                      DataCell(Text(num0(c['precision']).toStringAsFixed(2))),
                      DataCell(Text(num0(c['recall']).toStringAsFixed(2))),
                      DataCell(Text(num0(c['f1']).toStringAsFixed(2))),
                      DataCell(Text('${c['support']}')),
                    ]),
                ],
              ),
            ),
          ),
          const Section('Confusion matrix (rows = actual)'),
          if (matrix.isNotEmpty)
            Panel(
              child: Column(children: [
                for (var i = 0; i < matrix.length; i++)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 3),
                    child: Row(children: [
                      SizedBox(
                        width: 70,
                        child: Text(i < labels.length ? labels[i] : '$i', style: const TextStyle(fontSize: 11), overflow: TextOverflow.ellipsis),
                      ),
                      for (final v in (matrix[i] as List))
                        Expanded(
                          child: Container(
                            height: 30,
                            margin: const EdgeInsets.symmetric(horizontal: 1.5),
                            alignment: Alignment.center,
                            decoration: BoxDecoration(
                              color: Brand.teal.withOpacity(0.08 + 0.85 * (num0(v) / top)),
                              borderRadius: BorderRadius.circular(6),
                            ),
                            child: Text('${num0(v).round()}', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                          ),
                        ),
                    ]),
                  ),
              ]),
            ),
        ];
      },
    );
  }
}

// ------------------------------------------------------------------ surveys
class SurveysScreen extends StatelessWidget {
  const SurveysScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = ses(context);
    return StaffPage(
      title: 'Survey results',
      load: () => s.api.get('staff/surveys/'),
      body: (context, d, reload) => [
        metricGrid([
          Metric('SUS responses', '${d['sus_n']}'),
          Metric('SUS score', d['sus_mean'] == null ? '-' : '${d['sus_mean']} ${d['sus_grade'] ?? ''}', color: Brand.teal),
          Metric('Requirement surveys', '${d['req_n']}'),
        ]),
        const Section('Average per question (1 to 5)'),
        for (final q in rows(d['items']))
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Panel(
              child: Row(children: [
                Expanded(child: Text('${q['text']}', style: const TextStyle(fontSize: 13.5))),
                const SizedBox(width: 10),
                Text(q['mean'] == null ? '-' : '${q['mean']}', style: TextStyle(fontWeight: FontWeight.w900, color: Brand.teal)),
              ]),
            ),
          ),
        const Section('Comments'),
        if (((d['comments'] as List?) ?? const []).isEmpty) Text('No comments yet.', style: TextStyle(color: mutedOf(context))),
        for (final c in ((d['comments'] as List?) ?? const []))
          Padding(padding: const EdgeInsets.only(bottom: 8), child: Panel(child: Text('$c'))),
      ],
    );
  }
}

/// Pivot table: row names stay fixed on the left while the numbers scroll sideways.
class _Pivot extends StatelessWidget {
  final List<String> rows;
  final List<String> cols;
  final List table;
  const _Pivot({required this.rows, required this.cols, required this.table});

  String _cell(int i, int j) {
    if (i >= table.length) return '';
    final r = table[i] as List;
    if (j >= r.length) return '';
    final v = num0(r[j]);
    return v == 0 ? '-' : (v % 1 == 0 ? v.toStringAsFixed(0) : v.toStringAsFixed(1));
  }

  @override
  Widget build(BuildContext context) {
    final muted = mutedOf(context);
    const rowH = 46.0;
    return Panel(
      padding: EdgeInsets.zero,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(20),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          // fixed first column
          Container(
            width: 112,
            color: Brand.skin.panel2,
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const SizedBox(height: rowH),
              for (final r in rows)
                Container(
                  height: rowH,
                  alignment: Alignment.centerLeft,
                  padding: const EdgeInsets.symmetric(horizontal: 12),
                  child: Text(r, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                ),
            ]),
          ),
          Expanded(
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Column(children: [
                Row(children: [
                  for (final c in cols)
                    Container(
                      width: 84,
                      height: rowH,
                      alignment: Alignment.centerRight,
                      padding: const EdgeInsets.symmetric(horizontal: 12),
                      child: Text(c, maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(color: muted, fontWeight: FontWeight.w700, fontSize: 12.5)),
                    ),
                ]),
                for (var i = 0; i < rows.length; i++)
                  Row(children: [
                    for (var j = 0; j < cols.length; j++)
                      Container(
                        width: 84,
                        height: rowH,
                        alignment: Alignment.centerRight,
                        padding: const EdgeInsets.symmetric(horizontal: 12),
                        decoration: BoxDecoration(border: Border(top: BorderSide(color: lineOf(context)))),
                        child: Text(_cell(i, j), style: TextStyle(fontWeight: FontWeight.w600, color: _cell(i, j) == '-' ? muted : null)),
                      ),
                  ]),
              ]),
            ),
          ),
        ]),
      ),
    );
  }
}


/// Rules and anomalies can run to hundreds of rows, so show a few and let the person ask for more.
class _MiningList extends StatefulWidget {
  final dynamic data;
  const _MiningList(this.data);

  @override
  State<_MiningList> createState() => _MiningListState();
}

class _MiningListState extends State<_MiningList> {
  int _shown = 8;

  @override
  Widget build(BuildContext context) {
    final d = widget.data;
    if (d is! List) return DataTree(d);
    final more = d.length > _shown;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      DataTree(d.take(_shown).toList()),
      Padding(
        padding: const EdgeInsets.only(top: 6),
        child: Text(more ? 'Showing $_shown of ${d.length}' : 'Showing all ${d.length}',
            textAlign: TextAlign.center, style: TextStyle(color: mutedOf(context), fontSize: 12)),
      ),
      if (more)
        Center(
          child: OutlinedButton.icon(
            onPressed: () => setState(() => _shown += 8),
            icon: const Icon(Icons.expand_more),
            label: const Text('Show more'),
          ),
        ),
    ]);
  }
}
