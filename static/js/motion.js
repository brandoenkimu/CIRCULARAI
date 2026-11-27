/* Light-weight motion: reveals, count-ups, nav shrink, scroll progress, button ripples. Honors prefers-reduced-motion. */
(() => {
  const rm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const bar = document.createElement('div');
  bar.id = 'scrollbar';
  document.body.appendChild(bar);
  const nav = document.querySelector('.nav-wrap');
  const onScroll = () => {
    const h = document.documentElement,
      max = h.scrollHeight - h.clientHeight;
    bar.style.transform = 'scaleX(' + (max > 0 ? h.scrollTop / max : 0) + ')';
    nav && nav.classList.toggle('scrolled', h.scrollTop > 8);
  };
  addEventListener('scroll', onScroll, { passive: true });
  onScroll();
  if (rm) return;
  /* auto-reveal for app pages (landing page already uses data-rv) */
  if ('IntersectionObserver' in window) {
    const io = new IntersectionObserver(
      (es) =>
        es.forEach((e) => {
          if (e.isIntersecting) {
            e.target.classList.add('on');
            io.unobserve(e.target);
          }
        }),
      { threshold: 0.08, rootMargin: '0px 0px -30px 0px' },
    );
    const groups = document.querySelectorAll('#main .row,#main .bento-mini,#main .table tbody');
    document
      .querySelectorAll('#main h1,#main .eyebrow,#main .card:not([data-rv]),#main .table tbody tr')
      .forEach((el) => {
        if (el.closest('[data-rv]')) return;
        el.classList.add('m-in');
        const sib = [...(el.parentElement ? el.parentElement.children : [])];
        el.style.setProperty('--d', Math.min(sib.indexOf(el), 8) * 0.06 + 's');
        io.observe(el);
      });
  }
  /* count-up for KPI numbers like "KES 12,400" or "37" */
  document.querySelectorAll('#main .bignum:not([data-count])').forEach((el) => {
    const t = el.textContent.trim();
    const m = t.match(/^(\D*)([\d,]+(?:\.\d+)?)(.*)$/);
    if (!m || el.children.length) return;
    const to = parseFloat(m[2].replace(/,/g, ''));
    if (!isFinite(to) || to === 0) return;
    const dec = (m[2].split('.')[1] || '').length;
    const run = () => {
      const t0 = performance.now(),
        d = 900;
      const f = (n) => {
        const p = Math.min(1, (n - t0) / d),
          v = to * (1 - Math.pow(1 - p, 3));
        el.textContent =
          m[1] +
          v.toLocaleString('en-KE', { minimumFractionDigits: dec, maximumFractionDigits: dec }) +
          m[3];
        if (p < 1) requestAnimationFrame(f);
      };
      requestAnimationFrame(f);
    };
    if ('IntersectionObserver' in window) {
      const o = new IntersectionObserver((es) => {
        if (es[0].isIntersecting) {
          o.disconnect();
          run();
        }
      });
      o.observe(el);
    } else run();
  });
  /* ripple on accent buttons */
  document.addEventListener('pointerdown', (e) => {
    const b = e.target.closest('.btn-accent,.pillbtn');
    if (!b) return;
    const r = b.getBoundingClientRect(),
      s = Math.max(r.width, r.height),
      x = document.createElement('span');
    x.className = 'ripple';
    x.style.cssText = `width:${s}px;height:${s}px;left:${e.clientX - r.left - s / 2}px;top:${e.clientY - r.top - s / 2}px`;
    b.appendChild(x);
    setTimeout(() => x.remove(), 650);
  });
})();
