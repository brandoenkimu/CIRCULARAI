import 'package:flutter/material.dart';

import '../core/format.dart';
import '../core/session.dart';
import '../core/theme.dart';
import 'common.dart';

/// Cover banner with a big avatar, the person's name, role and badges. Used by the member and staff profiles.
class ProfileHeader extends StatelessWidget {
  final List<Widget> badges;
  final Widget? trailing;
  const ProfileHeader({super.key, this.badges = const [], this.trailing});

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    final u = s.user ?? <String, dynamic>{};
    final name = (u['name'] as String?) ?? '';
    return Container(
      padding: const EdgeInsets.fromLTRB(20, 22, 20, 20),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Brand.teal.withOpacity(0.95), Brand.blue.withOpacity(0.85)],
        ),
        borderRadius: BorderRadius.circular(28),
        boxShadow: [BoxShadow(color: Brand.teal.withOpacity(0.28), blurRadius: 28, offset: const Offset(0, 14))],
      ),
      child: Stack(children: [
        Positioned(
          right: -30,
          top: -30,
          child: Container(
            width: 130,
            height: 130,
            decoration: BoxDecoration(color: Colors.white.withOpacity(0.10), shape: BoxShape.circle),
          ),
        ),
        Positioned(
          right: 40,
          bottom: -50,
          child: Container(
            width: 100,
            height: 100,
            decoration: BoxDecoration(color: Colors.white.withOpacity(0.08), shape: BoxShape.circle),
          ),
        ),
        Row(children: [
          Container(
            padding: const EdgeInsets.all(3),
            decoration: const BoxDecoration(color: Colors.white, shape: BoxShape.circle),
            child: Container(
              width: 74,
              height: 74,
              alignment: Alignment.center,
              decoration: BoxDecoration(color: Brand.skin.bg, shape: BoxShape.circle),
              child: Text(
                _initials(name),
                style: TextStyle(color: Brand.teal, fontSize: 28, fontWeight: FontWeight.w900),
              ),
            ),
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(name,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(color: Brand.onAccent, fontSize: 22, fontWeight: FontWeight.w900)),
              const SizedBox(height: 2),
              Text(roleLabel(s.role), style: TextStyle(color: Brand.onAccent.withOpacity(0.85), fontWeight: FontWeight.w600)),
              const SizedBox(height: 2),
              Text((u['email'] as String?) ?? '',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(color: Brand.onAccent.withOpacity(0.75), fontSize: 12.5)),
              if (badges.isNotEmpty) ...[
                const SizedBox(height: 8),
                Wrap(spacing: 6, runSpacing: 6, children: badges),
              ],
            ]),
          ),
          if (trailing != null) trailing!,
        ]),
      ]),
    );
  }

  static String _initials(String name) {
    final parts = name.trim().split(RegExp(r'\s+'));
    if (parts.isEmpty || parts.first.isEmpty) return '?';
    return (parts.first[0] + (parts.length > 1 ? parts.last[0] : '')).toUpperCase();
  }
}

/// A white-on-colour badge for the header.
class HeaderBadge extends StatelessWidget {
  final IconData icon;
  final String text;
  const HeaderBadge(this.icon, this.text, {super.key});

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
        decoration: BoxDecoration(color: Colors.black.withOpacity(0.18), borderRadius: BorderRadius.circular(20)),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          Icon(icon, size: 13, color: Colors.white),
          const SizedBox(width: 4),
          Text(text, style: const TextStyle(color: Colors.white, fontSize: 11.5, fontWeight: FontWeight.w700)),
        ]),
      );
}

/// A tappable settings-style row with a coloured icon chip.
class MenuRow extends StatelessWidget {
  final IconData icon;
  final String title;
  final String? subtitle;
  final VoidCallback onTap;
  final Color? color;
  const MenuRow(this.icon, this.title, this.onTap, {super.key, this.subtitle, this.color});

  @override
  Widget build(BuildContext context) {
    final c = color ?? Brand.teal;
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Panel(
        onTap: onTap,
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        child: Row(children: [
          Container(
            width: 40,
            height: 40,
            decoration: BoxDecoration(color: c.withOpacity(0.14), borderRadius: BorderRadius.circular(12)),
            child: Icon(icon, color: c, size: 22),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(title, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
              if (subtitle != null) Text(subtitle!, style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
            ]),
          ),
          Icon(Icons.chevron_right, color: mutedOf(context)),
        ]),
      ),
    );
  }
}
