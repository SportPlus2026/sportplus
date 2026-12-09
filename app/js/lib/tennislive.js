// Tennis in diretta: il telefono legge il tabellone ESPN (ATP o WTA) solo se ci sono partite in corso
// o in programma a breve. Gli orari sono indicativi («a seguire»): si guarda fino a 10 ore dopo.
import { espnDates } from './soccerlive.js';

const SITE = 'https://site.api.espn.com/apis/site/v2/sports/tennis';
const AHEAD_MIN = 5, WINDOW_H = 10;

export function isLiveWindow(m, now) {
  if (m.state === 'post') return false;
  const min = (now - new Date(m.d)) / 60e3;
  return min >= -AHEAD_MIN && min <= WINDOW_H * 60;
}

export function liveTours(day, now) {
  const by = {};
  for (const t of day?.tournaments || []) {
    for (const m of t.matches) {
      if (!isLiveWindow(m, now)) continue;
      const tour = m.g === 'M' ? 'atp' : 'wta';
      const x = (by[tour] ||= { tour, ids: [], dates: new Set() });
      x.ids.push(m.id); espnDates(m.d).forEach((d) => x.dates.add(d));
    }
  }
  return Object.values(by).map((x) => ({ tour: x.tour, ids: x.ids, urls: [...x.dates].map((d) => `${SITE}/${x.tour}/scoreboard?dates=${d}`) }));
}

const num = (x) => { const n = Number(x); return Number.isFinite(n) ? Math.round(n) : null; };
export function parseLive(sb) {
  const out = {};
  for (const ev of sb?.events || []) for (const g of ev.groupings || []) for (const c of g.competitions || []) {
    const st = (c.status || {}).type || {};
    const cs = [...(c.competitors || [])].sort((a, b) => (a.order || 0) - (b.order || 0));
    if (cs.length !== 2) continue;
    const la = cs[0].linescores || [], lb = cs[1].linescores || [];
    const s = la.map((x, i) => [num(x.value), num(lb[i]?.value), num(x.tiebreak), num(lb[i]?.tiebreak)]).filter((x) => x[0] != null && x[1] != null);
    out[String(c.id)] = { state: st.state, st: st.name, detail: st.shortDetail || st.detail || '', s,
      w: cs[0].winner ? 1 : cs[1].winner ? 2 : null };
  }
  return out;
}

export function applyLive(day, live) {
  if (!day || !live || !Object.keys(live).length) return day;
  return { ...day, tournaments: day.tournaments.map((t) => ({ ...t, matches: t.matches.map((m) => {
    const x = live[m.id];
    return x && x.state ? { ...m, state: x.state, st: x.st || m.st, detail: x.detail || m.detail, s: x.s || m.s, w: x.w ?? m.w } : m;
  }) })) };
}

export async function fetchLive(day, now = new Date(), fetchFn = (u, i) => fetch(u, i)) {
  const out = {};
  await Promise.all(liveTours(day, now).map(async (t) => {
    for (const url of t.urls) {
      try {
        const r = await fetchFn(url, { cache: 'no-store' });
        if (!r.ok) continue;
        const got = parseLive(await r.json());
        for (const id of t.ids) if (got[id]) out[id] = got[id];
      } catch { /* ESPN non raggiungibile */ }
      if (t.ids.every((id) => out[id])) break;
    }
  }));
  return out;
}
