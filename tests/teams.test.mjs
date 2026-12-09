// Loghi: ogni sigla ESPN delle 30 squadre ha il suo codice NBA.com (unico).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { NBA_TEAM_ID, logoUrl } from '../app/js/lib/teams.js';

test('30 squadre, codici tutti diversi e nel blocco NBA', () => {
  const ids = Object.values(NBA_TEAM_ID);
  assert.equal(ids.length, 30); assert.equal(new Set(ids).size, 30);
  assert.ok(ids.every((x) => x >= 1610612737 && x <= 1610612766));
});

test('le sigle usate da ESPN nei dati reali sono tutte coperte', () => {
  const abbrs = new Set();
  for (const f of ['scoreboard_today.json', 'scoreboard_yesterday.json']) {
    const sb = JSON.parse(readFileSync(new URL('./fixtures/live/' + f, import.meta.url)));
    for (const e of sb.events) for (const c of e.competitions[0].competitors) abbrs.add(c.team.abbreviation);
  }
  const day = JSON.parse(readFileSync(new URL('./fixtures/nba/board_day.json', import.meta.url)));
  for (const g of day.games) { abbrs.add(g.home.abbr); abbrs.add(g.away.abbr); }
  for (const a of abbrs) assert.ok(logoUrl(a), a);
  assert.equal(logoUrl('MEM'), 'https://cdn.nba.com/logos/nba/1610612763/global/L/logo.svg');
  assert.equal(logoUrl('XYZ'), null);
});
