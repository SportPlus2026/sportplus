// Il ricalcolo sul telefono deve dare gli stessi numeri del server
// per ogni giocatore e mercato di una partita reale (alla linea del server).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { evaluate, series, rowsFor, MARKETS } from '../app/js/lib/calc.js';

const game = JSON.parse(readFileSync(new URL('./fixtures/nba/board_game.json', import.meta.url)));
const near = (a, b, msg) => (a == null || b == null) ? assert.equal(a, b, msg) : assert.ok(Math.abs(a - b) < 1e-4, `${msg}: ${a} ≠ ${b}`);

test('telefono = server su tutti i mercati di una partita reale', () => {
  let n = 0;
  for (const p of game.players) {
    for (const [mk, m] of Object.entries(p.markets)) {
      const r = evaluate(p, mk, m.line);
      const tag = `${p.name} ${mk}`;
      near(r.p, m.p, `${tag} p`);
      assert.equal(r.minOdds, m.minOdds, `${tag} quota minima`);
      if (m.ev != null) near(r.ev, m.ev, `${tag} EV`);
      for (const k of ['L5', 'L10', 'L20', 'L30', 'L50', 'season', 'h2h']) near(r.rates[k], m.rates[k], `${tag} ${k}`);
      assert.equal(r.h2hGames, m.h2hGames, `${tag} partite H2H`);
      assert.deepEqual(r.fails, m.starFails, `${tag} motivi stella`);
      n++;
    }
  }
  assert.ok(n > 300, `mercati confrontati: ${n}`);
});

test('cambiare linea sposta la probabilità nel verso giusto', () => {
  for (const p of game.players) {
    for (const mk of Object.keys(p.markets)) {
      const l = p.markets[mk].line;
      const lo = evaluate(p, mk, Math.max(0.5, l - 2)).p, mid = evaluate(p, mk, l).p, hi = evaluate(p, mk, l + 2).p;
      assert.ok(lo >= mid && mid >= hi, `${p.name} ${mk}: ${lo} ${mid} ${hi}`);
    }
  }
});

test('filtro casa/trasferta: le percentuali usano solo quelle partite', () => {
  const p = game.players[0];
  const home = evaluate(p, 'pts', p.markets.pts.line, { filter: 'home' });
  const homeVals = series(rowsFor(p.log.filter((r) => r[2] === 1), 'pts'), 'pts');
  assert.deepEqual(home.values, homeVals);
  assert.ok(Object.keys(MARKETS).length === 21);
});

test('mercato sospeso dalla pagella: mai ★, anche cambiando linea', () => {
  const pl = JSON.parse(JSON.stringify(game.players.find((p) => Object.values(p.markets).some((m) => m.dk))));
  const mk = Object.keys(pl.markets).find((k) => pl.markets[k].dk);
  const why = 'mercato sospeso dalla pagella: vinte 18 su 40 (45%) contro il 62% promesso';
  pl.markets[mk].suspended = why;
  for (const line of [pl.markets[mk].line, 0.5]) {
    const r = evaluate(pl, mk, line, { overOdds: 3.0 });
    assert.equal(r.star, false); assert.ok(r.fails.includes(why));
  }
});
