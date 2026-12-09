// Calcio in diretta: il telefono legge il risultato da ESPN (lettura pubblica, consentita dal browser),
// solo per le competizioni con partite in corso o appena iniziate. Se ESPN non risponde restano
// i dati del giorno e quelli scritti dal giro di fine partita (sports/soccer/meta/livestate).

const SITE = 'https://site.api.espn.com/apis/site/v2/sports/soccer';
const AHEAD_MIN = 5;     // si comincia a guardare 5 minuti prima del calcio d'inizio
const WINDOW_H = 4;      // e si smette 4 ore dopo (se ESPN non l'ha già data per finita)

const nyYmd = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit' });
// ESPN accetta un giorno solo e raggruppa per data di New York; se diversa si prova anche quella UTC
export const espnDates = (iso) => [...new Set([nyYmd.format(new Date(iso)).replace(/-/g, ''), new Date(iso).toISOString().slice(0, 10).replace(/-/g, '')])];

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
    const dates = [...new Set(ms.flatMap((m) => espnDates(m.date)))];
    out.push({ slug: l.slug, urls: dates.map((d) => `${SITE}/${l.slug}/scoreboard?dates=${d}`), ids: ms.map((m) => m.id) });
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
    for (const url of l.urls) {
      try {
        const r = await fetchFn(url, { cache: 'no-store' });
        if (!r.ok) continue;
        const got = parseLive(await r.json());
        for (const id of l.ids) if (got[id]) out[id] = got[id];
      } catch { /* ESPN non raggiungibile: restano gli altri dati */ }
      if (l.ids.every((id) => out[id])) break;
    }
  }));
  return out;
}
