// "Chiedi" per calcio e tennis: domande tipiche sui dati calcolati dai moduli del server.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { answerSoccer, answerTennis } from '../app/js/lib/asksport.js';

const S = JSON.parse(readFileSync(new URL('./fixtures/ask/soccer.json', import.meta.url)));
const T = JSON.parse(readFileSync(new URL('./fixtures/ask/tennis.json', import.meta.url)));
const sd = { date: '2026-12-08', day: S.day, verification: S.verification };
const td = { date: '2026-12-08', day: T.day, verification: T.verification };
const all = (r) => r.text.join(' ') + ' ' + r.items.map((i) => i.label + ' ' + (i.sub || '')).join(' ');
const ms = S.day.leagues[0].matches;

test('calcio: aiuto, consigliati, verifica', () => {
  assert.match(all(answerSoccer('ciao', sd)), /consigliati, le favorite/);
  const r = answerSoccer('Consigliati di oggi', sd);
  assert.equal(r.items.length, S.day.picks.length);
  assert.equal(r.items[0].label, S.day.picks[0].label); assert.deepEqual(r.items[0].open, { sport: 'calcio', id: S.day.picks[0].matchId });
  assert.match(all(answerSoccer('com è andata la verifica?', sd)), /7 consigliati riusciti su 10 \(70%\)/);
});

test('calcio: squadra, campionato, over e favorite', () => {
  const inter = answerSoccer('Inter', sd);
  assert.equal(inter.items.length, 1); assert.match(inter.items[0].label, /^Inter/); assert.equal(inter.items[0].open.id, ms[1].id);
  assert.equal(answerSoccer('torino', sd).items.length, 2);
  const sa = answerSoccer('partite di serie a', sd);
  assert.equal(sa.items.length, ms.length); assert.match(sa.text[0], /Serie A/);
  const over = answerSoccer('over 2,5 più probabili', sd);
  const best = ms.filter((m) => m.state === 'pre').sort((a, b) => b.p.o2_5 - a.p.o2_5)[0];
  assert.equal(over.items[0].open.id, best.id); assert.match(over.items[0].label, new RegExp(`Over 2,5 ${Math.round(best.p.o2_5 * 100)}%`));
  const under = answerSoccer('under milan', sd);
  assert.equal(under.items.length, 1); assert.match(under.items[0].label, /Under 2,5/);
  const fav = answerSoccer('favorite di oggi', sd);
  const f0 = ms.filter((m) => m.state === 'pre').sort((a, b) => Math.max(b.p['1'], b.p['2']) - Math.max(a.p['1'], a.p['2']))[0];
  assert.equal(fav.items[0].open.id, f0.id); assert.match(fav.items[0].sub, /quota minima/);
  assert.match(all(answerSoccer('gol gol', sd)), /Gol \d+%/);
});

test('calcio: giocatore tra i probabili titolari (schede caricate solo quando servono)', () => {
  const first = answerSoccer('Traoré', sd);
  assert.equal(first.needBoards, true);
  const r = answerSoccer('Traoré', { ...sd, boards: S.boards });
  assert.match(r.items[0].label, /Traoré/); assert.match(r.items[0].sub, /tiro in porta \d+%/);
  assert.match(all(answerSoccer('xyzwq', { ...sd, boards: S.boards })), /Non ho trovato/);
});

test('calcio: glossario e giorno vuoto', () => {
  assert.match(all(answerSoccer('cosa vuol dire quota minima?', sd)), /1 diviso la probabilità/);
  assert.match(all(answerSoccer('come scegliete i consigliati?', sd)), /tra 62% e 86%/);
  assert.match(all(answerSoccer('Inter', { day: null })), /non ci sono partite/);
});

test('tennis: giocatore, favoriti, consigliati, torneo, glossario', () => {
  const ms2 = T.day.tournaments[0].matches;
  const r = answerTennis('Tabilo', td);
  const m = ms2.find((x) => x.a.n === 'Alejandro Tabilo');
  assert.match(r.text.join(' '), new RegExp(`Probabilità di vittoria ${Math.round(m.p * 100)}%`));
  assert.deepEqual(r.items[0].open, { sport: 'tennis', id: m.id });
  assert.equal(answerTennis('fritz', td).items.length, 2);
  assert.match(answerTennis('fritz', td).text[0], /più giocatori|Taylor Fritz/);
  const fav = answerTennis('favoriti di oggi', td);
  const pre = ms2.filter((x) => x.state === 'pre').sort((a, b) => Math.max(b.p, 1 - b.p) - Math.max(a.p, 1 - a.p));
  assert.equal(fav.items[0].open.id, pre[0].id);
  assert.equal(answerTennis('consigliati', td).items.length, T.day.picks.length);
  assert.equal(answerTennis('partite di stockholm', td).items.length, ms2.length);
  assert.match(all(answerTennis('cos’è l’Elo?', td)), /punteggio di forza/);
  assert.match(all(answerTennis('come funziona l handicap?', td)), /almeno 4 giochi/);
  assert.match(all(answerTennis('verifica', td)), /6 consigliati riusciti su 8/);
  assert.match(all(answerTennis('sinner', { day: null })), /non ci sono partite/);
});
