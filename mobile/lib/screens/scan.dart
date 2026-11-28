import 'dart:io';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../core/api.dart';
import '../core/format.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/common.dart';
import 'home.dart';
import 'market.dart';

/// AI waste recognition: take or pick a photo, see the material, confidence and recovery value.
class ScanTab extends StatefulWidget {
  const ScanTab({super.key});

  @override
  State<ScanTab> createState() => _ScanTabState();
}

class _ScanTabState extends State<ScanTab> {
  final _picker = ImagePicker();
  XFile? _photo;
  double _kg = 5;
  double _quality = 0.8;
  bool _busy = false;
  Map<String, dynamic>? _result;
  String? _error;
  bool _corrected = false;

  Future<void> _pick(ImageSource source) async {
    try {
      final f = await _picker.pickImage(source: source, maxWidth: 1600, imageQuality: 85);
      if (f == null) return;
      setState(() {
        _photo = f;
        _result = null;
        _error = null;
        _corrected = false;
      });
    } catch (_) {
      if (mounted) toast(context, 'Could not open the camera or gallery. Check app permissions.', error: true);
    }
  }

  Future<void> _scan() async {
    final photo = _photo;
    if (photo == null) return;
    final s = Session.of(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final r = await s.api.upload(
        'scan/',
        fields: {'kg': _kg.toStringAsFixed(1), 'quality': _quality.toStringAsFixed(2)},
        fileField: 'image',
        filePath: photo.path,
      );
      if (mounted) setState(() => _result = r);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _correct(String label) async {
    final id = _result?['scan_id'];
    if (id == null) return;
    final s = Session.of(context);
    final ok = await guard(context, () => s.api.post('scan/$id/feedback/', body: {'label': label}));
    if (ok != null && mounted) {
      setState(() => _corrected = true);
      toast(context, 'Thanks. The model will learn from this.');
    }
  }

  @override
  Widget build(BuildContext context) {
    final muted = mutedOf(context);
    final r = _result;
    return Column(children: [
      const TabHeader('AI scan', subtitle: 'Point at one item and see what it is worth'),
      Expanded(
        child: ListView(padding: const EdgeInsets.fromLTRB(16, 10, 16, 24), children: [
          Panel(
            padding: EdgeInsets.zero,
            child: AspectRatio(
              aspectRatio: 4 / 3,
              child: _photo == null
                  ? Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                      const Icon(Icons.center_focus_strong_outlined, size: 54, color: Brand.teal),
                      const SizedBox(height: 10),
                      Text('Take or choose a photo', style: TextStyle(color: muted)),
                    ])
                  : ClipRRect(
                      borderRadius: BorderRadius.circular(18),
                      child: Stack(fit: StackFit.expand, children: [
                        Image.file(File(_photo!.path), fit: BoxFit.cover),
                        if (_busy) Container(color: Colors.black54, child: const Center(child: CircularProgressIndicator())),
                      ]),
                    ),
            ),
          ),
          const SizedBox(height: 12),
          Row(children: [
            Expanded(
              child: OutlinedButton.icon(
                onPressed: _busy ? null : () => _pick(ImageSource.camera),
                icon: const Icon(Icons.photo_camera_outlined),
                label: const Text('Camera'),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: OutlinedButton.icon(
                onPressed: _busy ? null : () => _pick(ImageSource.gallery),
                icon: const Icon(Icons.photo_library_outlined),
                label: const Text('Gallery'),
              ),
            ),
          ]),
          const Section('About the item'),
          Panel(
            child: Column(children: [
              Row(children: [
                const Text('Weight', style: TextStyle(fontWeight: FontWeight.w700)),
                const Spacer(),
                Text(kg(_kg), style: const TextStyle(fontWeight: FontWeight.w800, color: Brand.teal)),
              ]),
              Slider(
                value: _kg,
                min: 0.5,
                max: 200,
                divisions: 399,
                onChanged: (v) => setState(() => _kg = v),
              ),
              Row(children: [
                const Text('Cleanliness', style: TextStyle(fontWeight: FontWeight.w700)),
                const Spacer(),
                Text(percent(_quality), style: const TextStyle(fontWeight: FontWeight.w800, color: Brand.teal)),
              ]),
              Slider(
                value: _quality,
                min: 0.3,
                max: 1,
                divisions: 14,
                onChanged: (v) => setState(() => _quality = v),
              ),
            ]),
          ),
          const SizedBox(height: 14),
          GradientButton(
            label: 'Scan item',
            icon: Icons.auto_awesome,
            busy: _busy,
            onPressed: _photo == null ? null : _scan,
          ),
          if (_error != null) ...[
            const SizedBox(height: 12),
            Text(_error!, style: const TextStyle(color: Brand.bad)),
          ],
          if (r != null) ..._result_(r),
        ]),
      ),
    ]);
  }

  List<Widget> _result_(Map<String, dynamic> r) {
    final probs = (r['probs'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    final entries = probs.entries.toList()
      ..sort((a, b) => (b.value as num).compareTo(a.value as num));
    final est = r['estimate'] as Map<String, dynamic>?;
    final conf = (r['confidence'] as num).toDouble();
    final classes = ((r['classes'] as List<dynamic>?) ?? <dynamic>[]).cast<String>();
    final low = r['low_confidence'] == true;
    return [
      const Section('Result'),
      Panel(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(
              child: Text(
                (est?['material_name'] ?? r['label'] ?? '').toString().toUpperCase(),
                style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800),
              ),
            ),
            Pill(percent(conf), color: low ? Brand.warn : Brand.ok),
          ]),
          if (low) ...[
            const SizedBox(height: 8),
            const Text('Not very sure. Try a clearer photo, one item on a plain background.',
                style: TextStyle(color: Brand.warn)),
          ],
          const SizedBox(height: 12),
          for (final e in entries.take(4))
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Row(children: [
                SizedBox(width: 84, child: Text(e.key)),
                Expanded(
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(6),
                    child: LinearProgressIndicator(
                      minHeight: 8,
                      value: (e.value as num).toDouble().clamp(0.0, 1.0),
                      color: Brand.teal,
                      backgroundColor: Brand.teal.withOpacity(0.12),
                    ),
                  ),
                ),
                SizedBox(width: 46, child: Text(percent(e.value as num), textAlign: TextAlign.end)),
              ]),
            ),
        ]),
      ),
      if (est != null) ...[
        const SizedBox(height: 12),
        Panel(
          child: Column(children: [
            KeyValue('Recoverable', kg((est['recoverable_kg'] ?? 0) as num)),
            KeyValue('Estimated value', kes((est['value_kes'] ?? 0) as num), bold: true),
            KeyValue('CO2 avoided', '${est['co2_kg']} kg'),
            KeyValue('Price per kg', kes((est['price'] ?? 0) as num)),
          ]),
        ),
      ],
      const SizedBox(height: 12),
      GradientButton(
        label: 'List this for sale',
        icon: Icons.sell_outlined,
        onPressed: () => Navigator.of(context).push(MaterialPageRoute(
          builder: (_) => CreateListingScreen(
            materialSlug: est?['material'] as String?,
            kg: _kg,
            quality: _quality,
            scanId: r['scan_id'] as int?,
          ),
        )),
      ),
      if (classes.isNotEmpty && !_corrected) ...[
        const Section('Wrong? Tell us what it is'),
        Wrap(spacing: 8, runSpacing: 8, children: [
          for (final c in classes) ActionChip(label: Text(c), onPressed: () => _correct(c)),
        ]),
      ],
      if (_corrected) const Padding(padding: EdgeInsets.only(top: 12), child: Text('Correction saved.')),
    ];
  }
}
