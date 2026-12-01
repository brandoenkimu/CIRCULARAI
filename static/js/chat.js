/* Website chat: two-pane inbox, live updates over HTTP polling (same endpoints as the mobile app),
   tap or hover actions for reply, react, copy, delete and message info, and delivered / read ticks.
   All message text is written with textContent, never innerHTML. */
(() => {
  const root = document.getElementById('wc');
  const cfg = document.getElementById('wcConfig');
  if (!root || !cfg) return;

  const CID = Number(cfg.dataset.cid);
  const ME = Number(cfg.dataset.me);
  const PEER = cfg.dataset.peer || 'Them';
  const CAN_WRITE = cfg.dataset.allowed === '1';
  const REACTIONS = JSON.parse(document.getElementById('wc-reactions').textContent);
  const INITIAL = JSON.parse(document.getElementById('wc-initial').textContent);

  const EMOJI = [
    '😀', '😂', '😊', '😍', '🥰', '😎', '🤔', '😅', '😢', '😡', '👍', '👎', '👏', '🙏', '💪', '🙌',
    '🤝', '❤️', '🔥', '✨', '🎉', '✅', '❌', '⚠️', '♻️', '🌍', '📦', '🚚', '💰', '📍', '⏰', '👋',
    '🙂', '😉', '🤗', '😴',
  ];

  const $ = (id) => document.getElementById(id);
  const log = $('wcLog');
  const sub = $('wcSub');
  const conn = $('wcConn');
  const form = $('wcForm');
  const input = $('wcInput');
  const sendBtn = $('wcSend');
  const emojiBox = $('wcEmoji');
  const emojiBtn = $('wcEmojiBtn');
  const replyBar = $('wcReply');
  const replyName = $('wcReplyName');
  const replyText = $('wcReplyText');
  const info = $('wcInfo');
  const infoBody = $('wcInfoBody');
  const toastEl = $('wcToast');

  const store = new Map(); // id -> message, kept in sync with the server
  const nodes = new Map(); // id -> DOM node
  let after = 0;
  let lastDayKey = '';
  let replyTo = null;
  let sending = false;
  let timer = null;
  let busy = false;
  let failures = 0;
  let delay = 2000;
  let activeUntil = 0; // after sending or receiving, poll faster for a while
  const FAST = 1200;
  const IDLE = 2500;
  let lastPing = 0;
  let toastTimer = null;

  const csrf = () => document.querySelector('[name=csrfmiddlewaretoken]')?.value || '';
  const post = (url, fields = {}) =>
    fetch(url, {
      method: 'POST',
      headers: { 'X-CSRFToken': csrf() },
      body: new URLSearchParams(fields),
      credentials: 'same-origin',
    });

  const el = (tag, cls = '', text = null) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== null) n.textContent = text;
    return n;
  };
  const fmtTime = (iso) =>
    iso ? new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '';
  const fmtFull = (iso) =>
    iso
      ? new Date(iso).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
      : '';
  const sameDay = (a, b) => a.toDateString() === b.toDateString();
  const dayLabel = (d) => {
    const today = new Date();
    const yest = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 1);
    if (sameDay(d, today)) return 'Today';
    if (sameDay(d, yest)) return 'Yesterday';
    return d.toLocaleDateString([], { day: 'numeric', month: 'short' });
  };
  const statusOf = (m) => (m.read ? 'read' : m.delivered ? 'delivered' : 'sent');
  const STATUS_TEXT = { sent: 'Sent', delivered: 'Delivered', read: 'Read' };
  const nearBottom = () => log.scrollHeight - log.scrollTop - log.clientHeight < 120;
  const scrollToBottom = () => {
    log.scrollTop = log.scrollHeight;
  };

  function toast(msg) {
    toastEl.textContent = msg;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (toastEl.hidden = true), 2400);
  }

  /* ---------- ticks: one = sent, two = delivered, two blue = read ---------- */
  const NS = 'http://www.w3.org/2000/svg';
  function tickIcon(status) {
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 16 11');
    svg.setAttribute('width', '16');
    svg.setAttribute('height', '11');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('class', `wc-tick ${status}`);
    (status === 'sent' ? [0] : [0, 5]).forEach((dx) => {
      const p = document.createElementNS(NS, 'path');
      p.setAttribute('d', 'M1 5.6 4.2 8.6 9.8 2.2');
      p.setAttribute('transform', `translate(${dx} 0)`);
      p.setAttribute('fill', 'none');
      p.setAttribute('stroke', 'currentColor');
      p.setAttribute('stroke-width', '1.8');
      p.setAttribute('stroke-linecap', 'round');
      p.setAttribute('stroke-linejoin', 'round');
      svg.appendChild(p);
    });
    return svg;
  }

  /* ---------- building and painting messages ---------- */
  const hello = el('p', 'wc-hello', 'Say hello. Messages here are private between you two.');
  const typingEl = el('div', 'wc-typing');
  typingEl.hidden = true;
  typingEl.setAttribute('aria-label', `${PEER} is typing`);
  for (let i = 0; i < 3; i++) typingEl.appendChild(el('i'));

  function actButton(label, text, act) {
    const b = el('button', '', text);
    b.type = 'button';
    b.dataset.act = act;
    b.setAttribute('aria-label', label);
    b.title = label;
    return b;
  }

  function buildNode(m) {
    const mine = m.uid === ME;
    const node = el('div', 'wc-msg' + (mine ? ' me' : ''));
    node.dataset.id = m.id;

    if (m.reply) {
      const q = el('div', 'wc-quote');
      q.append(el('b', '', m.reply.name), el('span', '', m.reply.body || 'Message deleted'));
      node.appendChild(q);
    }

    const bubble = el('button', 'wc-bubble');
    bubble.type = 'button';
    bubble.setAttribute('aria-haspopup', 'menu');
    bubble.appendChild(el('p', 'wc-text'));
    node.appendChild(bubble);

    const acts = el('div', 'wc-acts');
    if (CAN_WRITE) acts.appendChild(actButton('Reply', '↩', 'reply'));
    acts.appendChild(actButton('More options', '⋯', 'menu'));
    node.appendChild(acts);

    node.appendChild(el('div', 'wc-rx'));

    const meta = el('div', 'wc-meta');
    const t = el('time', '', fmtTime(m.at));
    t.dateTime = m.at;
    meta.appendChild(t);
    if (mine) meta.appendChild(el('button', 'wc-status'));
    node.appendChild(meta);

    paint(m);
    return node;
  }

  function paint(m) {
    const node = nodes.get(m.id);
    if (!node) return;
    const mine = m.uid === ME;

    node.classList.toggle('gone', !!m.deleted);
    node.querySelector('.wc-text').textContent = m.deleted ? 'This message was deleted' : m.body;
    node.querySelector('.wc-bubble').disabled = !!m.deleted;
    const acts = node.querySelector('.wc-acts');
    acts.hidden = !!m.deleted;

    const rx = node.querySelector('.wc-rx');
    rx.replaceChildren();
    if (!m.deleted) {
      Object.entries(m.reactions || {}).forEach(([emoji, n]) => {
        const b = el('button', '', `${emoji} ${n}`);
        b.type = 'button';
        b.dataset.react = emoji;
        b.setAttribute('aria-pressed', String((m.mine || []).includes(emoji)));
        b.setAttribute('aria-label', `${emoji} reaction, ${n}`);
        rx.appendChild(b);
      });
    }

    if (mine) {
      const s = statusOf(m);
      const st = node.querySelector('.wc-status');
      st.className = `wc-status ${s}`;
      st.replaceChildren(tickIcon(s));
      st.setAttribute('aria-label', `${STATUS_TEXT[s]}. Show message info`);
      st.title = STATUS_TEXT[s];
      st.hidden = !!m.deleted;
    }
  }

  function appendMessage(m) {
    if (store.has(m.id)) return;
    store.set(m.id, m);
    after = Math.max(after, m.id);
    hello.hidden = true;

    const d = new Date(m.at);
    const key = d.toDateString();
    if (key !== lastDayKey) {
      lastDayKey = key;
      log.insertBefore(el('div', 'wc-day', dayLabel(d)), typingEl);
    }
    const node = buildNode(m);
    nodes.set(m.id, node);
    log.insertBefore(node, typingEl);
  }

  function applyState(state) {
    Object.entries(state || {}).forEach(([id, s]) => {
      const m = store.get(Number(id));
      if (!m) return;
      Object.assign(m, s);
      if (m.deleted) m.body = '';
      paint(m);
    });
  }

  function setPeer(peer) {
    typingEl.hidden = !peer.typing;
    sub.textContent = peer.typing ? 'typing…' : peer.status || '';
    sub.classList.toggle('live', !!peer.online && !peer.typing);
  }

  function setConn(state, text) {
    conn.className = `wc-conn ${state}`;
    conn.querySelector('span').textContent = text;
  }

  /* ---------- polling: pauses when the tab is hidden, backs off on 429 and errors ---------- */
  function schedule(ms) {
    clearTimeout(timer);
    timer = setTimeout(tick, ms);
  }

  function refresh() {
    clearTimeout(timer);
    tick();
  }

  async function tick() {
    if (busy) return;
    if (document.hidden) {
      schedule(8000);
      return;
    }
    busy = true;
    const stick = nearBottom();
    try {
      const r = await fetch(`/chat/${CID}/poll/?after=${after}`, {
        credentials: 'same-origin',
        cache: 'no-store',
        signal: AbortSignal.timeout(12000),
      });
      if (r.status === 429) throw Object.assign(new Error('slow'), { code: 429 });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const j = await r.json();
      const fresh = j.messages.filter((m) => !store.has(m.id));
      fresh.forEach(appendMessage);
      applyState(j.state);
      setPeer(j.peer);
      if (fresh.length) activeUntil = Date.now() + 20000;
      if (fresh.length && stick) scrollToBottom();
      if (fresh.some((m) => m.uid !== ME)) window.CA?.sound?.('message');
      failures = 0;
      delay = Date.now() < activeUntil ? FAST : IDLE;
      setConn('live', 'live');
    } catch (err) {
      failures += 1;
      if (err.code === 429) {
        delay = Math.min(15000, Math.max(5000, delay * 2));
        setConn('busy', 'slow down');
      } else {
        // a single failed request is normal on mobile data: retry quickly and only say
        // "reconnecting" after the second miss in a row
        delay = Math.min(8000, 1500 * failures);
        if (failures >= 2) setConn('reconnecting', 'reconnecting');
      }
    } finally {
      busy = false;
      schedule(delay);
    }
  }

  addEventListener('online', refresh);

  /* ---------- reply, copy, delete, info ---------- */
  function startReply(id) {
    const m = store.get(id);
    if (!CAN_WRITE || !m || m.deleted) return;
    replyTo = id;
    replyName.textContent = m.uid === ME ? 'yourself' : PEER;
    replyText.textContent = (m.body || '').slice(0, 90);
    replyBar.hidden = false;
    input.focus();
  }

  function clearReply() {
    replyTo = null;
    replyBar.hidden = true;
  }

  async function copyText(id) {
    const m = store.get(id);
    if (!m) return;
    try {
      await navigator.clipboard.writeText(m.body);
      toast('Copied');
    } catch {
      toast('Copy is not available here');
    }
  }

  async function removeMessage(id) {
    if (!confirm('Delete this message for everyone?')) return;
    const r = await post(`/chat/message/${id}/delete/`);
    if (!r.ok) return toast('Could not delete. Try again.');
    const m = store.get(id);
    if (m) {
      m.deleted = true;
      m.body = '';
      paint(m);
    }
  }

  function infoRow(label, value) {
    const row = el('div', 'wc-info-row');
    row.append(el('span', 'wc-info-k', label), el('span', 'wc-info-v', value));
    return row;
  }

  function openInfo(id) {
    const m = store.get(id);
    if (!m) return;
    closeMenu();
    infoBody.replaceChildren(
      infoRow('Sent', fmtFull(m.at)),
      infoRow('Delivered', m.delivered || m.read ? 'Yes' : 'Not yet'),
      infoRow('Read', m.read ? (m.read_at ? fmtFull(m.read_at) : 'Yes') : 'Not read yet'),
    );
    info.hidden = false;
    $('wcInfoClose').focus();
  }

  /* ---------- message menu (tap or click a bubble) ---------- */
  const menu = el('div', 'wc-menu');
  menu.setAttribute('role', 'menu');
  menu.hidden = true;
  document.body.appendChild(menu);
  let menuFor = null;

  function menuItem(label, icon, act, cls = '') {
    const b = el('button', `wc-menu-item ${cls}`);
    b.type = 'button';
    b.dataset.act = act;
    b.setAttribute('role', 'menuitem');
    b.append(el('span', 'wc-menu-ic', icon), el('span', '', label));
    return b;
  }

  function closeMenu() {
    menu.hidden = true;
    menuFor = null;
  }

  function openMenu(id, anchor) {
    const m = store.get(id);
    if (!m || m.deleted) return;
    menuFor = id;
    const mine = m.uid === ME;

    menu.replaceChildren();
    const react = el('div', 'wc-menu-react');
    REACTIONS.forEach((e) => {
      const b = el('button', '', e);
      b.type = 'button';
      b.dataset.react = e;
      b.setAttribute('aria-label', `React ${e}`);
      react.appendChild(b);
    });
    menu.appendChild(react);
    if (CAN_WRITE) menu.appendChild(menuItem('Reply', '↩', 'reply'));
    menu.appendChild(menuItem('Copy', '📋', 'copy'));
    if (mine) {
      menu.appendChild(menuItem('Message info', 'ⓘ', 'info'));
      menu.appendChild(menuItem('Delete for everyone', '🗑', 'delete', 'danger'));
    }

    menu.hidden = false;
    const r = anchor.getBoundingClientRect();
    const mw = menu.offsetWidth;
    const mh = menu.offsetHeight;
    let top = r.bottom + 8;
    if (top + mh > innerHeight - 8) top = Math.max(8, r.top - mh - 8);
    const left = Math.max(8, Math.min(mine ? r.right - mw : r.left, innerWidth - mw - 8));
    menu.style.top = `${top}px`;
    menu.style.left = `${left}px`;
    menu.querySelector('button')?.focus();
  }

  menu.addEventListener('click', async (e) => {
    const b = e.target.closest('button');
    if (!b || menuFor === null) return;
    const id = menuFor;
    closeMenu();
    if (b.dataset.react) {
      await post(`/chat/message/${id}/react/`, { emoji: b.dataset.react });
      return refresh();
    }
    switch (b.dataset.act) {
      case 'reply':
        return startReply(id);
      case 'copy':
        return copyText(id);
      case 'info':
        return openInfo(id);
      case 'delete':
        return removeMessage(id);
    }
  });

  /* ---------- clicks inside the log ---------- */
  log.addEventListener('click', async (e) => {
    const chip = e.target.closest('.wc-rx [data-react]');
    const node = e.target.closest('.wc-msg');
    if (!node) return;
    const id = Number(node.dataset.id);

    if (chip) {
      await post(`/chat/message/${id}/react/`, { emoji: chip.dataset.react });
      return refresh();
    }
    if (e.target.closest('.wc-status')) return openInfo(id);

    const act = e.target.closest('[data-act]');
    if (act?.dataset.act === 'reply') return startReply(id);
    if (act?.dataset.act === 'menu' || e.target.closest('.wc-bubble')) {
      return openMenu(id, node.querySelector('.wc-bubble'));
    }
  });

  log.addEventListener('scroll', closeMenu, { passive: true });

  document.addEventListener('click', (e) => {
    if (!menu.hidden && !menu.contains(e.target) && !e.target.closest('.wc-bubble, .wc-acts')) closeMenu();
  });

  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    closeMenu();
    info.hidden = true;
    emojiBox && (emojiBox.hidden = true);
  });

  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) refresh();
  });

  /* ---------- composer ---------- */
  function autoGrow() {
    input.style.height = 'auto';
    input.style.height = `${Math.min(input.scrollHeight, 140)}px`;
  }

  function typingPing() {
    const now = Date.now();
    if (now - lastPing < 2500) return;
    lastPing = now;
    post(`/chat/${CID}/typing/`).catch(() => {});
  }

  if (form) {
    input.addEventListener('input', () => {
      autoGrow();
      typingPing();
    });

    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        form.requestSubmit();
      }
    });

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const body = input.value.trim();
      if (!body || sending) return;
      sending = true;
      sendBtn.disabled = true;
      const payload = { body };
      if (replyTo) payload.reply_to = replyTo;
      try {
        const r = await post(`/chat/${CID}/send/`, payload);
        if (!r.ok) {
          toast(r.status === 429 ? 'Slow down a little, then send again.' : 'Message not sent. Try again.');
          return;
        }
        const m = await r.json();
        input.value = '';
        autoGrow();
        clearReply();
        emojiBox.hidden = true;
        emojiBtn.setAttribute('aria-expanded', 'false');
        appendMessage(m);
        scrollToBottom();
        activeUntil = Date.now() + 20000;
        schedule(FAST);
      } catch {
        toast('Connection problem. Your message was not sent.');
      } finally {
        sending = false;
        sendBtn.disabled = false;
        input.focus();
      }
    });

    $('wcReplyCancel').addEventListener('click', clearReply);

    EMOJI.forEach((e) => emojiBox.appendChild(el('button', '', e)));
    emojiBtn.addEventListener('click', () => {
      emojiBox.hidden = !emojiBox.hidden;
      emojiBtn.setAttribute('aria-expanded', String(!emojiBox.hidden));
    });
    emojiBox.addEventListener('click', (e) => {
      const b = e.target.closest('button');
      if (!b) return;
      const at = input.selectionStart ?? input.value.length;
      input.setRangeText(b.textContent, at, input.selectionEnd ?? at, 'end');
      input.focus();
      autoGrow();
    });
  }

  $('wcInfoClose').addEventListener('click', () => (info.hidden = true));
  $('wcBack')?.addEventListener('click', () => root.classList.remove('is-thread'));

  /* ---------- start ---------- */
  log.appendChild(hello);
  log.appendChild(typingEl);
  hello.hidden = INITIAL.length > 0;
  INITIAL.forEach(appendMessage);
  scrollToBottom();
  tick();
})();