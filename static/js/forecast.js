/* Forecast line chart (no library): history line, dashed forecast and a shaded 80 % band.
   Usage: <div class="fc-chart" data-fc="{...json from analytics.forecast()...}"></div> */
(function () {
  const NS = 'http://www.w3.org/2000/svg';
  const el = (n, a, p) => {
    const e = document.createElementNS(NS, n);
    for (const k in a || {}) e.setAttribute(k, a[k]);
    if (p) p.appendChild(e);
    return e;
  };
  const fmt = (v) => (v >= 1000 ? (v / 1000).toFixed(1) + 't' : Math.round(v) + '');

  function draw(box) {
    let d;
    try {
      d = JSON.parse(box.dataset.fc);
    } catch (e) {
      return;
    }
    const hist = d.history || [], fc = d.forecast || [];
    box.innerHTML = '';
    if (hist.length < 2) {
      box.innerHTML = '<div class="small text-secondary py-4">Not enough history to draw a chart yet.</div>';
      return;
    }
    const W = Math.max(box.clientWidth, 280), H = 270, L = 44, R = 14, T = 14, B = 34;
    const pts = hist.map((h) => h[1]).concat(fc.map((f) => f[1]));
    const hi = (d.upper || []).concat(pts);
    const maxY = Math.max.apply(null, hi) * 1.08 || 1;
    const n = hist.length + fc.length;
    const x = (i) => L + (i * (W - L - R)) / Math.max(n - 1, 1);
    const y = (v) => T + (1 - v / maxY) * (H - T - B);
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, width: '100%', height: H, role: 'img', 'aria-label': 'Monthly kg listed with forecast' }, box);
    for (let g = 0; g <= 4; g++) {
      const v = (maxY * g) / 4;
      el('line', { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: 'var(--line)' }, svg);
      const t = el('text', { x: L - 6, y: y(v) + 4, 'text-anchor': 'end', 'font-size': 10, fill: 'var(--mut)' }, svg);
      t.textContent = fmt(v);
    }
    const every = Math.ceil(n / 7);
    hist.concat(fc).forEach((p, i) => {
      if (i % every && i !== n - 1) return;
      const t = el('text', { x: x(i), y: H - 12, 'text-anchor': i === n - 1 ? 'end' : i === 0 ? 'start' : 'middle', 'font-size': 10, fill: 'var(--mut)' }, svg);
      t.textContent = p[0].replace(' 20', " '");
    });
    const hl = hist.length - 1;
    if (fc.length) {
      const up = [[x(hl), y(hist[hl][1])]].concat(fc.map((f, i) => [x(hl + 1 + i), y(d.upper[i])]));
      const lo = [[x(hl), y(hist[hl][1])]].concat(fc.map((f, i) => [x(hl + 1 + i), y(d.lower[i])])).reverse();
      el('polygon', { points: up.concat(lo).map((p) => p.join(',')).join(' '), fill: 'var(--warn)', opacity: 0.2 }, svg);
      const fl = [[x(hl), y(hist[hl][1])]].concat(fc.map((f, i) => [x(hl + 1 + i), y(f[1])]));
      el('polyline', { points: fl.map((p) => p.join(',')).join(' '), fill: 'none', stroke: 'var(--warn)', 'stroke-width': 2.4, 'stroke-dasharray': '6 5' }, svg);
    }
    el('polyline', { points: hist.map((h, i) => x(i) + ',' + y(h[1])).join(' '), fill: 'none', stroke: 'var(--a1)', 'stroke-width': 2.6, 'stroke-linejoin': 'round' }, svg);
    hist.forEach((h, i) => {
      const c = el('circle', { cx: x(i), cy: y(h[1]), r: 3.2, fill: 'var(--a1)' }, svg);
      el('title', {}, c).textContent = `${h[0]}: ${Math.round(h[1])} kg`;
    });
    fc.forEach((f, i) => {
      const c = el('circle', { cx: x(hl + 1 + i), cy: y(f[1]), r: 4, fill: 'var(--warn)' }, svg);
      el('title', {}, c).textContent = `${f[0]} forecast: ${Math.round(f[1])} kg (${Math.round(d.lower[i])} to ${Math.round(d.upper[i])})`;
    });
  }

  const all = () => document.querySelectorAll('.fc-chart[data-fc]').forEach(draw);
  addEventListener('DOMContentLoaded', all);
  let t;
  addEventListener('resize', () => { clearTimeout(t); t = setTimeout(all, 150); });
})();
