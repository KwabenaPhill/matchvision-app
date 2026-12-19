// Match Vision app 3.87 (12 Dec: #232 no units on the VIP, #240 taps and close at once, #241 pick marks).
// Match Vision app 3.86 (audit #P1, 11 Dec): members come from the private mailbox, never the public feed.
// 3.85 (#207, 10 Dec 22:10): every download has a time limit; the live banner says how fresh the scores are.
// Match Vision app 3.84 (#204 #201, 10 Dec 18:00): soonest games after the live ones; X on the Short and Correct Score post.
// Match Vision app 3.83 (#203, 10 Dec 15:55): live scores never go back, the phone's own look comes back in 1 minute.
// Match Vision app 3.82 (#202, 10 Dec 15:19): Save to gallery at once (no queue, one tap = one save).
// Match Vision app 3.80 (Philip 10 Dec 13:53, #193 "highly fast like a real app ... save everything on my phone"):
// the app opens AT ONCE from the copy saved on the phone and updates itself quietly in the background.
// Logos and pictures are saved on the phone the first time they show, so they always come, even on weak internet.
// feed.json is still fetched fresh by the app itself (it already shows the last saved picks first).
// Videos and other websites' files are never kept here (only Google's fonts, so the letters show at once).
// Match Vision app 4.37 (19 Dec #551 #554 #556: check next to the correct score, members open at once, no open moves, pictures keep their space); 4.36 (18 Dec #539 small crests first, 4x lighter); 4.35 (18 Dec #536 a lost Single says LOST, #537 one dot on live pills, #538 one LOST look); 4.34 (18 Dec #524 no blink, #525 PREDICTED one line, #526 red Live); 4.33 (18 Dec audit P1 P6: private parts from the mailbox only); was 4.32 (18 Dec #511 #514 #518 #503): pick cards without the grey band, deep ash lost cross, Games card with crests, profit line in parts.
// Match Vision app 4.31 (18 Dec #516): Rollover day buttons work again after tapping a won day.
// Match Vision app 4.30 (16 Dec #480): update first on open, LIVE / REFRESH bar.
// Match Vision app 4.29 (16 Dec #477 #478): VIP asked again until it comes; ESPN live games matched by id.
// Match Vision app 4.21 (15 Dec #430): members Ranked rows no longer shrink to circles.
const VERSION = '4.37';
const CACHE = 'mv-app-' + VERSION;          // the app itself (renewed with every version)
const PICS = 'mv-pics';                      // logos + pictures (kept between versions)
const FONTS = 'mv-fonts';                    // Inter / Outfit letters from Google (kept between versions)
const PICS_MAX = 2500;                       // at most this many pictures saved; the oldest go first
const FILES = ['./', 'index.html', 'manifest.json', 'icons/icon-192.png', 'icons/icon-512.png', 'icons/apple-touch-icon.png'];
self.addEventListener('message', event => {
  if (event.data === 'MV_VERSION' && event.ports && event.ports[0]) event.ports[0].postMessage(VERSION);
});
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(FILES.map(f => new Request(f, {cache: 'reload'})))));
  self.skipWaiting();
});
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key.startsWith('mv-app-') && key !== CACHE)
    .map(key => caches.delete(key)))));
  self.clients.claim();
});
let trimming = false, lastTrim = 0;
function trimPics() {                       // 3.82 (#202): counted at most once a minute, not after every picture
  if (trimming || Date.now() - lastTrim < 60000) return;
  trimming = true;
  lastTrim = Date.now();
  caches.open(PICS).then(cache => cache.keys().then(keys => {
    const extra = keys.length - PICS_MAX;
    return extra > 0 ? Promise.all(keys.slice(0, extra).map(k => cache.delete(k))) : null;
  })).catch(() => {}).then(() => { trimming = false; });
}
function savePic(cache, request, response) {
  if (response && response.ok && response.status === 200 && !response.headers.has('content-range')) {
    cache.put(request, response.clone()).then(trimPics).catch(() => {});
  }
  return response;
}
const isPic = url => /\.(png|jpe?g|webp|gif|svg)$/i.test(url.pathname) && !url.pathname.includes('/icons/');
self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET' || req.headers.has('range')) return;
  const url = new URL(req.url);
  // Google's fonts: saved once, then shown at once (updated quietly)
  if (url.origin === 'https://fonts.googleapis.com' || url.origin === 'https://fonts.gstatic.com') {
    event.respondWith(caches.open(FONTS).then(cache => cache.match(req).then(hit => {
      const net = fetch(req).then(r => { if (r && (r.ok || r.type === 'opaque')) cache.put(req, r.clone()).catch(() => {}); return r; });
      if (hit) { event.waitUntil(net.catch(() => {})); return hit; }
      return net;
    })));
    return;
  }
  if (url.origin !== self.location.origin) return;                       // other websites: untouched
  if (url.pathname.endsWith('feed.json') || /\.(mp4|mov|webm|m4a|mp3)$/i.test(url.pathname)) return;   // data + videos: untouched
  if (url.search.includes('full=')) return;   // 3.82 (#202): a Save to gallery goes straight to the internet, never stored or queued
  // Logos and pictures: from the phone at once. Team logos never change; other pictures update quietly behind.
  if (isPic(url)) {
    const forever = url.pathname.includes('/crests/');
    event.respondWith(caches.open(PICS).then(cache => cache.match(req, {ignoreSearch: forever}).then(hit => {
      const net = fetch(req).then(r => savePic(cache, req, r));
      if (hit) { if (!forever) event.waitUntil(net.catch(() => {})); return hit; }
      return net;
    })));
    return;
  }
  // The app itself (page, manifest, icons): from the phone at once, updated quietly in the background.
  const root = new URL('./', self.registration.scope).pathname;
  const page = req.mode === 'navigate';
  const shell = url.pathname === root || url.pathname === root + 'index.html' ||
    FILES.some(f => f !== './' && url.pathname === root + f);
  if (!shell) {                                // other pages (join, transfer ...): as before, internet first
    event.respondWith(fetch(req).then(r => { if (r && r.ok) { const c = r.clone(); caches.open(CACHE).then(k => k.put(req, c)); } return r; })
      .catch(() => caches.match(req)));
    return;
  }
  event.respondWith(caches.open(CACHE).then(cache => cache.match(req, {ignoreSearch: page}).then(hit => {
    const net = fetch(req).then(r => { if (r && r.ok) cache.put(page ? 'index.html' : req, r.clone()).catch(() => {}); return r; });
    const saved = hit || (page ? cache.match('index.html') : undefined);
    return Promise.resolve(saved).then(s => {
      if (s) { event.waitUntil(net.catch(() => {})); return s; }
      return net.catch(() => caches.match('index.html'));
    });
  })));
});
