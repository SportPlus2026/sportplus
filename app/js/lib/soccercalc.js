// Calcio nell'app: probabilità di statistiche (binomiale negativa / Poisson) e giocatori (Poisson + calibrazione).
// Stesse formule di pipeline/soccer/stats_model.py e players_model.py (test di parità).

// log Γ(x) (Lanczos, precisione ~1e-15)
const G = [676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059, 12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
export function lgamma(x) {
  if (x < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * x)) - lgamma(1 - x);
  x -= 1;
  let a = 0.99999999999980993;
  const t = x + 7.5;
  for (let i = 0; i < 8; i++) a += G[i] / (x + i + 1);
  return 0.5 * Math.log(2 * Math.PI) + (x + 0.5) * Math.log(t) - t + Math.log(a);
}
export function nbPmf(n, mu, k) {
  if (mu <= 0) return n === 0 ? 1 : 0;
  if (k > 1e6) return Math.exp(-mu + n * Math.log(mu) - lgamma(n + 1));
  const p = k / (k + mu);
  return Math.exp(lgamma(n + k) - lgamma(k) - lgamma(n + 1) + k * Math.log(p) + n * Math.log(1 - p));
}
// P(valore > linea) e P(valore == linea) (solo linee intere)
export function pOverStat(mu, line, k) {
  const top = Math.floor(line);
  let cdf = 0;
  for (let i = 0; i <= top; i++) cdf += nbPmf(i, mu, k);
  return [1 - cdf, Math.abs(line - Math.round(line)) < 1e-9 ? nbPmf(top, mu, k) : 0];
}
export function pAtLeast(mu, n) {
  let s = 0;
  for (let k = 0; k < n; k++) s += Math.exp(-mu + k * Math.log(Math.max(mu, 1e-300)) - lgamma(k + 1));
  return mu <= 0 ? (n <= 0 ? 1 : 0) : 1 - s;
}
export const CALIBRATION = {"g_1": [[0, 0], [4.4, 4.5], [14.1, 13.9], [24.1, 23.1], [33.4, 35.2], [43.3, 50.2]], "a_1": [[0, 0], [4.9, 5.1], [12.7, 11.9], [22.5, 23.1], [33.2, 43.4]], "sh_1": [[0, 0], [0.4, 1.5], [16.4, 26.0], [25.9, 29.2], [35.2, 35.3], [45.0, 41.7], [55.0, 50.0], [65.0, 60.2], [75.1, 71.5], [84.9, 79.7], [92.8, 90.1]], "sh_2": [[0, 0], [3.8, 5.7], [14.6, 14.6], [24.8, 23.5], [34.8, 34.3], [45.0, 43.6], [54.8, 50.9], [64.5, 60.2], [74.1, 70.5], [83.5, 81.2], [92.8, 92.5]], "sh_3": [[0, 0], [2.6, 3.5], [14.5, 16.3], [24.8, 25.0], [34.6, 33.1], [44.3, 43.0], [54.2, 53.3], [63.9, 61.6], [73.8, 71.3], [84.2, 87.2]], "sot_1": [[0, 0], [3.8, 5.2], [14.6, 14.3], [24.8, 21.9], [34.6, 34.0], [45.0, 42.8], [54.5, 52.1], [63.9, 62.6], [73.2, 72.9], [83.0, 85.6]], "sot_2": [[0, 0], [2.5, 2.9], [14.4, 14.7], [23.9, 24.0], [33.7, 35.6], [43.5, 44.8]], "yc_1": [[0, 0], [6.7, 9.3], [14.7, 15.8], [22.6, 22.4], [32.1, 21.0]], "fo_1": [[0, 0], [1.2, 2.5], [36.2, 42.6], [45.9, 47.6], [55.4, 55.3], [64.9, 63.5], [74.4, 71.5], [83.3, 77.9], [91.6, 85.5]], "fo_2": [[0, 0], [2.0, 4.5], [15.7, 17.8], [24.9, 25.0], [34.5, 33.1], [44.3, 40.2], [53.9, 46.5], [63.5, 53.1], [73.3, 66.9]]};
export function calibrated(key, p) {
  const pts = CALIBRATION[key];
  if (!pts || p == null) return p;
  const x = p * 100;
  for (let i = 0; i < pts.length - 1; i++) {
    const [x0, y0] = pts[i], [x1, y1] = pts[i + 1];
    if (x0 <= x && x <= x1) return x1 > x0 ? (y0 + (y1 - y0) * (x - x0) / (x1 - x0)) / 100 : y0 / 100;
  }
  const [xl, yl] = pts[pts.length - 1];
  return Math.max(0, Math.min(p, (x - (xl - yl)) / 100));
}
// Probabilità di un giocatore: "almeno n" (calibrata dove misurata) o "meno di n"
export function playerProb(exp, stat, n) {
  const raw = pAtLeast(exp, n);
  return calibrated(`${stat}_${n}`, raw);
}
export const minOdds = (p) => (p && p > 0 ? Math.floor(100 / p + 0.5) / 100 : null);
// Linee di una statistica attorno al valore atteso (mezzo punto)
export function statLines(mu, n = 5) {
  const c = Math.floor(mu) + 0.5;
  const out = [];
  for (let d = -Math.floor(n / 2); d <= Math.floor(n / 2); d++) if (c + d > 0) out.push(c + d);
  return out;
}
