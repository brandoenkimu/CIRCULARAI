/* CircularAI app shell: theme picker, toasts, sounds, live notifications (WebSocket), 3D tiles. */
(() => {
  const SKINS = [
    ['navy', 'Navy Blue', '#0e1a38'],
    ['midnight', 'Midnight Black', '#030406'],
    ['emerald', 'Emerald Green', '#0b2219'],
    ['purple', 'Royal Purple', '#18123a'],
    ['crimson', 'Crimson Red', '#26101a'],
    ['carbon', 'Carbon Gray', '#21252d'],
    ['white', 'Pure White', '#ffffff'],
  ];
  const ACCS = [
    ['gold', '#e0a82e'],
    ['blue', '#2f8cff'],
    ['green', '#19b97f'],
    ['purple', '#a855f7'],
    ['red', '#e5484d'],
    ['teal', '#17c3b2'],
    ['orange', '#f97316'],
    ['pink', '#ec4899'],
  ];
  const get = (k, d) => {
    try {
      return localStorage.getItem(k) || d;
    } catch {
      return d;
    }
  };
  const set = (k, v) => {
    try {
      localStorage.setItem(k, v);
    } catch {}
  };
  const root = document.documentElement;
  function applyTheme() {
    const s = get('ca.skin', 'navy'),
      a = get('ca.accent', 'teal');
    root.dataset.skin = s;
    root.dataset.accent = a;
    root.dataset.bsTheme = s === 'white' ? 'light' : 'dark';
  }
  applyTheme();

  /* theme menu */
  function drawMenu() {
    const m = $('#themeMenu');
    if (!m) return;
    const s = get('ca.skin', 'navy'),
      a = get('ca.accent', 'teal');
    m.innerHTML = `<div class="xs text-secondary mb-1">Theme</div><div class="tp-list mb-3">${SKINS.map((x) => `<button type="button" data-skin="${x[0]}" class="${s === x[0] ? 'on' : ''}"><i style="background:${x[2]}"></i>${x[1]}${ic('check', 'chk')}</button>`).join('')}</div><div class="xs text-secondary mb-2">Accent</div><div class="tp-acc">${ACCS.map((x) => `<button type="button" style="--c1:${x[1]}" data-accent="${x[0]}" class="${a === x[0] ? 'on' : ''}" aria-label="${x[0]} accent">${ic('check')}</button>`).join('')}</div>`;
  }
  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-skin],[data-accent]');
    if (!b) return;
    if (b.dataset.skin) set('ca.skin', b.dataset.skin);
    if (b.dataset.accent) set('ca.accent', b.dataset.accent);
    applyTheme();
    drawMenu();
  });

  /* sounds (WebAudio, off when the user mutes) */
  let ctx;
  CA.sound = (kind) => {
    if (get('ca.mute', '0') === '1') return;
    try {
      ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
      const t = ctx.currentTime,
        tones = {
          message: [660, 880],
          alert: [520, 390, 520],
          success: [523, 659, 784],
          error: [220, 180],
        }[kind] || [600];
      tones.forEach((f, i) => {
        const o = ctx.createOscillator(),
          g = ctx.createGain();
        o.frequency.value = f;
        o.type = 'sine';
        g.gain.setValueAtTime(0.0001, t + i * 0.11);
        g.gain.exponentialRampToValueAtTime(0.12, t + i * 0.11 + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, t + i * 0.11 + 0.18);
        o.connect(g).connect(ctx.destination);
        o.start(t + i * 0.11);
        o.stop(t + i * 0.11 + 0.2);
      });
    } catch {}
  };
  CA.toast = (title, body = '', kind = 'ok', url = '') => {
    let w = $('.toast-wrap');
    if (!w) {
      w = document.createElement('div');
      w.className = 'toast-wrap';
      document.body.appendChild(w);
    }
    const t = document.createElement(url ? 'a' : 'div');
    t.className = 'ca-toast ' + kind;
    if (url) t.href = url;
    t.innerHTML = `<div><b>${esc(title)}</b><div class="xs text-secondary">${esc(body)}</div></div>`;
    w.appendChild(t);
    setTimeout(() => t.remove(), 5200);
  };

  document.addEventListener('DOMContentLoaded', () => {
    drawMenu();
    $$('[data-logo]').forEach((e) => (e.innerHTML = logo(true)));
    $$('[data-i3]').forEach((e) => (e.innerHTML = CA.icon3d(e.dataset.i3, +e.dataset.s || 80)));
    CA.mountOrbs && CA.mountOrbs();
    const mute = $('#muteBtn');
    if (mute) {
      const d = () => (mute.innerHTML = ic(get('ca.mute', '0') === '1' ? 'mute' : 'pulse'));
      d();
      mute.onclick = () => {
        set('ca.mute', get('ca.mute', '0') === '1' ? '0' : '1');
        d();
      };
    }
    /* live notifications for any signed-in page.
       WebSocket when the server supports it; otherwise (e.g. Vercel) poll the unread counter. */
    if (document.body.dataset.auth === '1') {
      let failures = 0;
      const badge = (n) => {
        const b = $('#noteBadge');
        if (!b) return;
        b.textContent = n;
        b.hidden = !n;
      };
      const poll = async () => {
        try {
          const r = await fetch('/api/unread/', { credentials: 'same-origin' });
          if (r.ok) badge((await r.json()).n);
        } catch (e) {
          /* offline: try again later */
        }
        setTimeout(poll, document.hidden ? 60000 : 20000);
      };
      const open = () => {
        const ws = new WebSocket(
          (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws/me/',
        );
        window._me = ws;
        ws.onopen = () => (failures = 0);
        ws.onmessage = (ev) => {
          const d = JSON.parse(ev.data);
          if (d.type === 'message' && location.pathname.startsWith(d.url)) return;
          CA.sound(d.type === 'message' ? 'message' : 'alert');
          CA.toast(d.title, d.body, 'ok', d.url);
          const b = $('#noteBadge');
          badge((+(b && b.textContent) || 0) + 1);
        };
        ws.onclose = () => {
          failures += 1;
          if (failures >= 3) return poll(); // no WebSocket support here: fall back to polling
          setTimeout(open, 2000 * failures);
        };
      };
      open();
    }
    document.addEventListener('submit', (e) => {
      const b = e.target.querySelector('button[type=submit].go,button[type=submit].btn-accent');
      if (b && e.target.checkValidity()) b.classList.add('loading');
    });
  });
})();
