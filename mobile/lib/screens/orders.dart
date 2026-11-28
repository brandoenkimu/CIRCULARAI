import 'dart:async';

import 'package:flutter/material.dart';

import '../core/api.dart';
import '../core/config.dart';
import '../core/format.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/common.dart';
import 'extras.dart';
import 'home.dart';

class OrdersTab extends StatelessWidget {
  const OrdersTab({super.key});

  @override
  Widget build(BuildContext context) => Column(children: [
        TabHeader(
          'Orders',
          subtitle: 'Your purchases',
          trailing: TextButton(
            onPressed: () => Navigator.of(context)
                .push(MaterialPageRoute(builder: (_) => const ProductOrdersScreen())),
            child: const Text('Products'),
          ),
        ),
        const Expanded(child: OrdersBody()),
      ]);
}

class OrdersScreen extends StatelessWidget {
  const OrdersScreen({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Orders')),
        body: const SafeArea(child: OrdersBody()),
      );
}

class OrdersBody extends StatelessWidget {
  const OrdersBody({super.key});

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Loader(
      load: () => s.api.get('orders/'),
      builder: (context, d, reload) {
        final items = ((d['items'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
        if (items.isEmpty) {
          return ListView(children: const [
            SizedBox(height: 80),
            EmptyState(icon: Icons.receipt_long_outlined, title: 'No orders yet', text: 'Orders appear here.'),
          ]);
        }
        return ListView.separated(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
          itemCount: items.length,
          separatorBuilder: (_, __) => const SizedBox(height: 12),
          itemBuilder: (context, i) {
            final o = items[i];
            return Panel(
              onTap: () async {
                await Navigator.of(context)
                    .push(MaterialPageRoute(builder: (_) => OrderDetailScreen(id: o['id'] as int)));
                reload();
              },
              child: Row(children: [
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('Order #${o['id']} · ${o['material']}', style: const TextStyle(fontWeight: FontWeight.w800)),
                    const SizedBox(height: 4),
                    Text('${kg(o['kg'] as num)} · ${shortTime(o['created'] as String?)}',
                        style: TextStyle(color: mutedOf(context), fontSize: 13)),
                  ]),
                ),
                Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                  Text(kes(o['amount'] as num), style: const TextStyle(fontWeight: FontWeight.w800)),
                  const SizedBox(height: 4),
                  StatusPill(o['status'] as String),
                ]),
              ]),
            );
          },
        );
      },
    );
  }
}

class OrderDetailScreen extends StatefulWidget {
  final int id;
  const OrderDetailScreen({required this.id});

  @override
  State<OrderDetailScreen> createState() => _OrderDetailScreenState();
}

class _OrderDetailScreenState extends State<OrderDetailScreen> {
  int _key = 0;

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Scaffold(
      appBar: AppBar(title: Text('Order #${widget.id}')),
      body: SafeArea(
        child: Loader(
          key: ValueKey(_key),
          load: () => s.api.get('orders/${widget.id}/'),
          builder: (context, d, reload) {
            final o = d['order'] as Map<String, dynamic>;
            final mine = (o['buyer'] as Map<String, dynamic>)['id'] == s.user?['id'];
            return ListView(padding: const EdgeInsets.all(16), children: [
              Panel(
                child: Column(children: [
                  Row(children: [
                    Expanded(
                      child: Text('${o['material']} · ${kg(o['kg'] as num)}',
                          style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w800)),
                    ),
                    StatusPill(o['status'] as String),
                  ]),
                  const Divider(height: 24),
                  KeyValue('Material value', kes(o['value'] as num)),
                  KeyValue('Delivery fee', kes(o['delivery_fee'] as num)),
                  KeyValue('Total', kes(o['amount'] as num), bold: true),
                  const Divider(height: 24),
                  KeyValue('Seller', (o['seller'] as Map<String, dynamic>)['name'] as String),
                  KeyValue('Buyer', (o['buyer'] as Map<String, dynamic>)['name'] as String),
                  KeyValue('Placed', dateTime(o['created'] as String?)),
                ]),
              ),
              if (mine && o['status'] == 'pending') ...[
                const Section('Pay with M-Pesa'),
                PayPanel(
                  path: 'orders/${o['id']}/pay/',
                  amount: o['amount'] as num,
                  onPaid: () => setState(() => _key++),
                ),
              ],
              if (o['status'] == 'paid' || o['status'] == 'collected' || o['status'] == 'delivered')
                const Padding(
                  padding: EdgeInsets.only(top: 16),
                  child: Text('Payment received. The collector will deliver your material.'),
                ),
              ..._paidReceipt(context, o),
              if (o['status'] == 'delivered') ...[
                const SizedBox(height: 12),
                AfterSaleButtons(kind: 'order', refId: o['id'] as int),
              ],
            ]);
          },
        ),
      ),
    );
  }
}


List<Widget> _paidReceipt(BuildContext context, Map<String, dynamic> o) {
  final pays = ((o['payments'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
  final ok = pays.where((p) => p['status'] == 'success' || p['status'] == 'paid').toList();
  if (ok.isEmpty) return [];
  return [
    const SizedBox(height: 12),
    OutlinedButton.icon(
      onPressed: () => Navigator.of(context)
          .push(MaterialPageRoute(builder: (_) => ReceiptScreen(paymentId: ok.first['id'] as int))),
      icon: const Icon(Icons.receipt_long_outlined),
      label: const Text('View receipt'),
    ),
  ];
}

/// Phone number + Pay button, then waits for the M-Pesa PIN prompt result.
class PayPanel extends StatefulWidget {
  final String path;
  final num amount;
  final VoidCallback onPaid;
  const PayPanel({required this.path, required this.amount, required this.onPaid});

  @override
  State<PayPanel> createState() => _PayPanelState();
}

class _PayPanelState extends State<PayPanel> {
  final _phone = TextEditingController();
  bool _busy = false;
  String _state = 'idle'; // idle, waiting, success, failed
  String _message = '';
  String _receipt = '';
  bool _stop = false;

  @override
  void initState() {
    super.initState();
    _phone.text = (Session.read(context).user?['phone'] as String?) ?? '';
  }

  @override
  void dispose() {
    _stop = true;
    _phone.dispose();
    super.dispose();
  }

  Future<void> _pay() async {
    final s = Session.of(context);
    setState(() {
      _busy = true;
      _message = '';
    });
    try {
      final r = await s.api.post(widget.path, body: {'phone': _phone.text.trim()});
      if (!mounted) return;
      setState(() {
        _state = 'waiting';
        _busy = false;
      });
      await _wait(r['payment_id'] as int);
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _state = 'idle';
        _message = e.message;
      });
    }
  }

  Future<void> _wait(int id) async {
    final s = Session.of(context);
    final end = DateTime.now().add(const Duration(minutes: 3));
    while (!_stop && mounted && DateTime.now().isBefore(end)) {
      await Future<void>.delayed(Config.payPoll);
      if (_stop || !mounted) return;
      try {
        final r = await s.api.get('payments/$id/status/');
        final st = r['status'] as String;
        if (st == 'success') {
          setState(() {
            _state = 'success';
            _receipt = (r['receipt'] as String?) ?? '';
          });
          widget.onPaid();
          return;
        }
        if (st == 'failed' || st == 'cancelled' || st == 'timeout') {
          setState(() {
            _state = 'failed';
            _message = ((r['desc'] as String?) ?? '').isEmpty ? 'The payment was not completed.' : r['desc'] as String;
          });
          return;
        }
      } on ApiException {
        // keep waiting through brief network drops
      }
    }
    if (mounted && _state == 'waiting') {
      setState(() {
        _state = 'failed';
        _message = 'We did not get a confirmation. If money left your phone, it will show on the order shortly.';
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_state == 'waiting') {
      return Panel(
        child: Column(children: [
          const SizedBox(height: 6),
          const CircularProgressIndicator(),
          const SizedBox(height: 16),
          const Text('Check your phone', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
          const SizedBox(height: 6),
          Text('Enter your M-Pesa PIN to pay ${kes(widget.amount)}.',
              textAlign: TextAlign.center, style: TextStyle(color: mutedOf(context))),
        ]),
      );
    }
    if (_state == 'success') {
      return Panel(
        child: Column(children: [
          const Icon(Icons.check_circle, color: Brand.ok, size: 48),
          const SizedBox(height: 8),
          const Text('Payment received', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
          if (_receipt.isNotEmpty) Text('M-Pesa code $_receipt', style: TextStyle(color: mutedOf(context))),
        ]),
      );
    }
    return Panel(
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        TextField(
          controller: _phone,
          keyboardType: TextInputType.phone,
          decoration: const InputDecoration(
            labelText: 'M-Pesa phone number',
            hintText: '0712 345 678',
            prefixIcon: Icon(Icons.phone_android),
          ),
        ),
        if (_message.isNotEmpty) ...[
          const SizedBox(height: 10),
          Text(_message, style: const TextStyle(color: Brand.bad)),
        ],
        const SizedBox(height: 14),
        GradientButton(label: 'Pay ${kes(widget.amount)}', busy: _busy, onPressed: _pay),
      ]),
    );
  }
}

// ----------------------------------------------------------------- product orders
class ProductOrdersScreen extends StatelessWidget {
  const ProductOrdersScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Product orders')),
      body: SafeArea(
        child: Loader(
          load: () => s.api.get('product-orders/all/'),
          builder: (context, d, reload) {
            final items = ((d['items'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
            if (items.isEmpty) {
              return ListView(children: const [
                SizedBox(height: 80),
                EmptyState(icon: Icons.shopping_bag_outlined, title: 'No product orders', text: 'Orders you place or receive appear here.'),
              ]);
            }
            return ListView.separated(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
              itemCount: items.length,
              separatorBuilder: (_, __) => const SizedBox(height: 12),
              itemBuilder: (context, i) {
                final o = items[i];
                final seller = o['as_seller'] == true;
                return Panel(
                  onTap: () async {
                    await Navigator.of(context).push(
                        MaterialPageRoute(builder: (_) => ProductOrderScreen(order: o)));
                    reload();
                  },
                  child: Row(children: [
                    Expanded(
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text('${o['qty']} x ${o['product']}', style: const TextStyle(fontWeight: FontWeight.w800)),
                        Text(seller ? 'Sold to ${(o['buyer'] as Map<String, dynamic>)['name']}' : o['firm'] as String,
                            style: TextStyle(color: mutedOf(context), fontSize: 13)),
                      ]),
                    ),
                    Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                      Text(kes(o['amount'] as num), style: const TextStyle(fontWeight: FontWeight.w800)),
                      const SizedBox(height: 4),
                      StatusPill(o['status'] as String),
                    ]),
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

class ProductOrderScreen extends StatefulWidget {
  final Map<String, dynamic> order;
  const ProductOrderScreen({super.key, required this.order});

  @override
  State<ProductOrderScreen> createState() => _ProductOrderScreenState();
}

class _ProductOrderScreenState extends State<ProductOrderScreen> {
  late Map<String, dynamic> _o = Map<String, dynamic>.from(widget.order);
  Timer? _timer;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    // Delivery updates arrive by polling because the host has no websockets.
    _timer = Timer.periodic(Config.unreadPoll, (_) => _refresh());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _refresh() async {
    try {
      final d = await Session.read(context).api.get('product-orders/${_o['id']}/');
      if (mounted) setState(() => _o = d['order'] as Map<String, dynamic>);
    } on ApiException {
      // keep the last known state
    }
  }

  Future<void> _handover() async {
    setState(() => _busy = true);
    try {
      await Session.of(context).api.post('product-orders/${_o['id']}/handover/');
      await _refresh();
      if (mounted) toast(context, 'Marked as handed over.');
    } on ApiException catch (e) {
      if (mounted) toast(context, e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final o = _o;
    final status = o['status'] as String;
    final seller = o['as_seller'] == true;
    final fee = (o['delivery_fee'] as num?) ?? 0;
    return Scaffold(
      appBar: AppBar(title: Text('Order #${o['id']}')),
      body: SafeArea(
        child: ListView(padding: const EdgeInsets.all(16), children: [
          Panel(
            child: Column(children: [
              Row(children: [
                Expanded(
                  child: Text('${o['qty']} x ${o['product']}',
                      style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w800)),
                ),
                StatusPill(status),
              ]),
              const Divider(height: 24),
              KeyValue('Firm', o['firm'] as String),
              if (o['buyer'] != null) KeyValue('Buyer', (o['buyer'] as Map<String, dynamic>)['name'] as String),
              KeyValue('Delivery fee', kes(fee)),
              KeyValue('Total', kes(o['amount'] as num), bold: true),
              KeyValue('Placed', dateTime(o['created'] as String?)),
            ]),
          ),
          if (status == 'pending' && !seller) ...[
            const Section('Pay with M-Pesa'),
            PayPanel(
              path: 'product-orders/${o['id']}/pay/',
              amount: o['amount'] as num,
              onPaid: _refresh,
            ),
          ],
          if (seller && status == 'paid' && fee == 0) ...[
            const SizedBox(height: 14),
            GradientButton(label: 'Mark as handed over', busy: _busy, onPressed: _handover),
          ],
          if (seller && status == 'paid' && fee > 0)
            const Padding(
              padding: EdgeInsets.only(top: 14),
              child: Text('A collector will deliver this order. You do not need to do anything.'),
            ),
          if (status == 'fulfilled') ...[
            const SizedBox(height: 14),
            AfterSaleButtons(kind: 'product', refId: o['id'] as int),
          ],
        ]),
      ),
    );
  }
}
