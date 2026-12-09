// Calcio in diretta: il telefono legge il risultato da ESPN (lettura pubblica, consentita dal browser),
// solo per le competizioni con partite in corso o appena iniziate. Se ESPN non risponde restano
// i dati del giorno e quelli scritti dal giro di fine partita (sports/soccer/meta/livestate).

const SITE = 'https://site.api.espn.com/apis/site/v2/sports/soccer';
const AHEAD_MIN = 5;     // si comincia a guardare 5 minuti prima del calcio d'inizio
const WINDOW_H = 4;      // e si smette 4 ore dopo (se ESPN non l'ha già data per finita)

const ymd = (d) => d.toISOString().slice(0, 10).replace(/-/g, '');

// Partita da guardare ora?
export function isLiveWindow(m, now) {
  if (m.state === 'post') return false;
  const min = (now - new Date(m.date)) / 60e3;
  return min >= -AHEAD_MIN && min <= WINDOW_H * 60;
}

// Competizioni da leggere, con l'intervallo di date ESPN che contiene le loro partite
export function liveLeagues(day, now) {
  const out = [];
  for (const l of day?.leagues || []) {
    const ms = l.matches.filter((m) => isLiveWindow(m, now));
    if (!ms.length) continue;
    const t = new Date(Math.min(...ms.map((m) => new Date(m.date).getTime())));
    const a = new Date(t); a.setUTCDate(a.getUTCDate() - 1);
    const b = new Date(t); b.setUTCDate(b.getUTCDate() + 1);
    out.push({ slug: l.slug, url: `${SITE}/${l.slug}/scoreboard?dates=${ymd(a)}-${ymd(b)}&limit=200`, ids: ms.map((m) => m.id) });
  }
  return out;
}

// Tabellone ESPN → { id: { state, status, detail, completed, home, away } }
export function parseLive(sb) {
  const out = {};
  for (const ev of sb?.events || []) {
    const c = (ev.competitions || [])[0] || {};
    const st = (c.status || ev.status || {}).type || {};
    const side = (s) => (c.competitors || []).find((x) => x.homeAway === s);
    const sc = (x) => (x && x.score != null && x.score !== '' ? Number(x.score) : null);
    out[String(ev.id)] = { state: st.state, status: st.name, detail: st.shortDetail || st.detail || '', completed: !!st.completed,
      home: sc(side('home')), away: sc(side('away')) };
  }
  return out;
}

// Unisce i risultati alla giornata (copia: la giornata in memoria non cambia)
export function applyLive(day, live) {
  if (!day || !live || !Object.keys(live).length) return day;
  return { ...day, leagues: day.leagues.map((l) => ({ ...l, matches: l.matches.map((m) => {
    const s = live[m.id];
    if (!s || !s.state) return m;
    return { ...m, state: s.state, status: s.status || m.status, detail: s.detail || m.detail,
      home: { ...m.home, score: s.home ?? m.home.score }, away: { ...m.away, score: s.away ?? m.away.score } };
  }) })) };
}

// Legge ESPN per le competizioni in corso (in parallelo). Gli errori si ignorano.
export async function fetchLive(day, now = new Date(), fetchFn = (u, i) => fetch(u, i)) {
  const out = {};
  await Promise.all(liveLeagues(day, now).map(async (l) => {
    try {
      const r = await fetchFn(l.url, { cache: 'no-store' });
      if (!r.ok) return;
      const got = parseLive(await r.json());
      for (const id of l.ids) if (got[id]) out[id] = got[id];
    } catch { /* ESPN non raggiungibile: restano gli altri dati */ }
  }));
  return out;
}
