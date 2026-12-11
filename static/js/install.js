/* "Install CircularAI" helper. Android/Chrome: uses the browser's install prompt.
   iPhone/iPad Safari: no prompt exists, so we show a short Share > Add to Home Screen hint.
   Shown once, never when already installed, and a dismissal is remembered for 30 days. */
(function () {
  var KEY = 'ca.install.dismissed';
  function get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  var standalone = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  if (standalone) return;
  var t = parseInt(get(KEY) || '0', 10);
  if (t && Date.now() - t < 30 * 864e5) return;
  var ua = navigator.userAgent;
  var ios = /iPad|iPhone|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var safari = /Safari/.test(ua) && !/CriOS|FxiOS|EdgiOS|OPiOS/.test(ua);
  var deferred = null;

  function bar(text, action) {
    if (document.getElementById('ca-install')) return;
    var d = document.createElement('div');
    d.id = 'ca-install';
    d.setAttribute('role', 'dialog');
    d.setAttribute('aria-label', 'Install CircularAI');
    d.style.cssText = 'position:fixed;left:12px;right:12px;bottom:calc(12px + env(safe-area-inset-bottom));z-index:1080;' +
      'display:flex;gap:10px;align-items:center;padding:12px 14px;border-radius:16px;background:#0f1b3a;color:#fff;' +
      'border:1px solid rgba(255,255,255,.15);box-shadow:0 8px 30px rgba(0,0,0,.45);font:500 14px/1.35 Inter,system-ui,sans-serif;max-width:520px;margin:0 auto';
    var img = document.createElement('img');
    img.src = '/static/img/icon-192.png'; img.alt = ''; img.width = 40; img.height = 40;
    img.style.cssText = 'border-radius:10px;flex:none';
    var span = document.createElement('span');
    span.style.flex = '1'; span.textContent = text;
    d.appendChild(img); d.appendChild(span);
    if (action) {
      var b = document.createElement('button');
      b.type = 'button'; b.textContent = action.label;
      b.style.cssText = 'border:0;border-radius:999px;padding:8px 14px;background:#0e9f8e;color:#fff;font-weight:600;flex:none';
      b.onclick = function () { action.run(); d.remove(); };
      d.appendChild(b);
    }
    var x = document.createElement('button');
    x.type = 'button'; x.setAttribute('aria-label', 'Close'); x.textContent = '×';
    x.style.cssText = 'border:0;background:none;color:#fff;font-size:22px;line-height:1;opacity:.7;flex:none';
    x.onclick = function () { set(KEY, String(Date.now())); d.remove(); };
    d.appendChild(x);
    document.body.appendChild(d);
  }

  if (ios && safari) {
    setTimeout(function () {
      bar('Install CircularAI: tap the Share button, then “Add to Home Screen”.');
    }, 4000);
  } else if (ios) {
    setTimeout(function () { bar('To install CircularAI, open this page in Safari, then Share → Add to Home Screen.'); }, 4000);
  }
  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault(); deferred = e;
    setTimeout(function () {
      bar('Install CircularAI on your device for quick access.', {
        label: 'Install',
        run: function () { deferred.prompt(); deferred = null; }
      });
    }, 4000);
  });
  window.addEventListener('appinstalled', function () {
    var d = document.getElementById('ca-install'); if (d) d.remove();
  });
})();
