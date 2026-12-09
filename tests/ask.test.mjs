// Assistente "Chiedi": prove sui dati NBA reali salvati (giornata dell'8 dicembre).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { answer, norm, findMarket, findNumbers, findPlayers, findTeams } from '../app/js/lib/ask.js';
import { evaluate } from '../app/js/lib/calc.js';

const load = (f) => JSON.parse(readFileSync(new URL('./fixtures/nba/' + f, import.meta.url)));
const day = load('board_day.json');
const games = [load('board_game.json'), load('board_game2.json')];
const data = { date: day.date, day, games, verification: null };
const all = (r) => r.text.join(' ') + ' ' + r.items.map((i) => i.label + ' ' + (i.sub || '')).join(' ');
const castle = games[0].players.find((p) => p.name === 'Stephon Castle');

test('mercati riconosciuti dalle parole', () => {
  const cases = { 'punti': 'pts', 'rimbalzi': 'reb', 'assist': 'ast', 'punti rimbalzi assist': 'pra', 'punti + rimbalzi + assist': 'pra',
    'pra': 'pra', 'punti e rimbalzi': 'pr', 'p+a': 'pa', 'rimbalzi e assist': 'ra', 'triple': 'tpm', 'triple tentate': 'tpa',
    'tiri da 3': 'tpm', 'punti primo quarto': 'q1pts', 'punti 1q': 'q1pts', 'assist 1 quarto': 'q1ast', 'rubate': 'stl',
    'stoppate': 'blk', 'rubate e stoppate': 'sb', 'liberi': 'ftm', 'tiri liberi tentati': 'fta', 'tiri da 2': 'fg2m', 'tiri tentati': 'fga' };
  for (const [w, k] of Object.entries(cases)) assert.equal(findMarket(norm(w)), k, w);
  assert.equal(findMarket(norm('chi gioca stasera')), null);
});

test('numeri: linea e quota', () => {
  assert.deepEqual(findNumbers(norm('castle over 16,5 punti quota 1,90')), { line: 16.5, odds: 1.9 });
  assert.deepEqual(findNumbers(norm('castle over 16.5 punti @ 2.05')), { line: 16.5, odds: 2.05 });
  assert.deepEqual(findNumbers(norm('castle 20 punti')), { line: 20, odds: null });
  assert.deepEqual(findNumbers(norm('castle punti 1q')), { line: null, odds: null });
  assert.deepEqual(findNumbers(norm('castle punti primo quarto')), { line: null, odds: null });
  assert.deepEqual(findNumbers(norm('castle assist 1 quarto 2,5')), { line: 2.5, odds: null });
  assert.deepEqual(findNumbers(norm('castle 1q punti 4,5 quota 1,8')), { line: 4.5, odds: 1.8 });
});

test('giocatori: nome completo, cognome, accenti e maiuscole', () => {
  assert.equal(findPlayers(norm('Stephon Castle punti'), games)[0].p.name, 'Stephon Castle');
  assert.equal(findPlayers(norm('CASTLE punti'), games)[0].p.name, 'Stephon Castle');
  assert.equal(findPlayers(norm('champagnie'), games)[0].p.name, 'Julian Champagnie');
  assert.equal(findPlayers(norm('partite di stasera'), games).length, 0);
  assert.equal(findPlayers(norm('over consigliati di oggi'), games).length, 0);
  assert.equal(findPlayers(norm('chi è assente?'), games).length, 0);
});

test('squadre: soprannome, città, sigla in maiuscolo', () => {
  assert.equal(findTeams(norm('assenti grizzlies'), games)[0].team.abbr, 'MEM');
  assert.equal(findTeams(norm('assenti memphis'), games)[0].team.abbr, 'MEM');
  assert.equal(findTeams(norm('assenti MEM'), games, 'assenti MEM')[0].team.abbr, 'MEM');
  assert.equal(findTeams(norm('lui sa giocare'), games, 'lui sa giocare').length, 0);
});

test('giocatore + mercato + linea: stessi numeri della scheda', () => {
  const r = answer('Castle over 16,5 punti', data);
  const e = evaluate(castle, 'pts', 16.5);
  assert.match(r.text[0], new RegExp(`probabilità ${Math.round(e.p * 100)}%`));
  assert.match(r.text[0], new RegExp(`quota minima ${e.minOdds.toFixed(2).replace('.', ',')}`));
  assert.equal(r.items[0].player.playerId, castle.id);
  assert.equal(r.items[0].player.market, 'pts');
  // linea diversa: ricalcolo
  const r2 = answer('castle over 20.5 punti', data);
  const e2 = evaluate(castle, 'pts', 20.5);
  assert.match(r2.text[0], new RegExp(`probabilità ${Math.round(e2.p * 100)}%`));
  assert.ok(e2.p < e.p);
  // linea non a mezzo punto → arrotondata al mezzo punto
  assert.match(answer('castle over 20,4 punti', data).text[0], /Over 20,5/);
});

test('under e quota dell\u2019utente: valore atteso corretto', () => {
  const e = evaluate(castle, 'pts', 16.5);
  const r = answer('castle under 16,5 punti quota 1,90', data);
  assert.match(r.text[0], new RegExp(`Under 16,5 Punti .*probabilità ${Math.round(e.under * 100)}%`));
  assert.match(r.text[0], new RegExp(`quota minima ${e.minOddsUnder.toFixed(2).replace('.', ',')}`));
  const evv = e.under * 1.9 - 1;
  const shown = `${evv >= 0 ? '+' : ''}${(Math.round(evv * 1000) / 10).toLocaleString('it-IT', { maximumFractionDigits: 1 })}%`;
  assert.ok(r.text.some((t) => t.includes(`valore atteso è ${shown}`)), r.text.join('|'));
});

test('giocatore senza mercato: riepilogo con link alla scheda', () => {
  const r = answer('castle', data);
  assert.ok(r.items.length >= 3);
  assert.ok(r.items.every((i) => i.player.playerId === castle.id));
});

test('perché non è stella: spiega i controlli non superati', () => {
  const r = answer('perché Castle non è stella?', data);
  assert.ok(r.text.some((t) => t.startsWith('Non è ★ perché')));
});

test('giocatore fuori', () => {
  const r = answer('ty jerome punti', data);
  assert.match(r.text[0], /fuori/);
});

test('Over consigliati = stelle del giorno, ordinate per valore', () => {
  const r = answer('over consigliati di oggi', data);
  assert.equal(r.items.length, day.picks.length);
  const evs = day.picks.slice().sort((a, b) => (b.ev != null) - (a.ev != null) || (b.ev ?? 0) - (a.ev ?? 0) || b.p - a.p).map((x) => x.playerId);
  assert.ok(r.items.filter((i) => i.sub.includes('linea stimata')).length === day.picks.filter((x) => x.ev == null).length);
  assert.ok(!all(r).includes('valore +0%'));
  assert.deepEqual(r.items.map((i) => i.player.playerId), evs);
  for (const x of day.picks) assert.match(all(r), new RegExp(x.name));
});

test('probabilità più alte: ordinate, solo linee di riferimento, nessun giocatore fuori', () => {
  const r = answer('probabilità più alte', data);
  const ps = r.items.map((i) => parseInt(i.sub.match(/(\d+)%/)[1], 10));
  assert.deepEqual(ps, ps.slice().sort((a, b) => b - a));
  for (const it of r.items) {
    const g = games.find((x) => x.game.id === it.player.gameId); const p = g.players.find((x) => x.id === it.player.playerId);
    assert.ok(p.markets[it.player.market].dk); assert.notEqual(p.status, 'Out');
  }
  const u = answer('migliori under triple', data);
  assert.ok(u.items.length > 0 && u.items.every((i) => i.player.market === 'tpm' && i.label.includes('Under')));
});

test('assenti (tutti e per squadra) e partite', () => {
  assert.equal(answer('chi è assente?', data).items.length, day.absences.length);
  const mem = answer('assenti grizzlies', data);
  assert.ok(mem.items.length > 0 && mem.items.every((i) => i.label.endsWith('MEM')));
  const p = answer('partite di stasera', data);
  assert.equal(p.items.length, day.games.length);
  assert.match(p.items[0].sub, /ore \d\d:\d\d/);
});

test('glossario, aiuto e domanda non capita', () => {
  assert.match(answer('cos\u2019è la quota minima?', data).text[0], /^Quota minima/);
  assert.match(answer('cosa vuol dire DvP', data).text[0], /^DvP/);
  assert.match(answer('come funziona la proiezione?', data).text[0], /^Proiezione/);
  assert.match(answer('ciao', data).text[0], /Ciao/);
  for (const q of ['Come scegliete le ★?', 'come scegliete le stelle', 'quali sono i criteri delle stelle?', 'come si decide un over consigliato'])
    assert.match(answer(q, data).text[0], /^Over ★: /, q);
  assert.equal(answer('over consigliati di oggi', data).items.length, day.picks.length);
  assert.match(answer('xyz qwerty', data).text[0], /Non ho capito/);
  assert.match(answer('partite', { day: null, games: [] }).text[0], /non ci sono partite/);
});

test('verifica', () => {
  const v = { '30': { total: { n: 10, won: 7, rate: 0.7 } }, tutto: { total: { n: 12, won: 8, rate: 0.6667 } } };
  assert.match(answer('com\u2019è andata la verifica?', { ...data, verification: v }).text[0], /7 Over ★ riusciti su 10 \(70%\).*8 su 12 \(67%\)/);
});

test('giocatore che non gioca stanotte: risposta dall’elenco della lega', () => {
  const index = [{ id: '3112335', name: 'Nikola Jokić', team: 'DEN', nbaId: '203999', gp: 20, min: 35.2, pts: 29.1, reb: 12.4, ast: 10.2, tpm: 1.8,
    last: [['2026-12-07', 'GS', 31, 14, 11, 2]], next: { date: '2026-12-10', gameId: '999', opp: 'GS' } }];
  const r = answer('jokic punti', { ...data, index });
  assert.match(r.text[0], /Nikola Jokić \(DEN\) non gioca in questa giornata/);
  assert.match(r.text[0], /29,1 punti/);
  assert.deepEqual(r.items[0].player, { gameId: '999', playerId: '3112335', market: 'pts', date: '2026-12-10' });
  // chi gioca stanotte ha la precedenza sull'elenco
  assert.match(answer('castle punti', { ...data, index }).text[0], /Castle Over/);
});
