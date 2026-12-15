// Service worker: makes the app work offline after the first visit.
// Bump VERSION whenever you change app files so installed copies update.
const VERSION = 'ffb-grader-v1';

const APP_SHELL = [
  './', './index.html', './styles.css', './manifest.webmanifest',
  './js/app.js', './js/classifier.js', './js/camera.js', './js/grades.js', './js/store.js',
  './icons/icon-192.png', './icons/icon-512.png', './icons/maskable-512.png', './icons/apple-touch-icon.png',
  './vendor/ort/ort.wasm.min.js', './vendor/ort/ort-wasm-simd-threaded.mjs', './vendor/ort/ort-wasm-simd-threaded.wasm',
];
// The model is fetched network-first so a newly exported model.onnx is picked
// up when online, and the cached copy is used offline.
const MODEL_FILES = ['./model/model.onnx', './model/model.json'];

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(VERSION);
    await cache.addAll(APP_SHELL);
    // model.json is optional, model.onnx may not exist yet: don't fail install.
    await Promise.all(MODEL_FILES.map(u => cache.add(u).catch(() => {})));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const k of await caches.keys()) if (k !== VERSION) await caches.delete(k);
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;

  const isModel = url.pathname.includes('/model/');
  const isPage = req.mode === 'navigate';

  if (isModel || isPage) {
    // network first, fall back to cache
    event.respondWith((async () => {
      const cache = await caches.open(VERSION);
      try {
        const res = await fetch(req, { cache: 'no-cache' });
        if (res.ok) cache.put(isPage ? './index.html' : req, res.clone());
        return res;
      } catch {
        const hit = await cache.match(isPage ? './index.html' : req, { ignoreSearch: true });
        return hit || new Response('Offline and not cached', { status: 503 });
      }
    })());
    return;
  }

  // everything else: cache first, then network (and cache it)
  event.respondWith((async () => {
    const cache = await caches.open(VERSION);
    const hit = await cache.match(req, { ignoreSearch: true });
    if (hit) return hit;
    const res = await fetch(req);
    if (res.ok) cache.put(req, res.clone());
    return res;
  })());
});
