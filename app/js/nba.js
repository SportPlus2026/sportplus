// Lettura dei dati NBA ed Eurolega dal database (scritti dai lavori giornalieri): stesse schermate, stessi dati,
// cambia solo la cartella (sports/nba o sports/euroleague).
import { doc, getDoc, collection, getDocs } from '../vendor/firebase.js';
import { db } from './fb.js';
import { applyScores, applyGame } from './lib/live.js';

export { nyToday, shiftDay, dateLabel, dayLabel, currentSlate, tipTime, tipDay } from './lib/dates.js';
import { shiftDay } from './lib/dates.js';

// Dati del giorno (3 aggiornamenti al giorno) e dati live (ogni pochi minuti):
// in memoria per poco, poi si rileggono.
let LG = 'nba';
export const league = () => LG;
export function setLeague(x) { LG = x === 'euroleague' ? 'euroleague' : 'nba'; }

const cache = new Map();
const BASE_TTL = 10 * 60e3, LIVE_TTL = 60e3;
async function cached(key, ttl, load) {
  key = LG + ':' + key;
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
  const snap = await getDoc(doc(db, 'sports', LG, 'days', date));
  return snap.exists() ? snap.data() : null;
});

// Live: punteggi, assenti e linee di riferimento (scritti dal servizio live)
export const loadLive = (date) => cached('live:' + date, LIVE_TTL, async () => {
  const out = { scores: null, injuries: null, lines: {}, at: Date.now() };
  try {
    const qs = await getDocs(collection(db, 'sports', LG, 'days', date, 'live'));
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
  return applyScores(day, live.scores, live.lines);
}

const baseGame = (date, gameId) => cached(`game:${date}:${gameId}`, BASE_TTL, async () => {
  const [g, teams] = await Promise.all([
    getDoc(doc(db, 'sports', LG, 'days', date, 'games', gameId)),
    getDocs(collection(db, 'sports', LG, 'days', date, 'games', gameId, 'teams'))
  ]);
  if (!g.exists()) return null;
  return { ...g.data(), players: teams.docs.flatMap((t) => t.data().players || []),
    presence: Object.fromEntries(teams.docs.map((t) => [t.id, t.data().presence || null])),
    vsRole: Object.fromEntries(teams.docs.map((t) => [t.id, t.data().vsRole || null])) };
});

// Tutti i giocatori di una partita (due documenti, uno per squadra) con i dati live.
const merged = new Map();
export async function loadGame(date, gameId) {
  const [base, live] = await Promise.all([baseGame(date, gameId), loadLive(date)]);
  if (!base) return null;
  const key = `${LG}:${date}:${gameId}`;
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

// Tutti i giocatori della lega (per la ricerca): medie stagionali, ultime partite, prossima partita
export const loadIndex = () => cached('index', BASE_TTL, async () => {
  const snap = await getDoc(doc(db, 'sports', LG, 'meta', 'players'));
  return snap.exists() ? snap.data().players || [] : [];
});

export async function loadVerification() {
  const snap = await getDoc(doc(db, 'sports', LG, 'meta', 'verification'));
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
