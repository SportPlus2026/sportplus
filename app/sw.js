// Service worker di Sport+: l'app si apre anche con rete assente o lenta.
// Tutto si chiede prima alla rete (sempre aggiornato); se manca la rete
// si usa la copia salvata.
const VERSION = 'sp-v46';
const SHELL = [
  '/app/', '/css/sp.css', '/css/app.css', '/js/app.js', '/js/fb.js', '/js/session.js',
  '/js/lib/dom.js', '/js/lib/calc.js', '/js/lib/props.js', '/js/nba.js', '/js/screens.js', '/js/lines.js', '/js/betsui.js', '/js/askui.js', '/js/lib/ask.js', '/js/push.js', '/js/lib/live.js', '/js/lib/dates.js', '/js/lib/teams.js', '/js/lib/teammk.js', '/js/soccer.js', '/js/lib/soccercalc.js', '/js/lib/soccerlive.js', '/js/tennis.js', '/js/lib/tennislive.js', '/js/lib/asksport.js', '/js/lib/datastatus.js', '/js/lib/slips.js', '/js/slipsui.js', '/js/lib/livetext.js', '/js/lib/pitch.js', '/js/lib/court.js', '/js/lib/referee.js', '/js/lib/betstats.js', '/css/views.css', '/js/lib/access.js', '/js/lib/subscription.js', '/firebase-config.js',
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

// Notifiche push: il server manda solo dati, la notifica la mostriamo noi.
self.addEventListener('push', (e) => {
  let d = {};
  try { const j = e.data ? e.data.json() : {}; d = j.data || j.notification || j; } catch { d = { body: e.data ? e.data.text() : '' }; }
  e.waitUntil(self.registration.showNotification(d.title || 'Sport+', {
    body: d.body || '', tag: d.tag || undefined, icon: '/icons/icon-192.png', badge: '/icons/icon-192.png',
    data: { url: d.url || '/app/' }
  }));
});

self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  const url = new URL((e.notification.data && e.notification.data.url) || '/app/', self.location.origin).href;
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
    for (const c of list) if (c.url.startsWith(self.location.origin + '/app')) return c.focus();
    return self.clients.openWindow(url);
  }));
});
