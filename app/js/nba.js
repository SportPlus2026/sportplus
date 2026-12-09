// Lettura dei dati NBA dal database (scritti dal lavoro giornaliero).
import { doc, getDoc, collection, getDocs } from '../vendor/firebase.js';
import { db } from './fb.js';
import { applyScores, applyGame } from './lib/live.js';

// Le giornate NBA seguono il calendario di New York.
export function nyToday(now = new Date()) {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit' }).format(now);
}

export function shiftDay(iso, days) {
  const d = new Date(iso + 'T12:00:00Z');
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

// "mar 8 dic" (data della giornata NBA)
export function dayLabel(iso) {
  const d = new Date(iso + 'T12:00:00Z');
  return new Intl.DateTimeFormat('it-IT', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' }).format(d).replace('.', '');
}

// Orario di inizio in ora italiana: "01:30"
export function tipTime(isoUtc) {
  return new Intl.DateTimeFormat('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }).format(new Date(isoUtc));
}
export function tipDay(isoUtc) {
  return new Intl.DateTimeFormat('it-IT', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'Europe/Rome' }).format(new Date(isoUtc)).replace('.', '');
}

// Dati del giorno (3 aggiornamenti al giorno) e dati live (ogni pochi minuti):
// in memoria per poco, poi si rileggono.
const cache = new Map();
const BASE_TTL = 10 * 60e3, LIVE_TTL = 60e3;
async function cached(key, ttl, load) {
  const c = cache.get(key);
  if (c && c.p) return c.p;                                   // lettura già in corso
  if (c && Date.now() - c.t < ttl) return c.v;               // ancora fresco
  const p = load().then(
    (v) => { cache.set(key, { t: Date.now(), v }); return v; },
    (e) => { if (c) { cache.set(key, c); return c.v; } cache.delete(key); throw e; }); // senza rete: l'ultimo dato
  cache.set(key, { t: c ? c.t : 0, v: c ? c.v : undefined, p });
  return p;
}

const baseDay = (date) => cached('day:' + date, BASE_TTL, async () => {
  const snap = await getDoc(doc(db, 'sports', 'nba', 'days', date));
  return snap.exists() ? snap.data() : null;
});

// Live: punteggi, assenti e linee di riferimento (scritti dal servizio live)
export const loadLive = (date) => cached('live:' + date, LIVE_TTL, async () => {
  const out = { scores: null, injuries: null, lines: {}, at: Date.now() };
  try {
    const qs = await getDocs(collection(db, 'sports', 'nba', 'days', date, 'live'));
    for (const d of qs.docs) {
      if (d.id === 'scores') out.scores = d.data();
      else if (d.id === 'injuries') out.injuries = d.data();
      else out.lines[d.id] = d.data();
    }
  } catch { /* senza live si usano i dati del giorno */ }
  return out;
});

export async function loadDay(date) {
  const [day, live] = await Promise.all([baseDay(date), loadLive(date)]);
  return applyScores(day, live.scores);
}

const baseGame = (date, gameId) => cached(`game:${date}:${gameId}`, BASE_TTL, async () => {
  const [g, teams] = await Promise.all([
    getDoc(doc(db, 'sports', 'nba', 'days', date, 'games', gameId)),
    getDocs(collection(db, 'sports', 'nba', 'days', date, 'games', gameId, 'teams'))
  ]);
  if (!g.exists()) return null;
  return { ...g.data(), players: teams.docs.flatMap((t) => t.data().players || []) };
});

// Tutti i giocatori di una partita (due documenti, uno per squadra) con i dati live.
const merged = new Map();
export async function loadGame(date, gameId) {
  const [base, live] = await Promise.all([baseGame(date, gameId), loadLive(date)]);
  if (!base) return null;
  const key = `${date}:${gameId}`;
  const m = merged.get(key);
  if (m && m.base === base && m.live === live) return m.v;
  const v = applyGame(base, { scores: live.scores, injuries: live.injuries, lines: live.lines[gameId] });
  merged.set(key, { base, live, v });
  return v;
}

export async function loadAllGames(date, day) {
  const games = await Promise.all((day?.games || []).map((g) => loadGame(date, g.id)));
  return games.filter(Boolean);
}

export async function loadVerification() {
  const snap = await getDoc(doc(db, 'sports', 'nba', 'meta', 'verification'));
  return snap.exists() ? snap.data() : null;
}

export function clearCache() { cache.clear(); merged.clear(); }

// Stato del giocatore in italiano
export function statusIt(s) {
  const k = (s || '').toLowerCase();
  if (k === 'out') return { label: 'Fuori', cls: 'out' };
  if (['questionable', 'doubtful', 'day-to-day', 'game-time decision'].includes(k)) return { label: 'In dubbio', cls: 'doubt' };
  return null;
}
