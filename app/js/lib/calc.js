// Ricalcolo sul telefono a partire dalle partite del giocatore (stesso risultato del server).
import { pOverModel, pOverFinal, minOdds, ev, hitRate, starFails, pOverV2, pLineV2, pCal, CAL } from './props.js';

// Colonne delle righe compatte inviate dal server (run_nba.compact_rows)
export const COL = { date: 0, opp: 1, home: 2, min: 3, pts: 4, reb: 5, ast: 6, stl: 7, blk: 8, fga: 9, fgm: 10,
  tpa: 11, tpm: 12, fta: 13, ftm: 14, q1pts: 15, q1reb: 16, q1ast: 17, season: 18 };

// Mercati: chiave → [gruppo, etichetta, componenti]
export const MARKETS = {
  pts: ['Principali', 'Punti', ['pts']], reb: ['Principali', 'Rimbalzi', ['reb']], ast: ['Principali', 'Assist', ['ast']],
  pr: ['Combo', 'Punti + Rimbalzi', ['pts', 'reb']], pa: ['Combo', 'Punti + Assist', ['pts', 'ast']],
  ra: ['Combo', 'Rimbalzi + Assist', ['reb', 'ast']], pra: ['Combo', 'Punti + Rimbalzi + Assist', ['pts', 'reb', 'ast']],
  q1pts: ['1° quarto', 'Punti 1° quarto', ['q1pts']], q1reb: ['1° quarto', 'Rimbalzi 1° quarto', ['q1reb']],
  q1ast: ['1° quarto', 'Assist 1° quarto', ['q1ast']],
  stl: ['Difesa', 'Rubate', ['stl']], blk: ['Difesa', 'Stoppate', ['blk']], sb: ['Difesa', 'Rubate + Stoppate', ['stl', 'blk']],
  fga: ['Tiri', 'Tiri dal campo tentati', ['fga']], fgm: ['Tiri', 'Tiri dal campo realizzati', ['fgm']],
  fg2a: ['Tiri', 'Tiri da 2 tentati', ['fg2a']], fg2m: ['Tiri', 'Tiri da 2 realizzati', ['fg2m']],
  tpa: ['Tiri', 'Tiri da 3 tentati', ['tpa']], tpm: ['Tiri', 'Tiri da 3 realizzati', ['tpm']],
  fta: ['Tiri', 'Tiri liberi tentati', ['fta']], ftm: ['Tiri', 'Tiri liberi realizzati', ['ftm']]
};
export const GROUPS = ['Principali', 'Combo', '1° quarto', 'Difesa', 'Tiri'];
export const SHORT = { pts: 'Punti', reb: 'Rimbalzi', ast: 'Assist', pr: 'P+R', pa: 'P+A', ra: 'R+A', pra: 'PRA',
  q1pts: 'Punti 1Q', q1reb: 'Rimb. 1Q', q1ast: 'Assist 1Q', stl: 'Rubate', blk: 'Stoppate', sb: 'Rub.+Stop.',
  fga: 'Tiri tentati', fgm: 'Tiri segnati', fg2a: 'Tiri da 2 tent.', fg2m: 'Tiri da 2 segn.', tpa: 'Triple tent.',
  tpm: 'Triple', fta: 'Liberi tent.', ftm: 'Liberi segn.' };
const Q1 = new Set(['q1pts', 'q1reb', 'q1ast']);

function stat(row, k) {
  if (k === 'fg2a') return row[COL.fga] == null || row[COL.tpa] == null ? null : row[COL.fga] - row[COL.tpa];
  if (k === 'fg2m') return row[COL.fgm] == null || row[COL.tpm] == null ? null : row[COL.fgm] - row[COL.tpm];
  return row[COL[k]];
}

export function value(row, market) {
  let t = 0;
  for (const k of MARKETS[market][2]) { const v = stat(row, k); if (v == null) return null; t += v; }
  return t;
}

// Righe usate per un mercato (stesse regole del server): solo partite giocate;
// per il 1° quarto solo le partite con i dati del quarto (le ultime 30).
export function rowsFor(log, market) {
  const played = log.filter((r) => (r[COL.min] || 0) > 0);
  if (Q1.has(market)) return played.filter((r) => r[COL.q1pts] != null).slice(0, 30);
  return played;
}

export function series(rows, market) {
  const out = [];
  for (const r of rows) { const v = value(r, market); if (v != null) out.push(v); }
  return out;
}

// Ricalcolo completo di un mercato per una linea (e quote) scelte dall'utente.
// m: dati del mercato dal server; player: scheda del giocatore.
export function evaluate(player, market, line, { overOdds = null, filter = 'all' } = {}) {
  const m = player.markets[market];
  let log = player.log;
  if (filter === 'home') log = log.filter((r) => r[COL.home] === 1);
  if (filter === 'away') log = log.filter((r) => r[COL.home] === 0);
  const vals = series(rowsFor(player.log, market), market); // la probabilità usa sempre tutte le partite
  const shown = series(rowsFor(log, market), market);        // percentuali e grafico seguono il filtro
  const seasonVals = Q1.has(market) ? shown : series(rowsFor(log.filter((r) => r[COL.season] === 1), market), market);
  const h2hLog = filter === 'all' ? player.h2hLog : player.h2hLog.filter((r) => r[COL.home] === (filter === 'home' ? 1 : 0));
  const h2hVals = Q1.has(market) ? [] : series(rowsFor(h2hLog, market), market);
  const dk = m.dk;
  let pModel, fin;
  const calp = m.cal || CAL[market];
  if (!dk && calp) {   // senza linea DraftKings: probabilità calibrata sul passato (come il server; Eurolega: m.cal)
    pModel = pCal(market, m.projection, m.sd, line, hitRate(vals, line, 20), calp);
    fin = { p: pModel, pMarket: null };
  } else if (m.v2) {          // modello v2 (mercati principali): stessa formula del server
    pModel = pLineV2(m.v2.projection, m.v2.sd, line);
    fin = { p: pOverV2(line, m.v2, dk), pMarket: dk && dk.pOverMarket != null ? dk.pOverMarket : null };
  } else {
    pModel = pOverModel(vals, line, m.projection, m.base, m.sd);
    const pAtDk = dk ? pOverModel(vals, dk.line, m.projection, m.base, m.sd) : null;
    fin = pOverFinal(pModel, dk, line, pAtDk);
  }
  const p = fin.p == null ? null : Math.round(fin.p * 10000) / 10000;
  const odds = overOdds || (dk && line === dk.line ? dk.over : null);
  const under = 1 - p;
  const rates = { L5: hitRate(shown, line, 5), L10: hitRate(shown, line, 10), L20: hitRate(shown, line, 20),
    L30: hitRate(shown, line, 30), L50: hitRate(shown, line, 50), season: hitRate(seasonVals, line), h2h: hitRate(h2hVals, line) };
  const fails = starFails({ p, hasDK: !!dk, odds, projection: m.projection, line, l10: hitRate(vals, line, 10),
    season: hitRate(Q1.has(market) ? vals : series(rowsFor(player.log.filter((r) => r[COL.season] === 1), market), market), line),
    dvpRank: m.dvp ? m.dvp.rank : null, status: player.status, games: player.gamesSeason });
  if (m.suspended) fails.push(m.suspended);      // mercato sospeso dalla pagella automatica (come sul server)
  return { p, pModel, pMarket: fin.pMarket ?? null, minOdds: minOdds(p), ev: odds ? ev(p, odds) : null, odds,
    under, minOddsUnder: minOdds(under), rates, h2hGames: h2hVals.length, values: shown, fails, star: fails.length === 0 };
}

// Con / senza un compagno (stagione in corso): media e Over sulla linea scelta,
// separando le partite della squadra in cui il compagno ha giocato da quelle in cui mancava.
export function withWithout(player, market, line, presence, max = 8) {
  if (!presence?.mates?.length || !Array.isArray(player.ev)) return [];
  const teamGames = new Set(presence.games || []);
  const rows = [];
  player.log.forEach((r, i) => {
    const ev = player.ev[i];
    if (!ev || !teamGames.has(ev) || !((r[COL.min] || 0) > 0)) return;
    const v = value(r, market);
    if (v != null) rows.push([v, ev]);
  });
  const split = (vals) => ({ n: vals.length, avg: vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null,
    over: vals.filter((v) => v > line).length });
  return presence.mates.filter((m) => m.id !== player.id).slice(0, max).map((m) => {
    const on = new Set(m.ev);
    return { id: m.id, name: m.name, min: m.min, status: m.status,
      with: split(rows.filter(([, ev]) => on.has(ev)).map(([v]) => v)),
      without: split(rows.filter(([, ev]) => !on.has(ev)).map(([v]) => v)) };
  });
}

// Contro l'avversario di stasera: medie in carriera contro quella squadra (archivio dal 2021), confronto con la stagione,
// esito sulla linea scelta e ultimi incontri. player.h2hLog: partite contro l'avversario, dalla più recente.
export const VS_STATS = [['pts', 'Punti'], ['reb', 'Rimbalzi'], ['ast', 'Assist'], ['tpm', 'Triple'], ['pra', 'P+R+A'], ['min', 'Minuti']];
const avgOf = (rows, k) => {
  const v = rows.map((r) => (k === 'min' ? r[COL.min] : value(r, k))).filter((x) => x != null);
  return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
};
export function vsOpponent(player, market, line) {
  const h2h = rowsFor(player.h2hLog || [], 'pts');
  const all = rowsFor(player.log || [], 'pts');
  const cur = all.filter((r) => r[COL.season] === 1);
  const base = cur.length ? cur : all;
  const avg = {}, season = {};
  for (const [k] of VS_STATS) { avg[k] = avgOf(h2h, k); season[k] = avgOf(base, k); }
  const mRows = rowsFor(player.h2hLog || [], market);
  const mv = series(mRows, market);
  const over = mv.filter((v) => v > line).length;
  return {
    n: h2h.length, thisSeason: h2h.filter((r) => r[COL.season] === 1).length, avg, season, seasonLabel: cur.length ? 'stagione' : 'ultime stagioni',
    market: { n: mv.length, avg: mv.length ? mv.reduce((a, b) => a + b, 0) / mv.length : null, seasonAvg: avgOf(rowsFor(base, market), market), over, rate: mv.length ? over / mv.length : null },
    last: mRows.slice(0, 5).map((r) => ({ date: r[COL.date], home: r[COL.home] === 1, min: r[COL.min], v: value(r, market), over: value(r, market) > line,
      pts: r[COL.pts], reb: r[COL.reb], ast: r[COL.ast], tpm: r[COL.tpm] }))
  };
}

// Registro del giocatore senza (o con) un compagno: solo le partite della stagione in cui la squadra ha giocato
// e il compagno no (con: e il compagno sì)
export function logWithout(player, presence, mateId, withMate = false) {
  const mate = presence?.mates?.find((m) => m.id === mateId);
  if (!mate || !Array.isArray(player.ev)) return null;
  const team = new Set(presence.games || []), on = new Set(mate.ev);
  return player.log.filter((r, i) => player.ev[i] && team.has(player.ev[i]) && on.has(player.ev[i]) === withMate);
}
export const logWith = (player, presence, mateId) => logWithout(player, presence, mateId, true);

// Stesso ruolo contro l'avversario: chi ha affrontato quella squadra nel ruolo del giocatore, con la sua linea di
// riferimento di quella partita (se c'era) e il risultato; e il confronto con la linea scelta ora.
// rows: [{n, t, id, r (riga come il registro), l: {mercato: linea}}]
export function roleVsOpp(rows, market, line, exceptId = null) {
  const out = [];
  for (const x of rows || []) {
    if (x.id === exceptId) continue;
    const v = value(x.r, market);
    if (v == null || (x.r[COL.min] || 0) <= 0) continue;
    const L = x.l?.[market] ?? null;
    out.push({ date: x.r[COL.date], name: x.n, team: x.t, min: x.r[COL.min], v, line: L, result: L == null ? null : v > L ? 'over' : v < L ? 'under' : 'push',
      overMine: v > line });
  }
  const withLine = out.filter((x) => x.line != null);
  return { rows: out, n: out.length, games: new Set(out.map((x) => x.date)).size, rate: out.length ? out.filter((x) => x.overMine).length / out.length : null,
    hitters: out.filter((x) => x.overMine).length, avg: out.length ? out.reduce((a, x) => a + x.v, 0) / out.length : null,
    withLine: withLine.length, overTheirs: withLine.filter((x) => x.result === 'over').length,
    overMine: out.filter((x) => x.overMine).length };
}

// ── Doppia doppia / tripla doppia ──
// In doppia cifra (10 o più) in almeno 2 (DD) o 3 (TD) tra punti, rimbalzi, assist, rubate, stoppate.
export const DD_STATS = [['pts', 'punti'], ['reb', 'rimbalzi'], ['ast', 'assist'], ['stl', 'rubate'], ['blk', 'stoppate']];
export function ddGame(row) {
  const tens = DD_STATS.filter(([k]) => (row[COL[k]] || 0) >= 10).map(([k, l]) => ({ k, l, v: row[COL[k]] }));
  return { dd: tens.length >= 2, td: tens.length >= 3, tens };
}
// Partite giocate (prima le più recenti): quante DD/TD su ultime 5/10/20/50, stagione e testa a testa
export function ddSummary(log, h2hLog) {
  const played = (rows) => (rows || []).filter((r) => (r[COL.min] || 0) > 0);
  const all = played(log);
  const count = (rows, k) => { const n = rows.length; const w = rows.filter((r) => ddGame(r)[k]).length; return { n, w, rate: n ? w / n : null }; };
  const sets = { L5: all.slice(0, 5), L10: all.slice(0, 10), L20: all.slice(0, 20), L50: all.slice(0, 50),
    season: all.filter((r) => r[COL.season] === 1), H2H: played(h2hLog) };
  const out = {};
  for (const k of ['dd', 'td']) out[k] = Object.fromEntries(Object.entries(sets).map(([s, rows]) => [s, count(rows, k)]));
  return { ...out, rows: sets };
}
