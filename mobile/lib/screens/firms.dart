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
import 'more.dart';
import 'orders.dart';

/// Directory of verified manufacturing firms, as a list or on a map.
class FirmsScreen extends StatefulWidget {
  const FirmsScreen({super.key});

  @override
  State<FirmsScreen> createState() => _FirmsScreenState();
}

class _FirmsScreenState extends State<FirmsScreen> {
  bool _map = false;

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Firms'),
        actions: [
          IconButton(
            tooltip: _map ? 'Show list' : 'Show map',
            icon: Icon(_map ? Icons.view_list_rounded : Icons.map_outlined),
            onPressed: () => setState(() => _map = !_map),
          ),
        ],
      ),
      body: SafeArea(
        child: Loader(
          load: () => s.api.get('firms/'),
          builder: (context, d, reload) {
            final items = ((d['items'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
            if (items.isEmpty) {
              return ListView(children: const [
                SizedBox(height: 80),
                EmptyState(icon: Icons.factory_outlined, title: 'No firms yet', text: 'Verified manufacturers will appear here.'),
              ]);
            }
            void open(Map<String, dynamic> f) => Navigator.of(context)
                .push(MaterialPageRoute(builder: (_) => FirmDetailScreen(id: f['id'] as int)));
            if (_map) {
              final first = items.first;
              return Padding(
                padding: const EdgeInsets.all(12),
                child: AppMap(
                  height: double.infinity,
                  centerLat: (first['lat'] as num).toDouble(),
                  centerLon: (first['lon'] as num).toDouble(),
                  zoom: 10,
                  pins: [
                    for (final f in items)
                      MapPin((f['lat'] as num).toDouble(), (f['lon'] as num).toDouble(),
                          color: f['in_range'] == true ? Brand.ok : Brand.blue, icon: Icons.factory, onTap: () => open(f)),
                  ],
                ),
              );
            }
            return ListView.separated(
              padding: const EdgeInsets.all(16),
              itemCount: items.length,
              separatorBuilder: (_, __) => const SizedBox(height: 12),
              itemBuilder: (context, i) {
                final f = items[i];
                return Panel(
                  onTap: () => open(f),
                  child: Row(children: [
                    Container(
                      width: 46,
                      height: 46,
                      decoration: BoxDecoration(color: Brand.teal.withOpacity(0.14), borderRadius: BorderRadius.circular(12)),
                      child: const Icon(Icons.factory_outlined, color: Brand.teal),
                    ),
                    const SizedBox(width: 14),
                    Expanded(
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text(f['name'] as String, style: const TextStyle(fontWeight: FontWeight.w800)),
                        Text(
                          '${f['area']} · serves ${f['radius_km']} km${f['dist_km'] != null ? ' · ${f['dist_km']} km away' : ''}',
                          style: TextStyle(color: mutedOf(context), fontSize: 13),
                        ),
                      ]),
                    ),
                    if (f['in_range'] == true) const Pill('In range', color: Brand.ok),
                  ]),
                );
              },
            );
          },
        ),
      ),
    );
  }
}

class FirmDetailScreen extends StatelessWidget {
  final int id;
  const FirmDetailScreen({super.key, required this.id});

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Firm')),
      body: SafeArea(
        child: Loader(
          load: () => s.api.get('firms/$id/'),
          builder: (context, d, reload) {
            final f = d['firm'] as Map<String, dynamic>;
            final products = (f['products'] as List<dynamic>).cast<Map<String, dynamic>>();
            final mats = (f['materials'] as List<dynamic>).cast<Map<String, dynamic>>();
            return ListView(padding: const EdgeInsets.all(16), children: [
              AppMap(
                height: 220,
                centerLat: (f['lat'] as num).toDouble(),
                centerLon: (f['lon'] as num).toDouble(),
                zoom: 10,
                radiusKm: (f['radius_km'] as num).toDouble(),
                pins: [MapPin((f['lat'] as num).toDouble(), (f['lon'] as num).toDouble(), icon: Icons.factory)],
              ),
              const SizedBox(height: 14),
              Text(f['name'] as String, style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800)),
              Text('${f['area']} · serves ${f['radius_km']} km', style: TextStyle(color: mutedOf(context))),
              if (f['in_range'] != null) ...[
                const SizedBox(height: 6),
                Pill(f['in_range'] == true ? 'You are inside its range (${f['dist_km']} km)' : 'Outside its range (${f['dist_km']} km)',
                    color: f['in_range'] == true ? Brand.ok : Brand.warn),
              ],
              if ((f['about'] as String).isNotEmpty) ...[const SizedBox(height: 10), Text(f['about'] as String)],
              if (mats.isNotEmpty) ...[
                const Section('Buys'),
                Wrap(spacing: 8, runSpacing: 8, children: [for (final m in mats) Chip(label: Text(m['name'] as String))]),
              ],
              const Section('Products'),
              if (products.isEmpty) Text('No products in stock.', style: TextStyle(color: mutedOf(context))),
              for (final p in products)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Panel(
                    onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => ProductScreen(product: p))),
                    child: Row(children: [
                      Expanded(child: Text(p['name'] as String, style: const TextStyle(fontWeight: FontWeight.w700))),
                      Text(kes(p['price'] as num), style: const TextStyle(fontWeight: FontWeight.w800, color: Brand.teal)),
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

// ------------------------------------------------------- the manufacturer's own firm
class MyFirmScreen extends StatefulWidget {
  const MyFirmScreen({super.key});

  @override
  State<MyFirmScreen> createState() => _MyFirmScreenState();
}

class _MyFirmScreenState extends State<MyFirmScreen> {
  int _key = 0;

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('My firm')),
      body: SafeArea(
        child: Loader(
          key: ValueKey(_key),
          load: () => s.api.get('firm/'),
          builder: (context, d, reload) {
            final f = d['firm'] as Map<String, dynamic>?;
            if (f == null) {
              return EmptyState(
                icon: Icons.factory_outlined,
                title: 'Register your firm',
                text: 'Tell buyers what you make and how far you serve. An administrator verifies it before it is listed.',
                action: FilledButton(
                  onPressed: () async {
                    await Navigator.of(context).push(MaterialPageRoute(builder: (_) => const FirmFormScreen()));
                    setState(() => _key++);
                  },
                  child: const Text('Register firm'),
                ),
              );
            }
            final products = (f['products'] as List<dynamic>).cast<Map<String, dynamic>>();
            final supply = (f['supply'] as List<dynamic>).cast<Map<String, dynamic>>();
            return ListView(padding: const EdgeInsets.all(16), children: [
              Panel(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    Expanded(child: Text(f['name'] as String, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800))),
                    Pill(f['verified'] == true ? 'Verified' : 'Awaiting verification', color: f['verified'] == true ? Brand.ok : Brand.warn),
                  ]),
                  Text('${f['area']} · serves ${f['radius_km']} km', style: TextStyle(color: mutedOf(context))),
                  const SizedBox(height: 10),
                  OutlinedButton(
                    onPressed: () async {
                      await Navigator.of(context).push(MaterialPageRoute(builder: (_) => FirmFormScreen(firm: f)));
                      setState(() => _key++);
                    },
                    child: const Text('Edit details'),
                  ),
                ]),
              ),
              const SizedBox(height: 10),
              Row(children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ProductOrdersScreen())),
                    icon: const Icon(Icons.inventory_2_outlined),
                    label: const Text('Incoming orders'),
                  ),
                ),
              ]),
              Section('Products (${products.length})', trailing: TextButton.icon(
                onPressed: () async {
                  await Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ProductEditScreen()));
                  setState(() => _key++);
                },
                icon: const Icon(Icons.add),
                label: const Text('Add'),
              )),
              if (products.isEmpty) Text('No products yet.', style: TextStyle(color: mutedOf(context))),
              for (final p in products)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Panel(
                    onTap: () async {
                      await Navigator.of(context).push(MaterialPageRoute(builder: (_) => ProductEditScreen(product: p)));
                      setState(() => _key++);
                    },
                    child: Row(children: [
                      Expanded(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(p['name'] as String, style: const TextStyle(fontWeight: FontWeight.w700)),
                          Text('${p['stock']} in stock', style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
                        ]),
                      ),
                      if (p['active'] != true) const Pill('Hidden', color: Brand.warn),
                      const SizedBox(width: 8),
                      Text(kes(p['price'] as num), style: const TextStyle(fontWeight: FontWeight.w800, color: Brand.teal)),
                    ]),
                  ),
                ),
              if (supply.isNotEmpty) ...[
                const Section('Material within your range'),
                for (final l in supply)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Panel(
                      child: Row(children: [
                        Expanded(
                          child: Text('${(l['material'] as Map<String, dynamic>)['name']} · ${kg(l['kg'] as num)} · ${l['area']}'),
                        ),
                        Text('${l['dist_km']} km', style: TextStyle(color: mutedOf(context))),
                      ]),
                    ),
                  ),
              ],
            ]);
          },
        ),
      ),
    );
  }
}

class FirmFormScreen extends StatefulWidget {
  final Map<String, dynamic>? firm;
  const FirmFormScreen({super.key, this.firm});

  @override
  State<FirmFormScreen> createState() => _FirmFormScreenState();
}

class _FirmFormScreenState extends State<FirmFormScreen> {
  final _form = GlobalKey<FormState>();
  late final TextEditingController _name;
  late final TextEditingController _about;
  late final TextEditingController _radius;
  late final TextEditingController _phone;
  late String _area;
  double? _lat;
  double? _lon;
  final Set<int> _materials = {};
  List<Map<String, dynamic>> _all = [];
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    final f = widget.firm;
    final u = Session.read(context).user ?? <String, dynamic>{};
    _name = TextEditingController(text: f?['name'] as String? ?? u['name'] as String? ?? '');
    _about = TextEditingController(text: f?['about'] as String? ?? '');
    _radius = TextEditingController(text: '${f?['radius_km'] ?? 30}');
    _phone = TextEditingController(text: u['phone'] as String? ?? '');
    _area = f?['area'] as String? ?? u['area'] as String? ?? kAreas.first;
    if (!kAreas.contains(_area)) _area = kAreas.first;
    _lat = (f?['lat'] as num?)?.toDouble() ?? (u['lat'] as num?)?.toDouble();
    _lon = (f?['lon'] as num?)?.toDouble() ?? (u['lon'] as num?)?.toDouble();
    for (final m in ((f?['materials'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>()) {
      _materials.add(m['id'] as int);
    }
    _loadMaterials();
  }

  @override
  void dispose() {
    _name.dispose();
    _about.dispose();
    _radius.dispose();
    _phone.dispose();
    super.dispose();
  }

  Future<void> _loadMaterials() async {
    try {
      final m = await Session.read(context).api.get('meta/');
      if (!mounted) return;
      setState(() => _all = ((m['materials'] as List<dynamic>?) ?? <dynamic>[])
          .cast<Map<String, dynamic>>()
          .where((x) => x['slug'] != 'general')
          .toList());
    } on ApiException {
      // the form still works without the list
    }
  }

  Future<void> _locate() async {
    final p = await currentPosition(context);
    if (p != null && mounted) {
      setState(() {
        _lat = p.latitude;
        _lon = p.longitude;
      });
    }
  }

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return;
    final s = Session.of(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await s.api.post('firm/', body: {
        'name': _name.text.trim(),
        'about': _about.text.trim(),
        'area': _area,
        'phone': _phone.text.trim(),
        'radius_km': int.tryParse(_radius.text.trim()) ?? 30,
        'materials': _materials.toList(),
        if (_lat != null) 'lat': _lat,
        if (_lon != null) 'lon': _lon,
      });
      if (!mounted) return;
      toast(context, 'Firm saved.');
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
      appBar: AppBar(title: Text(widget.firm == null ? 'Register firm' : 'Edit firm')),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
          child: Form(
            key: _form,
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              TextFormField(
                controller: _name,
                decoration: const InputDecoration(labelText: 'Firm name'),
                validator: (v) => (v == null || v.trim().length < 2) ? 'Enter the firm name' : null,
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                value: _area,
                decoration: const InputDecoration(labelText: 'Area'),
                items: [for (final a in kAreas) DropdownMenuItem(value: a, child: Text(a))],
                onChanged: (v) => setState(() => _area = v ?? _area),
              ),
              const SizedBox(height: 12),
              TextFormField(controller: _phone, keyboardType: TextInputType.phone, decoration: const InputDecoration(labelText: 'Firm phone')),
              const SizedBox(height: 12),
              TextFormField(
                controller: _radius,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Service radius (km)', helperText: 'Between 2 and 300'),
                validator: (v) {
                  final n = int.tryParse((v ?? '').trim());
                  return (n == null || n < 2 || n > 300) ? 'Choose 2 to 300 km' : null;
                },
              ),
              const SizedBox(height: 12),
              TextFormField(controller: _about, maxLines: 3, maxLength: 400, decoration: const InputDecoration(labelText: 'About your firm')),
              const Section('Material you buy'),
              Wrap(spacing: 8, runSpacing: 8, children: [
                for (final m in _all)
                  FilterChip(
                    label: Text(m['name'] as String),
                    selected: _materials.contains(m['id']),
                    onSelected: (v) => setState(() => v ? _materials.add(m['id'] as int) : _materials.remove(m['id'] as int)),
                  ),
              ]),
              const SizedBox(height: 14),
              if (_lat != null && _lon != null)
                AppMap(height: 160, centerLat: _lat!, centerLon: _lon!, zoom: 12, interactive: false, pins: [MapPin(_lat!, _lon!, icon: Icons.factory)]),
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: _locate,
                icon: Icon(_lat == null ? Icons.my_location : Icons.check_circle, color: _lat == null ? null : Brand.ok),
                label: Text(_lat == null ? 'Place my firm using GPS' : 'Update location from GPS'),
              ),
              if (_error != null) ...[const SizedBox(height: 10), Text(_error!, style: const TextStyle(color: Brand.bad))],
              const SizedBox(height: 18),
              GradientButton(label: 'Save', busy: _busy, onPressed: _save),
            ]),
          ),
        ),
      ),
    );
  }
}

class ProductEditScreen extends StatefulWidget {
  final Map<String, dynamic>? product;
  const ProductEditScreen({super.key, this.product});

  @override
  State<ProductEditScreen> createState() => _ProductEditScreenState();
}

class _ProductEditScreenState extends State<ProductEditScreen> {
  final _form = GlobalKey<FormState>();
  late final TextEditingController _name;
  late final TextEditingController _about;
  late final TextEditingController _price;
  late final TextEditingController _stock;
  late final TextEditingController _weight;
  late bool _active;
  XFile? _photo;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    final p = widget.product;
    _name = TextEditingController(text: p?['name'] as String? ?? '');
    _about = TextEditingController(text: p?['about'] as String? ?? '');
    _price = TextEditingController(text: p == null ? '' : '${p['price']}');
    _stock = TextEditingController(text: p == null ? '' : '${p['stock']}');
    _weight = TextEditingController(text: p == null ? '1' : '${p['weight_kg']}');
    _active = p?['active'] as bool? ?? true;
  }

  @override
  void dispose() {
    for (final c in [_name, _about, _price, _stock, _weight]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return;
    final s = Session.of(context);
    final id = widget.product?['id'];
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await s.api.upload(
        id == null ? 'firm/products/new/' : 'firm/products/$id/edit/',
        fields: {
          'name': _name.text.trim(),
          'about': _about.text.trim(),
          'price': _price.text.trim(),
          'stock': _stock.text.trim(),
          'weight_kg': _weight.text.trim(),
          'active': _active ? 'on' : 'false',
        },
        fileField: _photo == null ? null : 'photo',
        filePath: _photo?.path,
      );
      if (!mounted) return;
      toast(context, 'Product saved.');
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
      appBar: AppBar(title: Text(widget.product == null ? 'New product' : 'Edit product')),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
          child: Form(
            key: _form,
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              TextFormField(
                controller: _name,
                decoration: const InputDecoration(labelText: 'Product name'),
                validator: (v) => (v == null || v.trim().isEmpty) ? 'Enter a name' : null,
              ),
              const SizedBox(height: 12),
              TextFormField(controller: _about, maxLength: 300, maxLines: 2, decoration: const InputDecoration(labelText: 'Description')),
              Row(children: [
                Expanded(
                  child: TextFormField(
                    controller: _price,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(labelText: 'Price (KES)'),
                    validator: (v) => (int.tryParse((v ?? '').trim()) ?? 0) < 1 ? 'At least 1' : null,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: TextFormField(
                    controller: _stock,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(labelText: 'In stock'),
                    validator: (v) => int.tryParse((v ?? '').trim()) == null ? 'Enter a number' : null,
                  ),
                ),
              ]),
              const SizedBox(height: 12),
              TextFormField(
                controller: _weight,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: const InputDecoration(labelText: 'Weight per unit (kg)', helperText: 'Used to work out the delivery fee'),
                validator: (v) => (double.tryParse((v ?? '').trim()) ?? 0) <= 0 ? 'Enter a weight' : null,
              ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Show in the shop'),
                value: _active,
                onChanged: (v) => setState(() => _active = v),
              ),
              OutlinedButton.icon(
                onPressed: () async {
                  final f = await ImagePicker().pickImage(source: ImageSource.gallery, maxWidth: 1600, imageQuality: 85);
                  if (f != null && mounted) setState(() => _photo = f);
                },
                icon: const Icon(Icons.photo_outlined),
                label: Text(_photo == null ? 'Add a photo' : 'Photo chosen'),
              ),
              if (_error != null) ...[const SizedBox(height: 10), Text(_error!, style: const TextStyle(color: Brand.bad))],
              const SizedBox(height: 18),
              GradientButton(label: 'Save product', busy: _busy, onPressed: _save),
            ]),
          ),
        ),
      ),
    );
  }
}
