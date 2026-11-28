import 'package:flutter/material.dart';

import '../core/api.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/common.dart';
import 'staff/staff_login.dart';

/// First screen for signed-out users: sign in with email or phone, or create an account.
class WelcomeScreen extends StatefulWidget {
  const WelcomeScreen({super.key});

  @override
  State<WelcomeScreen> createState() => _WelcomeScreenState();
}

class _WelcomeScreenState extends State<WelcomeScreen> {
  final _form = GlobalKey<FormState>();
  final _ident = TextEditingController();
  final _password = TextEditingController();
  bool _busy = false;
  bool _hide = true;
  String? _error;

  @override
  void dispose() {
    _ident.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_form.currentState!.validate()) return;
    final session = Session.of(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await session.login(_ident.text.trim(), _password.text);
      if (mounted) Navigator.of(context).popUntil((r) => r.isFirst);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final muted = mutedOf(context);
    return Scaffold(
      appBar: Navigator.of(context).canPop() ? AppBar() : null,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(24, 8, 24, 24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 440),
              child: Form(
                key: _form,
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  const Align(alignment: Alignment.centerLeft, child: Wordmark(size: 26)),
                  const SizedBox(height: 36),
                  const Text('Welcome back',
                      style: TextStyle(fontSize: 30, fontWeight: FontWeight.w800)),
                  const SizedBox(height: 6),
                  Text('Turn waste into value. Sign in to scan, sell and collect.',
                      style: TextStyle(color: muted, fontSize: 15)),
                  const SizedBox(height: 28),
                  TextFormField(
                    controller: _ident,
                    keyboardType: TextInputType.emailAddress,
                    autofillHints: const [AutofillHints.username],
                    decoration: const InputDecoration(
                      labelText: 'Email or phone number',
                      prefixIcon: Icon(Icons.person_outline),
                    ),
                    validator: (v) => (v == null || v.trim().isEmpty) ? 'Enter your email or phone' : null,
                  ),
                  const SizedBox(height: 14),
                  TextFormField(
                    controller: _password,
                    obscureText: _hide,
                    autofillHints: const [AutofillHints.password],
                    onFieldSubmitted: (_) => _submit(),
                    decoration: InputDecoration(
                      labelText: 'Password',
                      prefixIcon: const Icon(Icons.lock_outline),
                      suffixIcon: IconButton(
                        icon: Icon(_hide ? Icons.visibility_outlined : Icons.visibility_off_outlined),
                        onPressed: () => setState(() => _hide = !_hide),
                      ),
                    ),
                    validator: (v) => (v == null || v.isEmpty) ? 'Enter your password' : null,
                  ),
                  if (_error != null) ...[
                    const SizedBox(height: 14),
                    _ErrorBox(_error!),
                  ],
                  const SizedBox(height: 22),
                  GradientButton(label: 'Sign in', busy: _busy, onPressed: _submit),
                  const SizedBox(height: 14),
                  OutlinedButton(
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size.fromHeight(52),
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                    ),
                    onPressed: _busy
                        ? null
                        : () => Navigator.of(context)
                            .push(MaterialPageRoute(builder: (_) => const SignupScreen())),
                    child: const Text('Create an account'),
                  ),
                  const SizedBox(height: 22),
                  TextButton.icon(
                    onPressed: () => Navigator.of(context)
                        .push(MaterialPageRoute(builder: (_) => const StaffLoginScreen())),
                    icon: const Icon(Icons.badge_outlined, size: 18),
                    label: const Text('Staff sign in'),
                  ),
                  TextButton.icon(
                    onPressed: () => showServerDialog(context),
                    icon: const Icon(Icons.dns_outlined, size: 18),
                    label: const Text('Server'),
                  ),
                ]),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _ErrorBox extends StatelessWidget {
  final String text;
  const _ErrorBox(this.text);

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: Brand.bad.withOpacity(0.12),
          borderRadius: BorderRadius.circular(12),
        ),
        child: Row(children: [
          const Icon(Icons.error_outline, color: Brand.bad, size: 20),
          const SizedBox(width: 10),
          Expanded(child: Text(text)),
        ]),
      );
}

/// Let the user point the app at a different server (a real phone cannot use 10.0.2.2).
Future<void> showServerDialog(BuildContext context) async {
  final session = Session.of(context);
  final c = TextEditingController(text: session.baseUrl);
  final saved = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: const Text('Server address'),
      content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
        TextField(
          controller: c,
          keyboardType: TextInputType.url,
          decoration: const InputDecoration(hintText: 'https://your-app.vercel.app'),
        ),
        const SizedBox(height: 10),
        Text(
          'Emulator: http://10.0.2.2:8000\nPhone on Wi-Fi: http://<computer IP>:8000',
          style: TextStyle(color: mutedOf(ctx), fontSize: 12),
        ),
      ]),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
      ],
    ),
  );
  if (saved == true) await session.setBase(c.text);
  c.dispose();
}

const List<String> kAreas = [
  'Kerugoya',
  'Kutus',
  'Sagana',
  'Wanguru',
  'Mwea',
  'Kagio',
  'Baricho',
  'Nairobi CBD',
  'Westlands',
  'Thika',
  'Nyeri',
];

class SignupScreen extends StatefulWidget {
  const SignupScreen({super.key});

  @override
  State<SignupScreen> createState() => _SignupScreenState();
}

class _SignupScreenState extends State<SignupScreen> {
  final _form = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _phone = TextEditingController();
  final _pass = TextEditingController();
  final _confirm = TextEditingController();
  String _role = 'generator';
  String _area = 'Kerugoya';
  bool _terms = false;
  bool _busy = false;
  String? _error;
  Map<String, dynamic> _fieldErrors = {};

  static const _roles = <List<String>>[
    ['generator', 'Waste generator', 'I have waste to sell'],
    ['collector', 'Collector', 'I pick up and deliver'],
    ['buyer', 'Recycler / buyer', 'I buy recovered material'],
    ['manufacturer', 'Manufacturer / firm', 'I make products from it'],
  ];

  @override
  void dispose() {
    for (final c in [_name, _email, _phone, _pass, _confirm]) {
      c.dispose();
    }
    super.dispose();
  }

  String? _fe(String k) => _fieldErrors[k] as String?;

  Future<void> _submit() async {
    setState(() => _fieldErrors = {});
    if (!_form.currentState!.validate()) return;
    if (!_terms) {
      setState(() => _error = 'Please accept the terms to continue.');
      return;
    }
    final session = Session.of(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await session.signup({
        'name': _name.text.trim(),
        'email': _email.text.trim(),
        'phone': _phone.text.trim(),
        'role': _role,
        'area': _area,
        'password': _pass.text,
        'confirm': _confirm.text,
        'terms': true,
      });
      if (mounted) Navigator.of(context).popUntil((r) => r.isFirst);
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          _error = e.message;
          _fieldErrors = e.fields ?? {};
        });
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final muted = mutedOf(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Create account')),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
          child: Form(
            key: _form,
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Text('I am a...', style: TextStyle(color: muted, fontWeight: FontWeight.w600)),
              const SizedBox(height: 8),
              for (final r in _roles)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Panel(
                    onTap: () => setState(() => _role = r[0]),
                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                    child: Row(children: [
                      Icon(_role == r[0] ? Icons.radio_button_checked : Icons.radio_button_off,
                          color: _role == r[0] ? Brand.teal : muted),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(r[1], style: const TextStyle(fontWeight: FontWeight.w700)),
                          Text(r[2], style: TextStyle(color: muted, fontSize: 13)),
                        ]),
                      ),
                    ]),
                  ),
                ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _name,
                textCapitalization: TextCapitalization.words,
                decoration: InputDecoration(labelText: 'Full name', errorText: _fe('name')),
                validator: (v) => (v == null || v.trim().length < 3) ? 'Enter your full name' : null,
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _email,
                keyboardType: TextInputType.emailAddress,
                decoration: InputDecoration(labelText: 'Email', errorText: _fe('email')),
                validator: (v) => (v == null || !v.contains('@')) ? 'Enter a valid email' : null,
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _phone,
                keyboardType: TextInputType.phone,
                decoration: InputDecoration(
                  labelText: 'Phone (M-Pesa number)',
                  hintText: '0712 345 678',
                  errorText: _fe('phone'),
                ),
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                value: _area,
                decoration: const InputDecoration(labelText: 'Area'),
                items: [for (final a in kAreas) DropdownMenuItem(value: a, child: Text(a))],
                onChanged: (v) => setState(() => _area = v ?? _area),
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _pass,
                obscureText: true,
                decoration: InputDecoration(
                  labelText: 'Password',
                  helperText: 'At least 8 characters, not too common',
                  errorText: _fe('password'),
                ),
                validator: (v) => (v == null || v.length < 8) ? 'Use at least 8 characters' : null,
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _confirm,
                obscureText: true,
                decoration: InputDecoration(labelText: 'Confirm password', errorText: _fe('confirm')),
                validator: (v) => v != _pass.text ? 'Passwords do not match' : null,
              ),
              const SizedBox(height: 8),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                controlAffinity: ListTileControlAffinity.leading,
                value: _terms,
                onChanged: (v) => setState(() => _terms = v ?? false),
                title: const Text('I accept the Terms of use and Privacy notice'),
              ),
              if (_error != null) ...[const SizedBox(height: 6), _ErrorBox(_error!)],
              const SizedBox(height: 16),
              GradientButton(label: 'Create account', busy: _busy, onPressed: _submit),
              const SizedBox(height: 12),
              Text(
                'We email you a link to confirm your address. You need it before paying.',
                textAlign: TextAlign.center,
                style: TextStyle(color: muted, fontSize: 13),
              ),
            ]),
          ),
        ),
      ),
    );
  }
}
