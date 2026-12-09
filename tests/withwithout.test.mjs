// Filtro con / senza un compagno.
import test from 'node:test';
import assert from 'node:assert/strict';
import { withWithout } from '../app/js/lib/calc.js';

const row = (pts, min = 30, season = 1) => ['2026-12-01', 'MEM', 1, min, pts, 5, 3, 1, 0, 15, 7, 5, 2, 4, 3, null, null, null, season];
const player = { id: 'p', log: [row(30), row(28), row(10), row(12), row(20, 0), row(25), row(40, 30, 0)], ev: ['e1', 'e2', 'e3', 'e4', 'e5', 'e6', null] };
const presence = { games: ['e1', 'e2', 'e3', 'e4', 'e5', 'e6', 'e7'], mates: [
  { id: 'star', name: 'Star', min: 34, status: 'Out', ev: ['e3', 'e4', 'e6', 'e7'] },   // mancava in e1, e2, e5
  { id: 'p', name: 'Lui stesso', min: 30, status: 'Active', ev: ['e1'] }] };

test('separa le partite con e senza il compagno (solo stagione in corso, solo se il giocatore ha giocato)', () => {
  const [r] = withWithout(player, 'pts', 19.5, presence);
  assert.equal(r.name, 'Star'); assert.equal(r.status, 'Out');
  assert.deepEqual(r.without, { n: 2, avg: 29, over: 2 });          // e1 30, e2 28 (e5: 0 minuti, esclusa)
  assert.deepEqual(r.with, { n: 3, avg: (10 + 12 + 25) / 3, over: 1 });  // e3, e4, e6
});

test('il giocatore non compare come suo compagno; mercati combinati; dati mancanti', () => {
  assert.equal(withWithout(player, 'pts', 19.5, presence).length, 1);
  const [r] = withWithout(player, 'pra', 30, presence);
  assert.equal(r.without.avg, (30 + 5 + 3 + 28 + 5 + 3) / 2);
  assert.deepEqual(withWithout({ ...player, ev: undefined }, 'pts', 19.5, presence), []);
  assert.deepEqual(withWithout(player, 'pts', 19.5, null), []);
  const [q] = withWithout(player, 'q1pts', 5.5, presence);            // 1° quarto non disponibile in queste righe
  assert.equal(q.with.n + q.without.n, 0);
});
