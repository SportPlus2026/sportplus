// Service worker di Sport+: l'app si apre anche con rete assente o lenta.
// Tutto si chiede prima alla rete (sempre aggiornato); se manca la rete
// si usa la copia salvata.
const VERSION = 'sp-v6';
const SHELL = [
  '/app/', '/css/sp.css', '/css/app.css', '/js/app.js', '/js/fb.js', '/js/session.js',
  '/js/lib/dom.js', '/js/lib/calc.js', '/js/lib/props.js', '/js/nba.js', '/js/screens.js', '/js/lines.js', '/js/betsui.js', '/js/askui.js', '/js/lib/ask.js', '/js/lib/betstats.js', '/css/views.css', '/js/lib/access.js', '/js/lib/subscription.js', '/firebase-config.js',
  '/vendor/firebase.js', '/manifest.webmanifest', '/icons/icon-192.png',
  '/fonts/inter-latin-400-normal.woff2', '/fonts/inter-latin-600-normal.woff2', '/fonts/space-grotesk-latin-700-normal.woff2'
];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== location.origin) return; // Firebase e altri: sempre in rete
  if (url.pathname.startsWith('/__/')) return; // pagine di login di Firebase
  // Sempre prima la rete (così ogni aggiornamento arriva subito), cache come riserva.
  e.respondWith(fetch(req).then((res) => {
    if (res.ok) { const copy = res.clone(); caches.open(VERSION).then((c) => c.put(req, copy)); }
    return res;
  }).catch(() => caches.match(req).then((r) => r || (req.mode === 'navigate' ? caches.match('/app/') : Response.error()))));
});
