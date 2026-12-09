// Chiusura delle giocate: identica a pipeline/sportplus/bets.py (test di parità).
const MARKETS = { pts: ['pts'], reb: ['reb'], ast: ['ast'], pr: ['pts', 'reb'], pa: ['pts', 'ast'], ra: ['reb', 'ast'],
  pra: ['pts', 'reb', 'ast'], q1pts: ['q1pts'], q1reb: ['q1reb'], q1ast: ['q1ast'], stl: ['stl'], blk: ['blk'], sb: ['stl', 'blk'],
  fga: ['fga'], fgm: ['fgm'], fg2a: ['fg2a'], fg2m: ['fg2m'], tpa: ['tpa'], tpm: ['tpm'], fta: ['fta'], ftm: ['ftm'] };
import { pyRound as round } from './round.js';

export function marketValue(row, market) {
  const r = { ...row };
  if (r.fga != null && r.tpa != null) r.fg2a = r.fga - r.tpa;
  if (r.fgm != null && r.tpm != null) r.fg2m = r.fgm - r.tpm;
  const keys = MARKETS[market];
  if (!keys) return null;
  let t = 0;
  for (const k of keys) { if (r[k] == null) return null; t += r[k]; }
  return t;
}

export function settleLeg(leg, game) {
  if (!game) return null;
  const row = game.players.find((p) => p.id === leg.playerId);
  if (!row) return 'void';
  const v = marketValue(row, leg.market);
  if (v === null) return null;
  const line = Number(leg.line);
  if (v === line) return 'void';
  const over = v > line;
  return (leg.side === 'over' ? over : !over) ? 'won' : 'lost';
}

export function effectiveOdds(bet, legs) {
  let odds = Number(bet.odds);
  for (const l of legs) if (l.result === 'void' && l.odds) odds /= Number(l.odds);
  return round(odds, 4);
}

export function settleBet(bet, gamesById) {
  if (bet.status !== 'open' || bet.manual || bet.kind === 'fantasy' || bet.kind === 'manual') return null;
  const legs = (bet.legs || []).map((l) => ({ ...l }));
  if (!legs.length) return null;
  let changed = false;
  for (const l of legs) {
    if (['won', 'lost', 'void'].includes(l.result)) continue;
    const g = gamesById[l.gameId];
    const r = settleLeg(l, g);
    if (r) {
      l.result = r;
      const row = g && g.players.find((p) => p.id === l.playerId);
      l.actual = row ? marketValue(row, l.market) : null;
      changed = true;
    }
  }
  const results = legs.map((l) => l.result);
  const upd = changed ? { legs } : {};
  if (results.includes('lost')) Object.assign(upd, { status: 'lost', payout: 0 });
  else if (results.every((r) => r === 'won' || r === 'void')) {
    if (results.every((r) => r === 'void')) Object.assign(upd, { status: 'void', payout: round(bet.stake, 2) });
    else { const odds = effectiveOdds(bet, legs); Object.assign(upd, { status: 'won', payout: round(bet.stake * odds, 2), oddsSettled: odds }); }
  }
  return Object.keys(upd).length ? upd : null;
}

// Testo della notifica (come pipeline/sportplus/notify.py)
const eur = (x) => { const s = x.toFixed(2).split('.'); return s[0].replace(/\B(?=(\d{3})+(?!\d))/g, '.') + ',' + s[1] + ' €'; };
export function betMessage(bet, upd) {
  const st = upd.status;
  if (!['won', 'lost', 'void'].includes(st)) return null;
  const stake = bet.stake || 0, payout = upd.payout || 0;
  const title = st === 'won' ? `✅ Vinta: +${eur(payout - stake)}` : st === 'lost' ? `❌ Persa: -${eur(stake)}` : `↩️ Rimborsata: ${eur(payout)}`;
  return { title, body: String(bet.desc || 'Giocata').slice(0, 120), url: '/app/', tag: `bet-${bet._id || ''}` };
}
export const wants = (user, kind) => ((user || {}).notify || {})[kind] !== false;
export function canReceive(email, isAdmin, sub, now) {
  if (!email) return false;
  if (isAdmin) return true;
  return !!(sub && sub.status === 'active' && sub.expiresAt && sub.expiresAt > now);
}
