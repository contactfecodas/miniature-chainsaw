const CACHE_NAME = 'fecodas-pwa-v25';
const APP_SHELL = [
  '/',
  '/manifest.json',
  '/static/css/styles.css?v=25',
  '/static/icons/fecodas-logo.svg',
  '/static/icons/fecodas-stamp.png',
  '/static/icons/fecodas-stamp-light.png',
  '/static/js/i18n.js?v=25',
  '/static/js/api.js?v=25',
  '/static/js/views-core.js?v=25',
  '/static/js/views-modules.js?v=25',
  '/static/js/app.js?v=25'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET') return;

  // Network-first for API calls (graceful offline fallback)
  if (url.pathname.startsWith('/api/')) {
    event.respondWith(
      fetch(event.request)
        .then((res) => {
          if (res.ok && (url.pathname.includes('/catalog') || url.pathname.includes('/events') || url.pathname.includes('/my-card'))) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((c) => c.put(event.request, copy));
          }
          return res;
        })
        .catch(() => caches.match(event.request).then((cached) => cached || new Response(
          JSON.stringify({ detail: 'Connexion internet indisponible (mode hors-ligne).' }),
          { status: 503, headers: { 'Content-Type': 'application/json' } }
        )))
    );
    return;
  }

  // Network-first (no-cache) for HTML/JS/CSS/manifest so installed PWA ALWAYS gets updates immediately when online,
  // with automatic offline fallback to cached app shell!
  event.respondWith(
    fetch(event.request, { cache: 'no-cache' })
      .then((res) => {
        if (res.ok) {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((c) => c.put(event.request, copy));
        }
        return res;
      })
      .catch(() => caches.match(event.request).then((cached) => cached || caches.match('/')))
  );
});
