// Genera tests/fixtures/slips/expected.json con l'algoritmo dell'app (da rifare solo se l'algoritmo cambia).
import { readFileSync, writeFileSync } from 'node:fs';
import { nbaPool, propose } from '../app/js/lib/slips.js';
const inp = JSON.parse(readFileSync(new URL('./fixtures/slips/input.json', import.meta.url)));
export const CASES = [
  { n: 3, mode: 'safe' }, { n: 2, mode: 'safe' }, { n: 5, mode: 'safe' }, { n: 3, mode: 'target', lo: 2, hi: 3 }, { n: 3, mode: 'target', lo: 3, hi: 5 },
  { n: 4, mode: 'target', lo: 5, hi: 10 }, { n: 2, mode: 'target', lo: 2, hi: 3, sports: ['tennis', 'nba'] }, { n: 3, mode: 'safe', groups: ['ita.1'] },
  { n: 3, mode: 'safe', windowH: 12 }, { n: 3, mode: 'safe', mix: true }, { n: 3, mode: 'target', lo: 2, hi: 3, mix: true },
  { n: 2, mode: 'safe', mix: ['calcio', 'tennis'] }, { n: 3, mode: 'safe', mix: ['calcio', 'nba'] }, { n: 4, mode: 'target', lo: 3, hi: 5, mix: true }];
export function compute(inp) {
  const pool = [...inp.pool, ...nbaPool(inp.day, inp.games)];
  const now = new Date(inp.now);
  return { nbaPool: nbaPool(inp.day, inp.games), cases: CASES.map((c) => propose(pool, { ...c, now, sports: c.sports ? new Set(c.sports) : null, groups: c.groups ? new Set(c.groups) : null, count: 3 })
    .map((s) => ({ legs: s.legs.map((x) => `${x.sport}|${x.matchId}|${x.label}`), p: s.p, minOdds: s.minOdds, bookOdds: s.bookOdds })) ) };
}
if (process.argv[2] === 'write') writeFileSync(new URL('./fixtures/slips/expected.json', import.meta.url), JSON.stringify(compute(inp), null, 1));
