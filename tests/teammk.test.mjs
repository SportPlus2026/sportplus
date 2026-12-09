// Mercati di squadra nell'app: identici al server (Python) e coerenti.
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { board, sideProb, pCover, pOver, ncdf, ninv, marketMean } from '../app/js/lib/teammk.js';

const SD = { margin: 14.56, total: 18.91 };
let seed = 11; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const cases = [];
for (let i = 0; i < 300; i++) {
  const sl = Math.round((rnd() * 30 - 15) * 2) / 2 + 0, tl = Math.round((205 + rnd() * 40) * 2) / 2;
  const d = () => Math.round((1.5 + rnd() * 1.2) * 1e4) / 1e4;
  cases.push({ spreadLine: sl, spreadHomeOdds: d(), spreadAwayOdds: d(), totalLine: tl, overOdds: d(), underOdds: d(), mlHome: Math.round((1.05 + rnd() * 6) * 1e4) / 1e4, mlAway: Math.round((1.05 + rnd() * 6) * 1e4) / 1e4 });
}
const py = JSON.parse(spawnSync('python3', ['-c', `
import json,sys; sys.path.insert(0,'pipeline'); from sportplus import team as T
r=T.Ratings(); out=[]
for o in json.load(sys.stdin):
    b=T.team_board(r,'1','2',o); out.append({k:b[k] for k in ('ml','spread','total')})
print(json.dumps(out))`], { input: JSON.stringify(cases), maxBuffer: 1 << 26 }).stdout.toString());

test('tabellone identico al server su 300 partite simulate', () => {
  cases.forEach((o, i) => {
    const b = board(o, SD);
    for (const k of ['ml', 'spread', 'total']) {
      assert.deepEqual(b[k].p, py[i][k].p, `${k} ${i}`);
      assert.deepEqual(b[k].minOdds, py[i][k].minOdds, `${k} min ${i}`);
      assert.equal(b[k].line, py[i][k].line);
      if (k !== 'ml') assert.ok(Math.abs(b[k].mean - py[i][k].mean) < 0.002, `${k} mean ${i}`);
    }
  });
});

test('normale: precisione e inversa', () => {
  assert.ok(Math.abs(ncdf(1.959964) - 0.975) < 1e-6);
  assert.ok(Math.abs(ncdf(-1) - 0.158655) < 1e-6);
  for (const p of [0.01, 0.2, 0.5, 0.73, 0.99]) assert.ok(Math.abs(ncdf(ninv(p)) - p) < 1e-7);
});

test('linee alternative: alla linea del mercato ritorna il suo prezzo, poi si muove nel verso giusto', () => {
  const b = board({ spreadLine: -3.5, spreadHomeOdds: 1.8696, spreadAwayOdds: 1.9524, totalLine: 232.5, overOdds: 1.9009, underOdds: 1.9174, mlHome: 1.6211, mlAway: 2.36 }, SD);
  assert.equal(sideProb(b, 'spread', 'home', -3.5), b.spread.p[0]);
  assert.equal(sideProb(b, 'spread', 'away', 3.5), b.spread.p[1]);
  // la curva centrata sulla media del mercato ridà il prezzo di mercato anche calcolata da zero
  assert.ok(Math.abs(pCover(b.spread.mean, -3.5, SD.margin)[0] - b.spread.p[0]) < 1e-4);
  assert.ok(Math.abs(pOver(b.total.mean, 232.5, SD.total)[0] - b.total.p[0]) < 1e-4);
  assert.ok(sideProb(b, 'spread', 'home', -6.5) < b.spread.p[0]);   // handicap più duro → meno probabile
  assert.ok(sideProb(b, 'spread', 'away', 6.5) > b.spread.p[1]);
  assert.ok(sideProb(b, 'total', 'over', 225.5) > b.total.p[0]);
  assert.ok(sideProb(b, 'total', 'under', 225.5) < b.total.p[1]);
  // stessa linea, lati opposti: sommano a 1 (senza rimborso)
  for (const L of [-7, -6.5, -2, 0, 4.5]) assert.ok(Math.abs(sideProb(b, 'spread', 'home', L) + sideProb(b, 'spread', 'away', -L) - 1) < 1e-3, L);
  for (const L of [220, 228.5, 240]) assert.ok(Math.abs(sideProb(b, 'total', 'over', L) + sideProb(b, 'total', 'under', L) - 1) < 1e-3, L);
  assert.equal(sideProb(b, 'ml', 'home'), b.ml.p[0]);
  assert.ok(Math.abs(marketMean(-3.5, 0.5, 14.56, 'spread') - 3.5) < 1e-5);
});

test('senza prezzi: niente mercato', () => {
  const b = board({ mlHome: 1.5 }, SD);
  assert.equal(b.ml, undefined); assert.equal(b.spread, undefined);
  assert.equal(sideProb(b, 'spread', 'home', -3.5), null);
});
