// Mercati di squadra (vincente, handicap, totale) nell'app.
// Stesse formule di pipeline/sportplus/team.py (test di parità): probabilità del mercato
// senza margine, quota minima, e per le linee alternative la stessa curva centrata dove
// il mercato rende equa la sua linea.

export function ncdf(x) {
  // erf con precisione ~1e-7 (Abramowitz-Stegun 7.1.26 non basta: si usa la serie di W. J. Cody semplificata)
  const t = 1 / (1 + 0.5 * Math.abs(x) / Math.SQRT2);
  const y = 1 - t * Math.exp(-((x / Math.SQRT2) ** 2) - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 +
    t * (-0.18628806 + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277)))))))));
  return x >= 0 ? 0.5 * (1 + y) : 0.5 * (1 - y);
}
export function ninv(p) {
  let lo = -10, hi = 10;
  for (let i = 0; i < 80; i++) { const mid = (lo + hi) / 2; if (ncdf(mid) < p) lo = mid; else hi = mid; }
  return (lo + hi) / 2;
}
export const noVig = (a, b) => (a && b ? (1 / a) / (1 / a + 1 / b) : null);
export const minOdds = (p) => (p && p > 0 ? Math.floor(100 / p + 0.5) / 100 : null);
const r4 = (x) => Math.round(x * 1e4) / 1e4;
const isInt = (x) => Math.abs(x - Math.round(x)) < 1e-9;

// Probabilità (vince, rimborso) — handicap della squadra di casa / Over del totale
export function pCover(mu, line, sd) {
  const thr = -line;
  if (isInt(thr)) return [1 - ncdf((thr + 0.5 - mu) / sd), ncdf((thr + 0.5 - mu) / sd) - ncdf((thr - 0.5 - mu) / sd)];
  return [1 - ncdf((thr - mu) / sd), 0];
}
export function pOver(mu, line, sd) {
  if (isInt(line)) return [1 - ncdf((line + 0.5 - mu) / sd), ncdf((line + 0.5 - mu) / sd) - ncdf((line - 0.5 - mu) / sd)];
  return [1 - ncdf((line - mu) / sd), 0];
}
export const marketMean = (line, p, sd, kind) => (kind === 'spread' ? -line + sd * ninv(p) : line + sd * ninv(p));

// Tabellone dei mercati di una partita dai prezzi (anche quelli aggiornati dal live)
export function board(odds, sd, proj = null) {
  const o = odds || {};
  const out = { proj, sd };
  const pair = (p, o1, o2, line) => ({ line, p: [r4(p), r4(1 - p)], minOdds: [minOdds(r4(p)), minOdds(r4(1 - p))], odds: [o1, o2] });
  let p = noVig(o.mlHome, o.mlAway);
  if (p != null) out.ml = pair(p, o.mlHome, o.mlAway, null);
  p = noVig(o.spreadHomeOdds, o.spreadAwayOdds);
  if (p != null && o.spreadLine != null) out.spread = { ...pair(p, o.spreadHomeOdds, o.spreadAwayOdds, o.spreadLine), mean: r3(marketMean(o.spreadLine, p, sd.margin, 'spread')) };
  p = noVig(o.overOdds, o.underOdds);
  if (p != null && o.totalLine != null) out.total = { ...pair(p, o.overOdds, o.underOdds, o.totalLine), mean: r3(marketMean(o.totalLine, p, sd.total, 'total')) };
  return out;
}
const r3 = (x) => Math.round(x * 1e3) / 1e3;

// Probabilità di un lato (senza rimborso: se la linea è intera e finisce pari, la giocata è rimborsata).
// line è sempre nei termini del lato scelto: casa -3.5 / trasferta +3.5 / Over 221.5 / Under 221.5.
export function sideProb(b, market, side, line) {
  if (market === 'ml') return b.ml ? b.ml.p[side === 'home' ? 0 : 1] : null;
  const m = b[market];
  if (!m) return null;
  const first = side === 'home' || side === 'over';
  const marketLine = market === 'spread' && !first ? -m.line : m.line;
  if (line === marketLine) return m.p[first ? 0 : 1];
  const [w, push] = market === 'spread' ? pCover(m.mean, first ? line : -line, b.sd.margin) : pOver(m.mean, line, b.sd.total);
  return r4(first ? w / (1 - push) : (1 - w - push) / (1 - push));
}
