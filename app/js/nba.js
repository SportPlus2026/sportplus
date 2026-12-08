// Lettura dei dati NBA dal database (scritti dal lavoro giornaliero).
import { doc, getDoc, collection, getDocs } from '../vendor/firebase.js';
import { db } from './fb.js';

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

const cache = new Map();

export async function loadDay(date) {
  const key = 'day:' + date;
  if (cache.has(key)) return cache.get(key);
  const snap = await getDoc(doc(db, 'sports', 'nba', 'days', date));
  const val = snap.exists() ? snap.data() : null;
  cache.set(key, val);
  return val;
}

// Tutti i giocatori di una partita (due documenti, uno per squadra).
export async function loadGame(date, gameId) {
  const key = `game:${date}:${gameId}`;
  if (cache.has(key)) return cache.get(key);
  const [g, teams] = await Promise.all([
    getDoc(doc(db, 'sports', 'nba', 'days', date, 'games', gameId)),
    getDocs(collection(db, 'sports', 'nba', 'days', date, 'games', gameId, 'teams'))
  ]);
  if (!g.exists()) return null;
  const players = teams.docs.flatMap((t) => t.data().players || []);
  const val = { ...g.data(), players };
  cache.set(key, val);
  return val;
}

export async function loadAllGames(date, day) {
  const games = await Promise.all((day?.games || []).map((g) => loadGame(date, g.id)));
  return games.filter(Boolean);
}

export async function loadVerification() {
  const snap = await getDoc(doc(db, 'sports', 'nba', 'meta', 'verification'));
  return snap.exists() ? snap.data() : null;
}

export function clearCache() { cache.clear(); }

// Stato del giocatore in italiano
export function statusIt(s) {
  const k = (s || '').toLowerCase();
  if (k === 'out') return { label: 'Fuori', cls: 'out' };
  if (['questionable', 'doubtful', 'day-to-day', 'game-time decision'].includes(k)) return { label: 'In dubbio', cls: 'doubt' };
  return null;
}
