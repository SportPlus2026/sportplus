// Calcio in diretta sul telefono: quali competizioni leggere, lettura del tabellone ESPN, unione.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { espnDates, isLiveWindow, liveLeagues, parseLive, applyLive, fetchLive } from '../app/js/lib/soccerlive.js';

const sb = JSON.parse(readFileSync(new URL('./fixtures/soccer/scoreboard_ita1_20261213.json', import.meta.url)));
const m = (id, date, state = 'pre') => ({ id, date, state, home: { name: 'A', score: null }, away: { name: 'B', score: null } });
const day = { date: '2026-12-13', leagues: [
  { slug: 'ita.1', matches: [m('401875007', '2026-12-13T11:30Z'), m('401874766', '2026-12-13T14:00Z')] },
  { slug: 'eng.1', matches: [m('9', '2026-12-13T20:00Z')] },
  { slug: 'esp.1', matches: [m('8', '2026-12-13T09:00Z', 'post')] }] };
const at = (iso) => new Date(iso);

test('finestra: da 5 minuti prima a 4 ore dopo, mai le finite', () => {
  assert.equal(isLiveWindow(m('1', '2026-12-13T11:30Z'), at('2026-12-13T11:24Z')), false);
  assert.equal(isLiveWindow(m('1', '2026-12-13T11:30Z'), at('2026-12-13T11:26Z')), true);
  assert.equal(isLiveWindow(m('1', '2026-12-13T11:30Z'), at('2026-12-13T15:29Z')), true);
  assert.equal(isLiveWindow(m('1', '2026-12-13T11:30Z'), at('2026-12-13T15:31Z')), false);
  assert.equal(isLiveWindow(m('1', '2026-12-13T11:30Z', 'post'), at('2026-12-13T12:00Z')), false);
});

test('si leggono solo le competizioni con partite in corso', () => {
  const l = liveLeagues(day, at('2026-12-13T12:00Z'));
  assert.deepEqual(l, [{ slug: 'ita.1', ids: ['401875007'], urls: ['https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/scoreboard?dates=20261213'] }]);
  assert.deepEqual(liveLeagues(day, at('2026-12-13T05:00Z')), []);
  assert.deepEqual(liveLeagues(null, at('2026-12-13T05:00Z')), []);
});

test('lettura del tabellone ESPN vero e unione con la giornata', async () => {
  const live = JSON.parse(JSON.stringify(sb));
  const c = live.events[0].competitions[0];
  c.status.type = { name: 'STATUS_SECOND_HALF', state: 'in', completed: false, shortDetail: "63'" };
  c.competitors.find((x) => x.homeAway === 'home').score = '2';
  c.competitors.find((x) => x.homeAway === 'away').score = '1';
  const p = parseLive(live);
  assert.deepEqual(p['401875007'], { state: 'in', status: 'STATUS_SECOND_HALF', detail: "63'", completed: false, home: 2, away: 1 });
  assert.equal(p['401874766'].state, 'pre');
  const urls = [];
  const got = await fetchLive(day, at('2026-12-13T12:30Z'), async (u) => { urls.push(u); return Response.json(live); });
  assert.deepEqual(Object.keys(got), ['401875007']);   // solo le partite in finestra
  const d2 = applyLive(day, got);
  const x = d2.leagues[0].matches[0];
  assert.equal(x.state, 'in'); assert.equal(x.detail, "63'"); assert.equal(x.home.score, 2); assert.equal(x.away.score, 1); assert.equal(x.home.name, 'A');
  assert.equal(day.leagues[0].matches[0].state, 'pre');   // l'originale non cambia
  assert.equal(d2.leagues[0].matches[1], day.leagues[0].matches[1]);
});

test('ESPN non risponde: nessun errore, restano i dati', async () => {
  assert.deepEqual(await fetchLive(day, at('2026-12-13T12:30Z'), async () => new Response('', { status: 403 })), {});
  assert.deepEqual(await fetchLive(day, at('2026-12-13T12:30Z'), async () => { throw new TypeError('rete'); }), {});
  assert.equal(applyLive(day, {}), day);
});

test('date ESPN: giorno di New York, e quello UTC se diverso', () => {
  assert.deepEqual(espnDates('2026-12-13T14:00Z'), ['20261213']);
  assert.deepEqual(espnDates('2026-12-14T00:30Z'), ['20261213', '20261214']);
});
