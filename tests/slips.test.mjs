// Schedine: regole dell'algoritmo e selezioni NBA dai dati veri.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { nbaPool, eligible, propose, summarize, minOdds } from '../app/js/lib/slips.js';

const now = new Date('2026-12-12T10:00:00Z');
const at = (h) => new Date(now.getTime() + h * 36e5).toISOString();
let k = 0;
const leg = (sport, group, matchId, p, h = 5, odds = null) => ({ sport, group, groupName: group, matchId, start: at(h), match: 'M' + matchId, label: `L${++k}`, p, odds, leg: {} });
const pool = [
  leg('calcio', 'ita.1', 'a', 0.85), leg('calcio', 'ita.1', 'a', 0.80),            // stessa partita: una sola
  leg('calcio', 'eng.1', 'b', 0.78, 6, 1.4), leg('tennis', 'ATP-1', 'c', 0.76, 3), leg('nba', 'nba', 'd', 0.70, 14, 1.6),
  leg('calcio', 'ita.1', 'e', 0.66), leg('tennis', 'WTA-2', 'f', 0.64), leg('calcio', 'esp.1', 'g', 0.62),
  leg('calcio', 'ita.1', 'h', 0.90, 0.1),                                         // inizia tra 6 minuti: esclusa
  leg('calcio', 'ita.1', 'i', 0.88, 30)];                                         // fuori dalle 24 ore

test('selezioni utilizzabili: orario, sport, competizioni', () => {
  assert.deepEqual(eligible(pool, { now }).map((x) => x.matchId), ['a', 'a', 'b', 'c', 'd', 'e', 'f', 'g']);
  assert.deepEqual(eligible(pool, { now, windowH: 48 }).map((x) => x.matchId).slice(-1), ['i']);
  assert.deepEqual(eligible(pool, { now, sports: new Set(['tennis']) }).map((x) => x.matchId), ['c', 'f']);
  assert.deepEqual(eligible(pool, { now, groups: new Set(['ita.1', 'nba']) }).map((x) => x.matchId), ['a', 'a', 'd', 'e']);
});

test('più sicura: le più probabili, una per partita, tre proposte senza ripetizioni', () => {
  const r = propose(pool, { now, n: 3, mode: 'safe' });
  assert.equal(r.length, 2);   // 7 partite utilizzabili: 3 + 3, la terza non si riempie (resta solo una partita nuova)
  const ids = r.map((s) => s.legs.map((x) => x.matchId).sort().join(''));
  assert.deepEqual(ids, ['abc', 'ade']);
  assert.ok(Math.abs(r[0].p - 0.85 * 0.78 * 0.76) < 1e-12);
  assert.equal(r[0].minOdds, minOdds(0.85 * 0.78 * 0.76));
  assert.equal(r[1].legs.find((x) => x.matchId === 'a').p, 0.80);   // seconda proposta: l'altra selezione della partita a
  assert.deepEqual(r[0].legs.map((x) => x.matchId), ['c', 'a', 'b']);   // in ordine di orario
});

test('quota obiettivo: dentro la fascia, senza la selezione azzardo', () => {
  const r = propose(pool, { now, n: 3, mode: 'target', lo: 2.5, hi: 3.5, count: 1 });
  assert.equal(r.length, 1);
  const o = 1 / r[0].p;
  assert.ok(o >= 2.5 && o <= 3.5, o);
  // tra tutte le terne possibili nella fascia nessuna ha la selezione più debole più alta
  const e = eligible(pool, { now });
  const best = new Map(); for (const x of e) if (!best.has(x.matchId) || best.get(x.matchId).p < x.p) best.set(x.matchId, x);
  let bestWeak = 0;
  const xs = [...e];
  for (let i = 0; i < xs.length; i++) for (let j = i + 1; j < xs.length; j++) for (let l = j + 1; l < xs.length; l++) {
    const t = [xs[i], xs[j], xs[l]];
    if (new Set(t.map((x) => x.matchId)).size < 3) continue;
    const q = 1 / (t[0].p * t[1].p * t[2].p);
    if (q >= 2.5 && q <= 3.5) bestWeak = Math.max(bestWeak, Math.min(...t.map((x) => x.p)));
  }
  assert.equal(Math.min(...r[0].legs.map((x) => x.p)), bestWeak);
  assert.deepEqual(propose(pool, { now, n: 2, mode: 'target', lo: 20, hi: 30 }), []);   // impossibile: nessuna proposta
});

test('quota del bookmaker e valore quando tutte le selezioni hanno la quota', () => {
  const s = summarize([pool[2], pool[4]]);
  assert.equal(s.bookOdds, 2.24); assert.ok(Math.abs(s.ev - (0.78 * 0.70 * 2.24 - 1)) < 1e-12);
  assert.equal(summarize([pool[0], pool[2]]).bookOdds, null);
});

test('NBA: selezioni dalle linee di riferimento vere, al massimo 2 per partita, ★ sempre dentro', () => {
  const load = (f) => JSON.parse(readFileSync(new URL('./fixtures/nba/' + f, import.meta.url)));
  const day = load('board_day.json');
  const games = [load('board_game.json'), load('board_game2.json')].map((g) => ({ ...g, game: { ...g.game, state: 'pre' } }));
  const p = nbaPool(day, games);
  assert.ok(p.length > 0 && p.length <= 4);
  for (const x of p) {
    assert.equal(x.sport, 'nba'); assert.ok((x.p >= 0.56 && x.p <= 0.88) || x.star);
    const g = games.find((gg) => gg.game.id === x.matchId); const pl = g.players.find((q) => q.id === x.leg.playerId); const m = pl.markets[x.leg.market];
    if (m.dk && m.dk.line === m.line) { assert.ok(x.odds > 1); assert.equal(x.book, 'DraftKings'); assert.equal(x.leg.line, m.dk.line); }
    else { assert.ok(x.star); assert.equal(x.leg.side, 'over'); assert.equal(x.odds, null); assert.equal(x.leg.line, m.line); }   // ★ su linea stimata
    assert.equal(x.p, Math.round((x.leg.side === 'over' ? m.p : 1 - m.p) * 1e4) / 1e4);
  }
  for (const id of new Set(p.map((x) => x.matchId))) assert.ok(p.filter((x) => x.matchId === id).length <= 2);
  // in ogni partita le ★ vengono prima (le più probabili, al massimo 2)
  for (const g of games) {
    const st = day.picks.filter((s) => s.gameId === g.game.id).sort((a, b) => b.p - a.p).slice(0, 2);
    assert.deepEqual(p.filter((x) => x.matchId === g.game.id && x.star).map((x) => x.leg.playerId), st.map((s) => s.playerId));
  }
});

test('stessi risultati del server (dati condivisi in tests/fixtures/slips)', async () => {
  const { compute } = await import('./slips_expected.mjs');
  const inp = JSON.parse(readFileSync(new URL('./fixtures/slips/input.json', import.meta.url)));
  const exp = JSON.parse(readFileSync(new URL('./fixtures/slips/expected.json', import.meta.url)));
  assert.deepEqual(JSON.parse(JSON.stringify(compute(inp))), exp);
});
