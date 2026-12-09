// L'app unisce i dati live a quelli del giorno: linee nuove → probabilità ricalcolate
// con le stesse formule; assenti aggiornati; punteggi nella giornata.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { applyGame, applyScores } from '../app/js/lib/live.js';
import { evaluate } from '../app/js/lib/calc.js';
import { spawnSync } from 'node:child_process';

const load = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url)));
const day = load('./fixtures/nba/board_day.json');
const games = [load('./fixtures/nba/board_game.json'), load('./fixtures/nba/board_game2.json')];
const g79 = games.find((g) => g.game.id === '401937079');
// linee e assenti letti con lo stesso codice Python che li scrive nel database
const py = (code) => JSON.parse(spawnSync('python3', ['-c', `import json,sys; sys.path.insert(0,'pipeline'); from sportplus import parse as P; ${code}`], { maxBuffer: 1 << 26 }).stdout.toString());
const props = py("print(json.dumps(P.parse_propbets(json.load(open('tests/fixtures/live/propbets.json'))['items'])))");   // partita 401937079
const frozen = JSON.stringify(g79);

test('senza dati live la partita resta identica', () => {
  assert.equal(applyGame(g79, {}).players, g79.players);
});

test('linee nuove: linea, quote e probabilità aggiornate con le formule della scheda', () => {
  // linee spostate di un punto per vedere il ricalcolo
  const moved = {};
  for (const [pid, mks] of Object.entries(props)) for (const [mk, v] of Object.entries(mks)) (moved[pid] ||= {})[mk] = { ...v, line: v.line + 1, over: 2.1, under: 1.75, pOverMarket: 0.4545 };
  const out = applyGame(g79, { lines: { lines: moved, linesAt: 'x' } });
  let n = 0;
  for (const p of out.players) for (const [mk, m] of Object.entries(p.markets)) {
    const before = g79.players.find((x) => x.id === p.id).markets[mk];
    const nl = moved[p.id]?.[mk];
    if (!nl) { assert.deepEqual(m, before); continue; }
    n++;
    assert.equal(m.dk.line, nl.line); assert.equal(m.dk.over, 2.1);
    if (before.lineSource === 'dk' || !before.dk) assert.equal(m.line, nl.line);
    const r = evaluate(p, mk, m.line);
    assert.equal(m.p, r.p); assert.equal(m.minOdds, r.minOdds); assert.equal(m.ev, r.ev); assert.equal(m.star, r.star);
  }
  assert.ok(n > 50, 'mercati aggiornati: ' + n);
  assert.equal(JSON.stringify(g79), frozen); // l'originale non cambia
});

test('linee uguali: nessun ricalcolo', () => {
  const same = {};
  for (const p of g79.players) for (const [mk, m] of Object.entries(p.markets)) if (m.dk) (same[p.id] ||= {})[mk] = m.dk;
  const out = applyGame(g79, { lines: { lines: same } });
  out.players.forEach((p, i) => assert.equal(p.markets, g79.players[i].markets));
});

test('assenti: stato aggiornato (chi non è in elenco è disponibile)', () => {
  const someone = g79.players.find((p) => (p.status || 'Active') === 'Active');
  const outP = g79.players.find((p) => p.status === 'Out');
  const out = applyGame(g79, { injuries: { status: { [someone.id]: 'Out' } } });
  assert.equal(out.players.find((p) => p.id === someone.id).status, 'Out');
  if (outP) assert.equal(out.players.find((p) => p.id === outP.id).status, 'Active');
  // con i dati ESPN reali gli stati coincidono con quelli scritti dal server quella sera
  const real = py("print(json.dumps({k: v['status'] for k, v in P.parse_injuries(json.load(open('tests/fixtures/live/injuries.json'))).items() if v['status'] != 'Active'}))");
  const again = applyGame(g79, { injuries: { status: real } });
  assert.ok(again.players.filter((p) => p.statusLive).length <= 3);
});

test('punteggi nella giornata e nella partita', () => {
  const scores = { games: { '401937079': { state: 'in', detail: 'Q3 5:12', completed: false, home: 70, away: 66 } } };
  const d = applyScores(day, scores);
  const g = d.games.find((x) => x.id === '401937079');
  assert.equal(g.state, 'in'); assert.equal(g.home.score, 70); assert.equal(g.away.score, 66);
  assert.equal(d.games.find((x) => x.id !== '401937079').state, day.games.find((x) => x.id !== '401937079').state);
  assert.equal(applyGame(g79, { scores }).game.detail, 'Q3 5:12');
  assert.equal(day.games[0].home.score, 0); // l'originale non cambia
});
