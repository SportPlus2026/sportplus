// Sport+ live — l'orologio. ESPN non risponde alle richieste che arrivano da
// Cloudflare, quindi qui non si legge ESPN: ogni 15 minuti si guarda nel
// database se ci sono partite vicine, in corso o da chiudere e, solo allora,
// si avvia il giro live su GitHub (pipeline/live_nba.py), che legge ESPN.
import { accessToken, Firestore } from './google.js';

const REPO = 'SportPlus2026/sportplus';
const WORKFLOW = 'live.yml';
const NBA_WORKFLOW = 'nba.yml';
const BEFORE_H = 2;      // si comincia 2 ore prima della prima partita
const STALE_H = 5;       // una partita "da giocare" da più di 5 ore senza notizie: si lascia perdere
const MAX_TRIES = 3;

const fmt = (tz, opt) => new Intl.DateTimeFormat('en-CA', { timeZone: tz, ...opt });
export const nyDate = (d) => fmt('America/New_York', { year: 'numeric', month: '2-digit', day: '2-digit' }).format(d);
const nyHour = (d) => Number(fmt('America/New_York', { hour: '2-digit', hourCycle: 'h23' }).format(d));
export const shift = (iso, n) => { const d = new Date(iso + 'T12:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
export const datesFor = (now) => (nyHour(now) < 6 ? [shift(nyDate(now), -1), nyDate(now)] : [nyDate(now)]);

// Serve un giro live? (pura, provata nei test)
export function needLive(days, now) {
  const reasons = [];
  for (const { day, scores } of days) {
    for (const g of day?.games || []) {
      const s = scores?.games?.[g.id] || {};
      const state = s.state || g.state;
      const done = s.completed ?? g.completed;
      const settled = scores?.settled?.[g.id];
      const toTip = (new Date(g.date) - now) / 3600e3;
      if (state === 'in') reasons.push(`${g.id} in corso`);
      else if (done) { if (settled !== 'done' && !(settled >= MAX_TRIES)) reasons.push(`${g.id} da chiudere`); }
      else if (state === 'pre' && toTip < BEFORE_H && toTip > -STALE_H) reasons.push(`${g.id} inizia tra ${Math.round(toTip * 60)} min`);
    }
  }
  return reasons;
}

// NBA: un giro completo tra 50 e 25 minuti prima della palla a due (infortuni e linee dell'ultimo momento),
// finché il giro non segna la partita come aggiornata (sports/nba/days/{data}/live/pre)
export const PRE_FROM = 25, PRE_TO = 50;
export function needNbaPre(days, now) {
  const reasons = [];
  for (const { day, scores, pre } of days) {
    for (const g of day?.games || []) {
      const state = scores?.games?.[g.id]?.state || g.state;
      if (state !== 'pre' || pre?.games?.[g.id]) continue;
      const toTip = (new Date(g.date) - now) / 60e3;
      if (toTip >= PRE_FROM && toTip <= PRE_TO) reasons.push(`${g.id} pre-partita`);
    }
  }
  return reasons;
}

// Calcio: partite iniziate da almeno 105 minuti, non ancora chiuse (stesse regole di pipeline/live_soccer.py)
const SOCCER_DUE_MIN = 105, SOCCER_GIVE_UP_H = 10;
export function needSoccer(live, state, now) {
  const reasons = [];
  for (const [id, f] of Object.entries(live?.fixtures || {})) {
    const s = state?.settled?.[id];
    if (s === 'done' || (typeof s === 'number' && s >= MAX_TRIES)) continue;
    const age = (now - new Date(f.t)) / 60e3;
    if (age >= SOCCER_DUE_MIN && age <= SOCCER_GIVE_UP_H * 60) reasons.push(`calcio ${id} da chiudere`);
  }
  return reasons;
}

// Calcio: formazione ufficiale tra 55 e 25 minuti prima del calcio d'inizio, finché non è stata letta (pipeline/live_soccer.py)
const LINEUP_FROM = 25, LINEUP_TO = 55;
export function needLineups(live, state, now) {
  const reasons = [];
  for (const [id, f] of Object.entries(live?.fixtures || {})) {
    if (state?.lineups?.[id]) continue;
    const toKick = (new Date(f.t) - now) / 60e3;
    if (toKick >= LINEUP_FROM && toKick <= LINEUP_TO) reasons.push(`calcio ${id} formazioni`);
  }
  return reasons;
}

// Tennis: orari indicativi; da 90 minuti dopo l'orario previsto a 16 ore dopo, una volta all'ora (pipeline/live_tennis.py)
const TENNIS_DUE_MIN = 90, TENNIS_GIVE_UP_H = 16, TENNIS_TRIES = 6;
export function needTennis(live, state, now) {
  if (now.getUTCMinutes() >= 15) return [];          // solo al primo quarto d'ora di ogni ora
  const reasons = [];
  for (const [id, f] of Object.entries(live?.fixtures || {})) {
    const s = state?.settled?.[id];
    if (s === 'done' || (typeof s === 'number' && s >= TENNIS_TRIES)) continue;
    const age = (now - new Date(f.t)) / 60e3;
    if (age >= TENNIS_DUE_MIN && age <= TENNIS_GIVE_UP_H * 60) reasons.push(`tennis ${id} da chiudere`);
  }
  return reasons;
}

export async function check(env, now = new Date(), { dispatch = true, fetchFn = fetch } = {}) {
  const sa = JSON.parse(env.SA_JSON);
  const db = new Firestore(sa.project_id, await accessToken(sa, fetchFn, now.getTime()), fetchFn);
  const days = [];
  for (const date of datesFor(now)) {
    const day = (await db.get(`sports/nba/days/${date}`))?.data;
    if (!day) continue;
    days.push({ day, scores: (await db.get(`sports/nba/days/${date}/live/scores`))?.data || null,
      pre: (await db.get(`sports/nba/days/${date}/live/pre`))?.data || null });
  }
  const reasons = needLive(days, now);
  const preReasons = needNbaPre(days, now);
  let soccer = 'non letto';
  try {
    const live = (await db.get('sports/soccer/meta/live'))?.data;
    soccer = Object.keys(live?.fixtures || {}).length;
    if (live) {
      const lstate = (await db.get('sports/soccer/meta/livestate'))?.data || null;
      reasons.push(...needSoccer(live, lstate, now), ...needLineups(live, lstate, now));
    }
  } catch (e) { console.log('calcio', e.message); soccer = 'errore: ' + e.message; }
  let tennis = 'non letto';
  try {
    const live = (await db.get('sports/tennis/meta/live'))?.data;
    tennis = Object.keys(live?.fixtures || {}).length;
    if (live) reasons.push(...needTennis(live, (await db.get('sports/tennis/meta/livestate'))?.data || null, now));
  } catch (e) { console.log('tennis', e.message); tennis = 'errore: ' + e.message; }
  const run = async (workflow, body) => {
    const r = await fetchFn(`https://api.github.com/repos/${REPO}/actions/workflows/${workflow}/dispatches`, {
      method: 'POST', body: JSON.stringify(body),
      headers: { authorization: 'Bearer ' + env.GH_TOKEN, accept: 'application/vnd.github+json', 'user-agent': 'sportplus-live',
        'x-github-api-version': '2022-11-28', 'content-type': 'application/json' } });
    if (r.status !== 204) throw new Error('GitHub ' + r.status + ' ' + (await r.text()).slice(0, 200));
  };
  let started = false, preStarted = false;
  if (reasons.length && dispatch) { await run(WORKFLOW, { ref: 'main' }); started = true; }
  // giro NBA completo prima della palla a due (scrive davvero: i giri avviati a mano partono in prova)
  if (preReasons.length && dispatch) { await run(NBA_WORKFLOW, { ref: 'main', inputs: { dry_run: false } }); preStarted = true; }
  return { reasons, started, pre: preReasons, preStarted, soccer, tennis };
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(check(env, new Date(event.scheduledTime)).then((r) => console.log(JSON.stringify(r)), (e) => console.log('errore', e.message)));
  },
  // Controllo manuale: /run?key=… (chiave segreta); &start=1 avvia anche il giro.
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname === '/run' && env.LIVE_KEY && url.searchParams.get('key') === env.LIVE_KEY) {
      try { return Response.json(await check(env, new Date(), { dispatch: url.searchParams.get('start') === '1' })); }
      catch (e) { return Response.json({ error: e.message }, { status: 500 }); }
    }
    return new Response('Sport+ live', { status: 200 });
  }
};
