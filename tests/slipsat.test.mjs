import test from 'node:test';
import assert from 'node:assert/strict';
import { proposeAt, propose, TARGET_TOL } from '../app/js/lib/slips.js';

const now = new Date('2026-12-11T10:00:00Z');
const leg = (i, p, sport = 'calcio') => ({ sport, group: 'ita.1', groupName: 'Serie A', matchId: 'm' + i, start: '2026-12-11T19:00Z', match: 'M' + i, label: 'L' + i, p, odds: null, leg: {} });
const pool = [0.92, 0.88, 0.85, 0.8, 0.75, 0.7, 0.66, 0.6, 0.55, 0.5, 0.45, 0.4].map((p, i) => leg(i, p, i % 3 ? 'calcio' : 'nba'));

test('quota a scelta: la quota minima resta vicina a quella chiesta', () => {
  for (const target of [1.5, 2, 3, 4, 6, 10]) {
    const got = proposeAt(pool, { target, now, count: 3 });
    assert.ok(got.length >= 1, `nessuna schedina a ${target}`);
    for (const s of got) assert.ok(s.minOdds >= target * (1 - TARGET_TOL) - 0.01 && s.minOdds <= target * (1 + TARGET_TOL) + 0.01, `${target}: ${s.minOdds}`);
    const ids = got.flatMap((s) => s.legs.map((x) => x.matchId));
    assert.equal(new Set(ids).size, ids.length);                 // proposte diverse: nessuna selezione riusata
  }
});
test('quota a scelta automatica: la migliore tra 2, 3, 4 e 5 selezioni', () => {
  const target = 3;
  const auto = proposeAt(pool, { target, now, count: 1 })[0];
  const each = [2, 3, 4, 5].map((n) => propose(pool, { n, mode: 'target', lo: target * 0.92, hi: target * 1.08, now, count: 1 })[0]).filter(Boolean);
  assert.equal(auto.p, Math.max(...each.map((s) => s.p)));
  assert.deepEqual(proposeAt(pool, { target, n: 2, now, count: 1 })[0].legs.length, 2);
  assert.deepEqual(proposeAt(pool, { target: 500, now, count: 3 }), []);   // quota impossibile: niente
});
test('quota a scelta: con "Mescola" ci sono tutti gli sport', () => {
  for (const s of proposeAt(pool, { target: 4, now, count: 2, mix: true })) assert.deepEqual(new Set(s.legs.map((x) => x.sport)), new Set(['calcio', 'nba']));
});
