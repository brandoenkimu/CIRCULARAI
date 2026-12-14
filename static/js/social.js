/* Social tab (website). One renderer draws every post card from JSON, so feed, profile and post pages look the same.
   All text goes in through textContent, never innerHTML, so nothing a member writes can run as code. */
(function () {
  var S = window.SOCIAL || {};
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var el = function (t, c, x) { var e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };

  function post(url, fd) {
    fd = fd || new FormData();
    return fetch(url, { method: 'POST', body: fd, headers: { 'X-CSRFToken': S.csrf }, credentials: 'same-origin' })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { j._ok = r.ok; if (r.status === 429) j.error = 'Slow down a little.'; return j; }); });
  }
  function ago(iso) {
    var s = (Date.now() - new Date(iso)) / 1000;
    if (s < 60) return 'now'; if (s < 3600) return Math.floor(s / 60) + 'm';
    if (s < 86400) return Math.floor(s / 3600) + 'h'; if (s < 604800) return Math.floor(s / 86400) + 'd';
    return new Date(iso).toLocaleDateString();
  }
  function ava(a, size) {
    var d = el('span', 'soc-ava' + (size ? ' soc-ava-' + size : ''));
    paintAva(d, a.avatar, a.name, a.official);
    return d;
  }
  function paintAva(d, src, name, official) {
    d.textContent = '';
    if (official && !src) { d.classList.add('soc-off'); d.textContent = 'CA'; return; }
    if (src) { var i = el('img'); i.src = src; i.alt = ''; i.loading = 'lazy'; d.appendChild(i); return; }
    d.textContent = (name || '?').trim().charAt(0).toUpperCase();
  }
  var ROLE = { generator: 'Generator', collector: 'Collector', buyer: 'Recycler', manufacturer: 'Manufacturer', official: 'Official' };

  function card(p) {
    var c = el('article', 'soc-post card'); c.dataset.id = p.id;
    var h = el('header', 'soc-ph');
    var a = p.author, link = el('a', 'soc-who', null);
    link.href = a.official ? '/social/circularai/' : '/social/u/' + a.id + '/';
    link.appendChild(ava(a));
    var w = el('span'); w.appendChild(el('b', null, a.name + (a.official ? ' ✓' : '')));
    w.appendChild(el('small', null, (ROLE[a.role] || '') + ' · ' + a.area + ' · ' + ago(p.created)));
    link.appendChild(w); h.appendChild(link);
    var menu = el('div', 'dropdown ms-auto');
    var mb = el('button', 'btn btn-sm btn-ghost', '⋯'); mb.type = 'button'; mb.setAttribute('data-bs-toggle', 'dropdown'); mb.setAttribute('aria-label', 'More');
    var ul = el('ul', 'dropdown-menu dropdown-menu-end');
    function item(t, act) { var li = el('li'), b = el('button', 'dropdown-item', t); b.type = 'button'; b.dataset.act = act; b.dataset.id = p.id; li.appendChild(b); ul.appendChild(li); }
    if (p.mine || S.staff) item('Delete', 'delete');
    if (!p.mine && S.me) item('Report', 'report-post');
    if (!p.mine && !a.official && S.me) { var li = el('li'), b = el('button', 'dropdown-item', 'Block ' + a.name); b.type = 'button'; b.dataset.act = 'block'; b.dataset.uid = a.id; li.appendChild(b); ul.appendChild(li); }
    menu.appendChild(mb); menu.appendChild(ul); h.appendChild(menu); c.appendChild(h);
    if (p.photos.length) {
      var ph = el('div', 'soc-photos');
      p.photos.forEach(function (u) { var i = el('img'); i.src = u; i.alt = 'Post photo'; i.loading = 'lazy'; ph.appendChild(i); });
      c.appendChild(ph);
      if (p.photos.length > 1) c.appendChild(el('div', 'soc-dots small text-secondary', p.photos.length + ' photos, swipe →'));
    }
    if (p.caption) c.appendChild(el('p', 'soc-cap', p.caption));
    if (p.cta) { var cta = el('a', 'btn btn-accent btn-sm soc-cta', p.cta.label || 'Learn more'); cta.href = p.cta.url; c.appendChild(cta); }
    var f = el('footer', 'soc-pf');
    var lk = el('button', 'soc-btn' + (p.liked ? ' on' : ''), (p.liked ? '♥ ' : '♡ ') + p.likes); lk.type = 'button'; lk.dataset.act = 'like'; lk.dataset.id = p.id; lk.setAttribute('aria-label', 'Like');
    var cm = el('a', 'soc-btn', '💬 ' + p.comments); cm.href = '/social/post/' + p.id + '/';
    var vw = el('span', 'soc-btn static', '👁 ' + p.views);
    var sh = el('button', 'soc-btn', '↗ Share'); sh.type = 'button'; sh.dataset.act = 'share'; sh.dataset.id = p.id;
    if (!S.me) { lk.disabled = true; }
    f.appendChild(lk); f.appendChild(cm); f.appendChild(vw); f.appendChild(sh); c.appendChild(f);
    return c;
  }

  var feed = $('#feed'), last = 0;
  var layout = feed ? feed.dataset.layout : '';
  if (layout) feed.classList.add('soc-l-' + layout);
  // profile grid: square tiles like a TikTok profile; tapping one opens the post
  function tile(p) {
    var a = el('a', 'soc-tile'); a.href = '/social/post/' + p.id + '/';
    if (p.photos.length) { var i = el('img'); i.src = p.photos[0]; i.alt = p.caption || 'Post'; i.loading = 'lazy'; a.appendChild(i); }
    else a.appendChild(el('span', 'soc-tile-txt', p.caption));
    if (p.photos.length > 1) a.appendChild(el('span', 'soc-tile-n', '⧉ ' + p.photos.length));
    a.appendChild(el('span', 'soc-tile-m', '▶ ' + p.views));
    return a;
  }
  // feed card in the TikTok "explore" style: portrait photo, two-line caption, then author and like count
  function explore(p) {
    var c = el('article', 'soc-ex'); c.dataset.id = p.id;
    var a = el('a', 'soc-ex-img'); a.href = '/social/post/' + p.id + '/';
    if (p.photos.length) { var i = el('img'); i.src = p.photos[0]; i.alt = p.caption || 'Post'; i.loading = 'lazy'; a.appendChild(i); }
    else a.appendChild(el('span', 'soc-tile-txt', p.caption));
    if (p.photos.length > 1) a.appendChild(el('span', 'soc-tile-n', '⧉ ' + p.photos.length));
    if (p.official) a.appendChild(el('span', 'soc-ex-tag', 'Official'));
    a.appendChild(el('span', 'soc-ex-views', '▶ ' + p.views));
    c.appendChild(a);
    if (p.caption) c.appendChild(el('p', 'soc-ex-cap', p.caption));
    if (p.cta) { var cta = el('a', 'soc-ex-cta', p.cta.label || 'Learn more'); cta.href = p.cta.url; c.appendChild(cta); }
    var f = el('div', 'soc-ex-f'); var w = el('a', 'soc-ex-who'); w.href = p.author.official ? '/social/circularai/' : '/social/u/' + p.author.id + '/';
    w.appendChild(ava(p.author, 'sm')); w.appendChild(el('span', null, p.author.name)); f.appendChild(w);
    var lk = el('button', 'soc-ex-like' + (p.liked ? ' on' : ''), (p.liked ? '♥ ' : '♡ ') + p.likes); lk.type = 'button'; lk.dataset.act = 'like'; lk.dataset.id = p.id; lk.setAttribute('aria-label', 'Like');
    if (!S.me) lk.disabled = true; f.appendChild(lk); c.appendChild(f);
    return c;
  }
  function add(list) { list.forEach(function (p) { feed.appendChild(layout === 'tiles' ? tile(p) : layout === 'cards' ? explore(p) : card(p)); last = p.id; }); }
  if (feed) {
    var raw = $('#sdata'), items = raw ? JSON.parse(raw.textContent) : [];
    if (!items.length && feed.dataset.source !== 'feed') feed.appendChild(el('p', 'text-secondary text-center py-5', 'Nothing here yet.'));
    add(items);
    if (feed.dataset.source === 'feed') {
      var more = $('#more');
      var ids = items.filter(function (p) { return !p.pinned; }).map(function (p) { return p.id; });
      last = ids.length ? Math.min.apply(null, ids) : 0;
      if (items.length >= 10) more.hidden = false;
      if (!items.length) feed.appendChild(el('p', 'text-secondary text-center py-5', 'No posts yet. Be the first to post!'));
      more.onclick = function () {
        fetch('/social/feed/?tab=' + feed.dataset.tab + '&before=' + last, { credentials: 'same-origin' }).then(function (r) { return r.json(); })
          .then(function (j) { if (!j.posts.length) { more.hidden = true; return; } add(j.posts); });
      };
    }
  }
  // profile pictures drawn by the profile page header
  document.querySelectorAll('[data-ava]').forEach(function (d) { paintAva(d, d.dataset.ava, d.dataset.name, d.dataset.official); });

  // comments page: top comments with Facebook-style replies (one level deep, collapsed behind "View N replies")
  var cd = $('#cdata'), box = $('#cmts'), pid = $('#cmtForm') ? $('#cmtForm').dataset.post : '';
  function sendIcon() { return '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M2.5 20.5 22 12 2.5 3.5l.01 6.6L16 12 2.51 13.9z"/></svg>'; }
  function cmtRow(c, small) {
    var r = el('div', 'soc-cm'); var l = el('a', null); l.href = '/social/u/' + c.user.id + '/'; l.appendChild(ava(c.user, small ? 'xs' : 'sm'));
    var b = el('div', 'flex-grow-1 min-w-0'); var bub = el('div', 'soc-bub');
    var nm = el('a', 'soc-nm'); nm.href = l.href; nm.appendChild(el('b', null, c.user.name)); bub.appendChild(nm); // name opens the profile, like the picture
    var t = el('div', 'soc-bub-t');
    if (c.reply_to) t.appendChild(el('span', 'soc-at', c.reply_to + ' '));
    t.appendChild(document.createTextNode(c.body)); bub.appendChild(t); b.appendChild(bub);
    var acts = el('div', 'soc-acts'); acts.appendChild(el('span', null, ago(c.created)));
    r.appendChild(l); r.appendChild(b); r._acts = acts; r._body = b; b.appendChild(acts);
    return r;
  }
  function replyForm(thread, c, repliesBox, onSent) {
    var f = el('form', 'soc-compose soc-compose-sm');
    var inp = el('input'); inp.maxLength = 300; inp.placeholder = 'Reply to ' + c.user.name + '…'; inp.autocomplete = 'off'; inp.required = true; inp.id = 'rp' + c.id;
    var eb = el('button', 'soc-emoji-btn', '😊'); eb.type = 'button'; eb.dataset.emojiFor = inp.id; eb.setAttribute('aria-label', 'Add emoji');
    var sb = el('button', 'soc-send soc-send-sm'); sb.setAttribute('aria-label', 'Send reply'); sb.innerHTML = sendIcon();
    f.appendChild(eb); f.appendChild(inp); f.appendChild(sb);
    f.onsubmit = function (e) {
      e.preventDefault(); var fd = new FormData(); fd.append('body', inp.value); fd.append('parent', c.id);
      post('/social/post/' + pid + '/comment/', fd).then(function (j) { if (j.comment) { inp.value = ''; f.remove(); onSent(j.comment); } else alert(j.error || 'Could not reply.'); });
    };
    return f;
  }
  function thread(c, replies) {
    var th = el('div', 'soc-thread'); var top = cmtRow(c, false), rbox = el('div', 'soc-replies'), toggle = null, open = false, count = replies.length;
    function addReply(rc) { var rr = cmtRow(rc, true); decorate(rr, rc, true); rbox.appendChild(rr); }
    function decorate(row, cc, isReply) {
      var rp = el('button', 'soc-link', 'Reply'); rp.type = 'button';
      rp.onclick = function () {
        var old = th.querySelector('.soc-compose-sm'); if (old) old.remove();
        var f = replyForm(th, cc, rbox, function (nc) { count++; addReply(nc); show(true); }); row._body.appendChild(f);
        var i = f.querySelector('input'); i.value = ''; i.focus();
      };
      var lk = el('button', 'soc-link soc-clike', ''); lk.type = 'button';
      function paint() { lk.textContent = (cc.liked ? '❤️ ' : '🤍 ') + (cc.likes || 0); lk.setAttribute('aria-pressed', cc.liked ? 'true' : 'false'); lk.setAttribute('aria-label', cc.liked ? 'Unlike comment' : 'Like comment'); }
      paint();
      lk.onclick = function () { post('/social/comment/' + cc.id + '/like/').then(function (j) { if (j.liked != null) { cc.liked = j.liked; cc.likes = j.likes; paint(); } }); };
      if (S.me) { row._acts.appendChild(lk); row._acts.appendChild(rp); } else row._acts.appendChild(lk);
      if (cc.mine) { var d = el('button', 'soc-link', 'Delete'); d.type = 'button'; d.onclick = function () { post('/social/comment/' + cc.id + '/delete/').then(function () { (isReply ? row : th).remove(); }); }; row._acts.appendChild(d); }
    }
    function show(v) { open = v; rbox.hidden = !v; if (toggle) toggle.textContent = count ? (v ? 'Hide replies' : 'View ' + count + (count === 1 ? ' reply' : ' replies')) : ''; if (!toggle && count) mk(); }
    function mk() { toggle = el('button', 'soc-link soc-viewrep', ''); toggle.type = 'button'; toggle.onclick = function () { show(!open); }; top._body.appendChild(toggle); top._body.appendChild(rbox); show(open); }
    decorate(top, c, false); th.appendChild(top);
    replies.forEach(addReply);
    if (!toggle) { top._body.appendChild(rbox); rbox.hidden = true; if (count) mk(); }
    return th;
  }
  function renderComments(list) {
    box.textContent = ''; var kids = {};
    list.forEach(function (c) { if (c.parent) (kids[c.parent] = kids[c.parent] || []).push(c); });
    var tops = list.filter(function (c) { return !c.parent; });
    if (!tops.length) box.appendChild(el('p', 'text-secondary', 'No comments yet.'));
    tops.forEach(function (c) { box.appendChild(thread(c, kids[c.id] || [])); });
  }
  if (cd && box) {
    renderComments(JSON.parse(cd.textContent));
    $('#cmtForm').onsubmit = function (e) {
      e.preventDefault(); var fd = new FormData(); fd.append('body', $('#cmtBody').value);
      post('/social/post/' + this.dataset.post + '/comment/', fd).then(function (j) {
        if (j.comment) { var ph = box.querySelector('p.text-secondary'); if (ph) ph.remove(); box.appendChild(thread(j.comment, [])); $('#cmtBody').value = ''; } else alert(j.error || 'Could not comment.');
      });
    };
  }

  // clicks
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-act]'); if (!b) return; var act = b.dataset.act, id = b.dataset.id;
    if (act === 'like') post('/social/post/' + id + '/like/').then(function (j) { if (j.likes != null) { b.classList.toggle('on', j.liked); b.textContent = (j.liked ? '♥ ' : '♡ ') + j.likes; } });
    if (act === 'share') { var u = location.origin + '/social/post/' + id + '/'; if (navigator.share) navigator.share({ url: u }).catch(function () {}); else if (navigator.clipboard) navigator.clipboard.writeText(u).then(function () { b.textContent = 'Link copied'; }); }
    if (act === 'delete' && confirm('Delete this post?')) post('/social/post/' + id + '/delete/').then(function () { var c = b.closest('.soc-post'); if (c) c.remove(); });
    if (act === 'report-post' || act === 'report-user') {
      var why = prompt('What is wrong with this ' + (act === 'report-post' ? 'post' : 'profile') + '?'); if (!why) return;
      var fd = new FormData(); fd.append('kind', act === 'report-post' ? 'post' : 'user'); fd.append('id', act === 'report-post' ? id : b.dataset.uid); fd.append('reason', why);
      post('/social/report/', fd).then(function (j) { alert(j.ok ? 'Thanks. Our team will review it.' : (j.error || 'Could not send.')); });
    }
    if (act === 'block' && confirm('Block this person? You will no longer see each other.')) post('/social/u/' + b.dataset.uid + '/block/').then(function () { location.href = '/social/'; });
  });
  document.querySelectorAll('[data-review]').forEach(function (b) {
    b.onclick = function () {
      var row = b.closest('.soc-pend'), fd = new FormData(); fd.append('action', b.dataset.review);
      post('/social/post/' + row.dataset.id + '/review/', fd).then(function (j) { if (j.ok) location.reload(); else alert(j.error || 'Could not save.'); });
    };
  });
  var fb = $('#followBtn');
  if (fb) fb.onclick = function () {
    post(fb.dataset.url || '/social/u/' + fb.dataset.uid + '/follow/').then(function (j) {
      if (j.following == null) return;
      var was = fb.textContent === 'Following';
      fb.textContent = j.following ? 'Following' : 'Follow';
      var n = $('#fCount'); if (n && was !== !!j.following) n.textContent = Math.max(0, (parseInt(n.textContent, 10) || 0) + (j.following ? 1 : -1));
    });
  };

  // ---- emoji picker (own small panel, no outside library) ----
  var EMOJI = '😀 😁 😂 🤣 😊 😍 😘 😎 🤩 🥳 😇 🙂 😉 😋 🤔 😮 😢 😭 😡 🥺 👍 👎 👏 🙌 🙏 💪 👌 ✌️ 🤝 👋 ❤️ 🧡 💛 💚 💙 💜 🔥 ✨ 🎉 💯 ♻️ 🌍 🌱 🌿 🌳 ♻ 🗑️ 🧴 📦 🥫 🍾 🛍️ 🚛 🚚 🏭 🏪 💰 💵 📈 ⭐ 🌟 ✅ ❌ 👀 🙈 😅 😬 🤗 😴 🤯 😜 🙄 😏'.split(' ');
  var panel = null, target = null;
  function closeEmoji() { if (panel) { panel.remove(); panel = null; } }
  function openEmoji(btn, input) {
    closeEmoji(); target = input;
    panel = el('div', 'soc-emoji-panel'); panel.setAttribute('role', 'dialog'); panel.setAttribute('aria-label', 'Emoji');
    EMOJI.forEach(function (em) {
      var b = el('button', null, em); b.type = 'button';
      b.onclick = function () {
        var st = target.selectionStart == null ? target.value.length : target.selectionStart, en = target.selectionEnd == null ? st : target.selectionEnd;
        target.value = target.value.slice(0, st) + em + target.value.slice(en);
        target.focus(); target.selectionStart = target.selectionEnd = st + em.length;
      };
      panel.appendChild(b);
    });
    document.body.appendChild(panel);
    var r = btn.getBoundingClientRect(), w = panel.offsetWidth, h = panel.offsetHeight;
    panel.style.left = Math.max(8, Math.min(r.left, window.innerWidth - w - 8)) + 'px';
    panel.style.top = (r.top - h - 8 > 8 ? r.top - h - 8 : r.bottom + 8) + 'px';
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-emoji-for]');
    if (b) { e.preventDefault(); if (panel) closeEmoji(); else openEmoji(b, document.getElementById(b.dataset.emojiFor)); return; }
    if (panel && !e.target.closest('.soc-emoji-panel')) closeEmoji();
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeEmoji(); });

  // ---- people search ----
  var sq = $('#sQ'), sres = $('#sRes'), timer = null, seq = 0;
  function row(u) {
    var r = el('div', 'soc-sr'); var a = el('a', 'soc-sr-who'); a.href = '/social/u/' + u.id + '/';
    a.appendChild(ava(u, 'sm'));
    var t = el('span'); t.appendChild(el('b', null, u.name)); t.appendChild(el('small', null, (ROLE[u.role] || u.role) + ' · ' + u.area + ' · ' + u.followers + ' followers'));
    a.appendChild(t); r.appendChild(a);
    var f = el('button', 'btn btn-sm ' + (u.is_following ? 'btn-ghost' : 'btn-accent'), u.is_following ? 'Following' : 'Follow'); f.type = 'button';
    f.onclick = function () { post('/social/u/' + u.id + '/follow/').then(function (j) { if (j.following != null) { f.textContent = j.following ? 'Following' : 'Follow'; f.className = 'btn btn-sm ' + (j.following ? 'btn-ghost' : 'btn-accent'); } }); };
    r.appendChild(f); return r;
  }
  if (sq) {
    sq.oninput = function () {
      clearTimeout(timer); var q = sq.value.trim();
      if (q.length < 2) { sres.hidden = true; sres.textContent = ''; return; }
      timer = setTimeout(function () {
        var my = ++seq;
        fetch('/social/search/?q=' + encodeURIComponent(q), { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (j) {
          if (my !== seq) return; sres.textContent = ''; sres.hidden = false;
          if (!j.users || !j.users.length) { sres.appendChild(el('div', 'p-3 text-secondary', 'No one found for "' + q + '".')); return; }
          j.users.forEach(function (u) { sres.appendChild(row(u)); });
        });
      }, 250);
    };
    document.addEventListener('click', function (e) { if (!e.target.closest('.soc-search')) sres.hidden = true; });
    sq.onfocus = function () { if (sres.children.length) sres.hidden = false; };
  }

  // composer and profile editor
  document.querySelectorAll('.modal').forEach(function (m) { document.body.appendChild(m); });
  function modal(id) { var m = $(id); return m && window.bootstrap ? bootstrap.Modal.getOrCreateInstance(m) : null; }
  var nb = $('#newPostBtn'); if (nb) nb.onclick = function () { var m = modal('#composer'); if (m) m.show(); };
  var ph = $('#cPhotos'); if (ph) ph.onchange = function () {
    var p = $('#cPrev'); p.textContent = ''; Array.prototype.slice.call(ph.files, 0, 4).forEach(function (f) { var i = el('img'); i.src = URL.createObjectURL(f); i.alt = ''; p.appendChild(i); });
  };
  var cf = $('#composeForm'); if (cf) cf.onsubmit = function (e) {
    e.preventDefault(); $('#cGo').disabled = true; $('#cErr').textContent = '';
    post('/social/new/', new FormData(cf)).then(function (j) { if (j.pending) { alert('Sent. An admin will review it before it goes live.'); location.href = '/social/circularai/#review'; } else if (j.id) location.href = '/social/post/' + j.id + '/'; else { $('#cErr').textContent = j.error || 'Could not post.'; $('#cGo').disabled = false; } });
  };
  var eb = $('#editBtn'); if (eb) eb.onclick = function () { var m = modal('#editor'); if (m) m.show(); };
  // ---- profile picture: drag and zoom to fit the circle, then the cropped square is uploaded ----
  var crop = { img: null, zoom: 1, ox: 0, oy: 0 }, cv = $('#cropCv'), CS = 280;
  function cropBase() { return Math.max(CS / crop.img.width, CS / crop.img.height); }
  function cropClamp() {
    var s = cropBase() * crop.zoom, w = crop.img.width * s, h = crop.img.height * s;
    crop.ox = Math.min(0, Math.max(CS - w, crop.ox)); crop.oy = Math.min(0, Math.max(CS - h, crop.oy));
  }
  function cropDraw() {
    if (!crop.img) return; cropClamp();
    var c = cv.getContext('2d'), s = cropBase() * crop.zoom;
    c.clearRect(0, 0, CS, CS); c.drawImage(crop.img, crop.ox, crop.oy, crop.img.width * s, crop.img.height * s);
  }
  var av = $('#eAva');
  if (av && cv) {
    av.onchange = function () {
      var f = av.files[0]; if (!f) { crop.img = null; $('#cropWrap').hidden = true; return; }
      var im = new Image(); im.onload = function () {
        crop = { img: im, zoom: 1, ox: 0, oy: 0 }; $('#cropZoom').value = 1;
        var s = cropBase(); crop.ox = (CS - im.width * s) / 2; crop.oy = (CS - im.height * s) / 2;  // start centred
        $('#cropWrap').hidden = false; cropDraw();
      };
      im.onerror = function () { $('#eErr').textContent = 'That file is not a picture.'; };
      im.src = URL.createObjectURL(f);
    };
    $('#cropZoom').oninput = function () {
      var old = crop.zoom, z = parseFloat(this.value), k = z / old;  // zoom around the centre of the circle
      crop.ox = CS / 2 - (CS / 2 - crop.ox) * k; crop.oy = CS / 2 - (CS / 2 - crop.oy) * k; crop.zoom = z; cropDraw();
    };
    var drag = null, box = $('#cropBox');
    box.onpointerdown = function (e) { drag = { x: e.clientX, y: e.clientY, ox: crop.ox, oy: crop.oy }; box.setPointerCapture(e.pointerId); };
    box.onpointermove = function (e) { if (!drag) return; crop.ox = drag.ox + e.clientX - drag.x; crop.oy = drag.oy + e.clientY - drag.y; cropDraw(); };
    box.onpointerup = box.onpointercancel = function () { drag = null; };
  }
  function cropBlob(cb) {
    var out = document.createElement('canvas'); out.width = out.height = 400; var k = 400 / CS, s = cropBase() * crop.zoom;
    out.getContext('2d').drawImage(crop.img, crop.ox * k, crop.oy * k, crop.img.width * s * k, crop.img.height * s * k);
    out.toBlob(cb, 'image/jpeg', 0.9);
  }
  var ef = $('#editForm'); if (ef) ef.onsubmit = function (e) {
    e.preventDefault(); var fd = new FormData(ef); fd.set('hidden', $('#eHide').checked ? '1' : '0'); fd.delete('avatar');
    function send() { post(ef.dataset.action || '/social/settings/', fd).then(function (j) { if (j.ok) location.reload(); else $('#eErr').textContent = j.error || 'Could not save.'; }); }
    if (crop.img) cropBlob(function (b) { fd.set('avatar', b, 'avatar.jpg'); send(); }); else send();
  };
})();
