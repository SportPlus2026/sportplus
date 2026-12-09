// Sport+ live: ogni minuto (nelle ore delle partite NBA) aggiorna punteggi,
// e a turno una partita: linee di riferimento, assenti, oppure chiusura
// delle giocate a fine partita con notifica. Tutto gratis (Cloudflare Workers Free).
// Ogni giro fa un solo lavoro pesante per restare nei limiti del piano gratuito.
import { SITE, CORE, parseScoreboard, parsePropbets, parseInjuries, finalPlayers } from './espn.js';
import { settleBet, betMessage, wants, canReceive } from './settle.js';
import { accessToken, Firestore, sendPush } from './google.js';

const MAX_SUBREQ = 45;   // il piano gratuito ne consente 50 per giro
const MAX_TRIES = 3;     // box score illeggibile per 3 giri: ci pensa il lavoro giornaliero

const fmt = (tz, opt) => new Intl.DateTimeFormat('en-CA', { timeZone: tz, ...opt });
export const nyDate = (d) => fmt('America/New_York', { year: 'numeric', month: '2-digit', day: '2-digit' }).format(d);
const hourIn = (tz, d) => Number(fmt(tz, { hour: '2-digit', hourCycle: 'h23' }).format(d));
export const shift = (iso, n) => { const d = new Date(iso + 'T12:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
// Ore delle partite NBA viste dall'Italia: dalle 14 alle 10 del mattino dopo.
export const inWindow = (d) => { const h = hourIn('Europe/Rome', d); return h >= 14 || h < 10; };

// Lavori del giro: prima le chiusure, poi a rotazione linee e assenti.
export function planTasks(days, now) {
  const finals = [], rot = [];
  for (const { date, games, settled } of days) {
    let today = false;
    for (const g of games) {
      const s = settled[g.id];
      if (g.completed && s !== 'done' && (s || 0) < MAX_TRIES) finals.push({ kind: 'final', date, game: g });
      if (g.state === 'pre' && g.date && new Date(g.date) - now < 14 * 3600e3) { rot.push({ kind: 'lines', date, game: g }); today = true; }
      if (g.state === 'in') today = true;
    }
    if (today) rot.push({ kind: 'injuries', date });
  }
  if (finals.length) return finals[0];
  if (!rot.length) return null;
  const minute = Math.floor(now.getTime() / 60000);
  return rot[minute % rot.length];
}

export async function run(env, now = new Date(), { force = false, fetchFn = fetch } = {}) {
  if (!force && !inWindow(now)) return { skipped: 'fuori orario' };
  let calls = 0;
  const f = (url, init) => { if (++calls > MAX_SUBREQ) throw new Error('limite richieste'); return fetchFn(url, init); };
  const espn = async (url) => { const r = await f(url, { headers: { 'user-agent': 'Mozilla/5.0 (Sport+ live)' } }); if (!r.ok) throw new Error('espn ' + r.status); return r.json(); };
  const sa = JSON.parse(env.SA_JSON);
  const token = await accessToken(sa, f, now.getTime());
  const db = new Firestore(sa.project_id, token, f);
  const out = { scores: 0, task: null };

  const ny = nyDate(now);
  const dates = hourIn('America/New_York', now) < 6 ? [shift(ny, -1), ny] : [ny];
  const days = [];
  for (const date of dates) {
    const games = parseScoreboard(await espn(`${SITE}/scoreboard?dates=${date.replace(/-/g, '')}`)).filter((g) => g.home && g.away);
    if (!games.length) continue;
    const path = `sports/nba/days/${date}/live/scores`;
    const cur = (await db.get(path))?.data || {};
    const scores = Object.fromEntries(games.map((g) => [g.id, { state: g.state, statusName: g.statusName, detail: g.detail,
      completed: g.completed, home: g.home.score, away: g.away.score }]));
    if (JSON.stringify(scores) !== JSON.stringify(cur.games || {})) {
      await db.patch(path, { games: scores, at: now }, { mask: ['games', 'at'] });
      out.scores += 1;
    }
    days.push({ date, games, settled: cur.settled || {}, path });
  }

  const task = planTasks(days, now);
  if (!task) return out;
  out.task = task.kind + (task.game ? ' ' + task.game.id : '');
  if (task.kind === 'lines') out.lines = await doLines(task, db, espn, now);
  else if (task.kind === 'injuries') out.injuries = await doInjuries(task, db, espn, now);
  else out.final = await doFinal(task, days.find((d) => d.date === task.date), db, espn, now, { sa, token, f });
  out.reads = db.reads; out.writes = db.writes; out.calls = calls;
  return out;
}

async function doLines({ date, game }, db, espn, now) {
  const items = [];
  for (let page = 1; page <= 3; page++) {
    const d = await espn(`${CORE}/events/${game.id}/competitions/${game.id}/odds/100/propBets?limit=1000&page=${page}`);
    items.push(...(d.items || []));
    if (page >= (d.pageCount || 1)) break;
  }
  const lines = parsePropbets(items);
  const n = Object.keys(lines).length;
  if (!n) return 0; // nessuna linea (ancora): non si cancella quella che c'era
  await db.patch(`sports/nba/days/${date}/live/${game.id}`, { lines, linesAt: now }, { mask: ['lines', 'linesAt'] });
  return n;
}

async function doInjuries({ date }, db, espn, now) {
  const all = parseInjuries(await espn(`${SITE}/injuries`));
  const status = Object.fromEntries(Object.entries(all).filter(([, s]) => s !== 'Active'));
  const path = `sports/nba/days/${date}/live/injuries`;
  const cur = (await db.get(path))?.data || {};
  if (JSON.stringify(status) === JSON.stringify(cur.status || {})) return 0;
  await db.patch(path, { status, at: now }, { mask: ['status', 'at'] });
  return Object.keys(status).length;
}

async function doFinal({ game }, day, db, espn, now, { sa, token, f }) {
  const players = finalPlayers(await espn(`${SITE}/summary?event=${game.id}`));
  const tries = day.settled[game.id] || 0;
  if (!players) {
    await db.patch(day.path, { settled: { [game.id]: tries + 1 } }, { mask: [`settled.\`${game.id}\``] }).catch(() => {});
    return { error: 'box score incompleto', tries: tries + 1 };
  }
  const games = { [game.id]: { players } };
  const bets = (await db.openBets()).filter((b) => (b.data.legs || []).some((l) => l.gameId === game.id && !l.result));
  let closed = 0, partial = 0, pending = 0;
  const notes = [];
  for (const b of bets) {
    try {
      const upd = settleBet(b.data, games);
      if (!upd) continue;
      const fields = { ...upd };
      if (upd.status) Object.assign(fields, { settledAt: now, settledBy: 'auto' });
      await db.patch(b.path, fields, { updateTime: b.updateTime });
      if (upd.status) { closed++; notes.push({ uid: b.uid, bet: { ...b.data, _id: b.id }, upd }); } else partial++;
    } catch (e) {
      pending++;
      if (/limite richieste/.test(e.message)) break; // il resto al prossimo giro
    }
  }
  let sent = 0;
  for (const n of notes) {
    try { sent += await notify(n, db, sa.project_id, token, f, now); } catch { break; }
  }
  if (!pending) await db.patch(day.path, { settled: { [game.id]: 'done' } }, { mask: [`settled.\`${game.id}\``] }).catch(() => {});
  return { bets: bets.length, closed, partial, pending, sent };
}

const userCache = new Map();
async function notify({ uid, bet, upd }, db, projectId, token, f, now) {
  const msg = betMessage(bet, upd);
  if (!msg) return 0;
  let u = userCache.get(uid);
  if (!u) {
    const user = (await db.get(`users/${uid}`))?.data || {};
    const email = String(user.email || '').toLowerCase();
    const admin = email ? !!(await db.get(`admins/${email}`)) : false;
    const sub = email && !admin ? (await db.get(`subscriptions/${email}`))?.data : null;
    const tokens = wants(user, 'bets') && canReceive(email, admin, sub, now) ? await db.list(`users/${uid}/pushTokens`) : [];
    u = { tokens }; userCache.set(uid, u);
  }
  let sent = 0;
  for (const t of u.tokens) {
    const r = await sendPush(projectId, token, t.data.token || t.id, msg, f);
    if (r === 'ok') sent++;
    else if (r === 'gone') await db.del(`users/${uid}/pushTokens/${t.id}`);
  }
  return sent;
}

export default {
  async scheduled(event, env, ctx) {
    userCache.clear();
    ctx.waitUntil(run(env, new Date(event.scheduledTime)).then((r) => console.log(JSON.stringify(r)), (e) => console.log('errore', e.message)));
  },
  // Controllo manuale: /run?key=… (chiave segreta) esegue subito un giro.
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname === '/run' && env.LIVE_KEY && url.searchParams.get('key') === env.LIVE_KEY) {
      userCache.clear();
      try { return Response.json(await run(env, new Date(), { force: true })); }
      catch (e) { return Response.json({ error: e.message }, { status: 500 }); }
    }
    return new Response('Sport+ live', { status: 200 });
  }
};
