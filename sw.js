


































const VERSION = '5.10';
const CACHE = 'mv-app-' + VERSION;          
const PICS = 'mv-pics';                      
const FONTS = 'mv-fonts';                    
const PICS_MAX = 2500;                       
const FILES = ['./', 'index.html', 'manifest.json', 'icons/icon-192.png', 'icons/icon-512.png', 'icons/apple-touch-icon.png'];
self.addEventListener('message', event => {
  if (event.data === 'MV_VERSION' && event.ports && event.ports[0]) event.ports[0].postMessage(VERSION);
});
const CLEANED = 'abia-warriors al-hilal-omdurman al-nahda al-taee algeciras apr arosa badajoz cd-pamplona ey-pspor fc-sochi fk-zeleziarne-podbrezova fkm-nove-zamky gimn-stica-torrelavega kabuscorp kfum-oslo la-luz latina mfk-zemplin-michalovce otrant-olympic pamplona pau port-fc portugalete radomiak-radom sportivo-luqueno svay-rieng tekstilshchik trival-valderas'.split(' ');   
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(FILES.map(f => new Request(f, {cache: 'reload'})))));
  self.skipWaiting();
});
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key.startsWith('mv-app-') && key !== CACHE)
    .map(key => caches.delete(key)))).then(() => caches.open(PICS)).then(c => Promise.all(CLEANED.map(n => {
      const u = new URL('media/crests/s/' + n + '.webp', self.registration.scope).href;
      return c.match(u, {ignoreSearch: true}).then(hit => hit && fetch(u, {cache: 'reload'}).then(r => r.ok &&
        c.delete(u, {ignoreSearch: true}).then(() => c.put(u, r)))).catch(() => {});
    }))).catch(() => {}));
  self.clients.claim();
});
let trimming = false, lastTrim = 0;
function trimPics() {                       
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
  
  if (url.origin === 'https://fonts.googleapis.com' || url.origin === 'https://fonts.gstatic.com' ||
      (url.origin === self.location.origin && url.pathname.includes('/media/fonts/'))) {   
    event.respondWith(caches.open(FONTS).then(cache => cache.match(req).then(hit => {
      const net = fetch(req).then(r => { if (r && (r.ok || r.type === 'opaque')) cache.put(req, r.clone()).catch(() => {}); return r; });
      if (hit) { event.waitUntil(net.catch(() => {})); return hit; }
      return net;
    })));
    return;
  }
  if (url.origin !== self.location.origin) return;                       
  if (url.pathname.endsWith('feed.json') || /\.(mp4|mov|webm|m4a|mp3)$/i.test(url.pathname)) return;   
  if (url.search.includes('full=')) return;   
  
  if (isPic(url)) {
    const forever = url.pathname.includes('/crests/');
    event.respondWith(caches.open(PICS).then(cache => cache.match(req, {ignoreSearch: forever}).then(hit => {
      if (hit && forever) return hit;           // 219: a team logo never changes: from the phone, no data used
      const net = fetch(req).then(r => savePic(cache, req, r));
      if (hit) { event.waitUntil(net.catch(() => {})); return hit; }
      return net;
    })));
    return;
  }
  
  const root = new URL('./', self.registration.scope).pathname;
  const page = req.mode === 'navigate';
  const shell = url.pathname === root || url.pathname === root + 'index.html' ||
    FILES.some(f => f !== './' && url.pathname === root + f);
  if (!shell) {                                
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
