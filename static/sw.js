const CACHE_NAME = 'edusphere-pro-v5';
const OFFLINE_FALLBACK_URL = '/offline/';
const PRECACHE_URLS = [
  '/',
  '/courses/',
  '/offline/',
  '/static/css/edusphere.css',
  '/static/js/edusphere.js',
  '/static/manifest.json'
];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(cache => cache.addAll(PRECACHE_URLS).catch(() => {}))
  );
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k)))
    )
  );
  self.clients.claim();
});

function isExcludedFromOfflineCache(pathname) {
  return (
    pathname.includes('/live-room/') ||
    pathname.includes('/live/watch/') ||
    pathname.includes('/studio/') ||
    pathname.includes('/streaming/media/') ||
    pathname.includes('/streaming/download/') ||
    pathname.includes('/payments/') ||
    pathname.includes('/campus-ops/documents/') ||
    pathname.startsWith('/api/') ||
    pathname.startsWith('/admin-portal/') ||
    pathname.startsWith('/control-center/') ||
    pathname.startsWith('/django-admin/')
  );
}

self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);
  if (url.origin !== location.origin || isExcludedFromOfflineCache(url.pathname)) {
    return;
  }

  // Static assets: cache-first with background refresh
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      caches.match(event.request).then(cached => {
        const fetched = fetch(event.request)
          .then(resp => {
            if (resp && resp.status === 200) {
              const clone = resp.clone();
              caches.open(CACHE_NAME).then(c => c.put(event.request, clone));
            }
            return resp;
          })
          .catch(() => cached);
        return cached || fetched;
      })
    );
    return;
  }

  // HTML Navigation: network-first with cached fallback -> /offline/
  event.respondWith(
    fetch(event.request)
      .then(response => {
        if (response && response.status === 200 && !event.request.headers.get('Authorization')) {
          const clone = response.clone();
          caches.open(CACHE_NAME).then(cache => cache.put(event.request, clone));
        }
        return response;
      })
      .catch(() => caches.match(event.request).then(cached => cached || caches.match(OFFLINE_FALLBACK_URL)))
  );
});
