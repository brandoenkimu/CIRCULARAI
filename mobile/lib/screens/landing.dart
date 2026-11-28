import 'dart:async';

import 'package:flutter/material.dart';

import '../core/theme.dart';
import '../widgets/common.dart';
import 'auth.dart';
import 'staff/staff_login.dart';

class _Slide {
  final String photo;
  final String title;
  final String body;
  final IconData icon;
  const _Slide(this.photo, this.title, this.body, this.icon);
}

const List<_Slide> _slides = [
  _Slide('assets/photos/plastic_13.jpg', 'Snap it. Know its worth.',
      'Point your camera at waste and the AI names the material and tells you what it can earn.', Icons.center_focus_strong),
  _Slide('assets/photos/glass_4.jpg', 'Sell to buyers near you.',
      'List your sorted waste and let recyclers and manufacturers find you.', Icons.storefront),
  _Slide('assets/photos/metal_7.jpg', 'Pickups at your door.',
      'Request a collector, follow them on the map and chat when they arrive.', Icons.local_shipping),
  _Slide('assets/photos/paper_10.jpg', 'Paid straight to M-Pesa.',
      'Every sale and pickup is tracked with a receipt you can trust.', Icons.account_balance_wallet),
  _Slide('assets/photos/cardboard_1.jpg', 'A cleaner town, together.',
      'Turn what you throw away into income and keep it out of the landfill.', Icons.eco),
];

/// The first screen for signed-out people: a full-screen photo carousel with the main actions.
class LandingScreen extends StatefulWidget {
  const LandingScreen({super.key});

  @override
  State<LandingScreen> createState() => _LandingScreenState();
}

class _LandingScreenState extends State<LandingScreen> {
  final PageController _pages = PageController();
  Timer? _timer;
  int _page = 0;

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(const Duration(seconds: 5), (_) {
      if (!mounted || !_pages.hasClients) return;
      final next = (_page + 1) % _slides.length;
      _pages.animateToPage(next, duration: const Duration(milliseconds: 700), curve: Curves.easeInOutCubic);
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    _pages.dispose();
    super.dispose();
  }

  void _go(Widget w) => Navigator.of(context).push(MaterialPageRoute(builder: (_) => w));

  @override
  Widget build(BuildContext context) {
    final slide = _slides[_page];
    return Scaffold(
      backgroundColor: const Color(0xFF050A18),
      body: Stack(fit: StackFit.expand, children: [
        PageView.builder(
          controller: _pages,
          itemCount: _slides.length,
          onPageChanged: (i) => setState(() => _page = i),
          itemBuilder: (context, i) => AnimatedScale(
            scale: i == _page ? 1.14 : 1.0,
            duration: const Duration(seconds: 7),
            curve: Curves.linear,
            child: Image.asset(
              _slides[i].photo,
              fit: BoxFit.cover,
              filterQuality: FilterQuality.medium,
              errorBuilder: (_, __, ___) => Container(color: const Color(0xFF0B1530)),
            ),
          ),
        ),
        // darken the photo so the text is always readable
        const DecoratedBox(
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              stops: [0.0, 0.35, 0.75, 1.0],
              colors: [Color(0xB0050A18), Color(0x33050A18), Color(0xDD050A18), Color(0xFF050A18)],
            ),
          ),
        ),
        SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(24, 16, 24, 20),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                const Logo(size: 40),
                const SizedBox(width: 10),
                const Text('CircularAI',
                    style: TextStyle(color: Colors.white, fontSize: 22, fontWeight: FontWeight.w800)),
                const Spacer(),
                TextButton.icon(
                  style: TextButton.styleFrom(foregroundColor: Colors.white70),
                  onPressed: () => _go(const StaffLoginScreen()),
                  icon: const Icon(Icons.badge_outlined, size: 18),
                  label: const Text('Staff'),
                ),
              ]),
              const Spacer(),
              AnimatedSwitcher(
                duration: const Duration(milliseconds: 500),
                transitionBuilder: (child, anim) => FadeTransition(
                  opacity: anim,
                  child: SlideTransition(
                    position: Tween<Offset>(begin: const Offset(0, 0.12), end: Offset.zero).animate(anim),
                    child: child,
                  ),
                ),
                child: Column(
                  key: ValueKey(_page),
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        gradient: Brand.gradient,
                        borderRadius: BorderRadius.circular(16),
                      ),
                      child: Icon(slide.icon, color: Brand.onAccent, size: 26),
                    ),
                    const SizedBox(height: 16),
                    Text(slide.title,
                        style: const TextStyle(
                            color: Colors.white, fontSize: 34, height: 1.1, fontWeight: FontWeight.w900)),
                    const SizedBox(height: 10),
                    Text(slide.body,
                        style: const TextStyle(color: Color(0xFFC9D4EE), fontSize: 16, height: 1.4)),
                  ],
                ),
              ),
              const SizedBox(height: 22),
              Row(children: [
                for (var i = 0; i < _slides.length; i++)
                  AnimatedContainer(
                    duration: const Duration(milliseconds: 300),
                    margin: const EdgeInsets.only(right: 6),
                    height: 6,
                    width: i == _page ? 26 : 6,
                    decoration: BoxDecoration(
                      color: i == _page ? Brand.teal : Colors.white38,
                      borderRadius: BorderRadius.circular(6),
                    ),
                  ),
              ]),
              const SizedBox(height: 24),
              GradientButton(label: 'Get started', icon: Icons.arrow_forward_rounded, onPressed: () => _go(const SignupScreen())),
              const SizedBox(height: 12),
              OutlinedButton(
                style: OutlinedButton.styleFrom(
                  foregroundColor: Colors.white,
                  side: const BorderSide(color: Colors.white38),
                  minimumSize: const Size.fromHeight(52),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                ),
                onPressed: () => _go(const WelcomeScreen()),
                child: const Text('I already have an account'),
              ),
            ]),
          ),
        ),
      ]),
    );
  }
}
