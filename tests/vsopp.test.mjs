// Contro l'avversario: medie, confronto con la stagione, linea, ultimi incontri (dati veri del campione NBA).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { vsOpponent, COL, value, rowsFor } from '../app/js/lib/calc.js';

const g = JSON.parse(readFileSync(new URL('./fixtures/nba/board_game.json', import.meta.url)));
const p = g.players.find((x) => (x.h2hLog || []).filter((r) => r[COL.min] > 0).length >= 5);

test('medie contro l’avversario uguali al calcolo a mano', () => {
  const r = vsOpponent(p, 'pts', 20.5);
  const rows = p.h2hLog.filter((x) => (x[COL.min] || 0) > 0);
  const mean = (a) => a.reduce((s, x) => s + x, 0) / a.length;
  assert.equal(r.n, rows.length);
  assert.ok(Math.abs(r.avg.pts - mean(rows.map((x) => x[COL.pts]))) < 1e-9);
  assert.ok(Math.abs(r.avg.pra - mean(rows.map((x) => x[COL.pts] + x[COL.reb] + x[COL.ast]))) < 1e-9);
  assert.ok(Math.abs(r.avg.min - mean(rows.map((x) => x[COL.min]))) < 1e-9);
  const cur = p.log.filter((x) => (x[COL.min] || 0) > 0 && x[COL.season] === 1);
  assert.ok(Math.abs(r.season.pts - mean(cur.map((x) => x[COL.pts]))) < 1e-9);
  assert.equal(r.market.over, rows.filter((x) => x[COL.pts] > 20.5).length);
  assert.equal(r.last.length, Math.min(5, rows.length));
  assert.equal(r.last[0].date, rows[0][COL.date]);
  assert.equal(r.last[0].over, rows[0][COL.pts] > 20.5);
  assert.equal(r.thisSeason, rows.filter((x) => x[COL.season] === 1).length);
});

test('combo, nessun precedente', () => {
  const r = vsOpponent(p, 'pra', 30.5);
  assert.equal(r.market.n, rowsFor(p.h2hLog, 'pra').length);
  assert.equal(r.last[0].v, value(rowsFor(p.h2hLog, 'pra')[0], 'pra'));
  const e = vsOpponent({ ...p, h2hLog: [] }, 'pts', 10.5);
  assert.equal(e.n, 0); assert.equal(e.avg.pts, null); assert.equal(e.market.rate, null); assert.deepEqual(e.last, []);
});

import { logWithout, logWith, roleVsOpp } from '../app/js/lib/calc.js';
test('senza un compagno: solo le partite in cui mancava', () => {
  const pl = { log: [['d1'], ['d2'], ['d3'], ['d4']], ev: ['e1', 'e2', 'e3', null] };
  const presence = { games: ['e1', 'e2', 'e3'], mates: [{ id: 'm', ev: ['e2'] }] };
  assert.deepEqual(logWithout(pl, presence, 'm'), [['d1'], ['d3']]);
  assert.equal(logWithout(pl, presence, 'x'), null);
});
test('con un compagno: solo le partite in cui c’era anche lui (mai quelle fuori stagione)', () => {
  const pl = { log: [['d1'], ['d2'], ['d3'], ['d4']], ev: ['e1', 'e2', 'e3', null] };
  const presence = { games: ['e1', 'e2', 'e3'], mates: [{ id: 'm', ev: ['e2', 'e3', 'e9'] }] };
  assert.deepEqual(logWith(pl, presence, 'm'), [['d2'], ['d3']]);
  assert.deepEqual(logWithout(pl, presence, 'm'), [['d1']]);
  assert.equal(logWith(pl, presence, 'x'), null);
  assert.equal(logWith({ log: [['d1']] }, presence, 'm'), null);
});
test('stesso ruolo contro l’avversario: linea loro, risultato, confronto con la mia linea', () => {
  const row = (d, pts, reb = 5, min = 30) => [d, 'TOR', 0, min, pts, reb, 2, 1, 0, 10, 5, 3, 1, 2, 2, 4, 1, 0, 1];
  const rows = [{ n: 'Giannis', t: 'MIL', id: '1', r: row('2026-11-01', 35), l: { pts: 27.5 } },
    { n: 'Reid', t: 'MIN', id: '2', r: row('2026-11-03', 23), l: { pts: 15.5 } },
    { n: 'Randle', t: 'NYK', id: '3', r: row('2026-11-05', 12), l: { pts: 18.5 } },
    { n: 'Senza linea', t: 'BOS', id: '4', r: row('2026-11-07', 20), l: {} },
    { n: 'Lui stesso', t: 'LAL', id: '9', r: row('2026-10-30', 30), l: { pts: 20.5 } }];
  const r = roleVsOpp(rows, 'pts', 17.5, '9');
  assert.equal(r.n, 4); assert.equal(r.withLine, 3); assert.equal(r.overTheirs, 2); assert.equal(r.overMine, 3);
  assert.deepEqual(r.rows.map((x) => [x.name, x.line, x.v, x.result]), [['Giannis', 27.5, 35, 'over'], ['Reid', 15.5, 23, 'over'], ['Randle', 18.5, 12, 'under'], ['Senza linea', null, 20, null]]);
  assert.equal(r.avg, (35 + 23 + 12 + 20) / 4);
  assert.equal(roleVsOpp(rows, 'pr', 20).rows[0].v, 40);
  // quanti hanno fatto Over sulla mia linea, su quante partite dell'avversario
  assert.equal(r.hitters, 3); assert.equal(r.rate, 0.75); assert.equal(r.games, 4);
  assert.deepEqual(r.rows.map((x) => x.overMine), [true, true, false, true]);
  const two = [...rows, { n: 'Stessa sera', t: 'MIL', id: '5', r: row('2026-11-01', 8), l: {} }];
  const r2 = roleVsOpp(two, 'pts', 17.5, '9');
  assert.equal(r2.n, 5); assert.equal(r2.games, 4); assert.equal(r2.hitters, 3);
  assert.equal(roleVsOpp([], 'pts', 10).rate, null);
});
