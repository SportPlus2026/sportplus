// Conti del registro delle giocate (funzioni pure, testate).

export const SETTLED = new Set(['won', 'lost', 'void', 'cashout']);

// Profitto di una giocata chiusa: incasso − puntata (rimborsata = 0).
export function profitOf(b) {
  if (!SETTLED.has(b.status)) return 0;
  return round2((b.payout ?? 0) - b.stake);
}

export function stats(bets, bankrollStart = 0) {
  const closed = bets.filter((b) => SETTLED.has(b.status));
  const staked = closed.filter((b) => b.status !== 'void').reduce((t, b) => t + b.stake, 0);
  const profit = round2(closed.reduce((t, b) => t + profitOf(b), 0));
  const decided = closed.filter((b) => b.status === 'won' || b.status === 'lost' || b.status === 'cashout');
  const wins = decided.filter((b) => profitOf(b) > 0).length;
  const open = bets.filter((b) => b.status === 'open');
  return {
    profit, staked: round2(staked),
    roi: staked ? profit / staked : null,
    winRate: decided.length ? wins / decided.length : null,
    bankroll: round2((bankrollStart || 0) + profit),
    openCount: open.length, openStake: round2(open.reduce((t, b) => t + b.stake, 0)),
    closedCount: closed.length
  };
}

// Profitto cumulato giorno per giorno (per il grafico), in ordine di data.
export function profitSeries(bets) {
  const byDay = new Map();
  for (const b of bets) {
    if (!SETTLED.has(b.status)) continue;
    byDay.set(b.date, (byDay.get(b.date) || 0) + profitOf(b));
  }
  let cum = 0;
  return [...byDay.keys()].sort().map((d) => ({ date: d, value: (cum = round2(cum + byDay.get(d))) }));
}

// Quota totale di una schedina: prodotto delle quote.
export const comboOdds = (legs) => round2(legs.reduce((t, l) => t * (l.odds || 1), 1));
export const possibleWin = (stake, odds) => round2((stake || 0) * (odds || 0));

// Bilancio sito per sito (ogni sito ha le sue quote, le sue linee e il suo capitale): giocate, puntato, profitto,
// rendimento, vincenti, aperte, saldo. Le giocate senza sito finiscono in "Senza sito". In ordine di giocate.
export const NO_SITE = 'Senza sito';
export const siteOf = (b) => (b.site && String(b.site).trim()) || NO_SITE;
export function bySite(bets, capitals = {}, sites = []) {
  const names = [...new Set([...sites, ...bets.map(siteOf)])];
  return names.map((site) => {
    const mine = bets.filter((b) => siteOf(b) === site);
    return { site, n: mine.length, ...stats(mine, capitals?.[site] || 0), capital: capitals?.[site] || 0 };
  }).filter((x) => x.n || x.capital).sort((a, b) => b.n - a.n || a.site.localeCompare(b.site));
}

function round2(x) { return Math.round(x * 100) / 100; }
