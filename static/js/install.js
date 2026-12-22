/* "Install CircularAI" helper.
   Android/Chrome/Edge: uses the browser's install prompt (Install button).
   iPhone/iPad (Safari AND Chrome): iOS has no install prompt, so the banner is tappable and opens a
   step-by-step sheet, with a button that opens the system Share menu where "Add to Home Screen" lives.
   Shown once, never when already installed; a dismissal is remembered for 30 days. */
(function () {
  var KEY = 'ca.install.dismissed';
  function get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  var standalone = (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) || navigator.standalone === true;
  if (standalone) {
    /* Opened from the home-screen icon: tell the server this member has the app (signed-in members only). */
    try {
      var m = document.cookie.match(/csrftoken=([^;]+)/);
      if (m && document.body && document.body.dataset.auth !== '0') {
        fetch('/app/ping/', { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': m[1] } }).catch(function () {});
      }
    } catch (e) {}
    return;
  }
  var t = parseInt(get(KEY) || '0', 10);
  var snoozed = !!(t && Date.now() - t < 30 * 864e5);
  var ua = navigator.userAgent;
  var ios = /iPad|iPhone|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var iosChrome = ios && /CriOS/.test(ua);
  var iosOther = ios && /FxiOS|EdgiOS|OPiOS/.test(ua);
  var ipad = /iPad/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var deferred = null;
  var Z = '2147483000';

  function el(tag, css, text) {
    var n = document.createElement(tag);
    if (css) n.style.cssText = css;
    if (text) n.textContent = text;
    return n;
  }
  function btn(label, css, fn) {
    var b = el('button', 'border:0;cursor:pointer;touch-action:manipulation;-webkit-tap-highlight-color:transparent;' +
      'min-height:44px;font:600 15px/1 Inter,system-ui,sans-serif;' + css, label);
    b.type = 'button';
    b.addEventListener('click', function (e) { e.stopPropagation(); fn(e); });
    return b;
  }
  function dismiss() {
    set(KEY, String(Date.now()));
    var a = document.getElementById('ca-install'); if (a) a.remove();
    var s = document.getElementById('ca-install-sheet'); if (s) s.remove();
  }

  /* Share menu: on iPhone this opens the system sheet that contains "Add to Home Screen". */
  function openShare() {
    if (navigator.share) {
      navigator.share({ title: 'CircularAI', url: location.origin + '/' }).catch(function () {});
      return true;
    }
    return false;
  }

  function sheet() {
    if (document.getElementById('ca-install-sheet')) return;
    var wrap = el('div', 'position:fixed;inset:0;z-index:' + Z + ';background:rgba(0,0,0,.6);display:flex;align-items:flex-end;justify-content:center');
    wrap.id = 'ca-install-sheet';
    wrap.setAttribute('role', 'dialog'); wrap.setAttribute('aria-modal', 'true'); wrap.setAttribute('aria-label', 'Add CircularAI to your Home Screen');
    var card = el('div', 'width:100%;max-width:520px;background:#0f1b3a;color:#fff;border-radius:20px 20px 0 0;padding:20px 20px calc(20px + env(safe-area-inset-bottom));' +
      'font:500 15px/1.45 Inter,system-ui,sans-serif;box-shadow:0 -8px 30px rgba(0,0,0,.5)');
    card.appendChild(el('div', 'font:700 18px/1.3 Inter,system-ui,sans-serif;margin-bottom:12px', 'Add CircularAI to your Home Screen'));
    var where = ipad ? 'at the top of the screen' : (iosChrome ? 'in the Chrome toolbar' : 'at the bottom of Safari');
    var steps = ios ? [
      'Tap the Share button (a square with an arrow pointing up) ' + where + '. Tap “Share” below if you cannot find it.',
      'Scroll down the menu and tap “Add to Home Screen”. If you do not see it, tap “View More” first.',
      'Tap “Add” at the top right. CircularAI now opens like an app.'
    ] : [
      'Open your browser menu (the three dots at the top right).',
      'Tap “Install app” or “Add to Home screen”.',
      'Tap “Install”. CircularAI now opens like an app.'
    ];
    steps.forEach(function (s, i) {
      var row = el('div', 'display:flex;gap:12px;align-items:flex-start;margin:10px 0');
      row.appendChild(el('span', 'flex:none;width:26px;height:26px;border-radius:50%;background:#0e9f8e;color:#fff;font-weight:700;display:flex;align-items:center;justify-content:center', String(i + 1)));
      row.appendChild(el('span', 'flex:1', s));
      card.appendChild(row);
    });
    if (ios && iosOther) {
      card.appendChild(el('div', 'margin:8px 0;padding:8px 10px;border-radius:10px;background:rgba(245,184,61,.15);color:#f5b83d;font-size:13px',
        'This browser may not offer “Add to Home Screen”. If it is missing, open this page in Safari and try again.'));
    }
    var row2 = el('div', 'display:flex;gap:10px;margin-top:14px');
    if (ios && navigator.share) {
      row2.appendChild(btn('Share', 'flex:1;border-radius:12px;padding:12px;background:#0e9f8e;color:#fff', function () { openShare(); }));
    }
    row2.appendChild(btn('Got it', 'flex:1;border-radius:12px;padding:12px;background:rgba(255,255,255,.12);color:#fff', function () { dismiss(); }));
    card.appendChild(row2);
    wrap.appendChild(card);
    wrap.addEventListener('click', function (e) { if (e.target === wrap) wrap.remove(); });
    document.body.appendChild(wrap);
  }

  function bar(text, action) {
    if (document.getElementById('ca-install')) return;
    var d = el('div', 'position:fixed;left:12px;right:12px;bottom:calc(12px + env(safe-area-inset-bottom));z-index:' + Z + ';' +
      'display:flex;gap:10px;align-items:center;padding:10px 8px 10px 14px;border-radius:16px;background:#0f1b3a;color:#fff;' +
      'border:1px solid rgba(255,255,255,.15);box-shadow:0 8px 30px rgba(0,0,0,.45);font:500 14px/1.35 Inter,system-ui,sans-serif;' +
      'max-width:520px;margin:0 auto;touch-action:manipulation');
    d.id = 'ca-install';
    d.setAttribute('role', 'dialog');
    d.setAttribute('aria-label', 'Install CircularAI');
    var img = el('img', 'border-radius:10px;flex:none;pointer-events:none');
    img.src = '/static/img/icon-192.png'; img.alt = ''; img.width = 40; img.height = 40;
    d.appendChild(img);
    d.appendChild(el('span', 'flex:1', text));
    if (action) d.appendChild(btn(action.label, 'border-radius:999px;padding:0 16px;background:#0e9f8e;color:#fff;flex:none', function () { action.run(); }));
    var x = btn('×', 'background:none;color:#fff;font-size:24px;opacity:.8;flex:none;width:44px;padding:0', dismiss);
    x.setAttribute('aria-label', 'Close');
    d.appendChild(x);
    document.body.appendChild(d);
  }

  /* The landing-page button: use the browser's own prompt when there is one, otherwise show the steps. */
  function openInstall() {
    if (deferred) {
      var p = deferred; deferred = null;
      p.prompt();
      return;
    }
    sheet();
  }
  window.caInstall = { open: openInstall };
  function wire() {
    var b = document.getElementById('caInstallBtn');
    if (b) b.addEventListener('click', openInstall);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', wire); else wire();

  function show() {
    if (snoozed) return;
    if (ios) {
      bar('Install CircularAI on your iPhone.', { label: 'How', run: sheet });
    }
  }
  if (ios) {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { setTimeout(show, 3000); });
    else setTimeout(show, 3000);
  }
  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault(); deferred = e;
    if (snoozed) return;
    setTimeout(function () {
      if (!deferred) return;
      bar('Install CircularAI on your device for quick access.', {
        label: 'Install',
        run: function () {
          if (!deferred) return;
          deferred.prompt();
          var p = deferred; deferred = null;
          if (p.userChoice) p.userChoice.then(function () { var d = document.getElementById('ca-install'); if (d) d.remove(); });
        }
      });
    }, 3000);
  });
  window.addEventListener('appinstalled', function () {
    var d = document.getElementById('ca-install'); if (d) d.remove();
  });
})();
