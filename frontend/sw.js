const CACHE_NAME = 'fecodas-pwa-v14';
const APP_SHELL = [
  '/',
  '/manifest.json',
  '/static/css/styles.css',
  '/static/icons/fecodas-logo.svg',
  '/static/icons/fecodas-stamp.png',
  '/static/icons/fecodas-stamp-light.png',
  '/static/js/i18n.js',
  '/static/js/api.js',
  '/static/js/views-core.js',
  '/static/js/views-modules.js',
  '/static/js/app.js'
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

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET') return;

  // Network-first for API calls (graceful offline fallback)
  if (url.pathname.startsWith('/api/')) {
    event.respondWith(
      fetch(event.request)
        .then((res) => {
          if (res.ok && (url.pathname.includes('/catalog') || url.pathname.includes('/events'))) {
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

  // Stale-while-revalidate for static PWA assets
  event.respondWith(
    caches.match(event.request).then((cached) => {
      const networkFetch = fetch(event.request)
        .then((res) => {
          if (res.ok) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((c) => c.put(event.request, copy));
          }
          return res;
        })
        .catch(() => cached);
      return cached || networkFetch;
    })
  );
});
