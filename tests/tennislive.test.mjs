// Tennis in diretta sul telefono: tabellone ESPN vero (Stoccolma), finestra e unione.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { isLiveWindow, liveTours, parseLive, applyLive, fetchLive } from '../app/js/lib/tennislive.js';

const sb = JSON.parse(readFileSync(new URL('./fixtures/tennis/scoreboard_atp_stockholm.json', import.meta.url)));
const at = (iso) => new Date(iso);

test('lettura del tabellone: set, tie-break, vincitore', () => {
  const p = parseLive(sb);
  const id = Object.keys(p).find((k) => JSON.stringify(p[k].s) === JSON.stringify([[5, 7, null, null], [6, 4, null, null], [6, 7, 7, 9]]));
  assert.ok(id);
  assert.equal(p[id].w, 2); assert.equal(p[id].state, 'post');
});

test('si legge solo il circuito con partite in corso, unione senza toccare l’originale', async () => {
  const m = (id, d, g = 'M', state = 'pre') => ({ id, d, g, state, s: [], w: null });
  const day = { tournaments: [{ matches: [m('a', '2026-12-13T10:00Z'), m('b', '2026-12-13T09:00Z', 'W', 'post')] }, { matches: [m('c', '2026-12-14T10:00Z', 'W')] }] };
  assert.equal(isLiveWindow(day.tournaments[0].matches[0], at('2026-12-13T19:00Z')), true);
  assert.equal(isLiveWindow(day.tournaments[0].matches[0], at('2026-12-13T21:00Z')), false);
  const t = liveTours(day, at('2026-12-13T11:00Z'));
  assert.deepEqual(t, [{ tour: 'atp', ids: ['a'], urls: ['https://site.api.espn.com/apis/site/v2/sports/tennis/atp/scoreboard?dates=20261213'] }]);
  const live = { a: { state: 'in', st: 'STATUS_IN_PROGRESS', detail: '2nd set', s: [[6, 4, null, null], [2, 1, null, null]], w: null } };
  const got = await fetchLive(day, at('2026-12-13T11:00Z'), async () => Response.json({ events: [{ groupings: [{ competitions: [
    { id: 'a', status: { type: { state: 'in', name: 'STATUS_IN_PROGRESS', shortDetail: '2nd set' } },
      competitors: [{ order: 1, linescores: [{ value: 6 }, { value: 2 }] }, { order: 2, linescores: [{ value: 4 }, { value: 1 }] }] }] }] }] }));
  assert.deepEqual(got, live);
  const d2 = applyLive(day, got);
  assert.equal(d2.tournaments[0].matches[0].state, 'in'); assert.deepEqual(d2.tournaments[0].matches[0].s, live.a.s);
  assert.equal(day.tournaments[0].matches[0].state, 'pre');
  assert.deepEqual(await fetchLive(day, at('2026-12-13T11:00Z'), async () => { throw new TypeError('rete'); }), {});
});
