import test from 'node:test';
import assert from 'node:assert/strict';
import { stats, profitSeries, profitOf, comboOdds, possibleWin } from '../app/js/lib/betstats.js';

const B = (status, stake, payout, date = '2026-12-08') => ({ status, stake, payout, date });

test('profitto per esito', () => {
  assert.equal(profitOf(B('won', 10, 19)), 9);
  assert.equal(profitOf(B('lost', 10, 0)), -10);
  assert.equal(profitOf(B('void', 10, 10)), 0);
  assert.equal(profitOf(B('cashout', 10, 14.5)), 4.5);
  assert.equal(profitOf(B('open', 10, null)), 0);
});

test('bilancio, rendimento, percentuale di vincita', () => {
  const bets = [B('won', 10, 19), B('lost', 10, 0), B('lost', 20, 0), B('void', 5, 5), B('cashout', 10, 14), B('open', 50, null)];
  const s = stats(bets, 500);
  assert.equal(s.profit, 9 - 10 - 20 + 0 + 4);           // −17
  assert.equal(s.staked, 50);                             // i rimborsi non contano come puntata
  assert.equal(s.bankroll, 483);
  assert.ok(Math.abs(s.roi - (-17 / 50)) < 1e-12);
  assert.equal(s.winRate, 2 / 4);                         // vinta + cashout in attivo su 4 decise
  assert.equal(s.openCount, 1); assert.equal(s.openStake, 50);
  assert.deepEqual(stats([], 0), { profit: 0, staked: 0, roi: null, winRate: null, bankroll: 0, openCount: 0, openStake: 0, closedCount: 0 });
});

test('serie del profitto per giorno', () => {
  const s = profitSeries([B('won', 10, 19, '2026-12-09'), B('lost', 10, 0, '2026-12-08'), B('won', 10, 20, '2026-12-09'), B('open', 10, null, '2026-12-10')]);
  assert.deepEqual(s, [{ date: '2026-12-08', value: -10 }, { date: '2026-12-09', value: 9 }]);
});

test('schedina', () => {
  assert.equal(comboOdds([{ odds: 1.9 }, { odds: 1.9 }]), 3.61);
  assert.equal(possibleWin(10, 3.61), 36.1);
});

import { bySite, NO_SITE } from '../app/js/lib/betstats.js';
test('bilancio per sito: ogni sito il suo conto', () => {
  const bets = [
    { site: 'BGame', stake: 10, status: 'won', payout: 19, date: '2026-12-01' },
    { site: 'BGame', stake: 10, status: 'lost', payout: 0, date: '2026-12-02' },
    { site: 'EPlay', stake: 20, status: 'won', payout: 50, date: '2026-12-02' },
    { site: 'EPlay', stake: 5, status: 'open', date: '2026-12-03' },
    { stake: 4, status: 'void', payout: 4, date: '2026-12-03' }];
  const r = bySite(bets, { BGame: 100, Fastbet: 50 }, ['BGame', 'EPlay', 'Fastbet', 'Vuoto']);
  const g = Object.fromEntries(r.map((x) => [x.site, x]));
  assert.deepEqual(r.map((x) => x.site), ['BGame', 'EPlay', NO_SITE, 'Fastbet']);   // senza giocate e senza capitale: non c'è
  assert.equal(g.BGame.profit, -1); assert.equal(g.BGame.staked, 20); assert.equal(g.BGame.bankroll, 99); assert.equal(g.BGame.winRate, 0.5);
  assert.equal(g.EPlay.profit, 30); assert.equal(g.EPlay.roi, 1.5); assert.equal(g.EPlay.openCount, 1); assert.equal(g.EPlay.openStake, 5);
  assert.equal(g[NO_SITE].profit, 0); assert.equal(g[NO_SITE].roi, null);
  assert.equal(g.Fastbet.n, 0); assert.equal(g.Fastbet.bankroll, 50);
});
