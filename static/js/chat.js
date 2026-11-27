/* Chat over plain HTTP: send, poll every 2.5 s, replies, emoji, reactions, delete, typing, last seen.
   HTTP polling is used (not WebSockets) so the same code runs on Vercel and on a normal server. */
(() => {
  const data = document.getElementById('chatdata').dataset;
  const CID = +data.cid;
  const ME = +data.me;
  const REACTIONS = data.reactions.split(',');
  const EMOJI =
    '😀 😁 😂 🤣 😊 😍 😘 😎 🤔 😅 😢 😭 😡 👍 👎 👏 🙏 💪 🙌 🤝 ❤️ 💚 🔥 ✨ 🎉 ✅ ❌ ⚠️ ♻️ 🌍 📦 🚚 💰 📍 ⏰ 👋 🙂 😉 😴 🤗'.split(
      ' ',
    );
  const log = document.getElementById('log');
  const form = document.getElementById('f');
  const input = document.getElementById('body');
  const status = document.getElementById('peerStatus');
  const conn = document.getElementById('conn');
  const replyBar = document.getElementById('replyBar');
  const panel = document.getElementById('emojiPanel');
  const csrf = document.cookie.match(/csrftoken=([^;]+)/)?.[1] || window.CSRF || '';
  let after = 0;
  let replyTo = null;
  let lastTyping = 0;
  let baseStatus = status.textContent.trim();

  const post = (url, body = {}) =>
    fetch(url, {
      method: 'POST',
      headers: { 'X-CSRFToken': csrf, 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams(body),
      credentials: 'same-origin',
    });

  const scrollDown = () => (log.scrollTop = log.scrollHeight);
  const time = (iso) =>
    new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });

  /* ---------- drawing ---------- */
  function drawReactions(box, reactions, mine) {
    box.innerHTML = '';
    Object.entries(reactions).forEach(([e, n]) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'rxb' + (mine.includes(e) ? ' on' : '');
      b.dataset.e = e;
      b.textContent = `${e} ${n}`;
      box.appendChild(b);
    });
  }

  function draw(m) {
    const mine = m.uid === ME;
    const el = document.createElement('div');
    el.className = 'msg' + (mine ? ' me' : '') + (m.deleted ? ' gone' : '');
    el.dataset.id = m.id;
    el.dataset.mine = mine ? '1' : '0';
    if (m.reply) {
      const q = document.createElement('div');
      q.className = 'quote';
      const who = document.createElement('b');
      who.textContent = m.reply.name;
      const txt = document.createElement('span');
      txt.textContent = m.reply.body || 'Message deleted';
      q.append(who, txt);
      el.appendChild(q);
    }
    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    if (m.deleted) bubble.innerHTML = '<i>This message was deleted</i>';
    else bubble.textContent = m.body;
    const rx = document.createElement('div');
    rx.className = 'rx';
    drawReactions(rx, m.reactions, m.mine);
    const meta = document.createElement('div');
    meta.className = 'xs text-secondary meta';
    meta.innerHTML = `${time(m.at)}${mine ? ' · <span class="rd">' + (m.read ? 'Read' : 'Sent') + '</span>' : ''}`;
    el.append(bubble, rx, meta);
    log.appendChild(el);
    after = Math.max(after, m.id);
  }

  /* ---------- polling ---------- */
  let timer = null;
  const refresh = () => {
    clearTimeout(timer);
    poll();
  };

  async function poll() {
    try {
      const r = await fetch(`/chat/${CID}/poll/?after=${after}`, { credentials: 'same-origin' });
      if (!r.ok) throw new Error(r.status);
      const j = await r.json();
      const stick = log.scrollHeight - log.scrollTop - log.clientHeight < 80;
      const fresh = j.messages.filter((m) => !log.querySelector(`[data-id="${m.id}"]`));
      fresh.forEach(draw);
      if (fresh.some((m) => m.uid !== ME)) window.CA && CA.sound('message');
      if (fresh.length && stick) scrollDown();
      Object.entries(j.state).forEach(([id, s]) => {
        const el = log.querySelector(`[data-id="${id}"]`);
        if (!el) return;
        if (s.deleted && !el.classList.contains('gone')) {
          el.classList.add('gone');
          el.querySelector('.bubble').innerHTML = '<i>This message was deleted</i>';
        }
        const rd = el.querySelector('.rd');
        if (rd) rd.textContent = s.read ? 'Read' : 'Sent';
        drawReactions(el.querySelector('.rx'), s.reactions, s.mine);
      });
      status.textContent = j.peer.typing ? 'typing…' : j.peer.status || baseStatus;
      status.classList.toggle('text-success', j.peer.online && !j.peer.typing);
      conn.textContent = 'live';
    } catch (e) {
      conn.textContent = 'reconnecting…';
    }
    timer = setTimeout(poll, document.hidden ? 8000 : 2500);
  }

  /* ---------- sending ---------- */
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = input.value.trim();
    if (!body) return;
    input.value = '';
    panel.hidden = true;
    const payload = { body };
    if (replyTo) payload.reply_to = replyTo.id;
    clearReply();
    const r = await post(`/chat/${CID}/send/`, payload);
    if (r.ok) {
      draw(await r.json());
      scrollDown();
    } else {
      conn.textContent = r.status === 429 ? 'slow down' : 'not sent';
    }
  });

  input.addEventListener('input', () => {
    if (Date.now() - lastTyping > 2500) {
      lastTyping = Date.now();
      post(`/chat/${CID}/typing/`);
    }
  });

  /* ---------- reply, delete, react (small menu on each message) ---------- */
  function clearReply() {
    replyTo = null;
    replyBar.hidden = true;
  }
  document.getElementById('replyCancel').onclick = clearReply;

  const menu = document.createElement('div');
  menu.className = 'msg-menu';
  menu.hidden = true;
  document.body.appendChild(menu);
  let target = null;

  log.addEventListener('click', async (e) => {
    const chip = e.target.closest('.rxb');
    const el = e.target.closest('.msg');
    if (chip && el) {
      await post(`/chat/message/${el.dataset.id}/react/`, { emoji: chip.dataset.e });
      return refresh();
    }
    if (!el || el.classList.contains('gone')) return;
    target = el;
    const mine = el.dataset.mine === '1';
    menu.innerHTML =
      REACTIONS.map((r) => `<button type="button" data-react="${r}">${r}</button>`).join('') +
      '<button type="button" data-act="reply">Reply</button>' +
      (mine ? '<button type="button" data-act="delete" class="danger">Delete</button>' : '');
    const box = el.querySelector('.bubble').getBoundingClientRect();
    menu.style.top = `${window.scrollY + box.bottom + 6}px`;
    menu.style.left = `${Math.max(8, Math.min(window.scrollX + box.left, window.innerWidth - 300))}px`;
    menu.hidden = false;
    e.stopPropagation();
  });

  menu.addEventListener('click', async (e) => {
    const b = e.target.closest('button');
    if (!b || !target) return;
    const id = target.dataset.id;
    menu.hidden = true;
    if (b.dataset.react) await post(`/chat/message/${id}/react/`, { emoji: b.dataset.react });
    if (b.dataset.act === 'delete' && confirm('Delete this message for everyone?')) {
      await post(`/chat/message/${id}/delete/`);
    }
    if (b.dataset.react || b.dataset.act === 'delete') refresh();
    if (b.dataset.act === 'reply') {
      replyTo = { id };
      document.getElementById('replyName').textContent =
        target.dataset.mine === '1'
          ? 'yourself'
          : status.parentElement.querySelector('b').textContent;
      document.getElementById('replyText').textContent = target
        .querySelector('.bubble')
        .textContent.slice(0, 80);
      replyBar.hidden = false;
      input.focus();
    }
  });
  document.addEventListener('click', () => (menu.hidden = true));

  /* ---------- emoji picker ---------- */
  panel.innerHTML = EMOJI.map((e) => `<button type="button">${e}</button>`).join('');
  document.getElementById('emojiBtn').onclick = () => (panel.hidden = !panel.hidden);
  panel.addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    input.value += b.textContent;
    input.focus();
  });

  scrollDown();
  log.querySelectorAll('.msg').forEach((m) => (after = Math.max(after, +m.dataset.id)));
  poll();
})();
