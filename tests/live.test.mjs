// Orologio del servizio live (Cloudflare): decide quando avviare il giro su GitHub.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { enc, dec, encFields, decFields, accessToken } from '../live/src/google.js';
import { needLive, needSoccer, needTennis, needLineups, needNbaPre, check, datesFor } from '../live/src/index.js';

const day = JSON.parse(readFileSync(new URL('./fixtures/nba/board_day.json', import.meta.url)));
// partite dell'8/12: 401937079 alle 00:00 UTC del 9, 401937080 alle 02:30 UTC del 9
const at = (iso) => new Date(iso);

test('giornate da guardare (New York)', () => {
  assert.deepEqual(datesFor(at('2026-12-09T08:00:00Z')), ['2026-12-08', '2026-12-09']); // 03:00 a New York: anche la sera prima
  assert.deepEqual(datesFor(at('2026-12-09T04:30:00Z')), ['2026-12-08']);                 // 23:30 a New York
  assert.deepEqual(datesFor(at('2026-12-08T20:00:00Z')), ['2026-12-08']);
});

test('nessun giro nel pomeriggio, si parte 2 ore prima della prima partita', () => {
  assert.deepEqual(needLive([{ day, scores: null }], at('2026-12-08T20:00:00Z')), []);      // 4 ore prima
  const r = needLive([{ day, scores: null }], at('2026-12-08T22:30:00Z'));                   // 1h30 prima
  assert.deepEqual(r, ['401937079 inizia tra 90 min']);
});

test('partite in corso e da chiudere; stop quando tutto è chiuso', () => {
  const now = at('2026-12-09T05:00:00Z');
  const live = { games: { 401937079: { state: 'post', completed: true }, 401937080: { state: 'in', completed: false } }, settled: {} };
  assert.deepEqual(needLive([{ day, scores: live }], now), ['401937079 da chiudere', '401937080 in corso']);
  live.games['401937080'] = { state: 'post', completed: true }; live.settled = { 401937079: 'done', 401937080: 2 };
  assert.deepEqual(needLive([{ day, scores: live }], now), ['401937080 da chiudere']);
  live.settled['401937080'] = 3;   // 3 tentativi falliti: ci pensa il lavoro giornaliero
  assert.deepEqual(needLive([{ day, scores: live }], now), []);
  live.settled['401937080'] = 'done';
  assert.deepEqual(needLive([{ day, scores: live }], now), []);
});

test('partita "da giocare" senza notizie da ore: non si insiste', () => {
  assert.deepEqual(needLive([{ day, scores: null }], at('2026-12-09T08:00:00Z')), []);
});

test('Firestore: valori avanti e indietro senza perdite', () => {
  const o = { a: 1, b: 1.5, c: 'x', d: null, e: true, f: [1, 'y', { g: 2.25 }], h: { i: { j: [] } }, t: new Date('2026-12-09T01:00:00Z') };
  assert.deepEqual(decFields(encFields(o)), o);
  assert.deepEqual(enc(10), { integerValue: '10' }); assert.equal(dec({ integerValue: '42' }), 42);
});

test('accesso Google: firma RS256 valida', async () => {
  const kp = await crypto.subtle.generateKey({ name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' }, true, ['sign', 'verify']);
  const pk = Buffer.from(await crypto.subtle.exportKey('pkcs8', kp.privateKey)).toString('base64');
  const sa = { client_email: 'x@y.iam.gserviceaccount.com', private_key: `-----BEGIN PRIVATE KEY-----\n${pk.match(/.{1,64}/g).join('\n')}\n-----END PRIVATE KEY-----\n` };
  let seen;
  assert.equal(await accessToken(sa, async (u, init) => { seen = init.body; return new Response(JSON.stringify({ access_token: 'T' })); }), 'T');
  const jwt = decodeURIComponent(seen.split('assertion=')[1]).split('.');
  const b = (s) => Buffer.from(s.replace(/-/g, '+').replace(/_/g, '/'), 'base64');
  assert.match(JSON.parse(b(jwt[1])).scope, /datastore/);
  assert.ok(await crypto.subtle.verify('RSASSA-PKCS1-v1_5', kp.publicKey, b(jwt[2]), new TextEncoder().encode(jwt[0] + '.' + jwt[1])));
});

test('giro dell’orologio: legge il database e avvia GitHub solo se serve', async (t) => {
  const ri = crypto.subtle.importKey, rs = crypto.subtle.sign;
  crypto.subtle.importKey = async () => ({}); crypto.subtle.sign = async () => new Uint8Array(4);
  t.after(() => { crypto.subtle.importKey = ri; crypto.subtle.sign = rs; });
  const calls = [];
  let soccer = null, pre = null;
  const fetchFn = async (url, init = {}) => {
    calls.push([url, init]);
    if (url.endsWith('/documents/sports/nba/days/2026-12-08/live/pre') && pre) return Response.json({ fields: encFields(pre), updateTime: 'v' });
    if (url.startsWith('https://oauth2')) return Response.json({ access_token: 'T' });
    if (url.includes('/documents/sports/nba/days/2026-12-08/live/scores')) return new Response('{}', { status: 404 });
    if (url.endsWith('/documents/sports/nba/days/2026-12-08')) return Response.json({ fields: encFields(day), updateTime: 'v' });
    if (url.endsWith('/documents/sports/soccer/meta/live') && soccer) return Response.json({ fields: encFields(soccer), updateTime: 'v' });
    if (url.includes('/documents/')) return new Response('{}', { status: 404 });
    if (url.startsWith('https://api.github.com/')) return new Response(null, { status: 204 });
    throw new Error(url);
  };
  const env = { SA_JSON: JSON.stringify({ project_id: 'sp', client_email: 'x', private_key: '' }), GH_TOKEN: 'G' };
  assert.deepEqual(await check(env, at('2026-12-08T20:00:00Z'), { fetchFn }), { reasons: [], started: false, pre: [], preStarted: false, soccer: 0, tennis: 0 });
  assert.ok(!calls.some(([u]) => u.includes('api.github.com')));
  const r = await check(env, at('2026-12-08T23:00:00Z'), { fetchFn });
  assert.equal(r.preStarted, false);    // 60 minuti prima: troppo presto per il giro pre-partita
  assert.equal(r.started, true);
  const [u, init] = calls.find(([x]) => x.includes('api.github.com'));
  assert.equal(u, 'https://api.github.com/repos/SportPlus2026/sportplus/actions/workflows/live.yml/dispatches');
  assert.equal(init.headers.authorization, 'Bearer G'); assert.deepEqual(JSON.parse(init.body), { ref: 'main' });

  // 40 minuti prima della palla a due: giro live e giro NBA completo (che scrive davvero)
  calls.length = 0;
  const r3 = await check(env, at('2026-12-08T23:20:00Z'), { fetchFn });
  assert.deepEqual([r3.started, r3.preStarted, r3.pre], [true, true, ['401937079 pre-partita']]);
  const gh = calls.filter(([x]) => x.includes('api.github.com')).map(([x, i]) => [x.split('/workflows/')[1], JSON.parse(i.body)]);
  assert.deepEqual(gh, [['live.yml/dispatches', { ref: 'main' }], ['nba.yml/dispatches', { ref: 'main', inputs: { dry_run: false } }]]);
  // già aggiornata dal giro: non si riparte
  pre = { games: { 401937079: '2026-12-08T23:25:00+00:00' } }; calls.length = 0;
  const r4 = await check(env, at('2026-12-08T23:35:00Z'), { fetchFn });
  assert.deepEqual([r4.preStarted, r4.pre], [false, []]);
  assert.ok(!calls.some(([x]) => x.includes('nba.yml')));
  pre = null;

  // calcio: partita da chiudere anche senza NBA
  calls.length = 0; soccer = { fixtures: { 401875017: { t: '2026-12-08T14:00Z', lg: 'ita.1' } } };
  const r2 = await check(env, at('2026-12-08T16:00:00Z'), { fetchFn });
  assert.deepEqual(r2, { reasons: ['calcio 401875017 da chiudere'], started: true, pre: [], preStarted: false, soccer: 1, tennis: 0 });
});

test('calcio: si chiude da 105 minuti dopo l’inizio, una volta sola', () => {
  const live = { fixtures: { a: { t: '2026-12-06T14:00Z', lg: 'ita.1' }, b: { t: '2026-12-06T19:45Z', lg: 'ita.1' } } };
  assert.deepEqual(needSoccer(live, null, at('2026-12-06T15:40:00Z')), []);                       // 100 minuti
  assert.deepEqual(needSoccer(live, null, at('2026-12-06T15:45:00Z')), ['calcio a da chiudere']);
  assert.deepEqual(needSoccer(live, { settled: { a: 'done' } }, at('2026-12-06T16:00:00Z')), []);
  assert.deepEqual(needSoccer(live, { settled: { a: 2 } }, at('2026-12-06T16:00:00Z')), ['calcio a da chiudere']);
  assert.deepEqual(needSoccer(live, { settled: { a: 3 } }, at('2026-12-06T16:00:00Z')), []);
  assert.deepEqual(needSoccer(live, null, at('2026-12-07T00:30:00Z')), ['calcio b da chiudere']);   // a: oltre 10 ore, lasciata
  assert.deepEqual(needSoccer(null, null, at('2026-12-07T00:30:00Z')), []);
});

test('tennis: da 90 minuti dopo l’orario previsto, una volta all’ora, fino a 16 ore', () => {
  const live = { fixtures: { t1: { t: '2026-12-06T10:00Z', tour: 'atp' } } };
  assert.deepEqual(needTennis(live, null, at('2026-12-06T11:20:00Z')), []);                        // 80 minuti
  assert.deepEqual(needTennis(live, null, at('2026-12-06T12:05:00Z')), ['tennis t1 da chiudere']);
  assert.deepEqual(needTennis(live, null, at('2026-12-06T12:20:00Z')), []);                        // non al primo quarto d'ora
  assert.deepEqual(needTennis(live, { settled: { t1: 'done' } }, at('2026-12-06T13:05:00Z')), []);
  assert.deepEqual(needTennis(live, { settled: { t1: 5 } }, at('2026-12-06T13:05:00Z')), ['tennis t1 da chiudere']);
  assert.deepEqual(needTennis(live, { settled: { t1: 6 } }, at('2026-12-06T13:05:00Z')), []);
  assert.deepEqual(needTennis(live, null, at('2026-12-07T03:00:00Z')), []);                        // oltre 16 ore
});

test('orologio: formazioni ufficiali tra 55 e 25 minuti prima, una volta lette basta', () => {
  const live = { fixtures: { a: { t: '2026-12-06T14:00Z', lg: 'ita.1' } } };
  const at = (s) => new Date(s);
  assert.deepEqual(needLineups(live, null, at('2026-12-06T13:20:00Z')), ['calcio a formazioni']);
  assert.deepEqual(needLineups(live, null, at('2026-12-06T12:50:00Z')), []);
  assert.deepEqual(needLineups(live, null, at('2026-12-06T13:45:00Z')), []);
  assert.deepEqual(needLineups(live, { lineups: { a: true } }, at('2026-12-06T13:20:00Z')), []);
});

test('NBA: giro pre-partita tra 50 e 25 minuti prima, una volta sola, mai a partita iniziata', () => {
  const days = [{ day: { games: [{ id: 'a', date: '2026-12-09T00:00Z', state: 'pre' }, { id: 'b', date: '2026-12-09T02:30Z', state: 'pre' }] }, scores: null, pre: null }];
  assert.deepEqual(needNbaPre(days, at('2026-12-08T23:05:00Z')), []);                  // 55 minuti prima
  assert.deepEqual(needNbaPre(days, at('2026-12-08T23:10:00Z')), ['a pre-partita']);   // 50
  assert.deepEqual(needNbaPre(days, at('2026-12-08T23:35:00Z')), ['a pre-partita']);   // 25
  assert.deepEqual(needNbaPre(days, at('2026-12-08T23:40:00Z')), []);                  // 20: troppo tardi
  assert.deepEqual(needNbaPre(days, at('2026-12-09T01:50:00Z')), ['b pre-partita']);
  assert.deepEqual(needNbaPre([{ ...days[0], pre: { games: { a: 'x' } } }], at('2026-12-08T23:20:00Z')), []);
  assert.deepEqual(needNbaPre([{ ...days[0], scores: { games: { a: { state: 'in' } } } }], at('2026-12-08T23:20:00Z')), []);
  // controlli ogni 15 minuti: qualunque sia l'orario della partita, almeno uno cade nella finestra
  const tip = Date.parse('2026-12-09T00:00:00Z');
  for (let o = 0; o < 15; o++) {
    const g = [{ day: { games: [{ id: 'z', date: new Date(tip + o * 60e3).toISOString(), state: 'pre' }] } }];
    const ticks = [15, 30, 45, 60, 75].map((k) => new Date(tip - k * 60e3));
    assert.ok(ticks.some((t) => needNbaPre(g, t).length), `partita alle 00:${String(o).padStart(2, '0')}`);
  }
});
