/* Login page behaviour: email/phone tabs with sliding ink bar, password eye, demo chips (DEBUG only), OTP boxes, strength rules. */
(() => {
  const ink = () => {
    const t = $('#aTabs .on'),
      i = $('#ink');
    if (t && i) {
      i.style.width = t.offsetWidth + 'px';
      i.style.transform = `translateX(${t.offsetLeft}px)`;
    }
  };
  const setMode = (m) => {
    const id = $('#ident'),
      lab = $('#identLabel');
    if (!id) return;
    $('#mode').value = m;
    lab.textContent = m === 'email' ? 'Email' : 'Phone number';
    id.placeholder = m === 'email' ? 'you@example.com' : '0712 345 678';
    id.type = m === 'email' ? 'email' : 'tel';
    id.autocomplete = m === 'email' ? 'username' : 'tel-national';
  };
  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-tab]');
    if (t) {
      $$('#aTabs button').forEach((b) => b.classList.toggle('on', b === t));
      ink();
      setMode(t.dataset.tab);
    }
    const y = e.target.closest('[data-eye]');
    if (y) {
      const i = y.parentElement.querySelector('input');
      i.type = i.type === 'password' ? 'text' : 'password';
      y.innerHTML = ic(i.type === 'password' ? 'eye' : 'eyeoff');
    }
    const d = e.target.closest('[data-demo]');
    if (d) {
      setMode('email');
      $('#ident').value = d.dataset.demo;
      $('#pw').value = 'demo1234';
      d.closest('main,body').querySelector('form.a-form').requestSubmit();
    }
  });
  addEventListener('load', () => {
    ink();
    if ($('#mode') && $('#mode').value === 'phone') setMode('phone');
  });
  addEventListener('resize', ink);
  /* OTP: six boxes, auto-advance, paste. One guarded submit: shows "Verifying…" and locks the inputs so a second click cannot interrupt it. */
  const otp = $('#otp');
  if (otp) {
    const ins = $$('input', otp),
      form = otp.closest('form'),
      btn = form.querySelector('.go'),
      st = $('#otpStatus');
    let busy = false;
    ins[0].focus();
    const send = () => {
      if (busy || !ins.every((x) => x.value)) return;
      busy = true;
      form.classList.add('busy');
      btn.classList.add('loading');
      btn.disabled = true;
      btn.querySelector('span').textContent = 'Verifying…';
      if (st) st.hidden = false;
      ins.forEach((x) => (x.readOnly = true));
      form.submit();
    };
    form.addEventListener('submit', (e) => {
      if (busy) {
        e.preventDefault();
        return;
      }
      e.preventDefault();
      if (ins.every((x) => x.value)) send();
    });
    ins.forEach((el, i) => {
      el.addEventListener('input', () => {
        el.value = el.value.replace(/\D/g, '').slice(0, 1);
        if (el.value && ins[i + 1]) ins[i + 1].focus();
        send();
      });
      el.addEventListener('keydown', (e) => {
        if (e.key === 'Backspace' && !el.value && ins[i - 1]) ins[i - 1].focus();
      });
      el.addEventListener('paste', (e) => {
        const t = (e.clipboardData.getData('text') || '').replace(/\D/g, '').slice(0, 6);
        if (t) {
          e.preventDefault();
          t.split('').forEach((c, k) => (ins[k].value = c));
          send();
        }
      });
    });
    addEventListener('pageshow', () => {
      busy = false;
      btn.disabled = false;
      btn.classList.remove('loading');
      btn.querySelector('span').textContent = 'Verify and continue';
      if (st) st.hidden = true;
      ins.forEach((x) => (x.readOnly = false));
    });
  }
  /* signup: live password rules */
  const p = $('#id_password');
  if (p) {
    const R = {
      len: (v) => v.length >= 8,
      case: (v) => /[A-Z]/.test(v) && /[a-z]/.test(v),
      num: (v) => /\d/.test(v),
      sym: (v) => /[^A-Za-z0-9]/.test(v),
    };
    p.addEventListener('input', () =>
      Object.entries(R).forEach(([k, f]) => $(`[data-r=${k}]`).classList.toggle('ok', f(p.value))),
    );
  }
})();
