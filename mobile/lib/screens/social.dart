import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart' show RenderRepaintBoundary;
import 'package:image_picker/image_picker.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/api.dart';
import '../core/session.dart';
import 'chat.dart';

/// Social tab: a feed of member photo posts plus the official CircularAI page, member profiles,
/// comments, likes, follows. Same rules as the website (they share one server-side service).

void _toast(BuildContext c, String m) =>
    ScaffoldMessenger.of(c).showSnackBar(SnackBar(content: Text(m)));

class SocialAvatar extends StatelessWidget {
  final Map<String, dynamic> who; // {name, avatar, official}
  final double size;
  const SocialAvatar(this.who, {super.key, this.size = 40});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final url = who['avatar'] as String?;
    final official = who['official'] == true;
    final name = (who['name'] ?? '?').toString().trim();
    Widget inner;
    if (url != null && url.isNotEmpty) {
      inner = Image.network(url, fit: BoxFit.cover, width: size, height: size,
          errorBuilder: (_, __, ___) => Text(name.isEmpty ? '?' : name[0].toUpperCase()));
    } else {
      inner = Text(official ? 'CA' : (name.isEmpty ? '?' : name[0].toUpperCase()),
          style: TextStyle(fontWeight: FontWeight.w700, color: cs.onPrimary, fontSize: size * 0.4));
    }
    return Container(
      width: size,
      height: size,
      clipBehavior: Clip.antiAlias,
      alignment: Alignment.center,
      decoration: BoxDecoration(shape: BoxShape.circle, color: cs.primary),
      child: inner,
    );
  }
}

// ----------------------------------------------------------------- feed
class SocialTab extends StatefulWidget {
  const SocialTab({super.key});
  @override
  State<SocialTab> createState() => _SocialTabState();
}

class _SocialTabState extends State<SocialTab> with SingleTickerProviderStateMixin {
  late final TabController _tc = TabController(length: 2, vsync: this);
  @override
  void dispose() {
    _tc.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final s = Session.of(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Social'),
        actions: [
          IconButton(
            tooltip: 'Search people',
            icon: const Icon(Icons.search),
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const SocialSearchScreen())),
          ),
          IconButton(
            tooltip: 'CircularAI official page',
            icon: const Icon(Icons.verified_outlined),
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const SocialProfileScreen(official: true))),
          ),
          IconButton(
            tooltip: 'My profile',
            icon: const Icon(Icons.account_circle_outlined),
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => SocialProfileScreen(uid: s.user?['id'] as int?))),
          ),
        ],
        bottom: TabBar(controller: _tc, tabs: const [Tab(text: 'For you'), Tab(text: 'Following')]),
      ),
      floatingActionButton: FloatingActionButton.extended(
        icon: const Icon(Icons.add_a_photo_outlined),
        label: const Text('Post'),
        onPressed: () async {
          final ok = await Navigator.push<bool>(context, MaterialPageRoute(builder: (_) => const ComposeScreen()));
          if (ok == true && mounted) setState(() {});
        },
      ),
      body: TabBarView(controller: _tc, children: const [FeedList(tab: 'foryou'), FeedList(tab: 'following')]),
    );
  }
}

/// Admins and staff: browse what members post, like on the website, and remove anything that breaks the rules.
class CommunityScreen extends StatelessWidget {
  const CommunityScreen({super.key});
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Community posts'),
        actions: [
          IconButton(
            tooltip: 'Search people',
            icon: const Icon(Icons.search),
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const SocialSearchScreen())),
          ),
        ],
      ),
      body: const FeedList(tab: 'foryou'),
    );
  }
}

class FeedList extends StatefulWidget {
  final String tab;
  const FeedList({super.key, required this.tab});
  @override
  State<FeedList> createState() => _FeedListState();
}

class _FeedListState extends State<FeedList> with AutomaticKeepAliveClientMixin {
  final List<Map<String, dynamic>> _posts = [];
  bool _loading = true, _more = true;
  String? _error;
  @override
  bool get wantKeepAlive => true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load(reset: true));
  }

  Future<void> _load({bool reset = false}) async {
    final s = Session.read(context);
    if (reset) {
      _posts.clear();
      _more = true;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final q = {'tab': widget.tab, if (!reset && _posts.isNotEmpty) 'before': '${_posts.last['id']}'};
      final r = await s.api.get('social/feed/', query: q);
      final list = (r['posts'] as List? ?? []).cast<Map<String, dynamic>>();
      final pin = reset ? (r['pinned'] as List? ?? []).cast<Map<String, dynamic>>() : <Map<String, dynamic>>[];
      final ids = pin.map((e) => e['id']).toSet();
      if (mounted) {
        setState(() {
          _posts.addAll(pin);
          _posts.addAll(list.where((e) => !ids.contains(e['id'])));
          _more = list.length >= 12;
        });
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    if (_error != null && _posts.isEmpty) {
      return Center(child: Column(mainAxisSize: MainAxisSize.min, children: [
        Text(_error!), TextButton(onPressed: () => _load(reset: true), child: const Text('Try again'))]));
    }
    if (_loading && _posts.isEmpty) return const Center(child: CircularProgressIndicator());
    if (_posts.isEmpty) return const Center(child: Text('No posts yet. Be the first to post!'));
    return RefreshIndicator(
      onRefresh: () => _load(reset: true),
      child: NotificationListener<ScrollNotification>(
        // load the next page when the user gets near the bottom
        onNotification: (n) {
          if (_more && !_loading && n.metrics.pixels > n.metrics.maxScrollExtent - 500) _load();
          return false;
        },
        child: GridView.builder(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(10, 10, 10, 90),
          // columns follow the screen width: 2 on phones, more on tablets and landscape
          gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
              maxCrossAxisExtent: 210, childAspectRatio: 0.56, crossAxisSpacing: 10, mainAxisSpacing: 14),
          itemCount: _posts.length,
          itemBuilder: (c, i) => ExploreTile(post: _posts[i]),
        ),
      ),
    );
  }
}

/// TikTok explore-style tile: portrait photo with views, two-line caption, then author and likes.
class ExploreTile extends StatefulWidget {
  final Map<String, dynamic> post;
  const ExploreTile({super.key, required this.post});
  @override
  State<ExploreTile> createState() => _ExploreTileState();
}

class _ExploreTileState extends State<ExploreTile> {
  Map<String, dynamic> get p => widget.post;

  Future<void> _like() async {
    try {
      final r = await Session.read(context).api.post('social/post/${p['id']}/like/');
      setState(() {
        p['liked'] = r['liked'];
        p['likes'] = r['likes'];
      });
    } on ApiException catch (e) {
      if (mounted) _toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final a = p['author'] as Map<String, dynamic>;
    final photos = (p['photos'] as List).cast<String>();
    final caption = p['caption'] as String;
    final cs = Theme.of(context).colorScheme;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Expanded(
        child: GestureDetector(
          onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => PostScreen(id: p['id'] as int))),
          child: ClipRRect(
            borderRadius: BorderRadius.circular(8),
            child: Stack(fit: StackFit.expand, children: [
              Container(color: cs.surfaceContainerHighest),
              if (photos.isNotEmpty)
                Image.network(photos.first, fit: BoxFit.cover, errorBuilder: (_, __, ___) => const Center(child: Icon(Icons.broken_image_outlined)))
              else
                Padding(padding: const EdgeInsets.all(10), child: Center(child: Text(caption, maxLines: 6, overflow: TextOverflow.ellipsis, textAlign: TextAlign.center))),
              if (p['official'] == true)
                Positioned(left: 6, top: 6, child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                  decoration: BoxDecoration(color: cs.primary, borderRadius: BorderRadius.circular(4)),
                  child: Text('Official', style: TextStyle(color: cs.onPrimary, fontSize: 10, fontWeight: FontWeight.w700)))),
              if (photos.length > 1)
                Positioned(right: 6, top: 6, child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                  decoration: BoxDecoration(color: Colors.black54, borderRadius: BorderRadius.circular(10)),
                  child: Text('${photos.length}', style: const TextStyle(color: Colors.white, fontSize: 11)))),
              Positioned(left: 8, bottom: 6, child: Row(children: [
                const Icon(Icons.play_arrow, color: Colors.white, size: 16),
                Text('${p['views']}', style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w600, fontSize: 12, shadows: [Shadow(blurRadius: 3)])),
              ])),
            ]),
          ),
        ),
      ),
      if (caption.isNotEmpty && photos.isNotEmpty)
        Padding(padding: const EdgeInsets.only(top: 6), child: Text(caption, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 13))),
      const SizedBox(height: 4),
      Row(children: [
        SocialAvatar(a, size: 20),
        const SizedBox(width: 5),
        Expanded(child: Text('${a['name']}', maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 12, color: cs.onSurfaceVariant))),
        InkWell(
          onTap: _like,
          child: Row(children: [
            Icon(p['liked'] == true ? Icons.favorite : Icons.favorite_border, size: 16, color: p['liked'] == true ? Colors.red : cs.onSurfaceVariant),
            const SizedBox(width: 2),
            Text('${p['likes']}', style: TextStyle(fontSize: 12, color: cs.onSurfaceVariant)),
          ]),
        ),
      ]),
    ]);
  }
}

// ----------------------------------------------------------------- post card
class PostCard extends StatefulWidget {
  final Map<String, dynamic> post;
  final VoidCallback? onRemoved;
  final bool detail;
  const PostCard({super.key, required this.post, this.onRemoved, this.detail = false});
  @override
  State<PostCard> createState() => _PostCardState();
}

class _PostCardState extends State<PostCard> {
  Map<String, dynamic> get p => widget.post;
  int _page = 0;

  Future<void> _like() async {
    final s = Session.read(context);
    try {
      final r = await s.api.post('social/post/${p['id']}/like/');
      setState(() {
        p['liked'] = r['liked'];
        p['likes'] = r['likes'];
      });
    } on ApiException catch (e) {
      if (mounted) _toast(context, e.message);
    }
  }

  void _openAuthor() {
    final a = p['author'] as Map<String, dynamic>;
    Navigator.push(context, MaterialPageRoute(
        builder: (_) => a['official'] == true ? const SocialProfileScreen(official: true) : SocialProfileScreen(uid: a['id'] as int)));
  }

  Future<void> _menu(String v) async {
    final s = Session.read(context);
    try {
      if (v == 'delete') {
        await s.api.post('social/post/${p['id']}/delete/');
        widget.onRemoved?.call();
        if (widget.detail && mounted) Navigator.pop(context);
      } else if (v == 'report') {
        final why = await _ask(context, 'What is wrong with this post?');
        if (why == null || why.isEmpty) return;
        await s.api.post('social/report/', body: {'kind': 'post', 'id': p['id'], 'reason': why});
        if (mounted) _toast(context, 'Thanks. Our team will review it.');
      } else if (v == 'block') {
        await s.api.post('social/u/${(p['author'] as Map)['id']}/block/');
        widget.onRemoved?.call();
        if (mounted) _toast(context, 'Blocked.');
      }
    } on ApiException catch (e) {
      if (mounted) _toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final a = p['author'] as Map<String, dynamic>;
    final photos = (p['photos'] as List).cast<String>();
    final cta = p['cta'] as Map<String, dynamic>?;
    final mine = p['mine'] == true || p['can_delete'] == true; // staff can remove official posts
    return Card(
      margin: const EdgeInsets.fromLTRB(12, 8, 12, 4),
      clipBehavior: Clip.antiAlias,
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        ListTile(
          onTap: _openAuthor,
          leading: SocialAvatar(a),
          title: Text('${a['name']}${a['official'] == true ? ' ✓' : ''}', style: const TextStyle(fontWeight: FontWeight.w600)),
          subtitle: Text('${a['role'] == 'official' ? 'Official' : a['role']} · ${a['area']}'),
          trailing: PopupMenuButton<String>(
            onSelected: _menu,
            itemBuilder: (_) => [
              if (mine) const PopupMenuItem(value: 'delete', child: Text('Delete')),
              if (!mine) const PopupMenuItem(value: 'report', child: Text('Report')),
              if (!mine && a['official'] != true) const PopupMenuItem(value: 'block', child: Text('Block')),
            ],
          ),
        ),
        if (photos.isNotEmpty)
          GestureDetector(
            onTap: widget.detail ? null : () => Navigator.push(context, MaterialPageRoute(builder: (_) => PostScreen(id: p['id'] as int))),
            child: AspectRatio(
              aspectRatio: 1,
              child: Stack(children: [
                PageView(
                  onPageChanged: (i) => setState(() => _page = i),
                  children: [for (final u in photos) Container(color: Colors.black, child: Image.network(u, fit: BoxFit.contain,
                      errorBuilder: (_, __, ___) => const Center(child: Icon(Icons.broken_image_outlined))))],
                ),
                if (photos.length > 1)
                  Positioned(right: 10, top: 10, child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                    decoration: BoxDecoration(color: Colors.black54, borderRadius: BorderRadius.circular(12)),
                    child: Text('${_page + 1}/${photos.length}', style: const TextStyle(color: Colors.white, fontSize: 12)))),
              ]),
            ),
          ),
        if ((p['caption'] as String).isNotEmpty)
          Padding(padding: const EdgeInsets.fromLTRB(14, 10, 14, 0), child: Text(p['caption'] as String)),
        if (cta != null)
          Padding(
            padding: const EdgeInsets.fromLTRB(14, 8, 14, 0),
            child: FilledButton.tonal(
              onPressed: () async {
                final base = Session.read(context).baseUrl.replaceAll(RegExp(r'/+$'), '');
                await launchUrl(Uri.parse('$base${cta['url']}'), mode: LaunchMode.externalApplication);
              },
              child: Text((cta['label'] as String).isEmpty ? 'Learn more' : cta['label'] as String),
            ),
          ),
        Row(children: [
          TextButton.icon(
            onPressed: _like,
            icon: Icon(p['liked'] == true ? Icons.favorite : Icons.favorite_border, color: p['liked'] == true ? Colors.red : null),
            label: Text('${p['likes']}'),
          ),
          TextButton.icon(
            onPressed: widget.detail ? null : () => Navigator.push(context, MaterialPageRoute(builder: (_) => PostScreen(id: p['id'] as int))),
            icon: const Icon(Icons.chat_bubble_outline),
            label: Text('${p['comments']}'),
          ),
          const Spacer(),
          Padding(padding: const EdgeInsets.only(right: 12), child: Row(children: [
            const Icon(Icons.visibility_outlined, size: 18), const SizedBox(width: 4), Text('${p['views']}')])),
        ]),
      ]),
    );
  }
}

Future<String?> _ask(BuildContext context, String title) {
  final c = TextEditingController();
  return showDialog<String>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(title),
      content: TextField(controller: c, maxLength: 200, autofocus: true),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(ctx, c.text.trim()), child: const Text('Send')),
      ],
    ),
  );
}

// ----------------------------------------------------------------- post detail + comments
class PostScreen extends StatefulWidget {
  final int id;
  const PostScreen({super.key, required this.id});
  @override
  State<PostScreen> createState() => _PostScreenState();
}

class _PostScreenState extends State<PostScreen> {
  Map<String, dynamic>? _post;
  List<Map<String, dynamic>> _comments = [];
  String? _error;
  final _body = TextEditingController();
  final _focus = FocusNode();
  bool _sending = false;
  Map<String, dynamic>? _replyTo; // comment being answered (null = a new top comment)
  final Set<int> _open = {}; // threads whose replies are shown

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _body.dispose();
    _focus.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final r = await Session.read(context).api.get('social/post/${widget.id}/');
      if (!mounted) return;
      setState(() {
        _post = r['post'] as Map<String, dynamic>;
        _comments = (r['comments'] as List).cast<Map<String, dynamic>>();
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _send() async {
    final t = _body.text.trim();
    if (t.isEmpty || _sending) return;
    setState(() => _sending = true);
    try {
      final r = await Session.read(context).api.post('social/post/${widget.id}/comment/',
          body: {'body': t, if (_replyTo != null) 'parent': _replyTo!['id']});
      final c = r['comment'] as Map<String, dynamic>;
      _body.clear();
      setState(() {
        _comments.add(c);
        _post!['comments'] = (_post!['comments'] as int) + 1;
        if (c['parent'] != null) _open.add(c['parent'] as int); // show the thread the reply went into
        _replyTo = null;
      });
    } on ApiException catch (e) {
      if (mounted) _toast(context, e.message);
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  Future<void> _del(Map<String, dynamic> c) async {
    try {
      await Session.read(context).api.post('social/comment/${c['id']}/delete/');
      setState(() {
        _comments.removeWhere((x) => x['id'] == c['id'] || x['parent'] == c['id']); // replies go with their comment
        if (_replyTo != null && _replyTo!['id'] == c['id']) _replyTo = null;
      });
    } on ApiException catch (e) {
      if (mounted) _toast(context, e.message);
    }
  }

  /// Heart or un-heart a comment.
  Future<void> _likeComment(Map<String, dynamic> c) async {
    final was = c['liked'] == true;
    setState(() {
      c['liked'] = !was; // show the change at once, the server answer corrects it
      c['likes'] = ((c['likes'] as int?) ?? 0) + (was ? -1 : 1);
    });
    try {
      final r = await Session.read(context).api.post('social/comment/${c['id']}/like/');
      if (mounted) {
        setState(() {
          c['liked'] = r['liked'];
          c['likes'] = r['likes'];
        });
      }
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          c['liked'] = was;
          c['likes'] = ((c['likes'] as int?) ?? 0) + (was ? 1 : -1);
        });
        _toast(context, e.message);
      }
    }
  }

  /// Tap a commenter's picture or name to open their profile (staff open the official page).
  void _openUser(Map<String, dynamic> who) {
    Navigator.push(context, MaterialPageRoute(
        builder: (_) => who['official'] == true || who['id'] == 0 || const {'support', 'developer', 'maintenance', 'analyst', 'hr', 'admin'}.contains(who['role'])
            ? const SocialProfileScreen(official: true)
            : SocialProfileScreen(uid: who['id'] as int)));
  }

  void _reply(Map<String, dynamic> c) {
    setState(() => _replyTo = c);
    _focus.requestFocus();
  }

  Widget _tile(Map<String, dynamic> c, {bool reply = false}) {
    final cs = Theme.of(context).colorScheme;
    return Padding(
      padding: EdgeInsets.fromLTRB(reply ? 52 : 14, 6, 14, 2),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        GestureDetector(
          onTap: () => _openUser(c['user'] as Map<String, dynamic>),
          child: SocialAvatar(c['user'] as Map<String, dynamic>, size: reply ? 26 : 34),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
              decoration: BoxDecoration(color: cs.surfaceContainerHighest, borderRadius: BorderRadius.circular(16)),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                GestureDetector(
                  onTap: () => _openUser(c['user'] as Map<String, dynamic>),
                  child: Text((c['user'] as Map)['name'] as String, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                ),
                Text.rich(TextSpan(children: [
                  if (c['reply_to'] != null)
                    TextSpan(text: '${c['reply_to']} ', style: TextStyle(color: cs.primary, fontWeight: FontWeight.w600)),
                  TextSpan(text: c['body'] as String),
                ])),
              ]),
            ),
            Row(children: [
              TextButton.icon(
                style: TextButton.styleFrom(minimumSize: const Size(0, 28), padding: const EdgeInsets.symmetric(horizontal: 10)),
                onPressed: () => _likeComment(c),
                icon: Icon(c['liked'] == true ? Icons.favorite : Icons.favorite_border,
                    size: 16, color: c['liked'] == true ? Colors.redAccent : null),
                label: Text('${(c['likes'] as int?) ?? 0}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
              ),
              TextButton(
                style: TextButton.styleFrom(minimumSize: const Size(0, 28), padding: const EdgeInsets.symmetric(horizontal: 10)),
                onPressed: () => _reply(c),
                child: const Text('Reply', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
              ),
              if (c['mine'] == true || c['can_delete'] == true)
                TextButton(
                  style: TextButton.styleFrom(minimumSize: const Size(0, 28), padding: const EdgeInsets.symmetric(horizontal: 10)),
                  onPressed: () => _del(c),
                  child: const Text('Delete', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                ),
            ]),
          ]),
        ),
      ]),
    );
  }

  List<Widget> _thread() {
    final tops = _comments.where((c) => c['parent'] == null).toList();
    if (tops.isEmpty) return [const Padding(padding: EdgeInsets.all(16), child: Text('No comments yet.'))];
    final out = <Widget>[];
    for (final c in tops) {
      final kids = _comments.where((x) => x['parent'] == c['id']).toList();
      final open = _open.contains(c['id'] as int);
      out.add(_tile(c));
      if (kids.isNotEmpty) {
        out.add(Padding(
          padding: const EdgeInsets.only(left: 52),
          child: Align(
            alignment: Alignment.centerLeft,
            child: TextButton(
              onPressed: () => setState(() => open ? _open.remove(c['id'] as int) : _open.add(c['id'] as int)),
              child: Text(open ? 'Hide replies' : 'View ${kids.length} ${kids.length == 1 ? 'reply' : 'replies'}', style: const TextStyle(fontSize: 12)),
            ),
          ),
        ));
        if (open) out.addAll(kids.map((k) => _tile(k, reply: true)));
      }
    }
    return out;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Post')),
      body: _error != null
          ? Center(child: Text(_error!))
          : _post == null
              ? const Center(child: CircularProgressIndicator())
              : Column(children: [
                  Expanded(
                    child: ListView(children: [
                      PostCard(post: _post!, detail: true),
                      const Padding(padding: EdgeInsets.fromLTRB(16, 12, 16, 4), child: Text('Comments', style: TextStyle(fontWeight: FontWeight.w700))),
                      ..._thread(),
                    ]),
                  ),
                  if (_replyTo != null)
                    Container(
                      color: Theme.of(context).colorScheme.surfaceContainerHighest,
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 2),
                      child: Row(children: [
                        Expanded(child: Text('Replying to ${(_replyTo!['user'] as Map)['name']}', style: const TextStyle(fontSize: 13))),
                        IconButton(icon: const Icon(Icons.close, size: 18), onPressed: () => setState(() => _replyTo = null)),
                      ]),
                    ),
                  SafeArea(
                    child: Padding(
                      padding: const EdgeInsets.fromLTRB(10, 4, 10, 8),
                      // pill like the chat box: emoji button, text, round send icon
                      child: Container(
                        padding: const EdgeInsets.fromLTRB(4, 3, 4, 3),
                        decoration: BoxDecoration(
                          color: Theme.of(context).colorScheme.surfaceContainerHighest,
                          borderRadius: BorderRadius.circular(30),
                        ),
                        child: Row(children: [
                          IconButton(
                            tooltip: 'Emoji',
                            icon: const Icon(Icons.emoji_emotions_outlined),
                            onPressed: () => pickEmoji(context, _body),
                          ),
                          Expanded(
                            child: TextField(
                              controller: _body,
                              focusNode: _focus,
                              maxLength: 300,
                              decoration: InputDecoration(hintText: _replyTo == null ? 'Add a comment' : 'Write a reply', counterText: '', border: InputBorder.none),
                              onSubmitted: (_) => _send(),
                            ),
                          ),
                          IconButton.filled(
                            tooltip: 'Send',
                            onPressed: _sending ? null : _send,
                            icon: const Icon(Icons.send_rounded, size: 20),
                          ),
                        ]),
                      ),
                    ),
                  ),
                ]),
    );
  }
}

// ----------------------------------------------------------------- profile
class SocialProfileScreen extends StatefulWidget {
  final int? uid;
  final bool official;
  const SocialProfileScreen({super.key, this.uid, this.official = false});
  @override
  State<SocialProfileScreen> createState() => _SocialProfileScreenState();
}

class _SocialProfileScreenState extends State<SocialProfileScreen> {
  Map<String, dynamic>? _p;
  List<Map<String, dynamic>> _posts = [];
  List<Map<String, dynamic>> _pending = [];
  bool _staff = false, _admin = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _review(Map<String, dynamic> x, bool approve) async {
    try {
      await Session.read(context).api.post('social/post/${x['id']}/review/', body: {'approve': approve});
      if (mounted) {
        _toast(context, approve ? 'Approved. It is live.' : 'Rejected. The author was told.');
        _load();
      }
    } on ApiException catch (e) {
      if (mounted) _toast(context, e.message);
    }
  }

  Future<void> _load() async {
    try {
      final path = widget.official ? 'social/official/' : 'social/u/${widget.uid}/';
      final r = await Session.read(context).api.get(path);
      if (!mounted) return;
      setState(() {
        _p = r['profile'] as Map<String, dynamic>;
        _posts = (r['posts'] as List).cast<Map<String, dynamic>>();
        _staff = r['staff'] == true;
        _admin = r['is_admin'] == true;
        _pending = ((r['pending'] as List?) ?? const []).cast<Map<String, dynamic>>();
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _follow() async {
    try {
      final r = await Session.read(context)
          .api
          .post(widget.official ? 'social/official/follow/' : 'social/u/${_p!['id']}/follow/');
      setState(() {
        _p!['is_following'] = r['following'];
        _p!['followers'] = (_p!['followers'] as int) + (r['following'] == true ? 1 : -1);
      });
    } on ApiException catch (e) {
      if (mounted) _toast(context, e.message);
    }
  }

  Future<void> _more(String v) async {
    final s = Session.read(context);
    try {
      if (v == 'block') {
        await s.api.post('social/u/${_p!['id']}/block/');
        if (mounted) Navigator.pop(context);
      } else {
        final why = await _ask(context, 'What is wrong with this profile?');
        if (why == null || why.isEmpty) return;
        await s.api.post('social/report/', body: {'kind': 'user', 'id': _p!['id'], 'reason': why});
        if (mounted) _toast(context, 'Thanks. Our team will review it.');
      }
    } on ApiException catch (e) {
      if (mounted) _toast(context, e.message);
    }
  }

  Future<void> _open(String path) async {
    final base = Session.read(context).baseUrl.replaceAll(RegExp(r'/+$'), '');
    await launchUrl(Uri.parse('$base$path'), mode: LaunchMode.externalApplication);
  }

  @override
  Widget build(BuildContext context) {
    final p = _p;
    final cs = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(
        title: Text(p?['name'] as String? ?? 'Profile'),
        actions: [
          if (_admin && p != null)
            IconButton(
              tooltip: 'Edit page picture and description',
              icon: const Icon(Icons.edit_outlined),
              onPressed: () async {
                final ok = await Navigator.push<bool>(context, MaterialPageRoute(builder: (_) => EditOfficialScreen(profile: p)));
                if (ok == true) _load();
              },
            ),
          if (p != null && p['me'] != true && p['official'] != true && !Session.read(context).isStaff)
            PopupMenuButton<String>(onSelected: _more, itemBuilder: (_) => const [
              PopupMenuItem(value: 'report', child: Text('Report')),
              PopupMenuItem(value: 'block', child: Text('Block')),
            ]),
        ],
      ),
      floatingActionButton: (widget.official && _staff)
          ? FloatingActionButton.extended(
              icon: const Icon(Icons.add_a_photo_outlined),
              label: const Text('Post'),
              onPressed: () async {
                final ok = await Navigator.push<bool>(context, MaterialPageRoute(builder: (_) => ComposeScreen(official: true, isAdmin: _admin)));
                if (ok == true) _load();
              },
            )
          : null,
      body: _error != null
          ? Center(child: Text(_error!))
          : p == null
              ? const Center(child: CircularProgressIndicator())
              : RefreshIndicator(
                  onRefresh: _load,
                  child: ListView(children: [
                    Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(children: [
                        SocialAvatar({'name': p['name'], 'avatar': p['avatar'], 'official': p['official'] == true}, size: 92),
                        const SizedBox(height: 10),
                        Text('${p['name']}${p['official'] == true ? ' ✓' : ''}', style: Theme.of(context).textTheme.titleLarge),
                        Text('${p['role_label']} · ${p['area']}', style: TextStyle(color: cs.onSurfaceVariant)),
                        const SizedBox(height: 12),
                        Row(mainAxisAlignment: MainAxisAlignment.spaceEvenly, children: [
                          _stat('Following', p['following']), _stat('Followers', p['followers']),
                          _stat('Likes', p['likes']), _stat('Views', p['views']),
                        ]),
                        if ((p['bio'] as String).isNotEmpty) Padding(padding: const EdgeInsets.only(top: 10), child: Text(p['bio'] as String, textAlign: TextAlign.center)),
                        const SizedBox(height: 12),
                        Wrap(spacing: 8, children: [
                          if (p['me'] == true)
                            FilledButton(onPressed: () async {
                              final ok = await Navigator.push<bool>(context, MaterialPageRoute(builder: (_) => EditProfileScreen(profile: p)));
                              if (ok == true) _load();
                            }, child: const Text('Edit profile'))
                          else if (p['official'] == true) ...[
                            if (p['can_follow'] == true)
                              FilledButton(onPressed: _follow, child: Text(p['is_following'] == true ? 'Following' : 'Follow')),
                          ] else ...[
                            if (!Session.read(context).isStaff)
                            FilledButton(onPressed: _follow, child: Text(p['is_following'] == true ? 'Following' : 'Follow')),
                            if (p['can_chat'] == true)
                              OutlinedButton(
                                onPressed: () async {
                                  try {
                                    final r = await Session.read(context).api.post('chat/start/${p['id']}/');
                                    if (!mounted) return;
                                    Navigator.push(context, MaterialPageRoute(
                                        builder: (_) => ChatRoomScreen(id: r['id'] as int, name: p['name'] as String)));
                                  } on ApiException catch (e) {
                                    if (mounted) _toast(context, e.message);
                                  }
                                },
                                child: const Text('Message'),
                              ),
                          ],
                        ]),
                      ]),
                    ),
                    if (widget.official && _pending.isNotEmpty) _pendingSection(),
                    _shop(p),
                    const Divider(),
                    if (_posts.isEmpty) const Padding(padding: EdgeInsets.all(24), child: Center(child: Text('No posts yet.'))),
                    GridView.builder(
                      shrinkWrap: true,
                      physics: const NeverScrollableScrollPhysics(),
                      padding: const EdgeInsets.all(3),
                      // 3 columns on phones, more on wider screens
                      gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
                          maxCrossAxisExtent: 150, childAspectRatio: 0.75, crossAxisSpacing: 3, mainAxisSpacing: 3),
                      itemCount: _posts.length,
                      itemBuilder: (c, i) => _ProfileTile(
                        post: _posts[i],
                        onBack: _load, // reload after the post page, in case it was deleted
                      ),
                    ),
                  ]),
                ),
    );
  }

  /// Posts waiting for approval: admins can approve or reject, other staff see their own as "waiting".
  Widget _pendingSection() {
    final cs = Theme.of(context).colorScheme;
    return Card(
      color: cs.secondaryContainer,
      margin: const EdgeInsets.fromLTRB(12, 0, 12, 8),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(_admin ? 'Waiting for your approval (${_pending.length})' : 'Waiting for an admin',
              style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
          for (final x in _pending) ...[
            const Divider(height: 20),
            Text(_admin ? 'From ${x['author']}' : 'Your post', style: const TextStyle(fontWeight: FontWeight.w600)),
            if ((x['caption'] as String).isNotEmpty) Padding(padding: const EdgeInsets.only(top: 4), child: Text(x['caption'] as String)),
            if ((x['photos'] as List).isNotEmpty)
              SizedBox(
                height: 110,
                child: ListView(scrollDirection: Axis.horizontal, children: [
                  for (final u in (x['photos'] as List).cast<String>())
                    Padding(
                      padding: const EdgeInsets.only(top: 8, right: 8),
                      child: ClipRRect(borderRadius: BorderRadius.circular(8),
                          child: Image.network(u, width: 100, height: 100, fit: BoxFit.cover, errorBuilder: (_, __, ___) => const SizedBox(width: 100, height: 100))),
                    ),
                ]),
              ),
            if ((x['cta'] as String).isNotEmpty) Padding(padding: const EdgeInsets.only(top: 6), child: Text('Button: ${x['cta']}', style: TextStyle(color: cs.onSurfaceVariant))),
            const SizedBox(height: 8),
            if (_admin)
              Row(children: [
                Expanded(child: FilledButton.icon(onPressed: () => _review(x, true), icon: const Icon(Icons.check), label: const Text('Approve'))),
                const SizedBox(width: 8),
                Expanded(child: OutlinedButton.icon(onPressed: () => _review(x, false), icon: const Icon(Icons.close), label: const Text('Reject'))),
              ])
            else
              const Text('Waiting for admin approval', style: TextStyle(fontStyle: FontStyle.italic)),
          ],
        ]),
      ),
    );
  }

  Widget _stat(String l, Object? n) => Column(children: [
        Text('$n', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
        Text(l, style: const TextStyle(fontSize: 12)),
      ]);

  Widget _shop(Map<String, dynamic> p) {
    final shop = p['shop'] as Map<String, dynamic>;
    final items = (shop['items'] as List).cast<Map<String, dynamic>>();
    return Card(
      margin: const EdgeInsets.symmetric(horizontal: 12),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Padding(padding: const EdgeInsets.fromLTRB(16, 12, 16, 0), child: Text(p['official'] == true ? 'Get started' : 'Marketplace', style: const TextStyle(fontWeight: FontWeight.w700))),
        if (items.isEmpty) ListTile(title: Text(shop['label'] as String), subtitle: const Text('Nothing listed right now'), trailing: const Icon(Icons.open_in_new), onTap: () => _open('/marketplace/')),
        for (final i in items)
          ListTile(
            dense: true,
            title: Text(i['title'] as String),
            subtitle: Text(i['sub'] as String),
            trailing: const Icon(Icons.open_in_new, size: 18),
            onTap: () => _open(i['url'] as String),
          ),
      ]),
    );
  }
}

// ----------------------------------------------------------------- edit profile + compose
class EditProfileScreen extends StatefulWidget {
  final Map<String, dynamic> profile;
  const EditProfileScreen({super.key, required this.profile});
  @override
  State<EditProfileScreen> createState() => _EditProfileScreenState();
}

class _EditProfileScreenState extends State<EditProfileScreen> {
  late final _bio = TextEditingController(text: widget.profile['bio'] as String? ?? '');
  bool _hidden = false, _busy = false;
  String? _avatarPath, _error;

  Future<void> _pick() async {
    final f = await ImagePicker().pickImage(source: ImageSource.gallery, maxWidth: 1600, imageQuality: 90);
    if (f == null || !mounted) return;
    // let the person move and zoom the photo so it fits the round picture
    final cropped = await Navigator.push<String>(context, MaterialPageRoute(builder: (_) => CropAvatarScreen(path: f.path)));
    if (cropped != null) setState(() => _avatarPath = cropped);
  }

  Future<void> _save() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await Session.read(context).api.upload('social/settings/',
          fields: {'bio': _bio.text.trim(), 'hidden': _hidden ? '1' : '0'},
          fileField: _avatarPath == null ? null : 'avatar',
          filePath: _avatarPath);
      if (mounted) Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Edit profile')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        Center(
          child: GestureDetector(
            onTap: _pick,
            child: Stack(alignment: Alignment.bottomRight, children: [
              _avatarPath != null
                  ? CircleAvatar(radius: 50, backgroundImage: FileImage(File(_avatarPath!)))
                  : SocialAvatar({'name': widget.profile['name'], 'avatar': widget.profile['avatar']}, size: 100),
              const CircleAvatar(radius: 16, child: Icon(Icons.camera_alt, size: 16)),
            ]),
          ),
        ),
        if (_avatarPath != null) const Padding(padding: EdgeInsets.only(top: 8), child: Center(child: Text('New picture ready. Tap it to choose another.'))),
        const SizedBox(height: 16),
        TextField(controller: _bio, maxLength: 160, decoration: const InputDecoration(labelText: 'Bio')),
        SwitchListTile(contentPadding: EdgeInsets.zero, title: const Text('Hide my profile and posts'), value: _hidden, onChanged: (v) => setState(() => _hidden = v)),
        if (_error != null) Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
        const SizedBox(height: 12),
        FilledButton(onPressed: _busy ? null : _save, child: Text(_busy ? 'Saving...' : 'Save')),
      ]),
    );
  }
}

/// Admin only: change the picture and the description of the official CircularAI page.
class EditOfficialScreen extends StatefulWidget {
  final Map<String, dynamic> profile;
  const EditOfficialScreen({super.key, required this.profile});
  @override
  State<EditOfficialScreen> createState() => _EditOfficialScreenState();
}

class _EditOfficialScreenState extends State<EditOfficialScreen> {
  late final _bio = TextEditingController(text: widget.profile['bio'] as String? ?? '');
  bool _busy = false;
  String? _avatarPath, _error;

  Future<void> _pick() async {
    final f = await ImagePicker().pickImage(source: ImageSource.gallery, maxWidth: 1600, imageQuality: 90);
    if (f == null || !mounted) return;
    final cropped = await Navigator.push<String>(context, MaterialPageRoute(builder: (_) => CropAvatarScreen(path: f.path)));
    if (cropped != null) setState(() => _avatarPath = cropped);
  }

  Future<void> _save() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await Session.read(context).api.upload('social/official/settings/',
          fields: {'bio': _bio.text.trim()},
          fileField: _avatarPath == null ? null : 'avatar',
          filePath: _avatarPath);
      if (mounted) Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Edit CircularAI page')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        Center(
          child: GestureDetector(
            onTap: _pick,
            child: Stack(alignment: Alignment.bottomRight, children: [
              _avatarPath != null
                  ? CircleAvatar(radius: 50, backgroundImage: FileImage(File(_avatarPath!)))
                  : SocialAvatar({'name': widget.profile['name'], 'avatar': widget.profile['avatar'], 'official': true}, size: 100),
              const CircleAvatar(radius: 16, child: Icon(Icons.camera_alt, size: 16)),
            ]),
          ),
        ),
        const Padding(padding: EdgeInsets.only(top: 8), child: Center(child: Text('Tap the picture to change it. You can move and zoom it to fit.'))),
        const SizedBox(height: 16),
        TextField(controller: _bio, maxLength: 300, maxLines: 5, decoration: const InputDecoration(labelText: 'Page description')),
        if (_error != null) Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
        const SizedBox(height: 12),
        FilledButton(onPressed: _busy ? null : _save, child: Text(_busy ? 'Saving...' : 'Save')),
      ]),
    );
  }
}

class ComposeScreen extends StatefulWidget {
  /// true when staff post on the CircularAI page: photos are optional, a button can be added,
  /// and a post from anyone but an admin waits for an admin to approve it.
  final bool official;
  final bool isAdmin;
  const ComposeScreen({super.key, this.official = false, this.isAdmin = false});
  @override
  State<ComposeScreen> createState() => _ComposeScreenState();
}

class _ComposeScreenState extends State<ComposeScreen> {
  final _cap = TextEditingController();
  final _ctaLabel = TextEditingController();
  final _ctaUrl = TextEditingController();
  final List<String> _paths = [];
  bool _busy = false;
  String? _error;

  Future<void> _pick() async {
    final fs = await ImagePicker().pickMultiImage(maxWidth: 1600, imageQuality: 85);
    if (fs.isEmpty) return;
    setState(() {
      _paths
        ..clear()
        ..addAll(fs.take(4).map((e) => e.path));
    });
  }

  Future<void> _post() async {
    if (!widget.official && _paths.isEmpty) {
      setState(() => _error = 'Add at least one photo.');
      return;
    }
    if (widget.official && _paths.isEmpty && _cap.text.trim().isEmpty) {
      setState(() => _error = 'Write something or add a photo.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final r = await Session.read(context).api.upload('social/post/new/',
          fields: {
            'caption': _cap.text.trim(),
            if (widget.official) 'cta_label': _ctaLabel.text.trim(),
            if (widget.official) 'cta_url': _ctaUrl.text.trim(),
          },
          fileField: _paths.isEmpty ? null : 'photos',
          filePaths: _paths);
      if (!mounted) return;
      if (r['pending'] == true) _toast(context, 'Sent. It will go live once an admin approves it.');
      Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.official ? 'Post on CircularAI' : 'New post')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        if (widget.official)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Text(widget.isAdmin
                  ? 'Your post goes live on the official CircularAI page straight away.'
                  : 'An admin will be asked to approve your post before it goes live. You will be notified.'),
            ),
          ),
        OutlinedButton.icon(onPressed: _pick, icon: const Icon(Icons.photo_library_outlined), label: Text(_paths.isEmpty ? 'Choose photos (up to 4)' : 'Change photos (${_paths.length})')),
        if (_paths.isNotEmpty)
          SizedBox(
            height: 96,
            child: ListView(scrollDirection: Axis.horizontal, children: [
              for (final p in _paths) Padding(padding: const EdgeInsets.only(top: 8, right: 8), child: ClipRRect(borderRadius: BorderRadius.circular(8), child: Image.file(File(p), width: 88, height: 88, fit: BoxFit.cover))),
            ]),
          ),
        const SizedBox(height: 12),
        TextField(
          controller: _cap,
          maxLength: 500,
          maxLines: 4,
          decoration: InputDecoration(
            labelText: 'Caption',
            suffixIcon: IconButton(icon: const Icon(Icons.emoji_emotions_outlined), onPressed: () => pickEmoji(context, _cap)),
          ),
        ),
        if (widget.official) ...[
          TextField(controller: _ctaLabel, maxLength: 30, decoration: const InputDecoration(labelText: 'Button text (optional)', hintText: 'Shop now')),
          TextField(controller: _ctaUrl, decoration: const InputDecoration(labelText: 'Button link (optional)', hintText: '/marketplace/', helperText: 'A page on this site, starting with /')),
        ],
        if (_error != null) Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
        const SizedBox(height: 12),
        FilledButton(onPressed: _busy ? null : _post, child: Text(_busy ? 'Sending...' : (widget.official && !widget.isAdmin ? 'Send for approval' : 'Post'))),
      ]),
    );
  }
}

class _ProfileTile extends StatelessWidget {
  final Map<String, dynamic> post;
  final VoidCallback onBack;
  const _ProfileTile({required this.post, required this.onBack});

  @override
  Widget build(BuildContext context) {
    final photos = (post['photos'] as List).cast<String>();
    final cs = Theme.of(context).colorScheme;
    return GestureDetector(
      onTap: () async {
        await Navigator.push(context, MaterialPageRoute(builder: (_) => PostScreen(id: post['id'] as int)));
        onBack();
      },
      child: ClipRRect(
        borderRadius: BorderRadius.circular(4),
        child: Stack(fit: StackFit.expand, children: [
          Container(color: cs.surfaceContainerHighest),
          if (photos.isNotEmpty)
            Image.network(photos.first, fit: BoxFit.cover, errorBuilder: (_, __, ___) => const SizedBox())
          else
            Padding(padding: const EdgeInsets.all(8), child: Center(child: Text(post['caption'] as String, maxLines: 5, overflow: TextOverflow.ellipsis, textAlign: TextAlign.center, style: const TextStyle(fontSize: 12)))),
          if (photos.length > 1)
            Positioned(right: 4, top: 4, child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
              decoration: BoxDecoration(color: Colors.black54, borderRadius: BorderRadius.circular(10)),
              child: Text('${photos.length}', style: const TextStyle(color: Colors.white, fontSize: 10)))),
          Positioned(left: 5, bottom: 4, child: Row(children: [
            const Icon(Icons.play_arrow, color: Colors.white, size: 15),
            Text('${post['views']}', style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w600, fontSize: 11, shadows: [Shadow(blurRadius: 3)])),
          ])),
        ]),
      ),
    );
  }
}


/// Find other members by name or area, open their profile or follow them right from the list.
class SocialSearchScreen extends StatefulWidget {
  const SocialSearchScreen({super.key});
  @override
  State<SocialSearchScreen> createState() => _SocialSearchScreenState();
}

class _SocialSearchScreenState extends State<SocialSearchScreen> {
  final _q = TextEditingController();
  List<Map<String, dynamic>> _users = [];
  bool _busy = false, _searched = false;
  int _seq = 0;

  @override
  void dispose() {
    _q.dispose();
    super.dispose();
  }

  Future<void> _search(String text) async {
    final q = text.trim();
    final my = ++_seq;
    if (q.length < 2) {
      setState(() {
        _users = [];
        _searched = false;
      });
      return;
    }
    await Future<void>.delayed(const Duration(milliseconds: 300)); // wait for the user to stop typing
    if (my != _seq || !mounted) return;
    setState(() => _busy = true);
    try {
      final r = await Session.read(context).api.get('social/search/', query: {'q': q});
      if (my == _seq && mounted) {
        setState(() {
          _users = (r['users'] as List).cast<Map<String, dynamic>>();
          _searched = true;
        });
      }
    } on ApiException catch (e) {
      if (mounted) _toast(context, e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _follow(Map<String, dynamic> u) async {
    try {
      final r = await Session.read(context).api.post('social/u/${u['id']}/follow/');
      setState(() => u['is_following'] = r['following']);
    } on ApiException catch (e) {
      if (mounted) _toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: TextField(
          controller: _q,
          autofocus: true,
          onChanged: _search,
          textInputAction: TextInputAction.search,
          decoration: const InputDecoration(hintText: 'Search people by name or area', border: InputBorder.none),
        ),
        actions: [if (_q.text.isNotEmpty) IconButton(icon: const Icon(Icons.close), onPressed: () { _q.clear(); _search(''); })],
      ),
      body: _busy && _users.isEmpty
          ? const Center(child: CircularProgressIndicator())
          : _users.isEmpty
              ? Center(child: Text(_searched ? 'No one found.' : 'Type at least 2 letters.'))
              : ListView.builder(
                  itemCount: _users.length,
                  itemBuilder: (c, i) {
                    final u = _users[i];
                    return ListTile(
                      leading: SocialAvatar(u),
                      title: Text(u['name'] as String, style: const TextStyle(fontWeight: FontWeight.w600)),
                      subtitle: Text('${u['role_label']} · ${u['area']} · ${u['followers']} followers'),
                      onTap: () => Navigator.push(c, MaterialPageRoute(builder: (_) => SocialProfileScreen(uid: u['id'] as int))),
                      trailing: Session.read(context).isStaff
                          ? null
                          : u['is_following'] == true
                          ? OutlinedButton(onPressed: () => _follow(u), child: const Text('Following'))
                          : FilledButton(onPressed: () => _follow(u), child: const Text('Follow')),
                    );
                  },
                ),
    );
  }
}


const _emojis = '😀 😁 😂 🤣 😊 😍 😘 😎 🤩 🥳 😇 🙂 😉 😋 🤔 😮 😢 😭 😡 🥺 👍 👎 👏 🙌 🙏 💪 👌 ✌️ 🤝 👋 ❤️ 🧡 💛 💚 💙 💜 🔥 ✨ 🎉 💯 ♻️ 🌍 🌱 🌿 🌳 🗑️ 🧴 📦 🥫 🍾 🛍️ 🚛 🏭 🏪 💰 💵 📈 ⭐ 🌟 ✅ ❌ 👀 🙈 😅 😬 🤗 😴 🤯 😜 🙄 😏';

/// Small emoji sheet that inserts the chosen emoji at the cursor of [c].
Future<void> pickEmoji(BuildContext context, TextEditingController c) {
  final list = _emojis.split(' ');
  return showModalBottomSheet<void>(
    context: context,
    builder: (ctx) => SafeArea(
      child: SizedBox(
        height: 260,
        child: GridView.builder(
          padding: const EdgeInsets.all(12),
          gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(maxCrossAxisExtent: 52),
          itemCount: list.length,
          itemBuilder: (_, i) => InkWell(
            borderRadius: BorderRadius.circular(8),
            onTap: () {
              final t = c.text;
              final sel = c.selection;
              final a = sel.isValid ? sel.start : t.length;
              final b = sel.isValid ? sel.end : t.length;
              c.value = TextEditingValue(
                text: t.replaceRange(a, b, list[i]),
                selection: TextSelection.collapsed(offset: a + list[i].length),
              );
            },
            child: Center(child: Text(list[i], style: const TextStyle(fontSize: 26))),
          ),
        ),
      ),
    ),
  );
}


/// Drag to move and pinch (or double-tap) to zoom the photo inside a square; what is inside the circle is kept.
class CropAvatarScreen extends StatefulWidget {
  final String path;
  const CropAvatarScreen({super.key, required this.path});
  @override
  State<CropAvatarScreen> createState() => _CropAvatarScreenState();
}

class _CropAvatarScreenState extends State<CropAvatarScreen> {
  final _key = GlobalKey();
  final _tc = TransformationController();
  bool _busy = false;

  @override
  void dispose() {
    _tc.dispose();
    super.dispose();
  }

  Future<void> _done(double box) async {
    setState(() => _busy = true);
    try {
      final b = _key.currentContext!.findRenderObject() as RenderRepaintBoundary;
      final img = await b.toImage(pixelRatio: 400 / box); // square 400 x 400 picture
      final bytes = await img.toByteData(format: ui.ImageByteFormat.png);
      final f = File('${Directory.systemTemp.path}/avatar_${DateTime.now().millisecondsSinceEpoch}.png');
      await f.writeAsBytes(bytes!.buffer.asUint8List());
      if (mounted) Navigator.pop(context, f.path);
    } catch (_) {
      if (mounted) {
        setState(() => _busy = false);
        _toast(context, 'Could not prepare the picture. Try another photo.');
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final w = MediaQuery.of(context).size.width;
    final box = w > 420 ? 360.0 : w - 40;
    return Scaffold(
      appBar: AppBar(title: const Text('Fit your picture'), actions: [
        TextButton(onPressed: _busy ? null : () => _done(box), child: const Text('Done')),
      ]),
      body: Column(children: [
        const SizedBox(height: 24),
        Center(
          child: SizedBox(
            width: box,
            height: box,
            child: Stack(children: [
              RepaintBoundary(
                key: _key,
                child: ClipRect(
                  child: InteractiveViewer(
                    transformationController: _tc,
                    minScale: 1,
                    maxScale: 5,
                    child: SizedBox(width: box, height: box, child: Image.file(File(widget.path), fit: BoxFit.cover)),
                  ),
                ),
              ),
              // the circle guide sits above the photo and is not part of the saved picture
              IgnorePointer(child: CustomPaint(size: Size(box, box), painter: _CirclePainter())),
            ]),
          ),
        ),
        const Padding(
          padding: EdgeInsets.all(20),
          child: Text('Drag to move, pinch to zoom. The part inside the circle becomes your picture.', textAlign: TextAlign.center),
        ),
        if (_busy) const CircularProgressIndicator(),
      ]),
    );
  }
}

class _CirclePainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final shade = Path()
      ..addRect(Offset.zero & size)
      ..addOval(Rect.fromCircle(center: size.center(Offset.zero), radius: size.width / 2))
      ..fillType = PathFillType.evenOdd;
    canvas.drawPath(shade, Paint()..color = Colors.black54);
    canvas.drawCircle(size.center(Offset.zero), size.width / 2,
        Paint()..color = Colors.white..style = PaintingStyle.stroke..strokeWidth = 2);
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
