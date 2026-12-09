// Unione dei dati live (aggiornati ogni pochi minuti) con quelli del giorno.
// Funzioni pure: non modificano gli oggetti di partenza.
import { evaluate } from './calc.js';
import { board } from './teammk.js';

// Punteggi e stato delle partite nella giornata
export function applyScores(day, scores, gameDocs = null) {
  if (!day || (!scores?.games && !gameDocs)) return day;
  return { ...day, games: day.games.map((g) => mergeOdds(mergeGame(g, scores?.games?.[g.id]), gameDocs?.[g.id])) };
}
// Prezzi dei mercati di squadra aggiornati dal live: probabilità e quote minime ricalcolate
function mergeOdds(g, doc) {
  const o = doc?.gameOdds;
  if (!o || !g.team) return g;
  return { ...g, odds: { ...(g.odds || {}), ...o, spreadHome: o.spreadLine ?? g.odds?.spreadHome, total: o.totalLine ?? g.odds?.total },
    team: { ...board(o, g.team.sd, g.team.proj), live: true } };
}
function mergeGame(g, s) {
  if (!s) return g;
  return { ...g, state: s.state ?? g.state, statusName: s.statusName ?? g.statusName, detail: s.detail ?? g.detail,
    completed: s.completed ?? g.completed, home: { ...g.home, score: s.home ?? g.home.score }, away: { ...g.away, score: s.away ?? g.away.score } };
}

// Linee di riferimento e assenti nella partita (giocatori e mercati)
export function applyGame(game, { scores, injuries, lines } = {}) {
  if (!game) return game;
  const out = { ...game, game: mergeOdds(mergeGame(game.game, scores?.games?.[game.game.id]), lines) };
  const inj = injuries?.status || null;
  const L = lines?.lines || null;
  if (!inj && !L) return out;
  out.players = game.players.map((p) => {
    let q = p;
    if (inj) {
      const st = inj[p.id] || 'Active';
      if (st !== (p.status || 'Active')) q = { ...q, status: st, statusLive: true };
    }
    const pl = L?.[p.id];
    if (pl) {
      const markets = { ...q.markets };
      let changed = false;
      for (const [mk, dk] of Object.entries(pl)) {
        const m = markets[mk];
        if (!m) continue;
        const same = m.dk && m.dk.line === dk.line && m.dk.over === dk.over && m.dk.under === dk.under;
        if (same) continue;
        const useDk = m.lineSource === 'dk' || !m.dk;
        markets[mk] = { ...m, dk: { line: dk.line, over: dk.over, under: dk.under, pOverMarket: dk.pOverMarket },
          line: useDk ? dk.line : m.line, lineSource: useDk ? 'dk' : m.lineSource, liveAt: lines.linesAt || true };
        changed = true;
      }
      if (changed) {
        q = { ...q, markets };
        // probabilità, quota minima e valore ricalcolati con le linee nuove (stesse formule del server)
        for (const mk of Object.keys(pl)) {
          const m = markets[mk];
          if (!m?.liveAt) continue;
          const r = evaluate(q, mk, m.line);
          markets[mk] = { ...m, p: r.p, minOdds: r.minOdds, ev: r.ev, rates: r.rates, star: r.star, starFails: r.fails };
        }
      }
    }
    return q;
  });
  return out;
}
