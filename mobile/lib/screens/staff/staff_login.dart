import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../core/api.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../widgets/common.dart';

/// Staff sign-in: email + password, then the 6-digit code that is emailed to the staff member.
class StaffLoginScreen extends StatefulWidget {
  const StaffLoginScreen({super.key});

  @override
  State<StaffLoginScreen> createState() => _StaffLoginScreenState();
}

class _StaffLoginScreenState extends State<StaffLoginScreen> {
  final _email = TextEditingController();
  final _password = TextEditingController();
  final _code = TextEditingController();
  bool _busy = false;
  bool _hide = true;
  String? _error;
  String? _challenge; // set after step 1
  String _hint = '';
  String? _devCode;
  int _wait = 0;
  Timer? _timer;

  @override
  void dispose() {
    _timer?.cancel();
    _email.dispose();
    _password.dispose();
    _code.dispose();
    super.dispose();
  }

  void _startWait() {
    _timer?.cancel();
    _wait = 30;
    _timer = Timer.periodic(const Duration(seconds: 1), (t) {
      if (!mounted) {
        t.cancel();
        return;
      }
      setState(() => _wait = _wait > 0 ? _wait - 1 : 0);
      if (_wait == 0) t.cancel();
    });
  }

  void _take(Map<String, dynamic> r) {
    _challenge = r['challenge'] as String?;
    _hint = (r['email_hint'] as String?) ?? '';
    _devCode = r['dev_code'] as String?;
    _code.clear();
    _startWait();
  }

  Future<void> _step1() async {
    final email = _email.text.trim();
    if (email.isEmpty || _password.text.isEmpty) {
      setState(() => _error = 'Enter your work email and password.');
      return;
    }
    final session = Session.read(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final r = await session.staffStart(email, _password.text);
      if (mounted) setState(() => _take(r));
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _step2() async {
    final code = _code.text.trim();
    if (code.length != 6) {
      setState(() => _error = 'Enter the 6-digit code from your email.');
      return;
    }
    final session = Session.read(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await session.staffFinish(_challenge!, code);
      if (mounted) Navigator.of(context).popUntil((r) => r.isFirst);
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.message;
        if (e.code == 'expired') _challenge = null; // start again
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _resend() async {
    final session = Session.read(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final r = await session.staffResend(_challenge!);
      if (mounted) {
        setState(() => _take(r));
        toast(context, 'A new code was sent.');
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final muted = mutedOf(context);
    final second = _challenge != null;
    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          onPressed: () {
            if (second && !_busy) {
              setState(() {
                _challenge = null;
                _error = null;
              });
            } else {
              Navigator.of(context).pop();
            }
          },
        ),
      ),
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(24, 8, 24, 24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 440),
              child: AnimatedSwitcher(
                duration: const Duration(milliseconds: 300),
                child: Column(
                  key: ValueKey(second),
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Container(
                      width: 64,
                      height: 64,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(gradient: Brand.gradient, borderRadius: BorderRadius.circular(20)),
                      child: Icon(second ? Icons.mark_email_read_outlined : Icons.badge_outlined,
                          color: Brand.onAccent, size: 32),
                    ),
                    const SizedBox(height: 22),
                    Text(second ? 'Check your email' : 'Staff sign in',
                        style: const TextStyle(fontSize: 30, fontWeight: FontWeight.w900)),
                    const SizedBox(height: 6),
                    Text(
                      second
                          ? 'We sent a 6-digit code to $_hint. It expires in 5 minutes.'
                          : 'For the CircularAI team: support, HR, analysts, developers and administrators.',
                      style: TextStyle(color: muted, fontSize: 15),
                    ),
                    const SizedBox(height: 26),
                    if (!second) ...[
                      TextField(
                        controller: _email,
                        keyboardType: TextInputType.emailAddress,
                        autofillHints: const [AutofillHints.username],
                        decoration: const InputDecoration(
                            labelText: 'Work email', prefixIcon: Icon(Icons.alternate_email)),
                      ),
                      const SizedBox(height: 14),
                      TextField(
                        controller: _password,
                        obscureText: _hide,
                        onSubmitted: (_) => _step1(),
                        decoration: InputDecoration(
                          labelText: 'Password',
                          prefixIcon: const Icon(Icons.lock_outline),
                          suffixIcon: IconButton(
                            icon: Icon(_hide ? Icons.visibility_outlined : Icons.visibility_off_outlined),
                            onPressed: () => setState(() => _hide = !_hide),
                          ),
                        ),
                      ),
                    ] else ...[
                      TextField(
                        controller: _code,
                        keyboardType: TextInputType.number,
                        textAlign: TextAlign.center,
                        maxLength: 6,
                        autofocus: true,
                        inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                        onChanged: (v) {
                          if (v.length == 6 && !_busy) _step2();
                        },
                        style: const TextStyle(fontSize: 32, letterSpacing: 12, fontWeight: FontWeight.w800),
                        decoration: const InputDecoration(counterText: '', hintText: '------'),
                      ),
                      if (_devCode != null) ...[
                        const SizedBox(height: 8),
                        Text('Developer mode code: $_devCode',
                            textAlign: TextAlign.center, style: TextStyle(color: Brand.warn, fontWeight: FontWeight.w700)),
                      ],
                    ],
                    if (_error != null) ...[
                      const SizedBox(height: 14),
                      Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: Brand.bad.withOpacity(0.12),
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Row(children: [
                          const Icon(Icons.error_outline, color: Brand.bad, size: 20),
                          const SizedBox(width: 10),
                          Expanded(child: Text(_error!, style: const TextStyle(color: Brand.bad))),
                        ]),
                      ),
                    ],
                    const SizedBox(height: 22),
                    GradientButton(
                      label: second ? 'Verify and sign in' : 'Send me a code',
                      busy: _busy,
                      onPressed: second ? _step2 : _step1,
                    ),
                    if (second) ...[
                      const SizedBox(height: 10),
                      TextButton(
                        onPressed: (_wait > 0 || _busy) ? null : _resend,
                        child: Text(_wait > 0 ? 'Send a new code in ${_wait}s' : 'Send a new code'),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
