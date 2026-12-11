import test from 'node:test';
import assert from 'node:assert/strict';
import { courtSpots, rank } from '../app/js/lib/court.js';

const five = [{ id: 'c', pos: 'C' }, { id: 'pg', pos: 'PG' }, { id: 'sf', pos: 'SF' }, { id: 'pf', pos: 'PF' }, { id: 'sg', pos: 'SG' }];
test('quintetto: ruoli ai posti giusti, casa in basso e trasferta in alto', () => {
  const home = courtSpots(five, 'home');
  assert.deepEqual(home.map((p) => p.id), ['pg', 'sg', 'sf', 'pf', 'c']);
  const c = home.find((p) => p.id === 'c'), pg = home.find((p) => p.id === 'pg');
  assert.ok(c.y > pg.y && c.y > 170);                       // centro sotto il canestro in basso
  const away = courtSpots(five, 'away');
  assert.ok(away.find((p) => p.id === 'c').y < 20);          // trasferta: canestro in alto
  assert.equal(away.find((p) => p.id === 'sg').x, 100 - home.find((p) => p.id === 'sg').x);   // specchiati
  assert.ok([...home, ...away].every((p) => p.x > 0 && p.x < 100 && p.y > 0 && p.y < 188));
});
test('ruoli generici e mancanti: ordine stabile, sempre 5 posti diversi', () => {
  const g = courtSpots([{ id: 'a', pos: 'G' }, { id: 'b', pos: 'F' }, { id: 'c', pos: 'G' }, { id: 'd', pos: null }, { id: 'e', pos: 'C' }], 'home');
  assert.deepEqual(g.map((p) => p.id), ['a', 'c', 'd', 'b', 'e']);
  assert.equal(new Set(g.map((p) => `${p.x},${p.y}`)).size, 5);
  assert.equal(rank('pg'), 1); assert.equal(courtSpots(five.slice(0, 3), 'home').length, 3);
});
