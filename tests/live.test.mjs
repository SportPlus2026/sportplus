// Aggiornamenti live (Cloudflare Worker): parità con il codice Python già
// verificato sui dati reali, accesso a Firestore e un giro completo simulato.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { parsePropbets, parseInjuries, finalPlayers, parseScoreboard, americanToDecimal } from '../live/src/espn.js';
import { settleBet, betMessage, marketValue } from '../live/src/settle.js';
import { enc, dec, encFields, decFields, accessToken } from '../live/src/google.js';
import { run, planTasks, inWindow, nyDate } from '../live/src/index.js';
import { pyRound } from '../live/src/round.js';

const fx = (n) => JSON.parse(readFileSync(new URL('./fixtures/espn/' + n, import.meta.url)));
const summary = fx('summary_final.json');
const GID = summary.header.id;

// Giocate casuali (riproducibili) sulla partita finita del campione
function makeBets() {
  let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const ids = summary.boxscore.players.flatMap((t) => t.statistics[0].athletes.map((a) => a.athlete.id));
  const mks = ['pts', 'reb', 'ast', 'pr', 'pa', 'ra', 'pra', 'q1pts', 'q1reb', 'q1ast', 'stl', 'blk', 'sb', 'fga', 'fgm', 'fg2a', 'fg2m', 'tpa', 'tpm', 'fta', 'ftm'];
  const bets = [];
  for (let i = 0; i < 400; i++) {
    const n = 1 + Math.floor(rnd() * 3);
    const legs = [];
    for (let j = 0; j < n; j++) {
      const other = rnd() < 0.15; // selezione di un'altra partita (non ancora finita)
      legs.push({ gameId: other ? '999' : GID, playerId: rnd() < 0.05 ? '1' : ids[Math.floor(rnd() * ids.length)], market: mks[Math.floor(rnd() * mks.length)],
        line: Math.floor(rnd() * 30) + (rnd() < 0.8 ? 0.5 : 0), side: rnd() < 0.5 ? 'over' : 'under', odds: Math.round((1.4 + rnd()) * 100) / 100 });
    }
    const odds = Math.round(legs.reduce((a, l) => a * l.odds, 1) * 100) / 100;
    bets.push({ _id: 'b' + i, kind: n > 1 ? 'multi' : 'single', status: rnd() < 0.95 ? 'open' : 'won', manual: rnd() < 0.03, stake: [5, 10, 12.5, 20][i % 4], odds, desc: 'Giocata ' + i, legs });
  }
  return bets;
}
const BETS = makeBets();
const ref = JSON.parse(spawnSync('python3', [new URL('./live_ref.py', import.meta.url).pathname], { input: JSON.stringify(BETS), maxBuffer: 1 << 26 }).stdout.toString());

test('linee di riferimento: identiche al server', () => {
  assert.deepEqual(parsePropbets(fx('propbets.json').items), ref.props);
  assert.ok(Object.keys(ref.props).length > 10);
  assert.equal(americanToDecimal('-118'), 1.8475); assert.equal(americanToDecimal('+150'), 2.5); assert.equal(americanToDecimal('0'), null);
});

test('assenti: stessi stati del server', () => {
  assert.deepEqual(parseInjuries(fx('injuries.json')), ref.injuries);
});

test('box score finale: stesse righe del server (anche 1° quarto)', () => {
  const js = finalPlayers(summary).map((p) => ({ ...p }));
  const key = (a) => a.slice().sort((x, y) => (x.id < y.id ? -1 : 1));
  assert.deepEqual(key(js), key(ref.players));
  // box score incompleto → null (si aspetta)
  const broken = structuredClone(summary); broken.boxscore.players[0].statistics[0].athletes[0].stats[1] = '--';
  assert.equal(finalPlayers(broken), null);
});

test('chiusura giocate: 400 casi identici al server (singole, multiple, rimborsi, non giocati)', () => {
  const games = { [GID]: { players: finalPlayers(summary) } };
  let won = 0, lost = 0, voids = 0, partial = 0;
  BETS.forEach((b, i) => {
    const upd = settleBet(b, games);
    assert.deepEqual(upd, ref.settled[i].upd, 'giocata ' + i);
    if (upd?.status) assert.deepEqual(betMessage(b, upd), ref.settled[i].msg, 'notifica ' + i);
    if (upd?.status === 'won') won++; else if (upd?.status === 'lost') lost++; else if (upd?.status === 'void') voids++; else if (upd) partial++;
  });
  assert.ok(won > 20 && lost > 20 && partial > 5, `${won}/${lost}/${voids}/${partial}`);
});

test('arrotondamento identico a Python (anche nei pareggi esatti)', () => {
  const cases = [];
  for (let a = -2000; a <= 2000; a++) if (a <= -100 || a >= 100) cases.push(1 + (a < 0 ? 100 / -a : a / 100));
  let seed = 3; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let k = 0; k < 3000; k++) cases.push(rnd() * 500, Math.round(rnd() * 1e6) / 1e5, rnd() * 3 * [5, 10, 12.5, 20][k % 4], -rnd() * 50);
  cases.push(1.78125, 2.675, 0.125, 0.375, 2.5, 3.5, 0, 1e-9);
  const py = JSON.parse(spawnSync('python3', ['-c', 'import json,sys; xs=json.load(sys.stdin); print(json.dumps([[round(x,2),round(x,4)] for x in xs]))'], { input: JSON.stringify(cases) }).stdout.toString());
  cases.forEach((x, i) => { assert.equal(pyRound(x, 2), py[i][0], `${x} a 2`); assert.equal(pyRound(x, 4), py[i][1], `${x} a 4`); });
});

test('valori di mercato: tiri da 2 ricavati', () => {
  assert.equal(marketValue({ fga: 15, tpa: 6 }, 'fg2a'), 9);
  assert.equal(marketValue({ pts: 10 }, 'pra'), null);
});

test('Firestore: valori avanti e indietro senza perdite', () => {
  const o = { a: 1, b: 1.5, c: 'x', d: null, e: true, f: [1, 'y', { g: 2.25 }], h: { i: { j: [] } }, t: new Date('2026-12-09T01:00:00Z') };
  assert.deepEqual(decFields(encFields(o)), o);
  assert.deepEqual(enc(10), { integerValue: '10' }); assert.deepEqual(enc(1.85), { doubleValue: 1.85 });
  assert.equal(dec({ integerValue: '42' }), 42);
});

test('accesso Google: firma RS256 valida', async () => {
  const kp = await crypto.subtle.generateKey({ name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' }, true, ['sign', 'verify']);
  const pk = Buffer.from(await crypto.subtle.exportKey('pkcs8', kp.privateKey)).toString('base64');
  const sa = { client_email: 'x@y.iam.gserviceaccount.com', private_key: `-----BEGIN PRIVATE KEY-----\n${pk.match(/.{1,64}/g).join('\n')}\n-----END PRIVATE KEY-----\n` };
  let seen;
  const tok = await accessToken(sa, async (url, init) => { seen = init.body; return new Response(JSON.stringify({ access_token: 'T' })); }, Date.UTC(2026, 11, 9));
  assert.equal(tok, 'T');
  const jwt = decodeURIComponent(seen.split('assertion=')[1]).split('.');
  const b = (s) => Buffer.from(s.replace(/-/g, '+').replace(/_/g, '/'), 'base64');
  const claims = JSON.parse(b(jwt[1]));
  assert.equal(claims.iss, sa.client_email); assert.equal(claims.exp - claims.iat, 3600);
  assert.match(claims.scope, /datastore/); assert.match(claims.scope, /firebase\.messaging/);
  assert.ok(await crypto.subtle.verify('RSASSA-PKCS1-v1_5', kp.publicKey, b(jwt[2]), new TextEncoder().encode(jwt[0] + '.' + jwt[1])));
});

test('orari: finestra delle partite e giornata di New York', () => {
  assert.equal(inWindow(new Date('2026-12-09T13:30:00Z')), true);   // 14:30 Roma
  assert.equal(inWindow(new Date('2026-12-09T08:59:00Z')), true);   // 09:59 Roma
  assert.equal(inWindow(new Date('2026-12-09T09:00:00Z')), false);  // 10:00 Roma
  assert.equal(inWindow(new Date('2026-12-09T12:59:00Z')), false);  // 13:59 Roma
  assert.equal(nyDate(new Date('2026-12-09T04:30:00Z')), '2026-12-08'); // 23:30 a New York
});

test('lavori del giro: prima le chiusure, poi linee e assenti a rotazione', () => {
  const now = new Date('2026-12-08T22:00:00Z');
  const games = parseScoreboard(fx('scoreboard_today.json'));
  const day = { date: '2026-12-08', games, settled: {} };
  const seen = new Set();
  for (let m = 0; m < 6; m++) { const t = planTasks([day], new Date(now.getTime() + m * 60000)); seen.add(t.kind + (t.game ? t.game.id : '')); }
  assert.deepEqual([...seen].sort(), ['injuries', 'lines401937079', 'lines401937080']);
  const old = { date: '2026-12-07', games: parseScoreboard(fx('scoreboard_yesterday.json')), settled: { 401937103: 'done', 401937104: 3 } };
  const t = planTasks([old, day], now);
  assert.equal(t.kind, 'final'); assert.equal(t.game.id, '401937105'); // la 103 è chiusa, la 104 ha esaurito i tentativi
  assert.equal(planTasks([{ ...old, settled: { 401937103: 'done', 401937104: 'done', 401937105: 'done', 401937106: 'done' } }], now), null);
});

// ── Giro completo con ESPN, Firestore e notifiche simulati ──
function world() {
  const docs = new Map(); const pushes = []; const deleted = [];
  const ok = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { 'content-type': 'application/json' } });
  const B = '/v1/projects/sp/databases/(default)/documents';
  const fetchFn = async (url, init = {}) => {
    const u = new URL(url); const m = init.method || 'GET';
    if (u.host === 'oauth2.googleapis.com') return ok({ access_token: 'T' });
    if (u.host === 'site.api.espn.com') {
      if (u.pathname.endsWith('/scoreboard')) return ok(fx(u.searchParams.get('dates') === '20261207' ? 'scoreboard_yesterday.json' : 'scoreboard_today.json'));
      if (u.pathname.endsWith('/injuries')) return ok(fx('injuries.json'));
      if (u.pathname.endsWith('/summary')) return ok(summary);
    }
    if (u.host === 'sports.core.api.espn.com') return ok(u.searchParams.get('page') === '1' ? { ...fx('propbets.json'), pageCount: 1 } : { items: [] });
    if (u.host === 'fcm.googleapis.com') { const b = JSON.parse(init.body).message; pushes.push(b); return b.token === 'dead' ? ok({ error: { status: 'NOT_FOUND', details: [{ errorCode: 'UNREGISTERED' }] } }, 404) : ok({ name: 'x' }); }
    if (u.host === 'firestore.googleapis.com') {
      if (u.pathname.endsWith(':runQuery')) return ok([...docs].filter(([p, d]) => /^users\/[^/]+\/bets\//.test(p) && dec(d.fields.status) === 'open')
        .map(([p, d]) => ({ document: { name: `projects/sp/databases/(default)/documents/${p}`, fields: d.fields, updateTime: d.updateTime } })));
      const path = decodeURIComponent(u.pathname.slice(B.length + 1));
      if (m === 'GET') {
        if (docs.has(path)) { const d = docs.get(path); return ok({ name: path, fields: d.fields, updateTime: d.updateTime }); }
        const kids = [...docs].filter(([p]) => p.startsWith(path + '/') && !p.slice(path.length + 1).includes('/'));
        return kids.length ? ok({ documents: kids.map(([p, d]) => ({ name: 'x/documents/' + p, fields: d.fields })) }) : ok({ error: 'not found' }, 404);
      }
      if (m === 'DELETE') { docs.delete(path); deleted.push(path); return ok({}); }
      if (m === 'PATCH') {
        const cur = docs.get(path);
        const pre = u.searchParams.get('currentDocument.updateTime');
        if (pre && (!cur || cur.updateTime !== pre)) return ok({ error: 'FAILED_PRECONDITION' }, 400);
        const fields = { ...(cur?.fields || {}) }; const body = JSON.parse(init.body).fields;
        for (const fp of u.searchParams.getAll('updateMask.fieldPaths')) {
          const parts = fp.match(/`[^`]+`|[^.]+/g).map((x) => x.replace(/`/g, ''));
          if (parts.length === 1) fields[parts[0]] = body[parts[0]];
          else { const top = fields[parts[0]]?.mapValue?.fields || {}; top[parts[1]] = body[parts[0]].mapValue.fields[parts[1]]; fields[parts[0]] = { mapValue: { fields: top } }; }
        }
        docs.set(path, { fields, updateTime: String(Date.now() + Math.random()) });
        return ok({});
      }
    }
    throw new Error('richiesta inattesa ' + url);
  };
  const put = (p, o) => docs.set(p, { fields: encFields(o), updateTime: 'v1' });
  const get = (p) => (docs.has(p) ? decFields(docs.get(p).fields) : null);
  return { fetchFn, put, get, pushes, deleted, docs };
}
const ENV = { SA_JSON: JSON.stringify({ project_id: 'sp', client_email: 'x@y', private_key: '' }) };

test('giro completo: punteggi, chiusura giocate con notifica, poi linee e assenti', async (t) => {
  // la firma vera è provata sopra: qui si salta
  const real = crypto.subtle.importKey; crypto.subtle.importKey = async () => ({}); const realSign = crypto.subtle.sign; crypto.subtle.sign = async () => new Uint8Array(4);
  t.after(() => { crypto.subtle.importKey = real; crypto.subtle.sign = realSign; });
  const w = world();
  const players = finalPlayers(summary);
  const p0 = players[0];
  w.put('users/u1', { email: 'mario@x.it', notify: { picks: true, bets: true, expiry: true } });
  w.put('users/u1/pushTokens/tok1', { token: 'tok1', platform: 'android' });
  w.put('users/u1/pushTokens/dead', { token: 'dead', platform: 'web' });
  w.put('subscriptions/mario@x.it', { status: 'active', expiresAt: new Date('2027-01-01T00:00:00Z') });
  w.put('users/u2', { email: 'scaduto@x.it' });
  w.put('users/u2/pushTokens/tok2', { token: 'tok2', platform: 'ios' });
  w.put('subscriptions/scaduto@x.it', { status: 'active', expiresAt: new Date('2026-12-01T00:00:00Z') });
  const leg = { gameId: GID, playerId: p0.id, market: 'pts', line: p0.pts - 0.5, side: 'over', odds: 1.9 };
  w.put('users/u1/bets/a', { kind: 'single', status: 'open', manual: false, stake: 10, odds: 1.9, desc: 'Prova Over', legs: [leg] });
  w.put('users/u1/bets/b', { kind: 'multi', status: 'open', manual: false, stake: 10, odds: 3.61, desc: 'Doppia', legs: [leg, { ...leg, gameId: '401937079' }] });
  w.put('users/u2/bets/c', { kind: 'single', status: 'open', manual: false, stake: 5, odds: 2, desc: 'Under', legs: [{ ...leg, side: 'under' }] });
  w.put('users/u1/bets/d', { kind: 'single', status: 'open', manual: true, stake: 5, odds: 2, desc: 'Riaperta a mano', legs: [leg] });

  // 03:00 a New York del 9/12 (09:00 Roma): si guardano il 7 e l'8? no: ieri = 8/12, oggi = 9/12.
  // Per il campione usiamo il 7/12 come "ieri": ore 05:00 di New York dell'8/12.
  const now = new Date('2026-12-08T10:00:00Z'); // 11:00 Roma: fuori orario → niente
  assert.deepEqual(await run(ENV, now, { fetchFn: w.fetchFn }), { skipped: 'fuori orario' });

  const r = await run(ENV, new Date('2026-12-08T08:00:00Z'), { fetchFn: w.fetchFn }); // 09:00 Roma, 03:00 New York
  assert.equal(r.task, 'final ' + GID);
  assert.deepEqual(r.final, { bets: 4, closed: 2, partial: 1, pending: 0, sent: 1 });
  assert.equal(w.get('users/u1/bets/a').status, 'won');
  assert.equal(w.get('users/u1/bets/a').payout, 19);
  assert.equal(w.get('users/u1/bets/a').settledBy, 'auto');
  assert.equal(w.get('users/u1/bets/a').legs[0].actual, p0.pts);
  assert.equal(w.get('users/u1/bets/b').status, 'open');          // l'altra partita non è finita
  assert.equal(w.get('users/u1/bets/b').legs[0].result, 'won');
  assert.equal(w.get('users/u2/bets/c').status, 'lost');
  assert.equal(w.get('users/u1/bets/d').status, 'open');          // riaperta a mano: non si tocca
  assert.equal(w.pushes.filter((p) => p.token === 'tok1').length, 1); // solo l'abbonato attivo
  assert.equal(w.pushes.find((p) => p.token === 'tok1').data.title, '✅ Vinta: +9,00 €');
  assert.ok(!w.pushes.some((p) => p.token === 'tok2'));          // abbonamento scaduto: niente notifica
  assert.ok(w.deleted.includes('users/u1/pushTokens/dead'));     // telefono non più valido: tolto
  const sc = w.get('sports/nba/days/2026-12-07/live/scores');
  assert.equal(sc.settled[GID], 'done');
  assert.equal(Object.keys(sc.games).length, 4);
  assert.ok(Object.values(sc.games).every((g) => g.completed));

  // giro dopo: niente da chiudere su quella partita → passa alle altre finite
  const r2 = await run(ENV, new Date('2026-12-08T08:01:00Z'), { fetchFn: w.fetchFn });
  assert.match(r2.task, /^final /); assert.notEqual(r2.task, 'final ' + GID);
  assert.equal(r2.scores, 0); // punteggi invariati: nessuna scrittura

  // sera: linee e assenti a rotazione sulla giornata dell'8/12
  const kinds = new Set();
  for (let m = 0; m < 3; m++) {
    const rr = await run(ENV, new Date(Date.UTC(2026, 11, 8, 20, m)), { fetchFn: w.fetchFn });
    kinds.add(rr.task.split(' ')[0]);
    if (rr.lines) assert.ok(rr.lines > 10);
  }
  assert.deepEqual([...kinds].sort(), ['injuries', 'lines']);
  const live = w.get('sports/nba/days/2026-12-08/live/401937079');
  assert.deepEqual(live.lines, parsePropbets(fx('propbets.json').items));
  const inj = w.get('sports/nba/days/2026-12-08/live/injuries');
  assert.ok(Object.values(inj.status).every((s) => s !== 'Active'));
});
