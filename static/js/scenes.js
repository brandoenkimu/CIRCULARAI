/* =====================================================================
   CircularAI scenes (assets/js/scenes.js)
   Hand-built SVG illustrations + animations used on the landing page:
   1. Conveyor "detection" hero  2. Field-story carousel (4 scenes)
   3. Material loop diagram      4. Scroll reveal + card spotlight
   Real photographs: add file paths to CA.PHOTOS (one per slide, in order)
   and they are shown over the illustration automatically.
   ===================================================================== */
CA.PHOTOS = (() => {
  try {
    return JSON.parse(document.getElementById('fieldPhotos').dataset.json);
  } catch (e) {
    return [];
  }
})(); /* e.g. ['assets/img/sort.jpg','assets/img/collect.jpg','assets/img/plant.jpg','assets/img/reborn.jpg'] */
const svg = (vb, inner, cls = '') =>
  `<svg class="scene ${cls}" viewBox="${vb}" preserveAspectRatio="xMidYMax slice" role="img" aria-hidden="true">${inner}</svg>`;
const hills = (c, o, y, amp) =>
  `<path d="M0 ${y} C 150 ${y - amp} 300 ${y + amp * 0.6} 450 ${y - amp * 0.4} S 700 ${y - amp} 800 ${y} V500 H0Z" fill="${c}" opacity="${o}"/>`;
const stars = (n) => {
  _seed = 21;
  let s = '';
  for (let i = 0; i < n; i++)
    s += `<circle class="twk" cx="${rnd() * 800}" cy="${rnd() * 220}" r="${0.6 + rnd() * 1.4}" fill="#fff" style="animation-delay:${rnd() * 3}s"/>`;
  return s;
};
const house = (x, y, w, h, c, lit) =>
  `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${c}"/><path d="M${x - 6} ${y} L${x + w / 2} ${y - 26} L${x + w + 6} ${y}Z" fill="#1a1f2e"/>${[0, 1].map((i) => `<rect x="${x + 10 + i * (w / 2 - 4)}" y="${y + 14}" width="12" height="14" fill="${lit ? '#ffd88a' : '#2b3350'}"/>`).join('')}`;
const bin = (x, c, l) =>
  `<g transform="translate(${x} 372)"><path d="M0 0h70l-6 80H6Z" fill="${c}"/><rect x="-4" y="-10" width="78" height="14" rx="3" fill="${c}" style="filter:brightness(1.2)"/><text x="35" y="46" text-anchor="middle" style="fill:#fff;font-size:11px;font-weight:700">${l}</text></g>`;
const bottle = (x, d) =>
  `<g class="drop" style="animation-delay:${d}s"><g transform="translate(${x} 250)"><rect x="-6" y="0" width="12" height="30" rx="4" fill="#9fe3ff" opacity=".92"/><rect x="-3" y="-7" width="6" height="8" rx="1.5" fill="#2b6cff"/></g></g>`;
const truck = (y) =>
  `<g class="trk" transform="translate(0 ${y})"><rect x="0" y="-52" width="108" height="48" rx="5" fill="#f2c14e"/><path d="M108 -40h30l16 20v16h-46z" fill="#e5a82f"/><rect x="120" y="-34" width="16" height="12" fill="#bfe6f5"/><rect x="10" y="-44" width="86" height="8" rx="2" fill="#fff" opacity=".35"/>${[24, 128].map((cx) => `<g transform="translate(${cx} 0)"><circle r="13" fill="#111827"/><g class="wh"><circle r="6" fill="#9ca3af"/><rect x="-1" y="-6" width="2" height="12" fill="#111827"/><rect x="-6" y="-1" width="12" height="2" fill="#111827"/></g></g>`).join('')}</g>`;
CA.SCENES = [
  {
    k: 'Sort at source',
    t: 'Households and businesses separate material and scan what they cannot name.',
    v: 'dawn',
    s: () =>
      svg(
        '0 0 800 500',
        `<defs><linearGradient id="s1" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1b2a5e"/><stop offset=".6" stop-color="#d9826a"/><stop offset="1" stop-color="#f3b979"/></linearGradient><radialGradient id="g1"><stop offset="0" stop-color="#ffe3a8"/><stop offset="1" stop-color="#ffe3a8" stop-opacity="0"/></radialGradient></defs><rect width="800" height="500" fill="url(#s1)"/>${stars(26)}<circle cx="600" cy="250" r="140" fill="url(#g1)"/><circle cx="600" cy="250" r="46" fill="#ffe9bd"/>${hills('#5b4a6e', 0.8, 300, 40)}${hills('#2f3a5a', 0.95, 350, 30)}${house(80, 300, 110, 80, '#c9b8a6', 1)}${house(230, 310, 90, 70, '#b7a894', 0)}${house(540, 300, 120, 80, '#c9b8a6', 1)}<rect y="440" width="800" height="60" fill="#1f2a3d"/>${bottle(205, 0)}${bottle(345, 1.4)}${bottle(485, 2.6)}${bin(170, '#2b6cff', 'PET')}${bin(310, '#22a06b', 'GLASS')}${bin(450, '#e0a43a', 'PAPER')}`,
        'kb',
      ),
  },
  {
    k: 'Collect on the best route',
    t: 'Collectors accept jobs and follow a tour that avoids backtracking.',
    v: 'noon',
    s: () =>
      svg(
        '0 0 800 500',
        `<defs><linearGradient id="s2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0e3b4f"/><stop offset="1" stop-color="#8fd8cf"/></linearGradient></defs><rect width="800" height="500" fill="url(#s2)"/><circle cx="130" cy="110" r="38" fill="#fff6cf"/>${hills('#2c6b66', 0.9, 310, 50)}${hills('#1d4f50', 1, 350, 30)}${[60, 150, 260, 420, 520, 650].map((x, i) => `<rect x="${x}" y="${230 - (i % 3) * 28}" width="${46 + (i % 2) * 20}" height="${120 + (i % 3) * 28}" fill="#15393f" opacity=".9"/>`).join('')}<path class="route" d="M40 150 C 200 60 330 200 470 110 S 700 130 770 70" fill="none" stroke="#fff" stroke-width="3" stroke-dasharray="4 9" stroke-linecap="round"/>${[
          [40, 150],
          [300, 150],
          [470, 110],
          [770, 70],
        ]
          .map(
            (p, i) =>
              `<g transform="translate(${p[0]} ${p[1]})"><circle class="pin" r="9" fill="#f2c14e" style="animation-delay:${i * 0.5}s"/><circle r="4" fill="#0e3b4f"/></g>`,
          )
          .join(
            '',
          )}<rect y="392" width="800" height="108" fill="#222b36"/><line class="road" x1="0" y1="458" x2="800" y2="458" stroke="#f3e9c8" stroke-width="4" stroke-dasharray="26 22"/>${truck(446)}`,
        'kb',
      ),
  },
  {
    k: 'Recover at the plant',
    t: 'Sorted material is graded, baled and weighed, and the recovery estimate is checked against the scale.',
    v: 'dusk',
    s: () =>
      svg(
        '0 0 800 500',
        `<defs><linearGradient id="s3" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#20324a"/><stop offset="1" stop-color="#e08a55"/></linearGradient></defs><rect width="800" height="500" fill="url(#s3)"/>${hills('#3a4560', 0.85, 320, 40)}<rect x="130" y="210" width="360" height="170" fill="#2a3446"/><rect x="130" y="190" width="360" height="24" fill="#1d2433"/>${[0, 1, 2, 3, 4].map((i) => `<rect x="${150 + i * 66}" y="240" width="40" height="28" fill="#ffd88a" opacity=".85"/>`).join('')}<rect x="520" y="130" width="46" height="250" fill="#323c52"/>${[0, 1, 2, 3].map((i) => `<circle class="smoke" cx="543" cy="125" r="${14 + i * 3}" fill="#d8dee8" style="animation-delay:${i * 1.1}s"/>`).join('')}<g transform="translate(310 150)"><g class="gear"><circle r="26" fill="none" stroke="#f2c14e" stroke-width="8" stroke-dasharray="9 7"/><circle r="9" fill="#f2c14e"/></g></g><rect y="380" width="800" height="120" fill="#1b2230"/><rect x="60" y="388" width="420" height="12" rx="6" fill="#0f141d"/><line class="belt" x1="66" y1="394" x2="474" y2="394" stroke="#f2c14e" stroke-width="3" stroke-dasharray="10 14"/>${[
          [540, 330, '#2b6cff'],
          [600, 330, '#22a06b'],
          [660, 330, '#e0a43a'],
          [570, 372, '#e0a43a'],
          [630, 372, '#2b6cff'],
        ]
          .map(
            (b) =>
              `<rect x="${b[0]}" y="${b[1] + 10}" width="50" height="40" rx="3" fill="${b[2]}"/><path d="M${b[0]} ${b[1] + 25}h50M${b[0] + 25} ${b[1] + 10}v40" stroke="#0004" stroke-width="2"/>`,
          )
          .join('')}`,
        'kb',
      ),
  },
  {
    k: 'Reborn as something useful',
    t: 'Recovered material returns as new products, and every kilogram stays traceable.',
    v: 'night',
    s: () =>
      svg(
        '0 0 800 500',
        `<defs><linearGradient id="s4" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#04171a"/><stop offset="1" stop-color="#14614c"/></linearGradient></defs><rect width="800" height="500" fill="url(#s4)"/>${stars(60)}<circle cx="640" cy="110" r="42" fill="#e8f7ee"/><circle cx="624" cy="100" r="42" fill="#04171a" opacity=".55"/>${hills('#0d3f37', 0.95, 330, 45)}<g transform="translate(120 250)"><rect x="0" y="0" width="14" height="200" fill="#4a3426"/><circle cx="7" cy="-10" r="62" fill="#1f8a63"/><circle cx="-26" cy="14" r="40" fill="#1a7554"/><circle cx="42" cy="18" r="40" fill="#1a7554"/></g><g transform="translate(330 330)"><rect x="0" y="0" width="260" height="20" rx="4" fill="#2fb88a"/><rect x="0" y="32" width="260" height="20" rx="4" fill="#27a07a"/><rect x="20" y="52" width="16" height="60" fill="#1c6e55"/><rect x="224" y="52" width="16" height="60" fill="#1c6e55"/><rect x="-10" y="-60" width="16" height="60" fill="#1c6e55"/><rect x="254" y="-60" width="16" height="60" fill="#1c6e55"/><rect x="-10" y="-62" width="280" height="16" rx="4" fill="#2fb88a"/></g><g class="orbit-arrows" transform="translate(470 170)"><g class="gear" style="animation-duration:14s"><path d="M-40 0A40 40 0 0 1 28 -28" fill="none" stroke="#5fe3b0" stroke-width="7" stroke-linecap="round"/><path d="M40 0A40 40 0 0 1 -28 28" fill="none" stroke="#5fe3b0" stroke-width="7" stroke-linecap="round"/></g></g><rect y="470" width="800" height="30" fill="#082a26"/>`,
        'kb',
      ),
  },
];
/* ---- 1. Conveyor detection hero ---- */
const ITEMS = [
  [
    'PET plastic 94%',
    `<rect x="-11" y="-58" width="22" height="58" rx="7" fill="#9fe3ff" opacity=".95"/><rect x="-5" y="-68" width="10" height="11" rx="2" fill="#2b6cff"/><rect x="-11" y="-36" width="22" height="12" fill="#2b6cff" opacity=".6"/>`,
    38,
    70,
  ],
  [
    'Aluminium 91%',
    `<rect x="-15" y="-46" width="30" height="46" rx="5" fill="#cfd6df"/><rect x="-15" y="-34" width="30" height="10" fill="#e5484d"/><ellipse cx="0" cy="-46" rx="15" ry="4" fill="#aab3bf"/>`,
    44,
    58,
  ],
  [
    'Cardboard 88%',
    `<rect x="-28" y="-40" width="56" height="40" fill="#c89a5b"/><rect x="-4" y="-40" width="8" height="40" fill="#e0bb82"/><path d="M-28 -40 L-18 -50 H38 L28 -40" fill="#b6874a"/>`,
    70,
    66,
  ],
  [
    'E-waste 91%',
    `<rect x="-24" y="-30" width="48" height="30" rx="4" fill="#1f2937"/><path d="M-14 -22h10v8h12M2 -8h14" stroke="#34d399" stroke-width="2" fill="none"/><circle cx="14" cy="-22" r="3" fill="#34d399"/>`,
    58,
    54,
  ],
  [
    'Glass 90%',
    `<rect x="-16" y="-48" width="32" height="48" rx="6" fill="#3fbf7f" opacity=".85"/><rect x="-11" y="-56" width="22" height="9" rx="2" fill="#2f9a64"/><rect x="-10" y="-38" width="5" height="30" rx="2" fill="#fff" opacity=".35"/>`,
    48,
    64,
  ],
];
CA.conveyor =
  () => `<div class="cv-wrap"><div class="cv-hud"><span class="rec"></span> CLASSIFY · LIVE SCAN</div><svg class="cv" viewBox="0 60 600 340" role="img" aria-label="Animated conveyor belt where items are detected and sorted"><defs><linearGradient id="beam" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="var(--a1)" stop-opacity="0"/><stop offset=".5" stop-color="var(--a1)"/><stop offset="1" stop-color="var(--a1)" stop-opacity="0"/></linearGradient></defs>
<rect x="0" y="318" width="600" height="26" rx="13" fill="var(--panel2)" stroke="var(--line)"/><line class="belt" x1="14" y1="331" x2="586" y2="331" stroke="var(--mut)" stroke-width="2" stroke-dasharray="8 12" opacity=".6"/>${[40, 160, 280, 400, 520].map((x) => `<circle cx="${x}" cy="331" r="7" fill="var(--bg)" stroke="var(--line)"/>`).join('')}
<rect x="205" y="130" width="10" height="190" rx="3" fill="var(--panel2)"/><rect x="385" y="130" width="10" height="190" rx="3" fill="var(--panel2)"/><rect x="200" y="118" width="200" height="18" rx="9" fill="var(--panel2)" stroke="var(--line)"/><rect class="beam" x="214" y="140" width="172" height="3" fill="url(#beam)"/><text x="300" y="131" text-anchor="middle" style="font-size:9px;letter-spacing:.2em;fill:var(--a1)">SCANNER</text>
${ITEMS.map((it, i) => `<g class="cv-item" style="--d:${-i * 2.4}s"><g transform="translate(0 318)">${it[1]}<g class="cv-det"><rect x="${-it[2] / 2 - 8}" y="${-it[3] - 10}" width="${it[2] + 16}" height="${it[3] + 14}" rx="5" fill="none" stroke="var(--a1)" stroke-width="2" stroke-dasharray="6 4"/><rect x="${-it[2] / 2 - 8}" y="${-it[3] - 32}" width="${it[0].length * 6.4 + 14}" height="20" rx="4" fill="var(--a1)"/><text x="${-it[2] / 2 - 1}" y="${-it[3] - 18}" style="font-size:11px;font-weight:700;fill:var(--on-a)">${it[0]}</text></g></g></g>`).join('')}
<g transform="translate(470 360)"><rect width="110" height="32" rx="8" fill="var(--panel)" stroke="var(--line)"/><text x="12" y="14" style="font-size:9px;letter-spacing:.14em">RECOVERABLE</text><text x="12" y="27" id="cvTotal" style="font-size:12px;font-weight:700;fill:var(--fg)">0 kg</text></g></svg></div>`;
CA.conveyorTick = () => {
  const el = $('#cvTotal');
  if (!el) return;
  let v = 0;
  setInterval(() => {
    if (document.hidden) return;
    v += Math.round(6 + Math.random() * 9);
    el.textContent = fmt(v) + ' kg';
  }, 2400);
};
/* ---- 2. Field-story carousel ---- */
CA.carousel = () =>
  `<div id="story" class="carousel slide carousel-fade story" data-bs-ride="carousel" data-bs-interval="6500" data-bs-pause="hover"><div class="carousel-indicators story-ind">${CA.SCENES.map((s, i) => `<button type="button" data-bs-target="#story" data-bs-slide-to="${i}" class="${i ? '' : 'active'}" aria-label="Slide ${i + 1}"></button>`).join('')}</div><div class="carousel-inner">${CA.SCENES.map((s, i) => `<div class="carousel-item ${i ? '' : 'active'}">${s.s()}${CA.PHOTOS[i] ? `<img class="story-photo" src="${esc(CA.PHOTOS[i])}" alt="" loading="lazy">` : ''}<div class="story-cap"><div class="xs fw-bold" style="letter-spacing:.14em;color:var(--a1)">STAGE ${i + 1} OF ${CA.SCENES.length}</div><h3 class="h2 mb-2">${s.k}</h3><p class="mb-0">${s.t}</p></div></div>`).join('')}</div><button class="carousel-control-prev" type="button" data-bs-target="#story" data-bs-slide="prev" aria-label="Previous"><span class="story-arrow">‹</span></button><button class="carousel-control-next" type="button" data-bs-target="#story" data-bs-slide="next" aria-label="Next"><span class="story-arrow">›</span></button></div>`;
/* ---- 3. Material loop ---- */
CA.loopSvg = () => {
  const N = ['Generate', 'Scan', 'Collect', 'Recover', 'Reborn'];
  const pts = N.map((_, i) => {
    const a = -Math.PI / 2 + (i * 2 * Math.PI) / 5;
    return [260 + 170 * Math.cos(a), 210 + 150 * Math.sin(a)];
  });
  const d = `M${pts.map((p) => p.join(' ')).join(' L')}Z`;
  return `<svg class="loop" viewBox="0 0 520 420" role="img" aria-label="The circular loop: generate, scan, collect, recover, reborn"><ellipse cx="260" cy="210" rx="170" ry="150" fill="none" stroke="var(--line)" stroke-width="2" stroke-dasharray="3 9"/><path id="lp" d="M260 60 A170 150 0 1 1 259.9 60" fill="none"/><circle r="7" fill="var(--a1)"><animateMotion dur="14s" repeatCount="indefinite"><mpath href="#lp"/></animateMotion></circle><circle r="16" fill="var(--a1)" opacity=".25"><animateMotion dur="14s" repeatCount="indefinite"><mpath href="#lp"/></animateMotion></circle>${pts.map((p, i) => `<g class="lp-n" style="animation-delay:${i * 2.8}s" transform="translate(${p[0]} ${p[1]})"><circle r="30" fill="var(--panel)" stroke="var(--line)"/><text y="4" text-anchor="middle" style="fill:var(--fg);font-size:11px;font-weight:700">${N[i]}</text></g>`).join('')}<g transform="translate(260 210)"><text text-anchor="middle" y="-4" style="font-size:12px;letter-spacing:.2em">EVERY KG</text><text text-anchor="middle" y="14" style="fill:var(--a1);font-size:15px;font-weight:700">TRACEABLE</text></g></svg>`;
};
/* ---- 4. Scroll reveal + spotlight ---- */
CA.reveal = () => {
  if (!('IntersectionObserver' in window)) return;
  document.documentElement.classList.add('rv-on');
  const io = new IntersectionObserver(
    (es) =>
      es.forEach((e) => {
        if (e.isIntersecting) {
          e.target.classList.add('in');
          io.unobserve(e.target);
        }
      }),
    { threshold: 0.12 },
  );
  $$('[data-rv]').forEach((el, i) => {
    el.style.transitionDelay = (el.dataset.rv || 0) + 'ms';
    io.observe(el);
  });
};
document.addEventListener(
  'pointermove',
  (e) => {
    const c = e.target.closest && e.target.closest('.card-hov, .plat-row');
    if (!c) return;
    const r = c.getBoundingClientRect();
    c.style.setProperty('--mx', e.clientX - r.left + 'px');
    c.style.setProperty('--my', e.clientY - r.top + 'px');
  },
  { passive: true },
);
/* Wrap the landing init to mount scenes */
/* Mount the landing scenes (called from home.html) */
CA.initLanding = () => {
  const a = $('#conveyor');
  if (a) {
    a.innerHTML = CA.conveyor();
    CA.conveyorTick();
  }
  const b = $('#carouselMount');
  if (b) {
    b.innerHTML = CA.carousel();
  }
  const c = $('#loopMount');
  if (c) c.innerHTML = CA.loopSvg();
  CA.reveal();
  const tabs = $('#roleTabs');
  if (tabs)
    tabs.addEventListener('click', (e) => {
      const t = e.target.closest('[data-role]');
      if (!t) return;
      $$('#roleTabs button').forEach((x) => x.classList.toggle('active', x === t));
      $$('.role-pane').forEach((p) => (p.hidden = p.dataset.pane !== t.dataset.role));
    });
  $$('[data-count]').forEach((el) => {
    const to = +el.dataset.to,
      d = +el.dataset.dec,
      t0 = performance.now();
    const f = (now) => {
      const p = Math.min(1, (now - t0) / 1400);
      el.textContent = (to * (1 - Math.pow(1 - p, 3))).toFixed(d);
      if (p < 1) requestAnimationFrame(f);
    };
    requestAnimationFrame(f);
  });
};

/* Landing: swap bento placeholders for the generated 3D-style icons */
document.addEventListener('DOMContentLoaded', () =>
  setTimeout(
    () => $$('.i3dslot').forEach((e) => (e.innerHTML = CA.icon3d(e.dataset.i3, +e.dataset.s))),
    50,
  ),
);
