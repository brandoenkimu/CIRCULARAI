import 'dart:async';

import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/api.dart';
import '../core/format.dart';
import '../core/location.dart';
import '../core/osrm.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/common.dart';
import '../widgets/map.dart';
import 'extras.dart';
import 'home.dart';

/// Collector tab: open requests nearby and the collector's own jobs.
class JobsTab extends StatelessWidget {
  const JobsTab({super.key});

  @override
  Widget build(BuildContext context) => Column(children: const [
        TabHeader('Jobs', subtitle: 'Pickups near you'),
        Expanded(child: PickupsBody()),
      ]);
}

/// Generators open this from their home screen.
class PickupsScreen extends StatelessWidget {
  const PickupsScreen({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('My pickups')),
        body: const SafeArea(child: PickupsBody()),
      );
}

class PickupsBody extends StatefulWidget {
  const PickupsBody({super.key});

  @override
  State<PickupsBody> createState() => _PickupsBodyState();
}

class _PickupsBodyState extends State<PickupsBody> {
  int _key = 0;
  int? _busyId;

  Future<void> _act(String path, String ok) async {
    final s = Session.of(context);
    final r = await guard(context, () => s.api.post(path));
    if (r != null && mounted) {
      toast(context, ok);
      setState(() => _key++);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Loader(
      key: ValueKey(_key),
      every: const Duration(seconds: 30),
      load: () async {
        final d = await s.api.get('pickups/');
        if (s.isCollector) {
          try {
            d['deliveries'] = await s.api.get('deliveries/');
          } on ApiException {
            // pickups still show without deliveries
          }
        }
        return d;
      },
      builder: (context, d, reload) {
        final dl = (d['deliveries'] as Map<String, dynamic>?) ?? <String, dynamic>{};
        final dlOpen = ((dl['open'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
        final dlMine = ((dl['mine'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
        final mine = ((d['mine'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
        final open = ((d['open'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
        final children = <Widget>[];
        if (s.isCollector) {
          final cp = (d['profile'] as Map<String, dynamic>?) ?? <String, dynamic>{};
          children.add(Panel(
            child: Row(children: [
              Icon(cp['on_duty'] == true ? Icons.radio_button_checked : Icons.radio_button_off,
                  color: cp['on_duty'] == true ? Brand.ok : mutedOf(context)),
              const SizedBox(width: 12),
              Expanded(
                child: Text(cp['on_duty'] == true ? 'On duty · taking jobs within ${cp['radius_km']} km' : 'Off duty'),
              ),
            ]),
          ));
          children.add(const Section('Open requests near you'));
          if (open.isEmpty) {
            children.add(Padding(
              padding: const EdgeInsets.all(8),
              child: Text('No open pickups in your range right now.', style: TextStyle(color: mutedOf(context))),
            ));
          }
          for (final p in open) {
            children.add(Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: _PickupCard(
                p,
                action: FilledButton(
                  onPressed: () async {
                    setState(() => _busyId = p['id'] as int);
                    await _act('pickups/${p['id']}/accept/', 'Pickup accepted.');
                    if (mounted) setState(() => _busyId = null);
                  },
                  child: _busyId == p['id'] ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)) : const Text('Accept'),
                ),
              ),
            ));
          }
          if (dlOpen.isNotEmpty || dlMine.isNotEmpty) {
            children.add(const Section('Product deliveries'));
            for (final x in dlOpen) {
              children.add(Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: _DeliveryCard(
                  x,
                  action: FilledButton(
                    onPressed: () => _act('deliveries/${x['id']}/accept/', 'Delivery accepted.'),
                    child: const Text('Accept'),
                  ),
                ),
              ));
            }
            for (final x in dlMine) {
              children.add(Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: _DeliveryCard(
                  x,
                  action: FilledButton(
                    onPressed: () => _act('deliveries/${x['id']}/done/', 'Delivered. Payment is being settled.'),
                    child: const Text('Mark delivered'),
                  ),
                ),
              ));
            }
          }
          children.add(const Section('My jobs'));
        }
        if (mine.isEmpty) {
          children.add(Padding(
            padding: const EdgeInsets.all(8),
            child: Text(s.isCollector ? 'You have no jobs yet.' : 'No pickups yet. Open one of your listings and tap Request pickup.',
                style: TextStyle(color: mutedOf(context))),
          ));
        }
        for (final p in mine) {
          final status = p['status'] as String;
          Widget? action;
          if (s.isCollector && status == 'scheduled') {
            action = FilledButton(
              onPressed: () => _act('pickups/${p['id']}/advance/', 'Marked as collected.'),
              child: const Text('Mark collected'),
            );
          } else if (s.isCollector && status == 'collected') {
            action = FilledButton(
              onPressed: () => _act('pickups/${p['id']}/advance/', 'Delivered. Payment is being settled.'),
              child: const Text('Mark delivered'),
            );
          }
          if (!s.isCollector && (status == 'scheduled' || status == 'collected')) {
            action = OutlinedButton.icon(
              onPressed: () => Navigator.of(context)
                  .push(MaterialPageRoute(builder: (_) => TrackScreen(pickupId: p['id'] as int))),
              icon: const Icon(Icons.location_searching),
              label: const Text('Track'),
            );
          } else if (status == 'delivered') {
            action = SizedBox(width: 240, child: AfterSaleButtons(kind: 'pickup', refId: p['id'] as int));
          }
          children.add(Padding(padding: const EdgeInsets.only(bottom: 12), child: _PickupCard(p, action: action)));
        }
        return ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 24), children: children);
      },
    );
  }
}

class _PickupCard extends StatelessWidget {
  final Map<String, dynamic> p;
  final Widget? action;
  const _PickupCard(this.p, {this.action});

  @override
  Widget build(BuildContext context) {
    final muted = mutedOf(context);
    final col = p['collector'] as Map<String, dynamic>?;
    final dist = p['dist_km'];
    return Panel(
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Expanded(
            child: Text('${p['material']} · ${kg(p['kg'] as num)}',
                style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
          ),
          StatusPill(p['status'] as String),
        ]),
        const SizedBox(height: 4),
        Text(
          '${p['area']}${dist != null ? ' · $dist km' : ''} · ${(p['generator'] as Map<String, dynamic>)['name']}',
          style: TextStyle(color: muted, fontSize: 13),
        ),
        if (col != null) Text('Collector: ${col['name']}', style: TextStyle(color: muted, fontSize: 13)),
        if ((p['window'] as String).isNotEmpty) Text('Window: ${p['window']}', style: TextStyle(color: muted, fontSize: 13)),
        if (action != null) ...[
          const SizedBox(height: 12),
          Align(alignment: Alignment.centerRight, child: action),
        ],
      ]),
    );
  }
}

class _DeliveryCard extends StatelessWidget {
  final Map<String, dynamic> x;
  final Widget action;
  const _DeliveryCard(this.x, {required this.action});

  @override
  Widget build(BuildContext context) {
    final muted = mutedOf(context);
    return Panel(
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Expanded(
            child: Text('${x['qty']} x ${x['product']}', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
          ),
          Text(kes(x['fee'] as num), style: const TextStyle(fontWeight: FontWeight.w800, color: Brand.teal)),
        ]),
        const SizedBox(height: 4),
        Text('From ${x['firm']} (${x['firm_area']}) · ${x['dist_km']} km away', style: TextStyle(color: muted, fontSize: 13)),
        Text('Buyer: ${(x['buyer'] as Map<String, dynamic>)['name']}', style: TextStyle(color: muted, fontSize: 13)),
        const SizedBox(height: 12),
        Align(alignment: Alignment.centerRight, child: action),
      ]),
    );
  }
}

/// Collector's day: optimised stop order, duty switch, vehicle settings and GPS position.
class RouteTab extends StatefulWidget {
  const RouteTab({super.key});

  @override
  State<RouteTab> createState() => _RouteTabState();
}

class _RouteTabState extends State<RouteTab> {
  int _key = 0;
  Timer? _share;
  List<List<double>> _road = [];
  String _roadFor = '';

  @override
  void initState() {
    super.initState();
    // While this tab is open and the collector is on duty, the phone's position is sent every 30 seconds
    // so generators can follow the pickup. Nothing is sent in the background.
    _share = Timer.periodic(const Duration(seconds: 30), (_) => _shareNow());
  }

  @override
  void dispose() {
    _share?.cancel();
    super.dispose();
  }

  Future<void> _shareNow() async {
    try {
      var perm = await Geolocator.checkPermission();
      if (perm == LocationPermission.denied || perm == LocationPermission.deniedForever) return;
      if (!await Geolocator.isLocationServiceEnabled()) return;
      final p = await Geolocator.getCurrentPosition(desiredAccuracy: LocationAccuracy.high);
      if (!mounted) return;
      await Session.read(context).api.patch('collector/settings/', body: {'lat': p.latitude, 'lon': p.longitude});
    } catch (_) {
      // sharing is best effort
    }
  }

  Future<void> _loadRoad(List<List<double>> pts) async {
    final key = pts.map((e) => '${e[0]},${e[1]}').join('|');
    if (key == _roadFor) return;
    _roadFor = key;
    final r = await roadLine(pts);
    if (mounted) setState(() => _road = r);
  }

  Future<void> _save(Map<String, dynamic> body) async {
    final s = Session.of(context);
    final r = await guard(context, () => s.api.patch('collector/settings/', body: body));
    if (r != null && mounted) setState(() => _key++);
  }

  Future<void> _locate() async {
    final p = await currentPosition(context);
    if (p != null) {
      await _save({'lat': p.latitude, 'lon': p.longitude});
      if (mounted) toast(context, 'Your position was updated.');
    }
  }

  Future<void> _maps(double lat, double lon) async {
    final uri = Uri.parse('https://www.google.com/maps/search/?api=1&query=$lat,$lon');
    if (!await launchUrl(uri, mode: LaunchMode.externalApplication) && mounted) {
      toast(context, 'Could not open maps.', error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Column(children: [
      const TabHeader('My route', subtitle: 'Stops in the best order'),
      Expanded(
        child: Loader(
          key: ValueKey(_key),
          load: () => s.api.get('routes/'),
          builder: (context, d, reload) {
            final cp = d['profile'] as Map<String, dynamic>;
            final stops = ((d['stops'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
            final muted = mutedOf(context);
            return ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 24), children: [
              Panel(
                child: Column(children: [
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: const Text('On duty', style: TextStyle(fontWeight: FontWeight.w700)),
                    subtitle: const Text('Receive new pickup requests'),
                    value: cp['on_duty'] == true,
                    onChanged: (v) => _save({'on_duty': v}),
                  ),
                  const Divider(),
                  KeyValue('Vehicle', cp['vehicle'] as String),
                  KeyValue('Capacity', kg(cp['capacity_kg'] as num)),
                  KeyValue('Service radius', '${cp['radius_km']} km'),
                  const SizedBox(height: 8),
                  Row(children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: _locate,
                        icon: const Icon(Icons.my_location),
                        label: Text(cp['lat'] == null ? 'Set my position' : 'Update position'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    OutlinedButton(onPressed: () => _editSettings(cp), child: const Text('Edit')),
                  ]),
                ]),
              ),
              if (stops.isNotEmpty) ...[
                const SizedBox(height: 12),
                Builder(builder: (context) {
                  final base = d['base'] as Map<String, dynamic>;
                  final pts = <List<double>>[
                    [(base['lat'] as num).toDouble(), (base['lon'] as num).toDouble()],
                    for (final p in stops) [(p['lat'] as num).toDouble(), (p['lon'] as num).toDouble()],
                  ];
                  WidgetsBinding.instance.addPostFrameCallback((_) => _loadRoad(pts));
                  return AppMap(
                    height: 240,
                    centerLat: pts.first[0],
                    centerLon: pts.first[1],
                    zoom: 11,
                    line: _road,
                    pins: [
                      MapPin(pts.first[0], pts.first[1], color: Brand.blue, icon: Icons.local_shipping),
                      for (var i = 0; i < stops.length; i++) MapPin(pts[i + 1][0], pts[i + 1][1], label: '${i + 1}'),
                    ],
                  );
                }),
              ],
              Section('Stops (${stops.length})', trailing: Text('${d['km']} km', style: TextStyle(color: muted))),
              if (stops.isEmpty)
                const EmptyState(icon: Icons.route_outlined, title: 'No stops', text: 'Accept jobs and they appear here in order.'),
              for (final p in stops)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Panel(
                    child: Row(children: [
                      CircleAvatar(
                        backgroundColor: Brand.teal,
                        foregroundColor: const Color(0xFF03140F),
                        child: Text('${p['stop_order']}', style: const TextStyle(fontWeight: FontWeight.w800)),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text('${p['material']} · ${kg(p['kg'] as num)}', style: const TextStyle(fontWeight: FontWeight.w800)),
                          Text('${p['area']} · ${(p['generator'] as Map<String, dynamic>)['name']}',
                              style: TextStyle(color: muted, fontSize: 13)),
                        ]),
                      ),
                      IconButton(
                        tooltip: 'Open in maps',
                        icon: const Icon(Icons.directions, color: Brand.blue),
                        onPressed: () => _maps((p['lat'] as num).toDouble(), (p['lon'] as num).toDouble()),
                      ),
                    ]),
                  ),
                ),
            ]);
          },
        ),
      ),
    ]);
  }

  Future<void> _editSettings(Map<String, dynamic> cp) async {
    final vehicle = TextEditingController(text: cp['vehicle'] as String);
    final cap = TextEditingController(text: '${cp['capacity_kg']}');
    final radius = TextEditingController(text: '${cp['radius_km']}');
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Vehicle and range'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(controller: vehicle, decoration: const InputDecoration(labelText: 'Vehicle')),
          const SizedBox(height: 10),
          TextField(controller: cap, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Capacity (kg)')),
          const SizedBox(height: 10),
          TextField(controller: radius, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Service radius (km)')),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
        ],
      ),
    );
    if (ok == true) {
      await _save({
        'vehicle': vehicle.text.trim(),
        'capacity_kg': int.tryParse(cap.text.trim()) ?? cp['capacity_kg'],
        'radius_km': int.tryParse(radius.text.trim()) ?? cp['radius_km'],
      });
    }
    vehicle.dispose();
    cap.dispose();
    radius.dispose();
  }
}
