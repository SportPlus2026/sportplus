import test from 'node:test';
import assert from 'node:assert/strict';
import { sportStatus, STALE_H } from '../app/js/lib/datastatus.js';

const now = new Date('2026-12-09T14:00:00Z');
test('calcio: conteggi, verifica, giro live, notifica', () => {
  const s = sportStatus('calcio', {
    day: { updatedAt: '2026-12-09T10:37Z', picks: [1, 2, 3], leagues: [{ matches: [1, 2] }, { matches: [3] }] },
    verification: { 30: { total: { n: 10, won: 7, rate: 0.7, expected: 0.71 } } },
    live: { fixtures: { a: {}, b: {} } }, livestate: { at: { toDate: () => new Date('2026-12-09T13:00:00Z') } }, notified: '2026-12-09' }, now);
  assert.equal(s.matches, 3); assert.equal(s.picks, 3); assert.equal(s.stale, false);
  assert.ok(Math.abs(s.ageH - 3.383) < 0.01);
  assert.deepEqual(s.verif, { won: 7, n: 10, rate: 0.7, expected: 0.71 });
  assert.equal(s.watching, 2); assert.equal(s.liveAt.toISOString(), '2026-12-09T13:00:00.000Z'); assert.equal(s.notified, '2026-12-09');
});
test('NBA e tennis; dati vecchi o mancanti segnalati', () => {
  const n = sportStatus('nba', { day: { updatedAt: '2026-12-08T16:10:00+00:00', games: [1, 2, 3, 4], picks: [] }, verification: { 30: { total: { n: 0 } } } }, now);
  assert.equal(n.matches, 4); assert.equal(n.stale, true); assert.equal(n.verif, null); assert.equal(n.watching, null);
  assert.ok(n.ageH > STALE_H);
  const t = sportStatus('tennis', { day: { updatedAt: '2026-12-09T05:37Z', tournaments: [{ matches: [1, 2, 3, 4] }], picks: [] } }, now);
  assert.equal(t.matches, 4); assert.equal(t.stale, false);
  const e = sportStatus('tennis', {}, now);
  assert.equal(e.stale, true); assert.equal(e.updated, null); assert.equal(e.matches, 0);
});
