/* CircularAI service worker.
   - Images, fonts and vendor files: cache-first. Our own .js and .css: network-first, so an update is never hidden by an old copy.
   - Public pages only (home, impact, help, careers...): network-first with an offline fallback.
   - Signed-in pages, payments, chat, HR and APIs are NEVER cached, so nothing private stays on a shared device.
   - Receives web-push notifications and opens the right page when one is tapped. */
const VERSION = 'ca-v3'; // bump when static files change shape: this clears every older cache
const STATIC = VERSION + '-static';
const PAGES = VERSION + '-pages';
const PUBLIC_PAGES = /^\/($|how-it-works\/|impact\/|help\/|careers\/|privacy\/|terms\/|offline\/)/;
const NEVER =
  /^\/(payments|api|ws|console|login|logout|auth|verify|reset|chat|hr|staff|wallet|account|certificate|push)/;

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(PAGES)
      .then((cache) => cache.add('/offline/'))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((k) => !k.startsWith(VERSION)).map((k) => caches.delete(k))),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== location.origin || NEVER.test(url.pathname))
    return;

  if (url.pathname.startsWith('/static/')) {
    const ours = /\.(js|css)$/.test(url.pathname) && !url.pathname.startsWith('/static/vendor/');
    event.respondWith(
      caches.open(STATIC).then((cache) => {
        const fromNetwork = () =>
          fetch(request).then((response) => {
            if (response.ok) cache.put(request, response.clone());
            return response;
          });
        if (ours) return fromNetwork().catch(() => cache.match(request));
        return cache.match(request).then((hit) => hit || fromNetwork());
      }),
    );
    return;
  }

  if (request.mode === 'navigate') {
    const cacheable = PUBLIC_PAGES.test(url.pathname);
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (cacheable && response.ok && !response.redirected) {
            const copy = response.clone();
            caches.open(PAGES).then((cache) => cache.put(request, copy));
          }
          return response;
        })
        .catch(() => caches.match(request).then((hit) => hit || caches.match('/offline/'))),
    );
  }
});

self.addEventListener('push', (event) => {
  let data = { title: 'CircularAI', body: '', url: '/' };
  try {
    data = { ...data, ...event.data.json() };
  } catch (e) {
    /* plain-text push: keep the defaults */
  }
  event.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
      icon: '/static/img/icon-192.png',
      badge: '/static/img/icon-192.png',
      data: { url: data.url },
    }),
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const target = (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(
    self.clients.matchAll({ type: 'window' }).then((windows) => {
      for (const w of windows) {
        if ('focus' in w) {
          w.navigate(target);
          return w.focus();
        }
      }
      return self.clients.openWindow(target);
    }),
  );
});
