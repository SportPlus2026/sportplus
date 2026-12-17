// Probabilità, quota minima, valore atteso e filtro ★ calcolati sul telefono,
// così cambiano all'istante quando l'utente sposta la linea o scrive la quota.
// IDENTICO a pipeline/sportplus/model.py: un test confronta le due versioni.

export function normCdf(x) {
  const z = Math.abs(x) / Math.SQRT2;
  const t = 1 / (1 + 0.3275911 * z);
  const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-z * z);
  return 0.5 * (1 + (x >= 0 ? y : -y));
}

const clip = (p) => Math.min(0.99, Math.max(0.01, p));

// Calibrazione dal test sul passato (vedi model.py): p → 0,5 + 0,8 × (p − 0,5) − 0,01
export const CAL_K = 0.8, CAL_C = -0.01;
export const calibrate = (p) => clip(0.5 + CAL_K * (p - 0.5) + CAL_C);

// Probabilità dell'Over secondo il modello: ultime 20 partite riscalate per
// stasera (× proiezione/base) contate sulla linea, fuse con la curva normale
// (media = proiezione) che pesa come 6 partite.
export function pOverModel(recent, line, projection, base, sd) {
  if (projection == null || sd == null) return null;
  const last = recent.slice(0, 20);
  const scale = base ? projection / base : 1;
  const over = last.filter((v) => v * scale > line).length;
  const pNorm = 1 - normCdf((line - projection) / sd);
  return calibrate((over + 6 * pNorm) / (last.length + 6));
}

// 35% modello + 65% mercato DraftKings senza margine; se la linea è diversa da
// quella DraftKings, la probabilità di mercato si sposta quanto il modello.
export function pOverFinal(pModel, market, line, pModelAtMarketLine = null) {
  if (pModel == null) return { p: null, source: 'none' };
  if (!market || market.pOverMarket == null) return { p: clip(pModel), source: 'model' };
  let pm = market.pOverMarket;
  if (line !== market.line && pModelAtMarketLine != null) pm = pm + (pModel - pModelAtMarketLine);
  pm = clip(pm);
  return { p: clip(0.35 * pModel + 0.65 * pm), source: 'model+market', pMarket: pm };
}

export const minOdds = (p) => (p ? Math.round((1 / p) * 100) / 100 : null);
export const ev = (p, odds) => (p && odds ? p * odds - 1 : null);

export function hitRate(vals, line, n = null) {
  const xs = n ? vals.slice(0, n) : vals;
  if (!xs.length) return null;
  return xs.filter((v) => v > line).length / xs.length;
}

export const STAR = { pWithDk: 0.55, evWithDk: 0.04, pWithoutDk: 0.65, l10: 0.60, season: 0.55, dvpRank: 13, games: 8 };
const DOUBTFUL = new Set(['questionable', 'doubtful', 'day-to-day', 'game-time decision']);

// Motivi per cui un Over NON è suggerito (lista vuota = ★).
export function starFails(c) {
  const f = [];
  if (c.p == null) return ['probabilità assente'];
  if (c.hasDK) {
    if (c.p < STAR.pWithDk) f.push('probabilità sotto 55%');
    const e = ev(c.p, c.odds);
    if (e == null || e < STAR.evWithDk) f.push('valore atteso sotto +4%');
  } else f.push('serve la linea DraftKings (mercato non ancora provato)');
  if (c.projection == null || c.projection <= c.line) f.push('proiezione non sopra la linea');
  if (c.l10 == null || c.l10 < STAR.l10) f.push('meno di 6 su 10 sopra la linea');
  if (c.season == null || c.season < STAR.season) f.push('stagione sotto il 55%');
  if (c.dvpRank == null || c.dvpRank < STAR.dvpRank) f.push('la difesa avversaria limita il ruolo');
  const st = (c.status || '').trim().toLowerCase();
  if (DOUBTFUL.has(st) || st === 'out') f.push('giocatore in dubbio o fuori');
  if ((c.games || 0) < STAR.games) f.push('meno di 8 partite giocate');
  return f;
}

// Modello v2 (mercati principali, tarato sulle linee vere DraftKings): curva normale sulla proiezione,
// fusa a metà con il mercato (quota DraftKings senza margine se c'è, spostata come il modello se la linea è
// diversa; altrimenti la frequenza storica dell'Over). IDENTICO a pipeline/sportplus/model2.py (p_over).
const clip2 = (p) => Math.min(0.97, Math.max(0.03, p));
export const pLineV2 = (proj, sd, line) => 1 - normCdf((line - proj) / sd);
export function pOverV2(line, v2, dk) {
  const pl = pLineV2(v2.projection, v2.sd, line);
  const prior = dk && dk.pOverMarket != null ? clip2(dk.pOverMarket + pl - pLineV2(v2.projection, v2.sd, dk.line)) : v2.prior;
  return clip2(v2.wm * pl + (1 - v2.wm) * prior);
}

// Linee senza DraftKings: probabilità calibrata sul passato. IDENTICA a model2.py (p_cal, CAL).
export const CAL = {"pts": [-0.2305, 2.0365, 0.3111], "reb": [-0.2491, 3.2253, 0.3722], "ast": [-0.2794, 2.816, 0.2751], "pr": [-0.1968, 1.9011, 0.3186], "pa": [-0.2042, 2.0062, 0.3064], "ra": [-0.2813, 3.2097, 0.3395], "pra": [-0.1726, 1.816, 0.3152], "q1pts": [-0.1594, 0.4352, 0.4787], "q1reb": [-0.2659, 0.9161, 0.1238], "q1ast": [-0.3043, 0.8852, 0.1359], "stl": [-0.2535, 0.7006, 0.3754], "blk": [-0.3049, 0.5021, 0.4997], "sb": [-0.2374, 2.2401, 0.319], "fga": [-0.1049, 0.8278, 0.2092], "fgm": [-0.1618, 0.8771, 0.1898], "fg2a": [-0.1488, 0.8536, 0.2047], "fg2m": [-0.2056, 0.8907, 0.1987], "tpa": [-0.1997, 0.942, 0.2238], "tpm": [-0.2746, 2.1198, 0.3333], "fta": [-0.2237, 0.4699, 0.474], "ftm": [-0.3003, 0.5831, 0.378]};
const logit = (p) => { const q = Math.min(0.995, Math.max(0.005, p)); return Math.log(q / (1 - q)); };
export function pCal(mk, proj, sd, line, hit20, params = CAL[mk]) {
  if (!params || proj == null || sd == null) return null;    // params: taratura del mercato (Eurolega: arriva col dato)
  const [a, b, c] = params;
  const x = a + b * logit(pLineV2(proj, sd, line)) + c * logit(0.05 + 0.9 * (hit20 == null ? 0.5 : hit20));
  return clip(1 / (1 + Math.exp(-x)));
}
