import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../core/api.dart';
import '../core/config.dart';
import '../core/format.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/common.dart';
import 'home.dart';

/// Chat list: existing conversations plus people you are allowed to start one with.
class ChatTab extends StatefulWidget {
  const ChatTab({super.key});

  @override
  State<ChatTab> createState() => _ChatTabState();
}

class _ChatTabState extends State<ChatTab> {
  int _key = 0;

  Future<void> _open(int id, String name) async {
    await Navigator.of(context).push(MaterialPageRoute(builder: (_) => ChatRoomScreen(id: id, name: name)));
    if (mounted) {
      setState(() => _key++);
      Session.of(context).refreshCounts();
    }
  }

  Future<void> _start(Map<String, dynamic> person) async {
    final s = Session.of(context);
    final r = await guard(context, () => s.api.post('chat/start/${person['id']}/'));
    if (r != null) await _open(r['id'] as int, person['name'] as String);
  }

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Column(children: [
      const TabHeader('Chat', subtitle: 'Talk to people you trade with'),
      Expanded(
        child: Loader(
          key: ValueKey(_key),
          every: Config.unreadPoll,
          load: () => s.api.get('chat/'),
          builder: (context, d, reload) {
            final items = ((d['items'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
            final people = ((d['people'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
            final muted = mutedOf(context);
            return ListView(padding: const EdgeInsets.fromLTRB(16, 6, 16, 24), children: [
              if (items.isEmpty && people.isEmpty)
                const EmptyState(
                  icon: Icons.chat_bubble_outline,
                  title: 'No conversations yet',
                  text: 'You can chat with people you share a pickup or an order with, and with support.',
                ),
              for (final c in items)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Panel(
                    padding: const EdgeInsets.all(12),
                    onTap: () => _open(c['id'] as int, (c['peer'] as Map<String, dynamic>)['name'] as String),
                    child: Row(children: [
                      Avatar((c['peer'] as Map<String, dynamic>)['name'] as String,
                          online: (c['peer'] as Map<String, dynamic>)['online'] == true),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text((c['peer'] as Map<String, dynamic>)['name'] as String,
                              style: const TextStyle(fontWeight: FontWeight.w800)),
                          const SizedBox(height: 2),
                          Text(
                            c['last'] == null
                                ? (c['context'] as String)
                                : '${(c['last'] as Map<String, dynamic>)['mine'] == true ? 'You: ' : ''}${(c['last'] as Map<String, dynamic>)['body']}',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(color: muted, fontSize: 13),
                          ),
                        ]),
                      ),
                      Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                        if (c['last'] != null)
                          Text(shortTime((c['last'] as Map<String, dynamic>)['at'] as String?),
                              style: TextStyle(color: muted, fontSize: 12)),
                        const SizedBox(height: 4),
                        if ((c['unread'] as num) > 0)
                          CircleAvatar(
                            radius: 10,
                            backgroundColor: Brand.teal,
                            child: Text('${c['unread']}',
                                style: const TextStyle(color: Color(0xFF03140F), fontSize: 11, fontWeight: FontWeight.w800)),
                          ),
                      ]),
                    ]),
                  ),
                ),
              if (people.isNotEmpty) const Section('Start a chat'),
              for (final p in people)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Panel(
                    padding: const EdgeInsets.all(12),
                    onTap: () => _start(p),
                    child: Row(children: [
                      Avatar(p['name'] as String, size: 40),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(p['name'] as String, style: const TextStyle(fontWeight: FontWeight.w700)),
                          Text('${roleLabel(p['role'] as String)} · ${p['reason']}',
                              style: TextStyle(color: muted, fontSize: 12)),
                        ]),
                      ),
                      Icon(Icons.add_comment_outlined, color: Brand.teal),
                    ]),
                  ),
                ),
            ]);
          },
        ),
      ),
    ]);
  }
}

const List<String> _emojis = [
  '😀', '😂', '😊', '😍', '🙏', '👍', '👏', '🙌', '🔥', '🎉', '♻️', '🌍',
  '😮', '😢', '😅', '🤝', '💪', '✅', '❤️', '👌', '🚚', '💰', '📦', '👋',
];

/// Colour of the "read" ticks. Dark blue reads well on the teal bubble.
const Color _readTick = Color(0xFF0D47A1);

class ChatRoomScreen extends StatefulWidget {
  final int id;
  final String name;
  const ChatRoomScreen({required this.id, required this.name});

  @override
  State<ChatRoomScreen> createState() => _ChatRoomScreenState();
}

class _ChatRoomScreenState extends State<ChatRoomScreen> with WidgetsBindingObserver {
  final _input = TextEditingController();
  final _focus = FocusNode();
  final _scroll = ScrollController();
  final List<Map<String, dynamic>> _msgs = [];
  Map<String, dynamic> _peer = <String, dynamic>{};
  final List<String> _reactions = const ['👍', '❤️', '😂', '😮', '😢', '🙏'];
  Map<String, dynamic>? _replyTo;
  bool _loading = true; // true until the first successful load (or a non-busy error)
  bool _allowed = true;
  bool _emojiOpen = false;
  bool _sending = false;
  String? _error;
  DateTime _lastTyping = DateTime.fromMillisecondsSinceEpoch(0);
  bool _stick = true;

  // Polling state
  Timer? _timer;
  Duration _delay = Config.chatPoll; // current wait between polls; grows while the server is busy
  bool _busy = false; // a poll is in flight
  bool _active = true; // false while the app is in the background
  bool _slow = false; // the server asked us to slow down

  int? get _myId => Session.read(context).user?['id'] as int?;

  int get _lastId => _msgs.isEmpty ? 0 : _msgs.last['id'] as int;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _scroll.addListener(() {
      if (!_scroll.hasClients) return;
      _stick = _scroll.position.pixels >= _scroll.position.maxScrollExtent - 80;
    });
    _fetch();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _timer?.cancel();
    _input.dispose();
    _focus.dispose();
    _scroll.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _active = true;
      _retry();
    } else {
      // Stop polling while the app is in the background.
      _active = false;
      _timer?.cancel();
    }
  }

  /// Schedule the next poll (one-shot, so the wait can change between polls).
  void _schedule([Duration? after]) {
    _timer?.cancel();
    if (!mounted || !_active) return;
    _timer = Timer(after ?? _delay, _fetch);
  }

  /// Wait a bit longer after each throttled or failed poll, up to 30 seconds.
  Duration _backoff() => Duration(seconds: (_delay.inSeconds * 2).clamp(6, 30));

  /// Reset to normal polling and fetch now (used on resume and by the Try again button).
  void _retry() {
    _delay = Config.chatPoll;
    _fetch();
  }

  Future<void> _fetch() async {
    if (!mounted || !_active || _busy) return;
    _busy = true;
    _timer?.cancel();
    final s = Session.read(context);
    try {
      final r = await s.api.get(
        'chat/${widget.id}/messages/',
        query: _msgs.isEmpty ? null : {'after': '$_lastId'},
      );
      if (!mounted) return;
      final fresh = ((r['messages'] as List<dynamic>?) ?? <dynamic>[]).cast<Map<String, dynamic>>();
      final state = (r['state'] as Map<String, dynamic>?) ?? <String, dynamic>{};
      var changed = false;
      for (final m in _msgs) {
        final st = state['${m['id']}'] as Map<String, dynamic>?;
        if (st == null) continue;
        final differs = m['deleted'] != st['deleted'] ||
            m['read'] != st['read'] ||
            m['delivered'] != st['delivered'] ||
            m['read_at'] != st['read_at'] ||
            '${m['reactions']}' != '${st['reactions']}';
        if (differs) {
          m['deleted'] = st['deleted'];
          m['read'] = st['read'];
          m['delivered'] = st['delivered'];
          m['read_at'] = st['read_at'];
          m['reactions'] = st['reactions'];
          m['mine'] = st['mine'];
          if (st['deleted'] == true) m['body'] = '';
          changed = true;
        }
      }
      final ids = _msgs.map((m) => m['id']).toSet();
      final add = fresh.where((m) => !ids.contains(m['id'])).toList();
      setState(() {
        _peer = (r['peer'] as Map<String, dynamic>?) ?? _peer;
        _allowed = r['allowed'] != false;
        _msgs.addAll(add);
        _loading = false;
        _error = null;
        _slow = false;
      });
      _delay = Config.chatPoll; // success: back to normal speed
      if (add.isNotEmpty || changed) _toBottom();
      _schedule();
    } on ApiException catch (e) {
      if (!mounted) return;
      if (e.status == 429) {
        // Server is busy. Keep _loading as it is, so an empty chat stays on the spinner
        // with "Reconnecting…" instead of showing "Say hello". Messages already on screen stay.
        setState(() => _slow = true);
      } else {
        setState(() {
          _loading = false;
          if (_msgs.isEmpty) _error = e.message;
        });
      }
      _delay = _backoff();
      _schedule();
    } finally {
      _busy = false;
    }
  }

  void _toBottom({bool force = false}) {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!_scroll.hasClients) return;
      if (force || _stick) {
        _scroll.animateTo(
          _scroll.position.maxScrollExtent,
          duration: const Duration(milliseconds: 200),
          curve: Curves.easeOut,
        );
      }
    });
  }

  Future<void> _send() async {
    final text = _input.text.trim();
    if (text.isEmpty || _sending) return;
    final s = Session.of(context);
    setState(() => _sending = true);
    try {
      final m = await s.api.post('chat/${widget.id}/send/', body: {
        'body': text,
        if (_replyTo != null) 'reply_to': _replyTo!['id'],
      });
      if (!mounted) return;
      setState(() {
        _msgs.add(m);
        _input.clear();
        _replyTo = null;
        _emojiOpen = false;
      });
      _toBottom(force: true);
    } on ApiException catch (e) {
      if (mounted) toast(context, e.message, error: true);
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  void _typing() {
    final now = DateTime.now();
    if (now.difference(_lastTyping).inSeconds < 3) return;
    _lastTyping = now;
    Session.read(context).api.post('chat/${widget.id}/typing/').catchError((Object _) => <String, dynamic>{});
  }

  void _startReply(Map<String, dynamic> m) {
    setState(() => _replyTo = m);
    _focus.requestFocus();
  }

  Future<void> _react(Map<String, dynamic> m, String emoji) async {
    final s = Session.of(context);
    final r = await guard(context, () => s.api.post('chat/message/${m['id']}/react/', body: {'emoji': emoji}));
    if (r != null) _fetch();
  }

  Future<void> _delete(Map<String, dynamic> m) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete message?'),
        content: const Text('It will be removed for everyone in this chat.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          TextButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete', style: TextStyle(color: Brand.bad)),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    final s = Session.of(context);
    final r = await guard(context, () => s.api.post('chat/message/${m['id']}/delete/'));
    if (r != null && mounted) {
      setState(() {
        m['deleted'] = true;
        m['body'] = '';
      });
    }
  }

  void _copy(Map<String, dynamic> m) {
    Clipboard.setData(ClipboardData(text: (m['body'] as String?) ?? ''));
    toast(context, 'Copied');
  }

  /// Long-press menu. Everyone can react, reply and copy. Only the sender sees info and delete.
  void _menu(Map<String, dynamic> m) {
    if (m['deleted'] == true) return;
    final mine = m['uid'] == _myId;
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
            child: Wrap(spacing: 6, children: [
              for (final e in _reactions)
                InkWell(
                  borderRadius: BorderRadius.circular(20),
                  onTap: () {
                    Navigator.pop(ctx);
                    _react(m, e);
                  },
                  child: Padding(padding: const EdgeInsets.all(8), child: Text(e, style: const TextStyle(fontSize: 26))),
                ),
            ]),
          ),
          ListTile(
            leading: const Icon(Icons.reply),
            title: const Text('Reply'),
            onTap: () {
              Navigator.pop(ctx);
              _startReply(m);
            },
          ),
          ListTile(
            leading: const Icon(Icons.copy_outlined),
            title: const Text('Copy'),
            onTap: () {
              Navigator.pop(ctx);
              _copy(m);
            },
          ),
          if (mine)
            ListTile(
              leading: const Icon(Icons.info_outline),
              title: const Text('Message info'),
              onTap: () {
                Navigator.pop(ctx);
                _showInfo(m);
              },
            ),
          if (mine)
            ListTile(
              leading: const Icon(Icons.delete_outline, color: Brand.bad),
              title: const Text('Delete for everyone', style: TextStyle(color: Brand.bad)),
              onTap: () {
                Navigator.pop(ctx);
                _delete(m);
              },
            ),
        ]),
      ),
    );
  }

  /// Sent / delivered / read details for one of my messages.
  void _showInfo(Map<String, dynamic> m) {
    final read = m['read'] == true;
    final delivered = m['delivered'] == true || read;
    final readAt = m['read_at'] as String?;
    final muted = mutedOf(context);
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 4, 20, 20),
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Text('Message info', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 16)),
            const SizedBox(height: 12),
            _infoRow(Icons.check, 'Sent', _stampFull(m['at'] as String?), muted),
            _infoRow(
              Icons.done_all,
              'Delivered',
              delivered ? 'Yes' : 'Not yet',
              muted,
              color: delivered ? null : muted,
            ),
            _infoRow(
              Icons.done_all,
              'Read',
              read ? (readAt != null ? _stampFull(readAt) : 'Yes') : 'Not read yet',
              muted,
              color: read ? _readTick : muted,
            ),
          ]),
        ),
      ),
    );
  }

  Widget _infoRow(IconData icon, String label, String value, Color muted, {Color? color}) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Row(children: [
        Icon(icon, size: 18, color: color ?? Brand.teal),
        const SizedBox(width: 10),
        SizedBox(width: 90, child: Text(label, style: const TextStyle(fontWeight: FontWeight.w600))),
        Expanded(child: Text(value, style: TextStyle(color: muted))),
      ]),
    );
  }

  @override
  Widget build(BuildContext context) {
    final me = _myId;
    final status = _slow
        ? 'Reconnecting…'
        : ((_peer['typing'] == true) ? 'typing...' : ((_peer['status'] as String?) ?? ''));
    return Scaffold(
      appBar: AppBar(
        titleSpacing: 0,
        title: Row(children: [
          Avatar(widget.name, online: _peer['online'] == true, size: 38),
          const SizedBox(width: 10),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(widget.name,
                  style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800), overflow: TextOverflow.ellipsis),
              if (status.isNotEmpty)
                Text(status,
                    style: TextStyle(
                        fontSize: 12,
                        color: _slow
                            ? Brand.warn
                            : (_peer['online'] == true || _peer['typing'] == true ? Brand.ok : mutedOf(context)))),
            ]),
          ),
        ]),
      ),
      body: SafeArea(
        child: Column(children: [
          Expanded(
            child: _loading
                ? Center(
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                      const CircularProgressIndicator(),
                      if (_slow) ...[
                        const SizedBox(height: 12),
                        Text('Reconnecting…', style: TextStyle(color: Brand.warn, fontWeight: FontWeight.w600)),
                      ],
                    ]),
                  )
                : (_error != null && _msgs.isEmpty)
                    ? ErrorView(message: _error!, onRetry: _retry)
                    : _msgs.isEmpty
                        ? const EmptyState(
                            icon: Icons.waving_hand_outlined,
                            title: 'Say hello',
                            text: 'Messages are private between you two.',
                          )
                        : ListView.builder(
                            controller: _scroll,
                            padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
                            itemCount: _msgs.length,
                            itemBuilder: (context, i) {
                              final bubble = _Bubble(
                                m: _msgs[i],
                                mine: _msgs[i]['uid'] == me,
                                onLong: () => _menu(_msgs[i]),
                                onReact: (e) => _react(_msgs[i], e),
                                onTicks: () => _showInfo(_msgs[i]),
                              );
                              final day = _dayLabel(_msgs[i]['at'] as String?);
                              final newDay = i == 0 || day != _dayLabel(_msgs[i - 1]['at'] as String?);
                              if (!newDay) return bubble;
                              return Column(children: [_DayChip(day), bubble]);
                            },
                          ),
          ),
          if (!_allowed)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              color: Brand.warn.withValues(alpha: 0.12),
              child: const Text('You can no longer message this person.', textAlign: TextAlign.center),
            )
          else ...[
            if (_replyTo != null)
              Container(
                margin: const EdgeInsets.fromLTRB(12, 0, 12, 6),
                padding: const EdgeInsets.fromLTRB(12, 8, 4, 8),
                decoration: BoxDecoration(
                  color: Brand.teal.withValues(alpha: 0.10),
                  borderRadius: BorderRadius.circular(12),
                  border: Border(left: BorderSide(color: Brand.teal, width: 3)),
                ),
                child: Row(children: [
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('Replying to ${_replyTo!['uid'] == me ? 'yourself' : widget.name}',
                          style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12)),
                      Text('${_replyTo!['body']}', maxLines: 1, overflow: TextOverflow.ellipsis),
                    ]),
                  ),
                  IconButton(
                    icon: const Icon(Icons.close, size: 18),
                    onPressed: () => setState(() => _replyTo = null),
                  ),
                ]),
              ),
            if (_emojiOpen)
              Container(
                height: 150,
                padding: const EdgeInsets.all(8),
                child: GridView.count(
                  crossAxisCount: 8,
                  children: [
                    for (final e in _emojis)
                      InkWell(
                        onTap: () {
                          _input.text += e;
                          _input.selection = TextSelection.collapsed(offset: _input.text.length);
                        },
                        child: Center(child: Text(e, style: const TextStyle(fontSize: 24))),
                      ),
                  ],
                ),
              ),
            Padding(
              padding: const EdgeInsets.fromLTRB(8, 4, 8, 8),
              child: Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
                IconButton(
                  icon: Icon(_emojiOpen ? Icons.keyboard : Icons.emoji_emotions_outlined, color: Brand.teal),
                  onPressed: () {
                    FocusScope.of(context).unfocus();
                    setState(() => _emojiOpen = !_emojiOpen);
                  },
                ),
                Expanded(
                  child: TextField(
                    controller: _input,
                    focusNode: _focus,
                    minLines: 1,
                    maxLines: 5,
                    maxLength: 2000,
                    textCapitalization: TextCapitalization.sentences,
                    onChanged: (_) => _typing(),
                    onTap: () => setState(() => _emojiOpen = false),
                    decoration: const InputDecoration(hintText: 'Message', counterText: ''),
                  ),
                ),
                const SizedBox(width: 6),
                Container(
                  decoration: BoxDecoration(gradient: Brand.gradient, shape: BoxShape.circle),
                  child: IconButton(
                    icon: _sending
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2, color: Color(0xFF03140F)),
                          )
                        : const Icon(Icons.send_rounded, color: Color(0xFF03140F)),
                    onPressed: _sending ? null : _send,
                  ),
                ),
              ]),
            ),
          ],
        ]),
      ),
    );
  }
}

const _monthNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/// "1 Dec, 12:31" (the year is added only for earlier years).
String _stamp(String? iso) {
  final d = DateTime.tryParse(iso ?? '')?.toLocal();
  if (d == null) return '';
  final year = d.year == DateTime.now().year ? '' : ' ${d.year}';
  return '${d.day} ${_monthNames[d.month - 1]}$year, ${two(d.hour)}:${two(d.minute)}';
}

/// "1 Dec 2026, 12:31:05" for the message-info sheet.
String _stampFull(String? iso) {
  final d = DateTime.tryParse(iso ?? '')?.toLocal();
  if (d == null) return '';
  return '${d.day} ${_monthNames[d.month - 1]} ${d.year}, ${two(d.hour)}:${two(d.minute)}:${two(d.second)}';
}

/// "Today", "Yesterday" or "28 Nov 2026": the divider shown above the first message of each day.
String _dayLabel(String? iso) {
  final d = DateTime.tryParse(iso ?? '')?.toLocal();
  if (d == null) return '';
  final now = DateTime.now();
  final diff = DateTime(now.year, now.month, now.day).difference(DateTime(d.year, d.month, d.day)).inDays;
  if (diff == 0) return 'Today';
  if (diff == 1) return 'Yesterday';
  return '${d.day} ${_monthNames[d.month - 1]} ${d.year}';
}

class _DayChip extends StatelessWidget {
  final String label;
  const _DayChip(this.label);

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 10),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
          decoration: BoxDecoration(color: Brand.skin.panel2, borderRadius: BorderRadius.circular(99)),
          child: Text(label, style: TextStyle(color: mutedOf(context), fontSize: 12, fontWeight: FontWeight.w700)),
        ),
      );
}

class _Bubble extends StatelessWidget {
  final Map<String, dynamic> m;
  final bool mine;
  final VoidCallback onLong;
  final void Function(String emoji) onReact;
  final VoidCallback onTicks;
  const _Bubble({
    required this.m,
    required this.mine,
    required this.onLong,
    required this.onReact,
    required this.onTicks,
  });

  @override
  Widget build(BuildContext context) {
    final deleted = m['deleted'] == true;
    final dark = Theme.of(context).brightness == Brightness.dark;
    final bg = mine
        ? Brand.teal.withValues(alpha: dark ? 0.85 : 0.9)
        : (dark ? Brand.skin.panel2 : const Color(0xFFE6ECF8));
    final fg = mine ? const Color(0xFF03140F) : Theme.of(context).colorScheme.onSurface;
    final reply = m['reply'] as Map<String, dynamic>?;
    final reactions = (m['reactions'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    return Align(
      alignment: mine ? Alignment.centerRight : Alignment.centerLeft,
      child: GestureDetector(
        onLongPress: onLong,
        child: Container(
          margin: const EdgeInsets.symmetric(vertical: 3),
          constraints: BoxConstraints(maxWidth: MediaQuery.of(context).size.width * 0.78),
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 6),
          decoration: BoxDecoration(
            color: bg,
            borderRadius: BorderRadius.only(
              topLeft: const Radius.circular(16),
              topRight: const Radius.circular(16),
              bottomLeft: Radius.circular(mine ? 16 : 4),
              bottomRight: Radius.circular(mine ? 4 : 16),
            ),
          ),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            if (reply != null && !deleted)
              Container(
                margin: const EdgeInsets.only(bottom: 6),
                padding: const EdgeInsets.fromLTRB(8, 4, 8, 4),
                decoration: BoxDecoration(
                  color: Colors.black.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(8),
                  border: Border(left: BorderSide(color: fg.withValues(alpha: 0.6), width: 3)),
                ),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('${reply['name']}',
                      style: TextStyle(color: fg, fontWeight: FontWeight.w800, fontSize: 12)),
                  Text('${reply['body']}',
                      maxLines: 2, overflow: TextOverflow.ellipsis, style: TextStyle(color: fg, fontSize: 12)),
                ]),
              ),
            Text(
              deleted ? 'This message was deleted' : (m['body'] as String),
              style: TextStyle(
                color: fg,
                fontStyle: deleted ? FontStyle.italic : FontStyle.normal,
                fontSize: 15,
              ),
            ),
            const SizedBox(height: 2),
            Row(mainAxisSize: MainAxisSize.min, children: [
              Text(_stamp(m['at'] as String?), style: TextStyle(color: fg.withValues(alpha: 0.65), fontSize: 11)),
              if (mine && !deleted) ...[
                const SizedBox(width: 4),
                GestureDetector(
                  onTap: onTicks,
                  behavior: HitTestBehavior.opaque,
                  child: _ticks(fg),
                ),
              ],
            ]),
            if (reactions.isNotEmpty && !deleted)
              Wrap(spacing: 4, children: [
                for (final e in reactions.entries)
                  GestureDetector(
                    onTap: () => onReact(e.key),
                    child: Container(
                      margin: const EdgeInsets.only(top: 4),
                      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                      decoration: BoxDecoration(
                        color: Colors.black.withValues(alpha: 0.15),
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: Text('${e.key} ${e.value}', style: TextStyle(color: fg, fontSize: 12)),
                    ),
                  ),
              ]),
          ]),
        ),
      ),
    );
  }

  /// Sent: one grey tick. Delivered: two grey ticks. Read: two blue ticks.
  Widget _ticks(Color fg) {
    final read = m['read'] == true;
    final delivered = m['delivered'] == true || read;
    final String label = read ? 'Read' : (delivered ? 'Delivered' : 'Sent');
    return Semantics(
      label: label,
      child: Icon(
        delivered ? Icons.done_all : Icons.done,
        size: 15,
        color: read ? _readTick : fg.withValues(alpha: 0.6),
      ),
    );
  }
}