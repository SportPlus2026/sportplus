import test from 'node:test';
import assert from 'node:assert/strict';
import { refFactor } from '../app/js/lib/referee.js';

test('fattore arbitro: stessi numeri di Python', () => {
  const lg = { fo: 24, yc: 4 };
  assert.ok(Math.abs(refFactor({ n: 30, yc: 5, fo: 24 }, lg, 'yc') - Math.sqrt((5 * 30 + 10 * 4) / (40 * 4))) < 1e-12);
  assert.equal(refFactor({ n: 30, yc: 5, fo: 24 }, lg, 'fo'), 1);
  assert.equal(refFactor(null, lg, 'yc'), 1);
  assert.ok(refFactor({ n: 2, yc: 8, fo: 24 }, lg, 'yc') < refFactor({ n: 40, yc: 8, fo: 24 }, lg, 'yc'));
});
