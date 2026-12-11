// Effetto dell'arbitro su falli e gialli attesi: IDENTICO a pipeline/soccer/referees.py (referee_factor).
// Verificato sulla stagione scorsa (2.749 partite): migliora le previsioni dei gialli e, poco, dei falli.
export const REF_K = 10, REF_Q = 0.5;
export function refFactor(r, lg, s) {
  if (!r || !lg || !r.n || r[s] == null || !lg[s]) return 1;
  return ((r[s] * r.n + REF_K * lg[s]) / ((r.n + REF_K) * lg[s])) ** REF_Q;
}
