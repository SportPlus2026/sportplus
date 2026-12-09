// Stato dei dati per la dashboard admin (funzione pura, provata nei test).
// Per ogni sport: ultimo aggiornamento, partite e consigliati del giorno, verifica a 30 giorni,
// partite seguite dal giro di fine partita, ultima notifica dei consigliati.
export const STALE_H = 18;   // i lavori girano 3 volte al giorno: oltre 18 ore senza aggiornamento c'è un problema

const toDate = (x) => (x == null ? null : x instanceof Date ? x : typeof x.toDate === 'function' ? x.toDate() : new Date(x));

export function sportStatus(sport, { day, verification, live, livestate, notified }, now = new Date()) {
  const updated = toDate(day?.updatedAt);
  const ageH = updated && !isNaN(updated) ? (now - updated) / 36e5 : null;
  const matches = sport === 'nba' ? (day?.games || []).length
    : sport === 'calcio' ? (day?.leagues || []).reduce((t, l) => t + l.matches.length, 0)
      : (day?.tournaments || []).reduce((t, x) => t + x.matches.length, 0);
  const v = verification?.['30']?.total;
  return {
    sport, updated: ageH == null ? null : updated, ageH, stale: ageH == null || ageH > STALE_H,
    matches, picks: (day?.picks || []).length,
    verif: v && v.n ? { won: v.won, n: v.n, rate: v.rate, expected: v.expected ?? null } : null,
    watching: live ? Object.keys(live.fixtures || {}).length : null,
    liveAt: toDate(livestate?.at), notified: notified || null
  };
}
