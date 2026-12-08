import 'package:flutter/material.dart';

import '../core/theme.dart';
import 'common.dart';

double _n(dynamic v) => v is num ? v.toDouble() : (double.tryParse('$v') ?? 0);

/// Monthly kg line chart: solid history, dashed forecast and a shaded 80% range.
/// [history] and [forecast] are lists of [label, kg]; [lower] / [upper] have one value per forecast month.
class ForecastChart extends StatelessWidget {
  final List<dynamic> history;
  final List<dynamic> forecast;
  final List<dynamic> lower;
  final List<dynamic> upper;
  final double height;
  const ForecastChart({
    super.key,
    required this.history,
    required this.forecast,
    this.lower = const [],
    this.upper = const [],
    this.height = 200,
  });

  @override
  Widget build(BuildContext context) {
    if (history.length < 2) {
      return Padding(
        padding: const EdgeInsets.symmetric(vertical: 24),
        child: Text('Not enough history to draw a chart yet.', style: TextStyle(color: mutedOf(context))),
      );
    }
    return SizedBox(
      height: height,
      width: double.infinity,
      child: CustomPaint(
        painter: _ForecastPainter(
          hist: [for (final h in history) _n((h as List)[1])],
          labels: [for (final h in history) '${(h as List)[0]}', for (final f in forecast) '${(f as List)[0]}'],
          fc: [for (final f in forecast) _n((f as List)[1])],
          lo: [for (final v in lower) _n(v)],
          hi: [for (final v in upper) _n(v)],
          line: Brand.teal,
          band: Brand.warn,
          grid: lineOf(context),
          text: mutedOf(context),
        ),
      ),
    );
  }
}

class _ForecastPainter extends CustomPainter {
  final List<double> hist, fc, lo, hi;
  final List<String> labels;
  final Color line, band, grid, text;
  _ForecastPainter({
    required this.hist,
    required this.labels,
    required this.fc,
    required this.lo,
    required this.hi,
    required this.line,
    required this.band,
    required this.grid,
    required this.text,
  });

  void _label(Canvas c, String s, Offset at, {bool right = false}) {
    final tp = TextPainter(
      text: TextSpan(text: s, style: TextStyle(color: text, fontSize: 10)),
      textDirection: TextDirection.ltr,
    )..layout();
    tp.paint(c, right ? Offset(at.dx - tp.width, at.dy - tp.height / 2) : Offset(at.dx - tp.width / 2, at.dy));
  }

  @override
  void paint(Canvas canvas, Size size) {
    const l = 36.0, r = 8.0, t = 8.0, b = 22.0;
    final n = hist.length + fc.length;
    var top = 1.0;
    for (final v in [...hist, ...fc, ...hi]) {
      if (v > top) top = v;
    }
    top *= 1.08;
    double x(int i) => l + i * (size.width - l - r) / (n - 1 == 0 ? 1 : n - 1);
    double y(double v) => t + (1 - v / top) * (size.height - t - b);
    final gp = Paint()
      ..color = grid
      ..strokeWidth = 1;
    for (var g = 0; g <= 4; g++) {
      final v = top * g / 4;
      canvas.drawLine(Offset(l, y(v)), Offset(size.width - r, y(v)), gp);
      _label(canvas, v >= 1000 ? '${(v / 1000).toStringAsFixed(1)}t' : v.round().toString(), Offset(l - 4, y(v)), right: true);
    }
    final every = (n / 5).ceil();
    for (var i = 0; i < n; i++) {
      if (i % every != 0 && i != n - 1) continue;
      final s = labels[i].replaceFirst(' 20', " '");
      _label(canvas, s, Offset(x(i).clamp(l + 10, size.width - r - 12).toDouble(), size.height - b + 6));
    }
    final h = hist.length - 1;
    if (fc.isNotEmpty && hi.length == fc.length && lo.length == fc.length) {
      final path = Path()..moveTo(x(h), y(hist[h]));
      for (var i = 0; i < fc.length; i++) {
        path.lineTo(x(h + 1 + i), y(hi[i]));
      }
      for (var i = fc.length - 1; i >= 0; i--) {
        path.lineTo(x(h + 1 + i), y(lo[i]));
      }
      path.close();
      canvas.drawPath(path, Paint()..color = band.withValues(alpha: 0.22));
    }
    if (fc.isNotEmpty) {
      final p = Paint()
        ..color = band
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.4;
      var from = Offset(x(h), y(hist[h]));
      for (var i = 0; i < fc.length; i++) {
        final to = Offset(x(h + 1 + i), y(fc[i]));
        final d = (to - from);
        final len = d.distance;
        for (var k = 0.0; k < len; k += 10) {
          canvas.drawLine(from + d * (k / len), from + d * (((k + 6) > len ? len : k + 6) / len), p);
        }
        canvas.drawCircle(to, 3.6, Paint()..color = band);
        from = to;
      }
    }
    final lp = Paint()
      ..color = line
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.6
      ..strokeJoin = StrokeJoin.round;
    final path = Path()..moveTo(x(0), y(hist[0]));
    for (var i = 1; i < hist.length; i++) {
      path.lineTo(x(i), y(hist[i]));
    }
    canvas.drawPath(path, lp);
    canvas.drawCircle(Offset(x(h), y(hist[h])), 3.4, Paint()..color = line);
  }

  @override
  bool shouldRepaint(covariant _ForecastPainter o) => o.hist != hist || o.fc != fc || o.lo != lo || o.hi != hi;
}

/// "Expected supply next month" for buyers, firms and collectors (data comes from dashboard/ -> outlook).
class OutlookCard extends StatelessWidget {
  final Map<String, dynamic> outlook;
  const OutlookCard({super.key, required this.outlook});

  @override
  Widget build(BuildContext context) {
    final blocks = ((outlook['blocks'] as List?) ?? const []);
    if (blocks.isEmpty || blocks.every((b) => ((b as List)[1] as List).isEmpty)) return const SizedBox.shrink();
    final muted = mutedOf(context);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Section('Expected supply in ${outlook['month'] ?? 'next month'}'),
      Panel(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          for (final b in blocks) ...[
            Padding(
              padding: const EdgeInsets.only(top: 4, bottom: 6),
              child: Text('${(b as List)[0]}'.toUpperCase(),
                  style: TextStyle(color: muted, fontSize: 11, letterSpacing: 1.2, fontWeight: FontWeight.w700)),
            ),
            if ((b[1] as List).isEmpty)
              Text('Not enough history yet.', style: TextStyle(color: muted, fontSize: 13)),
            for (final r in (b[1] as List)) _row(context, Map<String, dynamic>.from(r as Map)),
            const SizedBox(height: 8),
          ],
          Text('${outlook['note'] ?? ''}', style: TextStyle(color: muted, fontSize: 11.5)),
        ]),
      ),
    ]);
  }

  Widget _row(BuildContext context, Map<String, dynamic> r) {
    final pct = r['change_pct'];
    final up = pct is num && pct >= 0;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(children: [
        Expanded(child: Text('${r['name']}', style: const TextStyle(fontWeight: FontWeight.w600))),
        Text('${_n(r['next']).round()} kg', style: const TextStyle(fontWeight: FontWeight.w800)),
        if (pct is num) ...[
          const SizedBox(width: 6),
          Text('${up ? '▲' : '▼'} ${pct.abs()}%', style: TextStyle(color: up ? Brand.ok : Brand.bad, fontSize: 11.5)),
        ],
        const SizedBox(width: 8),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
          decoration: BoxDecoration(
            color: mutedOf(context).withValues(alpha: 0.15),
            borderRadius: BorderRadius.circular(8),
          ),
          child: Text('${r['confidence']}', style: TextStyle(color: mutedOf(context), fontSize: 10.5)),
        ),
      ]),
    );
  }
}
