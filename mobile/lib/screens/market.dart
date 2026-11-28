import 'dart:io';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../core/api.dart';
import '../core/format.dart';
import '../core/location.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/common.dart';
import '../widgets/map.dart';
import 'auth.dart' show kAreas;
import 'home.dart';
import 'orders.dart';

/// Marketplace as a bottom-bar tab (buyers and firms).
class MarketTab extends StatelessWidget {
  const MarketTab({super.key});

  @override
  Widget build(BuildContext context) => Column(children: const [
        TabHeader('Marketplace', subtitle: 'Recovered material near you'),
        Expanded(child: MarketBody()),
      ]);
}

/// Marketplace as a normal screen with a back button (opened from other roles' home).
class MarketScreen extends StatelessWidget {
  const MarketScreen({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Marketplace')),
        body: const SafeArea(child: MarketBody()),
      );
}

class MarketBody extends StatefulWidget {
  const MarketBody({super.key});

  @override
  State<MarketBody> createState() => _MarketBodyState();
}

class _MarketBodyState extends State<MarketBody> {
  final _search = TextEditingController();
  final _scroll = ScrollController();
  final List<Map<String, dynamic>> _items = [];
  List<Map<String, dynamic>> _materials = [];
  String _material = '';
  String _sort = 'new';
  int _page = 1;
  bool _more = false;
  bool _busy = true;
  String? _error;
  int _total = 0;
  bool _map = false;

  @override
  void initState() {
    super.initState();
    _scroll.addListener(() {
      if (_more && !_busy && _scroll.position.pixels > _scroll.position.maxScrollExtent - 300) {
        _load(page: _page + 1);
      }
    });
    _init();
  }

  @override
  void dispose() {
    _search.dispose();
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _init() async {
    final s = Session.read(context);
    try {
      final m = await s.api.get('meta/');
      _materials = ((m['materials'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
    } on ApiException {
      // filters are optional
    }
    await _load();
  }

  Future<void> _load({int page = 1}) async {
    final s = Session.of(context);
    setState(() {
      _busy = true;
      if (page == 1) _error = null;
    });
    try {
      final r = await s.api.get('listings/', query: {
        if (_material.isNotEmpty) 'material': _material,
        if (_search.text.trim().isNotEmpty) 'q': _search.text.trim(),
        'sort': _sort,
        'page': '$page',
      });
      final rows = ((r['items'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
      if (!mounted) return;
      setState(() {
        if (page == 1) _items.clear();
        _items.addAll(rows);
        _page = page;
        _more = r['has_more'] == true;
        _total = (r['total'] as num?)?.toInt() ?? _items.length;
        _busy = false;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.message;
        _busy = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Column(children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 4),
        child: TextField(
          controller: _search,
          textInputAction: TextInputAction.search,
          onSubmitted: (_) => _load(),
          decoration: InputDecoration(
            hintText: 'Search material, area or note',
            prefixIcon: const Icon(Icons.search),
            suffixIcon: _search.text.isEmpty
                ? null
                : IconButton(
                    icon: const Icon(Icons.close),
                    onPressed: () {
                      _search.clear();
                      _load();
                    },
                  ),
          ),
        ),
      ),
      SizedBox(
        height: 46,
        child: ListView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: 12),
          children: [
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 6),
              child: ChoiceChip(
                label: const Text('All'),
                selected: _material.isEmpty,
                onSelected: (_) {
                  _material = '';
                  _load();
                },
              ),
            ),
            for (final m in _materials)
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 6),
                child: ChoiceChip(
                  label: Text(m['name'] as String),
                  selected: _material == m['slug'],
                  onSelected: (_) {
                    _material = m['slug'] as String;
                    _load();
                  },
                ),
              ),
          ],
        ),
      ),
      Padding(
        padding: const EdgeInsets.fromLTRB(20, 0, 12, 0),
        child: Row(children: [
          Text('$_total listings', style: TextStyle(color: mutedOf(context))),
          const Spacer(),
          IconButton(
            tooltip: _map ? 'Show list' : 'Show map',
            icon: Icon(_map ? Icons.view_list_rounded : Icons.map_outlined),
            onPressed: () => setState(() => _map = !_map),
          ),
          DropdownButton<String>(
            value: _sort,
            underline: const SizedBox.shrink(),
            items: [
              const DropdownMenuItem(value: 'new', child: Text('Newest')),
              const DropdownMenuItem(value: 'value', child: Text('Highest value')),
              const DropdownMenuItem(value: 'near', child: Text('Nearest')),
              if (s.isBuyer) const DropdownMenuItem(value: 'match', child: Text('Best match')),
            ],
            onChanged: (v) {
              _sort = v ?? 'new';
              _load();
            },
          ),
        ]),
      ),
      Expanded(child: _body()),
    ]);
  }

  Widget _body() {
    if (_busy && _items.isEmpty) return const Center(child: CircularProgressIndicator());
    if (_error != null && _items.isEmpty) return ErrorView(message: _error!, onRetry: _load);
    if (_items.isEmpty) {
      return const EmptyState(
        icon: Icons.search_off,
        title: 'Nothing found',
        text: 'Try another material or clear the search.',
      );
    }
    if (_map) {
      final pts = _items.where((l) => l['lat'] != null && l['lon'] != null).toList();
      if (pts.isEmpty) {
        return const EmptyState(icon: Icons.map_outlined, title: 'No locations', text: 'These listings have no map position.');
      }
      return Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
        child: Column(children: [
          Expanded(
            child: AppMap(
              height: double.infinity,
              centerLat: (pts.first['lat'] as num).toDouble(),
              centerLon: (pts.first['lon'] as num).toDouble(),
              zoom: 10,
              pins: [
                for (final l in pts)
                  MapPin((l['lat'] as num).toDouble(), (l['lon'] as num).toDouble(),
                      icon: Icons.recycling,
                      onTap: () => showModalBottomSheet<void>(
                            context: context,
                            builder: (_) => Padding(
                              padding: const EdgeInsets.all(16),
                              child: ListingCard(l),
                            ),
                          )),
              ],
            ),
          ),
          if (_more)
            TextButton(onPressed: _busy ? null : () => _load(page: _page + 1), child: const Text('Load more listings')),
          Text('Pins are approximate to protect sellers.', style: TextStyle(color: mutedOf(context), fontSize: 12)),
        ]),
      );
    }
    return RefreshIndicator(
      color: Brand.teal,
      onRefresh: () => _load(),
      child: ListView.separated(
        controller: _scroll,
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
        itemCount: _items.length + (_more ? 1 : 0),
        separatorBuilder: (_, __) => const SizedBox(height: 12),
        itemBuilder: (context, i) {
          if (i >= _items.length) {
            return const Padding(padding: EdgeInsets.all(16), child: Center(child: CircularProgressIndicator()));
          }
          return ListingCard(_items[i]);
        },
      ),
    );
  }
}

class ListingCard extends StatelessWidget {
  final Map<String, dynamic> l;
  const ListingCard(this.l);

  @override
  Widget build(BuildContext context) {
    final mat = l['material'] as Map<String, dynamic>;
    final muted = mutedOf(context);
    final dist = l['dist_km'];
    final match = l['match'];
    return Panel(
      padding: EdgeInsets.zero,
      onTap: () => Navigator.of(context)
          .push(MaterialPageRoute(builder: (_) => ListingDetailScreen(id: l['id'] as int))),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        if (l['photo'] != null) NetImage(l['photo'] as String?, height: 150, radius: 0),
        Padding(
          padding: const EdgeInsets.all(14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Expanded(
                child: Text('${mat['name']} · ${kg(l['kg'] as num)}',
                    style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
              ),
              if (match != null) Pill('${match is num ? match.round() : match}% match'),
              if (l['status'] != 'open') StatusPill(l['status'] as String),
            ]),
            const SizedBox(height: 4),
            Text(
              '${l['area']}${dist != null ? ' · $dist km away' : ''} · ${(l['owner'] as Map<String, dynamic>)['name']}',
              style: TextStyle(color: muted, fontSize: 13),
            ),
            const SizedBox(height: 10),
            Row(children: [
              Text(kes(l['value'] as num),
                  style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: Brand.teal)),
              const Spacer(),
              Text('${kg(l['recoverable_kg'] as num)} recoverable', style: TextStyle(color: muted, fontSize: 13)),
            ]),
          ]),
        ),
      ]),
    );
  }
}

class ListingDetailScreen extends StatefulWidget {
  final int id;
  const ListingDetailScreen({required this.id});

  @override
  State<ListingDetailScreen> createState() => _ListingDetailScreenState();
}

class _ListingDetailScreenState extends State<ListingDetailScreen> {
  bool _busy = false;

  Future<void> _buy(Map<String, dynamic> l) async {
    final s = Session.of(context);
    setState(() => _busy = true);
    final r = await guard(context, () => s.api.post('listings/${l['id']}/buy/'));
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) {
      final o = r['order'] as Map<String, dynamic>;
      Navigator.of(context).pushReplacement(MaterialPageRoute(builder: (_) => OrderDetailScreen(id: o['id'] as int)));
    }
  }

  Future<void> _pickup(Map<String, dynamic> l) async {
    final s = Session.of(context);
    setState(() => _busy = true);
    final r = await guard(context, () => s.api.post('listings/${l['id']}/pickup/', body: {'window': 'Morning'}));
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) {
      toast(context, r['assigned'] == true
          ? 'Pickup requested and a collector was assigned.'
          : 'Pickup requested. Collectors nearby were notified.');
    }
  }

  Future<void> _cancel(Map<String, dynamic> l) async {
    final s = Session.of(context);
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Cancel this listing?'),
        content: const Text('Buyers will no longer see it.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Keep')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Cancel listing')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    final r = await guard(context, () => s.api.post('listings/${l['id']}/cancel/'));
    if (r != null && mounted) Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Listing')),
      body: SafeArea(
        child: Loader(
          load: () => s.api.get('listings/${widget.id}/'),
          builder: (context, d, reload) {
            final l = d['listing'] as Map<String, dynamic>;
            final mat = l['material'] as Map<String, dynamic>;
            final mine = l['mine'] == true;
            final open = l['status'] == 'open';
            final parts = l['match'];
            return ListView(padding: const EdgeInsets.all(16), children: [
              NetImage(l['photo'] as String?, height: 200),
              const SizedBox(height: 14),
              Row(children: [
                Expanded(
                  child: Text('${mat['name']} · ${kg(l['kg'] as num)}',
                      style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800)),
                ),
                StatusPill(l['status'] as String),
              ]),
              const SizedBox(height: 4),
              Text('${l['area']} · listed by ${(l['owner'] as Map<String, dynamic>)['name']}',
                  style: TextStyle(color: mutedOf(context))),
              if ((l['note'] as String).isNotEmpty) ...[
                const SizedBox(height: 10),
                Text(l['note'] as String),
              ],
              if (l['lat'] != null && l['lon'] != null) ...[
                const SizedBox(height: 14),
                AppMap(
                  height: 170,
                  centerLat: (l['lat'] as num).toDouble(),
                  centerLon: (l['lon'] as num).toDouble(),
                  zoom: 13,
                  interactive: false,
                  pins: [MapPin((l['lat'] as num).toDouble(), (l['lon'] as num).toDouble(), icon: Icons.recycling)],
                ),
                if (!mine)
                  Padding(
                    padding: const EdgeInsets.only(top: 4),
                    child: Text('Approximate location', style: TextStyle(color: mutedOf(context), fontSize: 12)),
                  ),
              ],
              const Section('Recovery value'),
              Panel(
                child: Column(children: [
                  KeyValue('Recoverable', kg(l['recoverable_kg'] as num)),
                  KeyValue('Quality', percent(l['quality'] as num)),
                  KeyValue('CO2 avoided', '${l['co2']} kg'),
                  KeyValue('Material value', kes(l['value'] as num), bold: true),
                  if (parts != null) KeyValue('Match for you', '${parts is num ? parts.round() : parts}%'),
                ]),
              ),
              const SizedBox(height: 18),
              if (mine && open) ...[
                GradientButton(label: 'Request pickup', icon: Icons.local_shipping_outlined, busy: _busy, onPressed: () => _pickup(l)),
                const SizedBox(height: 10),
                OutlinedButton(onPressed: _busy ? null : () => _cancel(l), child: const Text('Cancel listing')),
              ] else if (!mine && open && s.isBuyer)
                GradientButton(label: 'Buy this', icon: Icons.shopping_cart_outlined, busy: _busy, onPressed: () => _buy(l))
              else if (!mine && open && !s.isBuyer)
                Text('Only recyclers and firms can buy material.', style: TextStyle(color: mutedOf(context))),
            ]);
          },
        ),
      ),
    );
  }
}

/// Generator tab: their own listings.
class MyListingsTab extends StatefulWidget {
  const MyListingsTab({super.key});

  @override
  State<MyListingsTab> createState() => _MyListingsTabState();
}

class _MyListingsTabState extends State<MyListingsTab> {
  int _key = 0;

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Column(children: [
      TabHeader(
        'My listings',
        subtitle: 'What you are selling',
        trailing: FilledButton.icon(
          onPressed: () async {
            await Navigator.of(context).push(MaterialPageRoute(builder: (_) => const CreateListingScreen()));
            if (mounted) setState(() => _key++);
          },
          icon: const Icon(Icons.add),
          label: const Text('New'),
        ),
      ),
      Expanded(
        child: Loader(
          key: ValueKey(_key),
          load: () => s.api.get('listings/mine/'),
          builder: (context, d, reload) {
            final items = ((d['items'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
            if (items.isEmpty) {
              return ListView(children: const [
                SizedBox(height: 80),
                EmptyState(
                  icon: Icons.sell_outlined,
                  title: 'No listings yet',
                  text: 'Scan an item, then list it for buyers.',
                ),
              ]);
            }
            return ListView.separated(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
              itemCount: items.length,
              separatorBuilder: (_, __) => const SizedBox(height: 12),
              itemBuilder: (_, i) => ListingCard(items[i]),
            );
          },
        ),
      ),
    ]);
  }
}

class CreateListingScreen extends StatefulWidget {
  final String? materialSlug;
  final double? kg;
  final double? quality;
  final int? scanId;
  const CreateListingScreen({this.materialSlug, this.kg, this.quality, this.scanId});

  @override
  State<CreateListingScreen> createState() => _CreateListingScreenState();
}

class _CreateListingScreenState extends State<CreateListingScreen> {
  final _form = GlobalKey<FormState>();
  final _kg = TextEditingController();
  final _note = TextEditingController();
  List<Map<String, dynamic>> _materials = [];
  int? _material;
  double _quality = 0.8;
  String _area = 'Kerugoya';
  double? _lat;
  double? _lon;
  XFile? _photo;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    if (widget.kg != null) _kg.text = widget.kg!.toStringAsFixed(1);
    if (widget.quality != null) _quality = widget.quality!;
    WidgetsBinding.instance.addPostFrameCallback((_) => _init());
  }

  @override
  void dispose() {
    _kg.dispose();
    _note.dispose();
    super.dispose();
  }

  Future<void> _init() async {
    final s = Session.of(context);
    _area = (s.user?['area'] as String?) ?? _area;
    if (!kAreas.contains(_area)) _area = kAreas.first;
    try {
      final m = await s.api.get('meta/');
      final rows = ((m['materials'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
      if (!mounted) return;
      setState(() {
        _materials = rows;
        final match = rows.where((r) => r['slug'] == widget.materialSlug);
        _material = match.isNotEmpty ? match.first['id'] as int : (rows.isNotEmpty ? rows.first['id'] as int : null);
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _locate() async {
    final p = await currentPosition(context);
    if (p != null && mounted) {
      setState(() {
        _lat = p.latitude;
        _lon = p.longitude;
      });
      toast(context, 'Pickup spot saved from your GPS.');
    }
  }

  Future<void> _submit() async {
    if (!_form.currentState!.validate() || _material == null) return;
    final s = Session.of(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await s.api.upload(
        'listings/new/',
        fields: {
          'material': '$_material',
          'kg': _kg.text.trim(),
          'quality': _quality.toStringAsFixed(2),
          'area': _area,
          'note': _note.text.trim(),
          if (_lat != null) 'lat': '$_lat',
          if (_lon != null) 'lon': '$_lon',
          if (widget.scanId != null) 'scan_id': '${widget.scanId}',
        },
        fileField: _photo == null ? null : 'photo',
        filePath: _photo?.path,
      );
      if (!mounted) return;
      toast(context, 'Listing published.');
      Navigator.of(context).pop();
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('New listing')),
      body: SafeArea(
        child: _materials.isEmpty && _error == null
            ? const Center(child: CircularProgressIndicator())
            : SingleChildScrollView(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
                child: Form(
                  key: _form,
                  child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    DropdownButtonFormField<int>(
                      value: _material,
                      decoration: const InputDecoration(labelText: 'Material'),
                      items: [
                        for (final m in _materials)
                          DropdownMenuItem(value: m['id'] as int, child: Text(m['name'] as String)),
                      ],
                      onChanged: (v) => setState(() => _material = v),
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _kg,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      decoration: const InputDecoration(labelText: 'Weight (kg)'),
                      validator: (v) {
                        final n = double.tryParse((v ?? '').trim());
                        return (n == null || n <= 0 || n > 50000) ? 'Enter a weight between 0.1 and 50,000' : null;
                      },
                    ),
                    const SizedBox(height: 12),
                    Panel(
                      child: Column(children: [
                        Row(children: [
                          const Text('Cleanliness', style: TextStyle(fontWeight: FontWeight.w700)),
                          const Spacer(),
                          Text(percent(_quality), style: const TextStyle(fontWeight: FontWeight.w800, color: Brand.teal)),
                        ]),
                        Slider(value: _quality, min: 0.3, max: 1, divisions: 14, onChanged: (v) => setState(() => _quality = v)),
                      ]),
                    ),
                    const SizedBox(height: 12),
                    DropdownButtonFormField<String>(
                      value: _area,
                      decoration: const InputDecoration(labelText: 'Area'),
                      items: [for (final a in kAreas) DropdownMenuItem(value: a, child: Text(a))],
                      onChanged: (v) => setState(() => _area = v ?? _area),
                    ),
                    const SizedBox(height: 8),
                    OutlinedButton.icon(
                      onPressed: _locate,
                      icon: Icon(_lat == null ? Icons.my_location : Icons.check_circle, color: _lat == null ? null : Brand.ok),
                      label: Text(_lat == null ? 'Use my exact location for pickup' : 'Exact location saved'),
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _note,
                      maxLength: 300,
                      maxLines: 3,
                      decoration: const InputDecoration(labelText: 'Note for buyers (optional)'),
                    ),
                    if (_photo != null)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: ClipRRect(
                          borderRadius: BorderRadius.circular(14),
                          child: Image.file(File(_photo!.path), height: 160, fit: BoxFit.cover),
                        ),
                      ),
                    OutlinedButton.icon(
                      onPressed: () async {
                        final f = await ImagePicker().pickImage(source: ImageSource.gallery, maxWidth: 1600, imageQuality: 85);
                        if (f != null && mounted) setState(() => _photo = f);
                      },
                      icon: const Icon(Icons.photo_outlined),
                      label: Text(_photo == null ? 'Add a photo' : 'Change photo'),
                    ),
                    if (_error != null) ...[
                      const SizedBox(height: 10),
                      Text(_error!, style: const TextStyle(color: Brand.bad)),
                    ],
                    const SizedBox(height: 18),
                    GradientButton(label: 'Publish listing', busy: _busy, onPressed: _submit),
                  ]),
                ),
              ),
      ),
    );
  }
}
