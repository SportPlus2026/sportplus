// Parità del modello v2: stessi numeri di Python (tests/test_model2.py) su 300 casi.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { pOverV2 } from '../app/js/lib/props.js';

test('modello v2: stessa probabilità di Python', () => {
  const cases = JSON.parse(readFileSync(new URL('./fixtures/v2_cases.json', import.meta.url)));
  assert.equal(cases.length, 300);
  for (const [i, c] of cases.entries()) assert.ok(Math.abs(pOverV2(c.line, c.v2, c.dk) - c.p) < 1e-12, `caso ${i}`);
});

import { evaluate, COL } from '../app/js/lib/calc.js';
test('scheda: con il modello v2 la probabilità sulla linea scelta è quella v2', () => {
  const row = (pts) => { const r = new Array(19).fill(0); r[COL.date] = '2026-12-01'; r[COL.min] = 30; r[COL.pts] = pts; r[COL.season] = 1; return r; };
  const log = Array.from({ length: 20 }, (_, i) => row(15 + (i % 10)));
  const v2 = { projection: 20, sd: 9, wm: 0.5, prior: 0.48 };
  const dk = { line: 19.5, over: 1.9, under: 1.9, pOverMarket: 0.5 };
  const player = { log, h2hLog: [], status: 'Active', gamesSeason: 20, markets: { pts: { projection: 20, base: 20, sd: 9, line: 19.5, dk, v2, dvp: null } } };
  for (const line of [17.5, 19.5, 22.5]) {
    const r = evaluate(player, 'pts', line);
    assert.equal(r.p, Math.round(pOverV2(line, v2, dk) * 10000) / 10000);
  }
  assert.ok(evaluate(player, 'pts', 17.5).p > evaluate(player, 'pts', 22.5).p);
});
