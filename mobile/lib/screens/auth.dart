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
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _phone = TextEditingController();
  final _pass = TextEditingController();
  final _confirm = TextEditingController();
  int _step = 0;
  String _role = 'generator';
  String _area = 'Kerugoya';
  bool _terms = false;
  bool _hide = true;
  bool _busy = false;
  String? _error;
  Map<String, dynamic> _fieldErrors = {};

  static const _roles = <List<Object>>[
    ['generator', 'Waste generator', 'I have waste to sell', Icons.delete_outline],
    ['collector', 'Collector', 'I pick up and deliver', Icons.local_shipping_outlined],
    ['buyer', 'Recycler / buyer', 'I buy recovered material', Icons.recycling],
    ['manufacturer', 'Manufacturer / firm', 'I make products from it', Icons.factory_outlined],
  ];

  static const _titles = ['Who are you?', 'Your details', 'Secure your account'];
  static const _subtitles = [
    'Pick the option that fits you best. You can still browse everything.',
    'We use these to match you with people nearby and to pay you by M-Pesa.',
    'Choose a strong password and you are done.',
  ];

  @override
  void initState() {
    super.initState();
    _pass.addListener(() => setState(() {}));
  }

  @override
  void dispose() {
    for (final c in [_name, _email, _phone, _pass, _confirm]) {
      c.dispose();
    }
    super.dispose();
  }

  String? _fe(String k) => _fieldErrors[k] as String?;

  /// 0 (empty) to 4 (strong)
  int get _strength {
    final p = _pass.text;
    if (p.isEmpty) return 0;
    var n = 0;
    if (p.length >= 8) n++;
    if (RegExp(r'[a-z]').hasMatch(p) && RegExp(r'[A-Z]').hasMatch(p)) n++;
    if (RegExp(r'\d').hasMatch(p)) n++;
    if (RegExp(r'[^A-Za-z0-9]').hasMatch(p)) n++;
    return n;
  }

  String? _checkStep() {
    if (_step == 1) {
      if (_name.text.trim().length < 3) return 'Enter your full name.';
      if (!_email.text.contains('@') || !_email.text.contains('.')) return 'Enter a valid email address.';
    }
    if (_step == 2) {
      if (_pass.text.length < 8) return 'Use at least 8 characters for the password.';
      if (_pass.text != _confirm.text) return 'The two passwords do not match.';
      if (!_terms) return 'Please accept the terms to continue.';
    }
    return null;
  }

  void _next() {
    final problem = _checkStep();
    if (problem != null) {
      setState(() => _error = problem);
      return;
    }
    setState(() => _error = null);
    if (_step < 2) {
      setState(() => _step++);
    } else {
      _submit();
    }
  }

  void _back() {
    if (_step == 0) {
      Navigator.of(context).pop();
    } else {
      setState(() {
        _step--;
        _error = null;
      });
    }
  }

  Future<void> _submit() async {
    final session = Session.of(context);
    setState(() {
      _busy = true;
      _error = null;
      _fieldErrors = {};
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
          // jump to the step that has the problem
          if (_fe('name') != null || _fe('email') != null || _fe('phone') != null) _step = 1;
        });
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _pickArea() async {
    final a = await showModalBottomSheet<String>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (ctx) => SafeArea(
        child: ConstrainedBox(
          constraints: BoxConstraints(maxHeight: MediaQuery.of(ctx).size.height * 0.7),
          child: ListView(shrinkWrap: true, padding: const EdgeInsets.fromLTRB(16, 0, 16, 16), children: [
            const Padding(
              padding: EdgeInsets.only(bottom: 8),
              child: Text('Where are you based?', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
            ),
            for (final x in kAreas)
              ListTile(
                title: Text(x),
                trailing: x == _area ? Icon(Icons.check_circle, color: Brand.teal) : null,
                onTap: () => Navigator.pop(ctx, x),
              ),
          ]),
        ),
      ),
    );
    if (a != null) setState(() => _area = a);
  }

  Widget _roleCard(List<Object> r) {
    final on = _role == r[0];
    return GestureDetector(
      onTap: () => setState(() => _role = r[0] as String),
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 220),
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: on ? Brand.teal.withOpacity(0.14) : Brand.skin.panel,
          borderRadius: BorderRadius.circular(20),
          border: Border.all(color: on ? Brand.teal : lineOf(context), width: on ? 2 : 1),
        ),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
            Container(
              width: 44,
              height: 44,
              decoration: BoxDecoration(
                gradient: on ? Brand.gradient : null,
                color: on ? null : Brand.skin.panel2,
                borderRadius: BorderRadius.circular(14),
              ),
              child: Icon(r[3] as IconData, color: on ? Brand.onAccent : mutedOf(context)),
            ),
            if (on) Icon(Icons.check_circle, color: Brand.teal, size: 22),
          ]),
          Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(r[1] as String, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
            const SizedBox(height: 2),
            Text(r[2] as String, style: TextStyle(color: mutedOf(context), fontSize: 12.5)),
          ]),
        ]),
      ),
    );
  }

  Widget _stepBody() {
    if (_step == 0) {
      return GridView.count(
        shrinkWrap: true,
        physics: const NeverScrollableScrollPhysics(),
        crossAxisCount: 2,
        mainAxisSpacing: 12,
        crossAxisSpacing: 12,
        childAspectRatio: 0.95,
        children: [for (final r in _roles) _roleCard(r)],
      );
    }
    if (_step == 1) {
      return Column(children: [
        TextField(
          controller: _name,
          textCapitalization: TextCapitalization.words,
          autofillHints: const [AutofillHints.name],
          decoration: InputDecoration(
            labelText: 'Full name',
            prefixIcon: const Icon(Icons.person_outline),
            errorText: _fe('name'),
          ),
        ),
        const SizedBox(height: 14),
        TextField(
          controller: _email,
          keyboardType: TextInputType.emailAddress,
          autofillHints: const [AutofillHints.email],
          decoration: InputDecoration(
            labelText: 'Email',
            prefixIcon: const Icon(Icons.alternate_email),
            errorText: _fe('email'),
          ),
        ),
        const SizedBox(height: 14),
        TextField(
          controller: _phone,
          keyboardType: TextInputType.phone,
          decoration: InputDecoration(
            labelText: 'Phone (M-Pesa number)',
            hintText: '0712 345 678',
            prefixIcon: const Icon(Icons.phone_outlined),
            errorText: _fe('phone'),
          ),
        ),
        const SizedBox(height: 14),
        // a tappable field instead of a dropdown, so the label never collides with the text
        InkWell(
          borderRadius: BorderRadius.circular(14),
          onTap: _pickArea,
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
            decoration: BoxDecoration(color: Brand.skin.panel2, borderRadius: BorderRadius.circular(14)),
            child: Row(children: [
              Icon(Icons.place_outlined, color: mutedOf(context)),
              const SizedBox(width: 12),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('Area', style: TextStyle(color: mutedOf(context), fontSize: 12)),
                  const SizedBox(height: 2),
                  Text(_area, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
                ]),
              ),
              Icon(Icons.keyboard_arrow_down, color: mutedOf(context)),
            ]),
          ),
        ),
      ]);
    }
    final labels = ['', 'Weak', 'Fair', 'Good', 'Strong'];
    final colors = [Colors.transparent, Brand.bad, Brand.warn, Brand.blue, Brand.ok];
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      TextField(
        controller: _pass,
        obscureText: _hide,
        autofillHints: const [AutofillHints.newPassword],
        decoration: InputDecoration(
          labelText: 'Password',
          prefixIcon: const Icon(Icons.lock_outline),
          errorText: _fe('password'),
          suffixIcon: IconButton(
            icon: Icon(_hide ? Icons.visibility_outlined : Icons.visibility_off_outlined),
            onPressed: () => setState(() => _hide = !_hide),
          ),
        ),
      ),
      const SizedBox(height: 10),
      Row(children: [
        for (var i = 1; i <= 4; i++)
          Expanded(
            child: AnimatedContainer(
              duration: const Duration(milliseconds: 250),
              height: 6,
              margin: EdgeInsets.only(right: i < 4 ? 6 : 0),
              decoration: BoxDecoration(
                color: i <= _strength ? colors[_strength] : Brand.skin.panel2,
                borderRadius: BorderRadius.circular(6),
              ),
            ),
          ),
      ]),
      const SizedBox(height: 6),
      Text(
        _pass.text.isEmpty ? 'At least 8 characters. Mix letters, numbers and a symbol.' : labels[_strength],
        style: TextStyle(color: _pass.text.isEmpty ? mutedOf(context) : colors[_strength], fontSize: 12.5),
      ),
      const SizedBox(height: 14),
      TextField(
        controller: _confirm,
        obscureText: _hide,
        decoration: InputDecoration(
          labelText: 'Confirm password',
          prefixIcon: const Icon(Icons.lock_reset),
          errorText: _fe('confirm'),
        ),
      ),
      const SizedBox(height: 14),
      Panel(
        onTap: () => setState(() => _terms = !_terms),
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        child: Row(children: [
          Checkbox(value: _terms, onChanged: (v) => setState(() => _terms = v ?? false)),
          const SizedBox(width: 4),
          const Expanded(child: Text('I accept the Terms of use and the Privacy notice.', style: TextStyle(fontSize: 14))),
        ]),
      ),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final muted = mutedOf(context);
    return Scaffold(
      appBar: AppBar(
        leading: IconButton(icon: const Icon(Icons.arrow_back), onPressed: _busy ? null : _back),
        title: Text('Step ${_step + 1} of 3', style: TextStyle(fontSize: 15, color: muted, fontWeight: FontWeight.w600)),
      ),
      body: SafeArea(
        child: Column(children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
            child: ClipRRect(
              borderRadius: BorderRadius.circular(6),
              child: TweenAnimationBuilder<double>(
                tween: Tween<double>(begin: 0, end: (_step + 1) / 3),
                duration: const Duration(milliseconds: 350),
                curve: Curves.easeOutCubic,
                builder: (context, v, _) => LinearProgressIndicator(
                  value: v,
                  minHeight: 6,
                  color: Brand.teal,
                  backgroundColor: Brand.skin.panel2,
                ),
              ),
            ),
          ),
          Expanded(
            child: SingleChildScrollView(
              padding: const EdgeInsets.fromLTRB(20, 14, 20, 20),
              child: AnimatedSwitcher(
                duration: const Duration(milliseconds: 280),
                transitionBuilder: (child, anim) => FadeTransition(
                  opacity: anim,
                  child: SlideTransition(
                    position: Tween<Offset>(begin: const Offset(0.05, 0), end: Offset.zero).animate(anim),
                    child: child,
                  ),
                ),
                child: Column(
                  key: ValueKey(_step),
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(_titles[_step], style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w900)),
                    const SizedBox(height: 6),
                    Text(_subtitles[_step], style: TextStyle(color: muted, fontSize: 15)),
                    const SizedBox(height: 22),
                    _stepBody(),
                  ],
                ),
              ),
            ),
          ),
          // buttons stay pinned at the bottom, clear of the inputs
          Container(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 16),
            decoration: BoxDecoration(
              color: Brand.skin.bg,
              border: Border(top: BorderSide(color: lineOf(context))),
            ),
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              if (_error != null) ...[_ErrorBox(_error!), const SizedBox(height: 10)],
              GradientButton(
                label: _step == 2 ? 'Create account' : 'Continue',
                icon: _step == 2 ? Icons.check_rounded : Icons.arrow_forward_rounded,
                busy: _busy,
                onPressed: _next,
              ),
              if (_step == 2) ...[
                const SizedBox(height: 8),
                Text(
                  'We email you a link to confirm your address. You need it before paying.',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: muted, fontSize: 12.5),
                ),
              ],
            ]),
          ),
        ]),
      ),
    );
  }
}
