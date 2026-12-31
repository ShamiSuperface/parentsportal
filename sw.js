/* Service worker for parentsportal.org.il: lets the installed app open without a network.
   Pages and site files: network first, so data updates arrive as soon as they are published.
   If the network is missing, or slow (over 4 seconds) for a page that was opened before,
   the saved copy opens. A page never opened before shows the offline page.
   Nothing is sent from here. The usage counter (a POST) passes through untouched.
   Bump VERSION when this file or offline.html changes. */
const VERSION = 'pp-v1';
const CORE = ['/', '/offline.html', '/manifest.webmanifest', '/cities.json', '/icons/icon-192.png', '/icons/icon-512.png'];
const FONTS = /^https:\/\/fonts\.(googleapis|gstatic)\.com\//;

self.addEventListener('install', e => {
  e.waitUntil(caches.open(VERSION).then(c => c.addAll(CORE)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(ks => Promise.all(ks.filter(k => k !== VERSION).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

async function fromNetwork(e, key, wait, page) {
  const cache = await caches.open(VERSION);
  const net = fetch(e.request).then(res => {
    if (res.ok && !res.redirected) cache.put(key, res.clone());
    // a page that moved (for example /holon to /holon/) must reach the browser as a redirect
    return page && res.redirected ? Response.redirect(res.url, 301) : res;
  });
  e.waitUntil(net.catch(() => {}));
  const saved = await cache.match(key);
  if (!saved) return net.catch(() => page ? caches.match('/offline.html') : Response.error());
  if (!wait) return net.catch(() => saved);
  const slow = new Promise(r => setTimeout(() => r(saved), wait));
  return Promise.race([net.catch(() => saved), slow]);
}

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin === location.origin) {
    const page = req.mode === 'navigate';
    // walk.js and addr.js hold the data of the largest city pages (tools/big_pages.py): same rule as the page itself
    const data = /\/(walk|addr)\.js$/.test(url.pathname);
    e.respondWith(fromNetwork(e, url.origin + url.pathname, page || data ? 4000 : 0, page));
    return;
  }
  if (FONTS.test(req.url)) {
    // a font address never changes its content: saved copy first
    e.respondWith(caches.open(VERSION).then(c => c.match(req).then(m => m || fetch(req).then(res => {
      if (res.ok || res.type === 'opaque') c.put(req, res.clone());
      return res;
    }))));
  }
});
