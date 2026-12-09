// Calcio nell'app: stesse probabilità del server (Python).
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { nbPmf, pOverStat, pAtLeast, calibrated, playerProb, lgamma } from '../app/js/lib/soccercalc.js';

let seed = 5; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const cases = [];
for (let i = 0; i < 400; i++) cases.push({ mu: 0.05 + rnd() * 28, line: Math.floor(rnd() * 30) + (rnd() < 0.8 ? 0.5 : 0), k: [12, 50, 1e9][i % 3], n: 1 + (i % 3), stat: ['sot', 'sh', 'fo', 'g'][i % 4], p: rnd() });
const py = JSON.parse(spawnSync('python3', ['-c', `
import json,sys; sys.path.insert(0,'pipeline'); from soccer import stats_model as ST, players_model as PM
out=[]
for c in json.load(sys.stdin):
    po=ST.p_over(c['mu'], c['line'], c['k'])
    out.append({'po': po, 'al': PM.p_at_least(c['mu']/5, c['n']), 'cal': PM.calibrated(f"{c['stat']}>={c['n']}", c['p'])})
print(json.dumps(out))`], { input: JSON.stringify(cases), maxBuffer: 1 << 26 }).stdout.toString());

test('statistiche (binomiale negativa e Poisson) identiche al server', () => {
  cases.forEach((c, i) => {
    const [a, b] = pOverStat(c.mu, c.line, c.k);
    assert.ok(Math.abs(a - py[i].po[0]) < 1e-9, `${i} ${a} ${py[i].po[0]}`);
    assert.ok(Math.abs(b - py[i].po[1]) < 1e-9);
  });
});

test('giocatori: "almeno n" e calibrazione identici al server', () => {
  cases.forEach((c, i) => {
    assert.ok(Math.abs(pAtLeast(c.mu / 5, c.n) - py[i].al) < 1e-9, `${i}`);
    assert.ok(Math.abs(calibrated(`${c.stat}_${c.n}`, c.p) - py[i].cal) < 1e-12, `${i} cal`);
  });
});

test('controlli di base', () => {
  assert.ok(Math.abs(lgamma(5) - Math.log(24)) < 1e-12);
  let s = 0; for (let n = 0; n < 200; n++) s += nbPmf(n, 9.3, 50);
  assert.ok(Math.abs(s - 1) < 1e-9);
  assert.equal(playerProb(0, 'sot', 1), 0);
  assert.ok(playerProb(1.2, 'sot', 1) > playerProb(1.2, 'sot', 2));
});
