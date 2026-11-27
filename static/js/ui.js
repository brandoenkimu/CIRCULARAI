/* CircularAI UI kit: icons, logo, 3D-style tiles, orb, charts (shared with the static prototype) */
const CA = (window.CA = window.CA || {});
const $ = (s, r = document) => r.querySelector(s),
  $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) =>
  String(s ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const IC = {
  home: 'M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10',
  store: 'M3 9l1-5h16l1 5M4 9v11h16V9M9 20v-6h6v6',
  scan: 'M4 8V5a1 1 0 011-1h3M16 4h3a1 1 0 011 1v3M20 16v3a1 1 0 01-1 1h-3M8 20H5a1 1 0 01-1-1v-3M4 12h16',
  book: 'M4 5a2 2 0 012-2h13v16H6a2 2 0 00-2 2zM4 19a2 2 0 012-2h13',
  leaf: 'M5 19C5 9 11 4 20 4c0 9-5 15-15 15zM5 19l8-8',
  help: 'M12 17h.01M9.1 9a3 3 0 115.8 1c-.6 1.2-2.2 1.6-2.9 2.6',
  bell: 'M6 8a6 6 0 1112 0c0 7 3 8 3 8H3s3-1 3-8M10 20a2 2 0 004 0',
  user: 'M12 12a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0',
  lock: 'M6 11h12v10H6zM8 11V7a4 4 0 118 0v4',
  mail: 'M3 6h18v12H3zM3 7l9 7 9-7',
  eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 100-6 3 3 0 000 6z',
  eyeoff:
    'M3 3l18 18M10.6 6.1A9.8 9.8 0 0112 6c6 0 10 6 10 6a17 17 0 01-3.2 3.8M6.5 6.8C3.6 8.6 2 12 2 12s4 7 10 7c1.6 0 3-.4 4.3-1',
  chat: 'M21 12a8 8 0 01-11.6 7.1L3 21l1.9-5.4A8 8 0 1121 12z',
  chart: 'M4 20V8M10 20V4M16 20v-9M22 20H2',
  truck:
    'M2 6h11v10H2zM13 10h4l3 3v3h-7M6 19a2 2 0 100-4 2 2 0 000 4zM17 19a2 2 0 100-4 2 2 0 000 4z',
  box: 'M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4M12 11v10',
  db: 'M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6',
  shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z',
  alert:
    'M12 9v4M12 17h.01M10.3 3.9L2.4 18a2 2 0 001.7 3h15.8a2 2 0 001.7-3L13.7 3.9a2 2 0 00-3.4 0z',
  list: 'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01',
  brain:
    'M9 4a3 3 0 00-3 3 3 3 0 00-2 5 3 3 0 002 5 3 3 0 006 0V7a3 3 0 00-3-3zM15 4a3 3 0 013 3 3 3 0 012 5 3 3 0 01-2 5 3 3 0 01-6 0',
  users: 'M16 11a3 3 0 100-6M9 11a4 4 0 100-8 4 4 0 000 8zM2 21a7 7 0 0114 0M17 14a6 6 0 015 6',
  settings:
    'M12 15a3 3 0 100-6 3 3 0 000 6zM19 12l2 1-2 3-2-1a7 7 0 01-2 1l-.5 2h-3L11 16a7 7 0 01-2-1l-2 1-2-3 2-1V10L5 9l2-3 2 1a7 7 0 012-1l.5-2h3L15 6a7 7 0 012 1l2-1 2 3-2 1z',
  pulse: 'M3 12h4l3-8 4 16 3-8h4',
  route:
    'M6 19a2 2 0 100-4 2 2 0 000 4zM18 9a2 2 0 100-4 2 2 0 000 4zM8 17h6a4 4 0 000-8h-4a3 3 0 010-6h6',
  check: 'M5 12l5 5 9-10',
  plus: 'M12 5v14M5 12h14',
  send: 'M22 2L11 13M22 2l-7 20-4-9-9-4z',
  sun: 'M12 17a5 5 0 100-10 5 5 0 000 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4',
  palette:
    'M12 3a9 9 0 100 18c1.5 0 2-1 1.5-2s0-2 1.5-2h2a3 3 0 003-3c0-5-4-11-8-11zM7.5 11h.01M10 7h.01M15 7h.01',
  vol: 'M11 5L6 9H2v6h4l5 4zM15.5 8.5a5 5 0 010 7M19 5a10 10 0 010 14',
  mute: 'M11 5L6 9H2v6h4l5 4zM22 9l-6 6M16 9l6 6',
  menu: 'M3 6h18M3 12h18M3 18h18',
  out: 'M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4M16 17l5-5-5-5M21 12H9',
  globe: 'M12 21a9 9 0 100-18 9 9 0 000 18zM3 12h18M12 3a14 14 0 010 18M12 3a14 14 0 000 18',
  google:
    'M21 12.2c0-.7-.1-1.3-.2-1.9H12v3.6h5a4.3 4.3 0 01-1.9 2.8v2.3h3c1.8-1.6 2.9-4 2.9-6.8zM12 21c2.6 0 4.7-.9 6.3-2.3l-3-2.3c-.8.6-1.9.9-3.3.9-2.5 0-4.7-1.7-5.4-4H3.5v2.4A9 9 0 0012 21zM6.6 13.3a5.4 5.4 0 010-3.4V7.5H3.5a9 9 0 000 8.2zM12 6.6c1.4 0 2.7.5 3.7 1.4l2.8-2.8A9 9 0 003.5 7.5l3.1 2.4c.7-2.300 2.9-3.300 5.400-3.300z',
  x: 'M6 6l12 12M18 6L6 18',
  cloud: 'M7 18a4 4 0 010-8 6 6 0 0111.5 1.5A3.5 3.5 0 0118 18z',
  zap: 'M13 2L3 14h8l-1 8 10-12h-8z',
  map: 'M9 4L3 6v14l6-2 6 2 6-2V4l-6 2zM9 4v14M15 6v14',
  cpu: 'M7 7h10v10H7zM9 1v3M15 1v3M9 20v3M15 20v3M1 9h3M1 15h3M20 9h3M20 15h3',
  trend: 'M3 17l6-6 4 4 8-8M15 7h6v6',
  recycle: 'M7 19H4l3-5M7 19l-3-5M17 5h3l-3 5M12 3l3 5M9 21H5.5M14.500 21H18l-1.500-2.500',
  star: 'M12 2l3 7 7 .6-5.300 4.700L18.200 22 12 18l-6.200 4 1.500-7.700L2 9.600 9 9z',
  phone: 'M5 4h4l2 5-2.500 1.500a11 11 0 005 5L15 13l5 2v4a2 2 0 01-2 2A16 16 0 013 6a2 2 0 012-2z',
};
const ic = (n, c = '') =>
  `<svg class="ico ${c}" viewBox="0 0 24 24" aria-hidden="true"><path d="${IC[n] || IC.help}"/></svg>`;
let _lg = 0;
function logo(animated = true, id = 'l' + ++_lg) {
  const arc = 'M16.77 44.27 A46 46 0 0 1 103.23 44.27',
    head = '106.65,53.67 110.75,41.53 95.71,47.01';
  return `<svg viewBox="0 0 120 120" role="img" aria-label="CircularAI logo"><defs><linearGradient id="${id}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="var(--a1)"/><stop offset="1" stop-color="var(--a2)"/></linearGradient></defs>
<g ${animated ? `style="transform-origin:60px 60px;animation:spin 18s linear infinite"` : ''}><g fill="none" stroke="url(#${id})" stroke-width="8" stroke-linecap="round"><path d="${arc}"/><path d="${arc}" transform="rotate(180 60 60)"/></g><g fill="url(#${id})"><polygon points="${head}"/><polygon points="${head}" transform="rotate(180 60 60)"/></g></g>
<path d="M42 80 C36 55 52 34 82 33 C84 62 68 82 42 80Z" fill="url(#${id})"/>
<g stroke="var(--logo-cut)" stroke-width="2.4" stroke-linecap="round" fill="none"><path d="M42 80 L74 40"/><path d="M52 68 L52 56M60 58 L72 58M66 50 L66 44"/></g>
<g fill="var(--logo-cut)"><circle cx="52" cy="55" r="2.6" ${animated ? 'class="pls"' : ''}/><circle cx="73.500" cy="58" r="2.6" ${animated ? 'class="pls"' : ''}/><circle cx="66" cy="43" r="2.6" ${animated ? 'class="pls"' : ''}/></g></svg>`;
}

const fmt = (n) => Math.round(n).toLocaleString('en-KE'),
  f1 = (n) => (Math.round(n * 10) / 10).toLocaleString('en-KE');
let _seed = 7;
const rnd = () => {
  _seed = (_seed * 1664525 + 1013904223) % 4294967296;
  return _seed / 4294967296;
};
CA.S = {};
let _g3 = 0;
/* ---- Glossy 3D-style tile icons ---- */
CA.icon3d = (kind, size = 96) => {
  const id = 'i3' + ++_g3;
  const objs = {
    bottle: `<g transform="translate(48 50)"><rect x="-12" y="-6" width="24" height="42" rx="9" fill="#fff" opacity=".95"/><rect x="-6" y="-22" width="12" height="18" rx="4" fill="#fff" opacity=".9"/><rect x="-6" y="-26" width="12" height="6" rx="2" fill="#0003"/><rect x="-12" y="8" width="24" height="12" fill="#0002"/><path d="M-7 -2v30" stroke="#fff" stroke-width="3" opacity=".55" stroke-linecap="round"/></g>`,
    chart: `<g transform="translate(48 52)"><rect x="-26" y="2" width="10" height="22" rx="3" fill="#fff" opacity=".7"/><rect x="-10" y="-8" width="10" height="32" rx="3" fill="#fff" opacity=".85"/><rect x="6" y="-20" width="10" height="44" rx="3" fill="#fff"/><path d="M-28 -6 L-8 -22 L6 -10 L26 -34" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/><path d="M14 -36 H28 V-22" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></g>`,
    eye: `<g transform="translate(48 48)"><path d="M-30 0 Q0 -26 30 0 Q0 26 -30 0Z" fill="#fff"/><circle r="13" fill="var(--a2)"/><circle r="6" fill="#0b1630"/><circle cx="-4" cy="-4" r="3" fill="#fff"/></g>`,
    truck: `<g transform="translate(48 52)"><rect x="-30" y="-20" width="36" height="26" rx="4" fill="#fff"/><path d="M6 -12h14l10 12v6H6z" fill="#fff" opacity=".85"/><circle cx="-16" cy="10" r="7" fill="#0b1630"/><circle cx="-16" cy="10" r="3" fill="#fff"/><circle cx="18" cy="10" r="7" fill="#0b1630"/><circle cx="18" cy="10" r="3" fill="#fff"/></g>`,
    shield: `<g transform="translate(48 48)"><path d="M0 -30 L26 -20 V0 C26 18 12 28 0 32 C-12 28 -26 18 -26 0 V-20Z" fill="#fff"/><path d="M-11 0 l8 9 l15 -18" fill="none" stroke="var(--a2)" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/></g>`,
    leaf: `<g transform="translate(48 48)"><path d="M-26 26 C-30 -8 -6 -28 28 -28 C28 8 8 30 -26 26Z" fill="#fff"/><path d="M-26 26 L12 -10" stroke="var(--a2)" stroke-width="4" stroke-linecap="round"/></g>`,
    bin: `<g transform="translate(48 50)"><path d="M-22 -14 H22 L18 28 H-18Z" fill="#fff"/><rect x="-26" y="-24" width="52" height="9" rx="3" fill="#fff" opacity=".9"/><rect x="-6" y="-30" width="12" height="7" rx="2" fill="#fff" opacity=".8"/><path d="M-8 -6v26M0 -6v26M8 -6v26" stroke="var(--a2)" stroke-width="3" stroke-linecap="round"/></g>`,
  };
  return `<svg class="i3d" width="${size}" height="${size}" viewBox="0 0 96 96" aria-hidden="true"><defs><linearGradient id="${id}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="var(--b2)"/><stop offset="1" stop-color="var(--b1)"/></linearGradient><radialGradient id="${id}h" cx=".3" cy=".18" r=".7"><stop offset="0" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient><filter id="${id}s"><feDropShadow dx="0" dy="6" stdDeviation="5" flood-color="#000" flood-opacity=".35"/></filter></defs><rect x="6" y="6" width="84" height="84" rx="26" fill="url(#${id})" filter="url(#${id}s)"/><rect x="6" y="6" width="84" height="84" rx="26" fill="url(#${id}h)"/><rect x="7" y="7" width="82" height="82" rx="25" fill="none" stroke="#fff" stroke-opacity=".35"/>${objs[kind] || objs.leaf}</svg>`;
};

/* ---- Particle orb: Fibonacci sphere with fibres from a focal point ---- */
CA.orb = (cv, state = 'running') => {
  if (!cv || cv._orb) return;
  cv._orb = 1;
  const x = cv.getContext('2d');
  const dpr = Math.min(2, devicePixelRatio || 1);
  const N = state === 'idle' ? 260 : 700;
  const P = [];
  const ga = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < N; i++) {
    const y = 1 - (i / (N - 1)) * 2,
      r = Math.sqrt(1 - y * y),
      t = i * ga;
    P.push([Math.cos(t) * r, y, Math.sin(t) * r, Math.random()]);
  }
  let w = 0,
    h = 0,
    vis = true,
    raf;
  const rs = () => {
    const b = cv.getBoundingClientRect();
    w = b.width;
    h = b.height;
    cv.width = w * dpr;
    cv.height = h * dpr;
    x.setTransform(dpr, 0, 0, dpr, 0, 0);
  };
  rs();
  addEventListener('resize', rs);
  const io =
    'IntersectionObserver' in window
      ? new IntersectionObserver((e) => {
          vis = e[0].isIntersecting;
          if (vis) loop();
        })
      : null;
  io && io.observe(cv);
  const rm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let a = 0;
  const col = () =>
    getComputedStyle(document.documentElement).getPropertyValue('--a1').trim() || '#17c3b2';
  const loop = () => {
    if (!vis || !cv.isConnected) return;
    a += state === 'idle' ? 0.0035 : state === 'failed' ? 0.012 : 0.007;
    const R = Math.min(w, h) * 0.38,
      cx = w * 0.52,
      cy = h * 0.5,
      c = state === 'failed' ? '#ef4444' : col();
    x.clearRect(0, 0, w, h);
    const fx = cx - R * 0.62,
      fy = cy + R * 0.12;
    const ca = Math.cos(a),
      sa = Math.sin(a);
    const pts = P.map((p) => {
      const X = p[0] * ca + p[2] * sa,
        Z = -p[0] * sa + p[2] * ca;
      const j = state === 'failed' ? (Math.random() - 0.5) * 0.08 : 0;
      return [cx + (X + j) * R, cy + (p[1] + j) * R, Z, p[3]];
    });
    x.lineWidth = 0.5;
    pts.forEach((p, i) => {
      if (i % 3 || p[2] < -0.2) return;
      x.strokeStyle = c;
      x.globalAlpha = 0.1 + (0.18 * (p[2] + 1)) / 2;
      x.beginPath();
      x.moveTo(fx, fy);
      x.lineTo(p[0], p[1]);
      x.stroke();
    });
    pts.forEach((p) => {
      const d = (p[2] + 1) / 2;
      x.globalAlpha = 0.25 + 0.75 * d;
      x.fillStyle = p[3] > 0.82 ? c : '#fff';
      x.beginPath();
      x.arc(p[0], p[1], 0.5 + d * 1.1 * (p[3] > 0.82 ? 1.4 : 1), 0, 6.283);
      x.fill();
    });
    x.globalAlpha = 1;
    const g = x.createRadialGradient(fx, fy, 0, fx, fy, R * 0.35);
    g.addColorStop(0, c);
    g.addColorStop(1, 'transparent');
    x.globalAlpha = 0.55;
    x.fillStyle = g;
    x.fillRect(fx - R, fy - R, R * 2, R * 2);
    x.globalAlpha = 1;
    if (!rm) raf = requestAnimationFrame(loop);
  };
  loop();
};

/* ---- Step chart with hover marker ---- */
CA.stepChart = (vals, labels, h = 150) => {
  const w = 760,
    p = 8,
    mx = Math.max(...vals, 1),
    n = vals.length,
    bw = (w - 2 * p) / n;
  let d = '',
    pts = [];
  vals.forEach((v, i) => {
    const y = h - 26 - (v / mx) * (h - 50),
      x0 = p + i * bw;
    d += (i ? `L${x0} ${y}` : `M${x0} ${y}`) + `L${x0 + bw} ${y}`;
    pts.push([x0 + bw / 2, y, v, labels[i]]);
  });
  const grid =
    [...Array(8).keys()]
      .map(
        (i) =>
          `<line class="axis" x1="${p + (i * (w - 2 * p)) / 7}" x2="${p + (i * (w - 2 * p)) / 7}" y1="6" y2="${h - 26}"/>`,
      )
      .join('') +
    [0, 1, 2, 3]
      .map(
        (i) =>
          `<line class="axis" x1="${p}" x2="${w - p}" y1="${6 + (i * (h - 32)) / 3}" y2="${6 + (i * (h - 32)) / 3}"/>`,
      )
      .join('');
  const id = 'sc' + ++_g3;
  setTimeout(() => {
    const s = document.getElementById(id);
    if (!s) return;
    const m = s.querySelector('.mk'),
      t = s.querySelector('.tp'),
      tt = s.querySelector('.tt'),
      ln = s.querySelector('.ml');
    s.addEventListener('pointermove', (e) => {
      const r = s.getBoundingClientRect(),
        X = ((e.clientX - r.left) / r.width) * w;
      let b = pts[0];
      pts.forEach((q) => {
        if (Math.abs(q[0] - X) < Math.abs(b[0] - X)) b = q;
      });
      m.setAttribute('cx', b[0]);
      m.setAttribute('cy', b[1]);
      ln.setAttribute('x1', b[0]);
      ln.setAttribute('x2', b[0]);
      ln.setAttribute('y1', b[1]);
      t.setAttribute('x', b[0]);
      t.setAttribute('y', b[1] - 12);
      tt.textContent = b[2];
      s.classList.add('hv');
    });
  }, 0);
  return `<svg id="${id}" class="step-chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="Usage chart">${grid}<path d="${d}" fill="none" stroke="var(--fg)" stroke-opacity=".7" stroke-width="1.6"/><line class="ml" x1="0" x2="0" y1="0" y2="${h - 26}" stroke="var(--a1)" stroke-dasharray="2 3"/><circle class="mk" r="4" cx="${pts[0][0]}" cy="${pts[0][1]}" fill="#e8f56b"/><g class="tp"><text class="tt" text-anchor="middle" style="fill:#e8f56b;font-family:var(--fm);font-size:11px">${pts[0][2]}</text></g>${pts.map((q) => `<text x="${q[0]}" y="${h - 8}" text-anchor="middle" style="font-family:var(--fm);font-size:10px">${esc(q[3])}</text>`).join('')}</svg>`;
};

/* ---- Radial tick gauge ---- */
CA.gauge = (pct, size = 56) => {
  const n = 36,
    r1 = 22,
    r2 = 27;
  let t = '';
  for (let i = 0; i < n; i++) {
    const a = (i / n) * Math.PI * 2 - Math.PI / 2,
      on = i / n <= pct / 100;
    t += `<line x1="${30 + Math.cos(a) * r1}" y1="${30 + Math.sin(a) * r1}" x2="${30 + Math.cos(a) * r2}" y2="${30 + Math.sin(a) * r2}" stroke="${on ? (pct < 70 ? 'var(--warn)' : 'var(--a1)') : 'var(--line)'}" stroke-width="1.6" stroke-linecap="round"/>`;
  }
  return `<svg width="${size}" height="${size}" viewBox="0 0 60 60" aria-label="${pct}%">${t}<text x="30" y="33" text-anchor="middle" style="fill:var(--fg);font-size:10px;font-weight:600;font-family:var(--fm)">${pct}%</text></svg>`;
};
/* ---- Trace timeline ---- */
CA.trace = (ev) =>
  `<div class="trace">${ev.map((e) => `<div class="tr-row ${e.k || ''}"><span class="tr-t">${e.t}</span><span class="tr-dot"></span><span class="tr-x">${esc(e.x)}</span></div>`).join('')}</div>`;
CA.wave = () =>
  `<span class="wave">${[...Array(28).keys()].map((i) => `<i style="animation-delay:${(i * 0.07).toFixed(2)}s"></i>`).join('')}</span>`;
CA.tag = (s) =>
  `<span class="stag ${s}">${{ running: 'RUNNING', idle: 'IDLED', failed: 'FAILED' }[s]}</span>`;
/* mount orbs found in the DOM after a render */
CA.mountOrbs = () => $$('canvas[data-orb]').forEach((c) => CA.orb(c, c.dataset.orb));

/* Applies values that templates pass as data attributes (keeps template tags out of inline CSS) */
(() => {
  const run = () => {
    document.querySelectorAll('[data-w]').forEach((e) => (e.style.width = e.dataset.w + '%'));
    document.querySelectorAll('[data-wp]').forEach((e) => (e.style.width = e.dataset.wp));
    document.querySelectorAll('[data-h]').forEach((e) => (e.style.height = e.dataset.h + '%'));
    document.querySelectorAll('[data-bg]').forEach((e) => (e.style.background = e.dataset.bg));
    document
      .querySelectorAll('[data-hv]')
      .forEach((e) => e.style.setProperty('--h', e.dataset.hv + '%'));
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', run);
  else run();
})();
