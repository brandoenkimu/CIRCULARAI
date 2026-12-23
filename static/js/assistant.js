/* CircuraAI Assistant: a floating helper that answers, speaks, listens and takes people to the right page.
   Runs fully in the browser (no data leaves the page). Website only. */
(function () {
  'use strict';
  var root = document.getElementById('caAsst');
  if (!root) return;
  var $ = function (id) { return document.getElementById(id); };
  var D = {};
  try { D = JSON.parse($('caAsstData').textContent); } catch (e) {}
  var orb = $('caaOrb'), panel = $('caaPanel'), body = $('caaBody'), chips = $('caaChips'), input = $('caaInput');
  var store = {
    get: function (k, d) { try { var v = localStorage.getItem(k); return v === null ? d : v; } catch (e) { return d; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  };
  var mobile = function () { return window.matchMedia('(max-width: 767.98px)').matches; };
  var POS = ['tl', 'ml', 'bl', 'tr', 'mr', 'br'];

  /* ---------------------------------------------------------------- where things are */
  var P = {
    home: ['Home', '/'], how: ['How it works', '/how-it-works/'], market: ['Marketplace', '/marketplace/'],
    scan: ['AI Scan', D.auth ? '/scan/' : '/login/?next=/scan/'], products: ['Reusable products', '/products/'],
    firms: ['Manufacturing firms', '/firms/'], impact: ['Impact', '/impact/'], careers: ['Careers', '/careers/'],
    help: ['Help centre', '/help/'], support: ['Support', '/support/'], tickets: ['Open a ticket', D.auth ? '/tickets/' : '/login/?next=/tickets/'],
    login: ['Sign in', '/login/'], signup: ['Create account', '/signup/'], terms: ['Terms', '/terms/'], privacy: ['Privacy', '/privacy/'],
    dash: ['My dashboard', '/dashboard/'], wallet: ['Wallet', '/wallet/'], orders: ['Orders', '/orders/'], pickups: ['Pickups', '/pickups/'],
    notes: ['Notifications', '/notifications/'], profile: ['Profile', '/profile/'], listings: ['My listings', '/listings/mine/'],
    chat: ['Messages', '/chat/'], contact: ['Contact us', '/help/#contact']
  };
  function L(keys) { return keys.map(function (k) { return { label: P[k][0], href: P[k][1] }; }); }

  /* ---------------------------------------------------------------- what it can talk about */
  // keys are matched as whole words or phrases; more matches means a better fit.
  var INTENTS = [
    { id: 'hi', keys: ['hi', 'hello', 'hey', 'habari', 'jambo', 'good morning', 'good evening'], say: function () { return 'Hello' + (D.name ? ' ' + D.name : '') + '! I am the CircuraAI Assistant. Tell me what you need, or pick an option below.'; }, links: [] },
    { id: 'thanks', keys: ['thanks', 'thank you', 'asante', 'cheers'], say: 'You are welcome! Anything else I can help with?', links: [] },
    { id: 'what', keys: ['what is circularai', 'about', 'what do you do', 'who are you', 'circularai'], say: 'CircularAI turns waste into value. You scan an item with your phone, the AI tells you what it is and what it is worth, and a collector near you picks it up. Manufacturers buy the recovered material.', links: ['how', 'market', 'impact'] },
    { id: 'how', keys: ['how it works', 'how does it work', 'steps', 'process', 'jinsi'], say: 'It takes three steps: 1) Scan an item and enter its weight. 2) List it on the marketplace and a collector accepts the pickup. 3) Get paid by M-Pesa when it is collected.', links: ['how', 'scan'] },
    { id: 'scan', keys: ['scan', 'camera', 'photo', 'identify', 'classify', 'recognise', 'recognize', 'picha'], say: 'AI Scan looks at a photo of your waste and tells you the material, its quality and the price you can expect. Sign in first, then open AI Scan.', links: ['scan', 'login'] },
    { id: 'market', keys: ['marketplace', 'buy', 'sell', 'listing', 'listings', 'materials', 'soko', 'nunua', 'uza'], say: 'The marketplace lists recovered materials from generators. Buyers pay by M-Pesa; sellers list from the scan result.', links: ['market', 'products', 'listings'] },
    { id: 'products', keys: ['products', 'reusable', 'recycled products', 'bidhaa'], say: 'Reusable products are items made from recovered waste by our partner manufacturers.', links: ['products', 'firms'] },
    { id: 'firms', keys: ['firms', 'manufacturer', 'manufacturers', 'factory', 'factories', 'companies'], say: 'See the verified manufacturing firms that buy and use recovered materials.', links: ['firms'] },
    { id: 'pay', keys: ['pay', 'payment', 'mpesa', 'm-pesa', 'wallet', 'money', 'paid', 'malipo', 'pesa'], say: 'Payments are by M-Pesa. Buyers get a prompt on their phone; sellers and collectors see what they are owed and what was paid in their Wallet.', links: ['wallet', 'orders', 'help'] },
    { id: 'pickup', keys: ['pickup', 'pick up', 'collect', 'collector', 'collection', 'delivery', 'deliver'], say: 'After you list an item, a collector near you accepts the pickup and you can follow them live. Collectors manage jobs in Pickups.', links: ['pickups', 'listings'] },
    { id: 'impact', keys: ['impact', 'co2', 'carbon', 'environment', 'recycled', 'certificate'], say: 'The Impact page shows how many kilograms were recovered and the CO2 saved. You can also get a certificate for your own contribution.', links: ['impact'] },
    { id: 'jobs', keys: ['job', 'jobs', 'career', 'careers', 'vacancy', 'vacancies', 'hiring', 'work for you', 'apply', 'position', 'positions', 'cv', 'kazi'], say: 'Open positions are on the Careers page. To apply you go through 3 quick steps: your details, your CV (PDF or Word), then a short note. Our AI checks that your CV is complete, a person reviews it, and you get an email at every step with what to do next.', links: ['careers'] },
    { id: 'account', keys: ['sign up', 'signup', 'register', 'create account', 'join', 'new account', 'jisajili'], say: D.auth ? 'You are already signed in. Open your dashboard to continue.' : 'Creating an account is free and takes a minute.', links: D.auth ? ['dash'] : ['signup', 'login'] },
    { id: 'login', keys: ['login', 'log in', 'sign in', 'ingia'], say: D.auth ? 'You are signed in already.' : 'Use the sign-in page. Forgot your password? There is a reset link there.', links: D.auth ? ['dash', 'profile'] : ['login', 'signup'] },
    { id: 'password', keys: ['forgot password', 'reset password', 'password', 'cannot login', "can't login"], say: 'On the sign-in page choose "Forgot password". A reset link is emailed to you and works once.', links: ['login', 'support'] },
    { id: 'support', keys: ['support', 'help', 'problem', 'issue', 'complaint', 'agent', 'human', 'ticket', 'msaada', 'assist'], say: 'I can point you to people. Signed-in members can open a ticket and chat with an agent live. For anything else use the Help centre or the contact form.', links: ['tickets', 'help', 'contact'] },
    { id: 'contact', keys: ['contact', 'email', 'call', 'phone', 'reach', 'address', 'whatsapp', 'wasiliana'], say: function () { return 'You can reach the team by email at ' + D.email + ', or send a message from the contact form in the Help centre. Replies come by email.'; }, links: ['contact', 'help'] },
    { id: 'privacy', keys: ['privacy', 'data', 'delete my data', 'terms', 'policy', 'safe', 'secure', 'location'], say: 'We only share your pickup point with the people on your pickup or order. You can download or delete your data from Profile.', links: ['privacy', 'terms', 'profile'] },
    { id: 'app', keys: ['app', 'install', 'download', 'android', 'iphone', 'ios', 'home screen', 'apk'], say: 'You can take CircularAI in your pocket: download the Android app, or on iPhone tap Share, then Add to Home Screen. The install section on the home page has the QR code.', links: ['home'] },
    { id: 'lang', keys: ['swahili', 'kiswahili', 'language', 'english', 'lugha'], say: 'Use the language switch in the top bar to change between English and Swahili.', links: [] }
  ];
  var NAV_WORDS = /^(go to|goto|take me to|take me|open|show me|show|navigate to|navigate|visit|nipeleke|fungua|enda)\b/;

  function words(s) { return (' ' + s.toLowerCase().replace(/[^a-z0-9+'\- ]+/g, ' ').replace(/\s+/g, ' ') + ' '); }
  function score(text, keys) {
    var w = words(text), n = 0;
    keys.forEach(function (k) { if (w.indexOf(' ' + k + ' ') > -1) n += k.indexOf(' ') > -1 ? 2 : 1; });
    return n;
  }
  var STOP = ' i a an the is are do does can how what to my me you your of for in on it and or with be this that '.split(' ');
  function faqFind(text) {
    var tw = words(text).trim().split(' ').filter(function (x) { return x.length > 2 && STOP.indexOf(x) < 0; });
    if (!tw.length) return null;
    var best = null, bs = 0;
    (D.faq || []).forEach(function (f) {
      var hay = words(f.q + ' ' + f.a), s = 0;
      tw.forEach(function (x) { if (hay.indexOf(' ' + x) > -1) s += (words(f.q).indexOf(' ' + x) > -1 ? 2 : 1); });
      if (s > bs) { bs = s; best = f; }
    });
    return bs >= 3 ? best : null;
  }

  var PAGE_MATCH = [
    ['home', ['home', 'homepage', 'main page', 'nyumbani']], ['how', ['how it works']], ['market', ['marketplace', 'market', 'soko']],
    ['scan', ['scan', 'ai scan']], ['products', ['products', 'reusable products']], ['firms', ['firms', 'manufacturers', 'manufacturing firms']],
    ['impact', ['impact']], ['careers', ['careers', 'jobs', 'vacancies']], ['help', ['help centre', 'help center', 'help', 'faq']],
    ['support', ['support']], ['tickets', ['ticket', 'tickets']], ['login', ['login', 'sign in']], ['signup', ['sign up', 'register']],
    ['terms', ['terms']], ['privacy', ['privacy']], ['dash', ['dashboard']], ['wallet', ['wallet']], ['orders', ['orders']],
    ['pickups', ['pickups', 'pickup']], ['notes', ['notifications']], ['profile', ['profile', 'account']], ['listings', ['my listings']],
    ['chat', ['messages', 'chat']], ['contact', ['contact', 'contact us']]
  ];
  function navTarget(text) {
    var t = text.toLowerCase().replace(NAV_WORDS, '').replace(/\b(the|page|please|my)\b/g, ' ').replace(/\s+/g, ' ').trim();
    if (!t) return null;
    var best = null, bl = 0;
    PAGE_MATCH.forEach(function (m) { m[1].forEach(function (k) { if ((' ' + t + ' ').indexOf(' ' + k + ' ') > -1 && k.length > bl) { best = m[0]; bl = k.length; } }); });
    return best;
  }

  function answer(text) {
    var t = text.trim();
    var isNav = NAV_WORDS.test(t.toLowerCase());
    if (isNav) {
      var k = navTarget(t);
      if (k) return { say: 'Taking you to ' + P[k][0] + '.', links: [k], go: P[k][1] };
    }
    var best = null, bs = 0;
    INTENTS.forEach(function (i) { var s = score(t, i.keys); if (s > bs) { bs = s; best = i; } });
    var f = faqFind(t);
    if (f && bs < 3) return { say: f.a, links: ['help'], title: f.q };
    if (best && bs > 0) return { say: typeof best.say === 'function' ? best.say() : best.say, links: best.links };
    var k2 = navTarget(t);
    if (k2) return { say: 'Here is ' + P[k2][0] + '.', links: [k2] };
    return { say: 'I am not sure I understood. I can show you pages, explain how CircularAI works, help with payments, jobs or support. Try one of the options below, or contact the team.', links: ['help', 'contact', 'tickets'] };
  }

  /* ---------------------------------------------------------------- chat window */
  function add(who, text, links) {
    var m = document.createElement('div');
    m.className = 'caa-m ' + (who === 'me' ? 'caa-me' : 'caa-bot');
    m.textContent = text;
    if (links && links.length) {
      var box = document.createElement('div'); box.className = 'caa-links';
      links.forEach(function (l) {
        var a = document.createElement('a'); a.href = l.href; a.textContent = l.label; box.appendChild(a);
      });
      m.appendChild(box);
    }
    body.appendChild(m); body.scrollTop = body.scrollHeight;
    return m;
  }
  function typing() {
    var m = document.createElement('div'); m.className = 'caa-m caa-bot caa-typing'; m.innerHTML = '<span></span><span></span><span></span>';
    body.appendChild(m); body.scrollTop = body.scrollHeight; return m;
  }
  function ask(text) {
    text = (text || '').trim(); if (!text) return;
    add('me', text); input.value = '';
    var t = typing();
    setTimeout(function () {
      t.remove();
      var r = answer(text), links = (r.links || []).map(function (x) { return typeof x === 'string' ? { label: P[x][0], href: P[x][1] } : x; });
      add('bot', r.say, links);
      speak(r.say);
      if (r.go) setTimeout(function () { location.href = r.go; }, 1400);
      store.set('ca.asst.seen', '1');
    }, 380);
  }
  function setChips() {
    var list = D.auth
      ? [['Dashboard', 'go to dashboard'], ['Wallet', 'wallet'], ['AI Scan', 'scan'], ['Marketplace', 'marketplace'], ['Support', 'support'], ['Contact', 'contact']]
      : [['How it works', 'how it works'], ['Marketplace', 'marketplace'], ['Careers', 'jobs'], ['Support', 'support'], ['Contact', 'contact'], ['Sign up', 'sign up']];
    chips.innerHTML = '';
    list.forEach(function (c) {
      var b = document.createElement('button'); b.type = 'button'; b.textContent = c[0];
      b.onclick = function () { ask(c[1]); }; chips.appendChild(b);
    });
  }

  /* ---------------------------------------------------------------- voice out */
  var speakOn = store.get('ca.asst.speak', '1') === '1', synth = window.speechSynthesis;
  var speakBtn = $('caaSpeak');
  function paintSpeak() { speakBtn.setAttribute('aria-pressed', speakOn ? 'true' : 'false'); speakBtn.textContent = speakOn ? '🔊' : '🔇'; }
  // A soft, calm woman's voice: pick the best-sounding female voice the device has.
  var FEMALE = ['aria', 'jenny', 'zira', 'samantha', 'google uk english female', 'google us english', 'libby', 'sonia', 'natasha', 'hazel', 'susan', 'karen', 'tessa', 'moira', 'fiona', 'victoria', 'allison', 'ava', 'serena', 'female', 'woman', 'catherine', 'linda', 'heera', 'neerja', 'zuri'];
  var MALE = ['david', 'mark', 'george', 'guy', 'daniel', 'alex', 'fred', 'james', 'ryan', 'thomas', 'male', 'rishi', 'oliver', 'arthur', 'richard', 'brian', 'christopher', 'eric', 'roger', 'steffan', 'prabhat', 'abeo'];
  function pickVoice(lang) {
    var vs = synth ? synth.getVoices() : [], pre = lang.slice(0, 2);
    var pool = vs.filter(function (v) { return v.lang.replace('_', '-').slice(0, 2) === pre; });
    if (!pool.length) pool = vs;
    function female(v) { var n = v.name.toLowerCase(); return FEMALE.some(function (f) { return n.indexOf(f) > -1; }) && !MALE.some(function (m) { return n.indexOf(m) > -1; }); }
    var best = null, bs = -1;
    pool.forEach(function (v) {
      var n = v.name.toLowerCase(), s = 0;
      if (female(v)) s += 10;
      else if (MALE.some(function (m) { return n.indexOf(m) > -1; })) s -= 10;
      if (/natural|neural|online/.test(n)) s += 5;          // the smoother, human-sounding voices
      if (v.lang.replace('_', '-') === lang) s += 3;
      if (/en-ke|en-gb|en-us/i.test(v.lang)) s += 1;
      if (s > bs) { bs = s; best = v; }
    });
    return best;
  }
  function speak(text) {
    if (!speakOn || !synth || !text) return;
    try {
      synth.cancel();
      var clean = text.replace(/https?:\/\/\S+/g, '').replace(/[\u{1F300}-\u{1FAFF}]/gu, '').replace(/\s+/g, ' ');
      var lang = (document.documentElement.lang || 'en').slice(0, 2) === 'sw' ? 'sw-KE' : 'en-GB';
      var v = pickVoice(lang), u = new SpeechSynthesisUtterance(clean);
      u.lang = v ? v.lang : lang;
      if (v) u.voice = v;
      u.rate = 0.92;    // unhurried
      u.pitch = 1.12;   // a little higher and softer
      u.volume = 0.9;
      synth.speak(u);
    } catch (e) {}
  }
  if (synth && synth.addEventListener) synth.addEventListener('voiceschanged', function () { synth.getVoices(); });
  if (!synth) { speakBtn.hidden = true; }
  speakBtn.onclick = function () { speakOn = !speakOn; store.set('ca.asst.speak', speakOn ? '1' : '0'); if (!speakOn && synth) synth.cancel(); paintSpeak(); };
  paintSpeak();

  /* ---------------------------------------------------------------- voice in */
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition, rec = null, listening = false, mic = $('caaMic'), status = $('caaStatus');
  if (!SR) { mic.hidden = true; }
  else {
    mic.onclick = function () {
      if (listening) { rec && rec.stop(); return; }
      try {
        if (synth) synth.cancel();
        rec = new SR();
        rec.lang = (document.documentElement.lang || 'en').slice(0, 2) === 'sw' ? 'sw-KE' : 'en-KE';
        rec.interimResults = true; rec.maxAlternatives = 1; rec.continuous = false;
        var finalText = '';
        rec.onstart = function () { listening = true; mic.classList.add('rec'); status.textContent = 'Listening... speak now'; };
        rec.onresult = function (e) {
          var s = ''; for (var i = e.resultIndex; i < e.results.length; i++) { s += e.results[i][0].transcript; if (e.results[i].isFinal) finalText = s; }
          input.value = s;
        };
        rec.onerror = function (e) {
          status.textContent = e.error === 'not-allowed' ? 'Microphone blocked. Allow it in your browser, or type instead.' : 'Could not hear you. Try again or type.';
        };
        rec.onend = function () {
          listening = false; mic.classList.remove('rec');
          if (finalText) { status.textContent = 'AI-powered · here to help'; ask(finalText); }
          else if (status.textContent.indexOf('Listening') === 0) status.textContent = 'AI-powered · here to help';
        };
        rec.start();
      } catch (e) { status.textContent = 'Voice is not available here. Please type.'; }
    };
  }

  /* ---------------------------------------------------------------- open / close */
  function open(v) {
    root.dataset.open = v ? '1' : '0'; panel.hidden = !v; orb.setAttribute('aria-expanded', v ? 'true' : 'false');
    if (v) {
      if (!body.children.length) {
        add('bot', (D.name ? 'Hi ' + D.name + '! ' : 'Hi! ') + 'I am the CircuraAI Assistant. I can take you to any page, explain how things work, point you to support, and I can listen if you tap the microphone.');
        setChips();
      }
      if (!mobile()) setTimeout(function () { input.focus(); }, 60);
    } else { if (synth) synth.cancel(); if (listening && rec) rec.stop(); }
    store.set('ca.asst.open', v ? '1' : '0');
  }
  $('caaClose').onclick = function () { open(false); orb.focus(); };
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && root.dataset.open === '1') open(false); });
  $('caaForm').onsubmit = function (e) { e.preventDefault(); ask(input.value); };

  /* ---------------------------------------------------------------- pinning and dragging */
  var pos = store.get('ca.asst.pos', 'br');
  if (POS.indexOf(pos) < 0) pos = 'br';
  function setPos(p) {
    pos = p; POS.forEach(function (x) { root.classList.remove('caa-' + x); }); root.classList.add('caa-' + p);
    root.style.top = root.style.left = root.style.right = root.style.bottom = '';
    store.set('ca.asst.pos', p);
    [].forEach.call(document.querySelectorAll('#caaPos [data-pos]'), function (b) { b.classList.toggle('on', b.dataset.pos === p); });
  }
  [].forEach.call(document.querySelectorAll('#caaPos [data-pos]'), function (b) { b.onclick = function () { setPos(b.dataset.pos); $('caaPos').hidden = true; }; });
  $('caaPosBtn').onclick = function () { var p = $('caaPos'); p.hidden = !p.hidden; };

  var drag = null, moved = false;
  root.addEventListener('dragstart', function (e) { e.preventDefault(); });
  document.addEventListener('dragstart', function (e) { if (drag) e.preventDefault(); });
  orb.addEventListener('pointerdown', function (e) {
    if (mobile()) return;
    var r = root.getBoundingClientRect();
    drag = { dx: e.clientX - r.left, dy: e.clientY - r.top, x: e.clientX, y: e.clientY, w: r.width, h: r.height };
    moved = false;
    if (e.pointerType === 'mouse') e.preventDefault();
    try { orb.setPointerCapture(e.pointerId); } catch (x) {}
  });
  orb.addEventListener('pointermove', function (e) {
    if (!drag) return;
    if (!moved && Math.abs(e.clientX - drag.x) + Math.abs(e.clientY - drag.y) < 6) return;
    if (!moved) { moved = true; root.classList.add('caa-drag'); panel.style.visibility = 'hidden'; }
    root.style.left = Math.max(4, Math.min(innerWidth - drag.w - 4, e.clientX - drag.dx)) + 'px';
    root.style.top = Math.max(4, Math.min(innerHeight - drag.h - 4, e.clientY - drag.dy)) + 'px';
    root.style.right = root.style.bottom = 'auto';
  });
  function endDrag(e) {
    if (!drag) return;
    var was = moved; drag = null; panel.style.visibility = '';
    if (was) {
      var r = root.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      var col = cx < innerWidth / 2 ? 'l' : 'r', row = cy < innerHeight / 3 ? 't' : cy < innerHeight * 2 / 3 ? 'm' : 'b';
      root.classList.remove('caa-drag'); setPos(row + col);
      orb.dataset.justDragged = '1'; setTimeout(function () { delete orb.dataset.justDragged; }, 50);
    }
  }
  orb.addEventListener('pointerup', endDrag); orb.addEventListener('pointercancel', endDrag);
  orb.addEventListener('click', function () { if (orb.dataset.justDragged) return; open(root.dataset.open !== '1'); });
  window.addEventListener('resize', function () { if (mobile()) { root.style.top = root.style.left = root.style.right = root.style.bottom = ''; } });

  setPos(pos);
  root.hidden = false;
  window.caAssistant = { open: function () { open(true); }, ask: function (t) { open(true); ask(t); } };
  if (store.get('ca.asst.open', '0') === '1' && !mobile()) open(true);
})();
