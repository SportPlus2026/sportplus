// Lettura dei dati ESPN per gli aggiornamenti live. Stesse regole di
// pipeline/sportplus/parse.py (verificato dai test di parità).

export const SITE = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba';
export const CORE = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba';

export function num(v) {
  if (v === null || v === undefined) return null;
  const s = String(v).trim();
  if (s === '' || s === '--' || s === '-') return null;
  const x = Number(s);
  return Number.isFinite(x) ? x : null;
}
function pair(v) {
  if (!v || !String(v).includes('-')) return [null, null];
  const i = String(v).indexOf('-');
  return [num(String(v).slice(0, i)), num(String(v).slice(i + 1))];
}
import { pyRound as round } from './round.js';

export function americanToDecimal(am) {
  const a = num(am);
  if (a === null || a === 0) return null;
  return round(1 + (a < 0 ? 100 / Math.abs(a) : a / 100), 4);
}
export function noVig(o, u) {
  if (!o || !u) return null;
  const io = 1 / o, iu = 1 / u;
  return io / (io + iu);
}

// Partite: solo quello che serve dal vivo (stato e punteggio)
export function parseScoreboard(sb) {
  const out = [];
  for (const ev of sb?.events || []) {
    const comp = ev.competitions?.[0] || {};
    const t = {};
    for (const c of comp.competitors || []) t[c.homeAway] = { id: c.team?.id, abbr: c.team?.abbreviation, score: num(c.score) };
    const st = comp.status?.type || {};
    out.push({ id: ev.id, date: ev.date, state: st.state || null, statusName: st.name || null, detail: st.shortDetail || null,
      completed: !!st.completed, home: t.home || null, away: t.away || null });
  }
  return out;
}

const PROP_MARKETS = {
  'Total Points': 'pts', 'Total Rebounds': 'reb', 'Total Assists': 'ast', 'Total 3-Point Field Goals': 'tpm',
  'Total Steals': 'stl', 'Total Blocks': 'blk', 'Total Points and Rebounds': 'pr', 'Total Points and Assists': 'pa',
  'Total Assists and Rebounds': 'ra', 'Total Points, Rebounds, and Assists': 'pra', 'Total Steals and Blocks': 'sb'
};
const athleteId = (ref) => { const m = /\/athletes\/(\d+)/.exec(ref || ''); return m ? m[1] : null; };

// athleteId → { mercato: {line, over, under, pOverMarket} } — coppie Over/Under pulite
export function parsePropbets(items) {
  const groups = new Map();
  for (const it of items || []) {
    const mk = PROP_MARKETS[it?.type?.name];
    const pid = athleteId(it?.athlete?.$ref);
    if (!mk || !pid) continue;
    const k = pid + '|' + mk;
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(it);
  }
  const out = {};
  for (const [k, rows] of groups) {
    if (rows.length !== 2) continue;
    const lines = rows.map((r) => num(r?.odds?.total?.value));
    if (lines[0] === null || lines[0] !== lines[1]) continue;
    const dec = rows.map((r) => americanToDecimal(r?.odds?.american?.value));
    if (!dec.every(Boolean)) continue;
    const [pid, mk] = k.split('|');
    (out[pid] ||= {})[mk] = { line: lines[0], over: dec[0], under: dec[1], pOverMarket: round(noVig(dec[0], dec[1]), 4) };
  }
  return out;
}

// Stato infortuni (stessa regola del server: si fida di fantasyStatus)
export function injuryStatus(it) {
  const fs = String(it?.details?.fantasyStatus?.abbreviation || '').toUpperCase();
  const raw = String(it?.status || '').trim();
  if (fs === 'GTD') return 'Questionable';
  if (fs === 'OUT') return 'Out';
  return raw || 'Active';
}
export function parseInjuries(inj) {
  const out = {};
  for (const team of inj?.injuries || []) for (const it of team.injuries || []) {
    let pid = null;
    for (const l of it?.athlete?.links || []) { const m = /\/id\/(\d+)/.exec(l.href || ''); if (m) { pid = m[1]; break; } }
    if (pid) out[pid] = injuryStatus(it);
  }
  return out;
}

// Box score finale → righe giocatore come nell'archivio del server (compact_game).
const BOX = { MIN: 'min', PTS: 'pts', REB: 'reb', AST: 'ast', TO: 'tov', STL: 'stl', BLK: 'blk', OREB: 'oreb', DREB: 'dreb', PF: 'pf' };
const PAIRS = { FG: ['fgm', 'fga'], '3PT': ['tpm', 'tpa'], FT: ['ftm', 'fta'] };
const NEED = ['pts', 'reb', 'ast', 'stl', 'blk', 'fga', 'fgm', 'tpa', 'tpm', 'fta', 'ftm', 'oreb', 'tov'];

export function firstQuarter(summary) {
  const s = {};
  const add = (pid, k, v = 1) => { if (!pid) return; (s[pid] ||= { pts: 0, reb: 0, ast: 0 })[k] += v; };
  for (const p of summary?.plays || []) {
    if (p?.period?.number !== 1) continue;
    const parts = (p.participants || []).map((x) => x?.athlete?.id);
    const typ = String(p?.type?.text || '').toLowerCase();
    const text = String(p.text || '').toLowerCase();
    if (p.scoringPlay && parts.length) {
      add(parts[0], 'pts', Number(p.scoreValue || 0));
      if (parts.length > 1 && text.includes('assist')) add(parts[1], 'ast');
    } else if (typ.includes('rebound') && parts.length && !typ.includes('team')) add(parts[0], 'reb');
  }
  return s;
}

export function finalPlayers(summary) {
  const rows = [];
  for (const team of summary?.boxscore?.players || []) {
    const tid = team?.team?.id;
    for (const block of team.statistics || []) {
      const labels = block.labels || block.names || [];
      for (const a of block.athletes || []) {
        const ath = a.athlete || {};
        const r = { id: ath.id, team: tid, didNotPlay: !!a.didNotPlay || !(a.stats && a.stats.length) };
        (a.stats || []).forEach((val, i) => {
          const lab = labels[i];
          if (lab in BOX) r[BOX[lab]] = num(val);
          else if (lab in PAIRS) { const [m, t] = pair(val); r[PAIRS[lab][0]] = m; r[PAIRS[lab][1]] = t; }
        });
        rows.push(r);
      }
    }
  }
  if (!rows.length) return null;
  const q1 = firstQuarter(summary);
  const teams = new Set();
  const players = [];
  for (const r of rows) {
    if (r.didNotPlay || !r.min) continue;
    if (NEED.some((k) => r[k] === null || r[k] === undefined)) return null; // incompleto: meglio aspettare
    const q = q1[r.id] || { pts: 0, reb: 0, ast: 0 };
    const p = { id: r.id, team: r.team, min: r.min, q1pts: q.pts, q1reb: q.reb, q1ast: q.ast };
    for (const k of NEED) p[k] = r[k];
    players.push(p); teams.add(r.team);
  }
  return teams.size === 2 ? players : null;
}
