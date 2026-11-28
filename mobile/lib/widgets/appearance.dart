import 'package:flutter/material.dart';

import '../core/session.dart';
import '../core/theme.dart';

/// Pick a background skin and an accent colour, exactly like the website's theme switcher.
class AppearancePicker extends StatelessWidget {
  const AppearancePicker({super.key});

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    final muted = mutedOf(context);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      const Text('Background', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 16)),
      const SizedBox(height: 4),
      Text('Choose how the app looks.', style: TextStyle(color: muted, fontSize: 13)),
      const SizedBox(height: 12),
      SizedBox(
        height: 96,
        child: ListView.separated(
          scrollDirection: Axis.horizontal,
          itemCount: kSkins.length,
          separatorBuilder: (_, __) => const SizedBox(width: 10),
          itemBuilder: (context, i) {
            final k = kSkins[i];
            final on = k.id == s.skinId;
            return GestureDetector(
              onTap: () => s.setLook(skin: k.id),
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 220),
                width: 78,
                padding: const EdgeInsets.all(8),
                decoration: BoxDecoration(
                  color: k.bg,
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: on ? Brand.teal : lineOf(context), width: on ? 2.5 : 1),
                ),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Container(height: 14, decoration: BoxDecoration(color: k.panel, borderRadius: BorderRadius.circular(5))),
                  const SizedBox(height: 5),
                  Container(height: 14, width: 44, decoration: BoxDecoration(color: k.panel2, borderRadius: BorderRadius.circular(5))),
                  const Spacer(),
                  Row(children: [
                    Expanded(child: Text(k.name, style: TextStyle(color: k.text, fontSize: 11.5, fontWeight: FontWeight.w700))),
                    if (on) Icon(Icons.check_circle, size: 14, color: Brand.teal),
                  ]),
                ]),
              ),
            );
          },
        ),
      ),
      const SizedBox(height: 20),
      const Text('Accent colour', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 16)),
      const SizedBox(height: 12),
      Wrap(spacing: 12, runSpacing: 12, children: [
        for (final a in kAccents)
          GestureDetector(
            onTap: () => s.setLook(accent: a.id),
            child: AnimatedContainer(
              duration: const Duration(milliseconds: 220),
              width: 46,
              height: 46,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                gradient: LinearGradient(colors: [a.a, a.b], begin: Alignment.topLeft, end: Alignment.bottomRight),
                border: Border.all(color: a.id == s.accentId ? Brand.skin.text : Colors.transparent, width: 2.5),
              ),
              child: a.id == s.accentId ? const Icon(Icons.check, color: Colors.white, size: 22) : null,
            ),
          ),
      ]),
    ]);
  }
}
