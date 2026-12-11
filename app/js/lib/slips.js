// Schedine: dalle selezioni del giorno (NBA, calcio, tennis) alle schedine proposte.
// Regole (uguali nel server, pipeline/slips.py, provate con gli stessi dati):
//  - una sola selezione per partita (selezioni della stessa partita sono legate: il prodotto sbaglierebbe);
//  - solo partite che iniziano tra almeno 10 minuti e dentro la finestra scelta;
//  - probabilità della schedina = prodotto delle probabilità; quota minima = 1 / probabilità;
//  - "Più sicura": le selezioni più probabili; "Quota obiettivo": la combinazione con quota minima nella fascia
//    che ha la selezione più debole più forte possibile (niente "selezione azzardo" per alzare la quota);
//  - più proposte: ogni nuova schedina non riusa le selezioni delle precedenti.

export const MIN_AHEAD_MIN = 10;
export const NBA_BAND = [0.56, 0.88];
const SHORT_NBA = { pts: 'Punti', reb: 'Rimbalzi', ast: 'Assist', pr: 'P+R', pa: 'P+A', ra: 'R+A', pra: 'PRA', tpm: 'Triple', stl: 'Rubate', blk: 'Stoppate',
  sb: 'Rub.+Stop.', q1pts: 'Punti 1Q', q1reb: 'Rimb. 1Q', q1ast: 'Assist 1Q', tpa: 'Triple tent.', fga: 'Tiri tentati', fgm: 'Tiri segnati',
  fg2a: 'Tiri da 2 tent.', fg2m: 'Tiri da 2 segn.', fta: 'Liberi tent.', ftm: 'Liberi segn.' };
const num1 = (x) => Number(x).toLocaleString('it-IT', { maximumFractionDigits: 1 });
export const legId = (x) => `${x.sport}|${x.matchId}|${x.label}`;
export const minOdds = (p) => Math.floor(100 / p + 0.5) / 100;

// Selezioni NBA: Over/Under sulle linee di riferimento (DraftKings) con probabilità nella fascia; al massimo 2 per partita
export function nbaPool(day, games) {
  const stars = new Map((day?.picks || []).map((x) => [`${x.gameId}|${x.playerId}|${x.market}`, x.side || 'over']));
  const out = [];
  for (const g of games || []) {
    const gm = g.game;
    if (!gm || gm.state !== 'pre') continue;
    const match = `${gm.away.abbr} @ ${gm.home.abbr}`;
    const cands = [];
    for (const p of g.players || []) {
      if (['out', 'doubtful'].includes(String(p.status || '').toLowerCase())) continue;
      for (const [mk, m] of Object.entries(p.markets || {})) {
        if (m.p == null) continue;
        const starSide = stars.get(`${gm.id}|${p.id}|${mk}`);
        const star = starSide != null;
        const ref = m.dk && m.dk.line === m.line;
        if (!ref && !star) continue;   // senza linea di riferimento solo gli Over ★ (linea stimata, già verificati)
        for (const [side, prob, odds] of ref ? [['over', m.p, m.dk.over], ['under', 1 - m.p, m.dk.under]] : [[starSide, starSide === 'over' ? m.p : 1 - m.p, null]]) {
          if (!(prob >= NBA_BAND[0] && prob <= NBA_BAND[1]) && !(star && side === starSide)) continue;
          const label = `${p.name} ${side === 'over' ? 'Over' : 'Under'} ${num1(m.line)} ${SHORT_NBA[mk] || mk}`;
          cands.push({ sport: 'nba', group: 'nba', groupName: 'NBA', matchId: gm.id, start: gm.date, match, label, p: Math.round(prob * 1e4) / 1e4,
            odds: odds || null, book: odds ? 'DraftKings' : null, star: star && side === starSide, player: p.id,
            leg: { gameId: gm.id, playerId: p.id, name: p.name, team: p.team, opp: p.opp, market: mk, line: m.line, side, gameLabel: match } });
        }
      }
    }
    cands.sort((a, b) => (b.star - a.star) || (b.p - a.p));
    const seen = new Set();
    let n = 0;
    for (const c of cands) {
      if (seen.has(c.player)) continue;
      seen.add(c.player); out.push(c); n += 1;
      if (n >= 2) break;
    }
  }
  return out;
}

// Selezioni utilizzabili ora con le scelte dell'utente
export function eligible(pool, { now = new Date(), windowH = 24, sports = null, groups = null } = {}) {
  const t0 = now.getTime() + MIN_AHEAD_MIN * 60e3, t1 = now.getTime() + windowH * 36e5;
  return pool.filter((x) => {
    const t = new Date(x.start).getTime();
    return t >= t0 && t <= t1 && (!sports || sports.has(x.sport)) && (!groups || groups.has(x.group));
  });
}

const product = (legs) => legs.reduce((a, x) => a * x.p, 1);
export function summarize(legs) {
  const p = product(legs);
  const book = legs.every((x) => x.odds) ? legs.reduce((a, x) => a * x.odds, 1) : null;
  return { legs, p, minOdds: minOdds(p), bookOdds: book ? Math.round(book * 100) / 100 : null, ev: book ? p * book - 1 : null };
}
const byP = (a, b) => b.p - a.p || (a.label < b.label ? -1 : a.label > b.label ? 1 : 0);

// "Più sicura": per ogni partita la selezione più probabile, poi le n più probabili
function safest(cands, n, req = []) {
  const best = new Map();
  for (const x of [...cands].sort(byP)) if (!best.has(x.sport + x.matchId)) best.set(x.sport + x.matchId, x);
  const ranked = [...best.values()].sort(byP);
  // sport richiesti (schedina mista): prima la selezione migliore di ognuno, poi le più probabili
  const must = req.map((s) => ranked.find((x) => x.sport === s)).sort(byP).slice(0, n);
  const legs = [...must, ...ranked.filter((x) => !must.includes(x)).slice(0, n - must.length)].sort(byP);
  return legs.length === n ? legs : null;
}

// "Quota obiettivo": quota minima tra lo e hi; tra le combinazioni possibili quella con la selezione più debole
// più alta, poi con la probabilità totale più alta. Si cerca tra le 30 selezioni più vicine alla probabilità ideale.
function targeted(cands, n, lo, hi, req = []) {
  const ideal = Math.pow(1 / Math.sqrt(lo * hi), 1 / n);
  const best = new Map();
  const near = [...cands].sort((a, b) => Math.abs(Math.log(a.p / ideal)) - Math.abs(Math.log(b.p / ideal)) || byP(a, b));
  for (const x of near) if (!best.has(x.sport + x.matchId)) best.set(x.sport + x.matchId, x);
  let top = [...best.values()].slice(0, 30);
  for (const s of req) top = [...top, ...[...best.values()].filter((x) => x.sport === s && !top.includes(x)).slice(0, 6)];   // sport richiesti: anche le loro 6 più adatte
  top.sort(byP);
  const need = req.length <= n ? req : [];
  let win = null;
  const pick = [];
  const rec = (start, prod) => {
    if (pick.length === n) {
      const o = 1 / prod;
      if (o < lo || o > hi || !need.every((s) => pick.some((x) => x.sport === s))) return;
      const weakest = pick[pick.length - 1].p;   // in ordine decrescente: l'ultima è la più debole
      if (!win || weakest > win.weakest + 1e-12 || (Math.abs(weakest - win.weakest) <= 1e-12 && prod > win.prod + 1e-12)) win = { weakest, prod, legs: [...pick] };
      return;
    }
    for (let i = start; i <= top.length - (n - pick.length); i++) {
      const np = prod * top[i].p;
      if (1 / np > hi) break;   // le seguenti sono meno probabili e ogni aggiunta alza la quota: inutile andare avanti
      pick.push(top[i]); rec(i + 1, np); pick.pop();
    }
  };
  rec(0, 1);
  return win ? win.legs : null;
}

// Proposte: fino a `count` schedine, senza riusare le selezioni già proposte
// Sport che devono esserci tutti (schedina mista): mix=true → tutti quelli disponibili; mix=lista → quelli (null se uno manca)
export function required(cands, mix) {
  const have = [...new Set(cands.map((x) => x.sport))].sort();
  let req = [];
  if (mix === true) req = have;
  else if (Array.isArray(mix) && mix.length) {
    if (mix.some((s) => !have.includes(s))) return null;
    req = [...mix].sort();
  }
  return req.length > 1 ? req : [];
}

export function propose(pool, { n = 3, mode = 'safe', lo = 2, hi = 3, count = 3, mix = null, ...filters } = {}) {
  let cands = eligible(pool, filters);
  const out = [];
  for (let k = 0; k < count; k++) {
    const req = required(cands, mix);
    if (!req) break;
    const legs = mode === 'safe' ? safest(cands, n, req) : targeted(cands, n, lo, hi, req);
    if (!legs) break;
    out.push(summarize([...legs].sort((a, b) => new Date(a.start) - new Date(b.start) || byP(a, b))));
    const used = new Set(legs.map(legId));
    cands = cands.filter((x) => !used.has(legId(x)));
  }
  return out;
}

// "Quota a scelta": la schedina migliore con quota minima vicina a quella chiesta (±8%), con le stesse regole delle altre
// (una selezione per partita, selezione più debole più forte possibile). n = numero di selezioni; null = lo sceglie
// l'algoritmo: per ogni numero da 2 a 5 la migliore, poi la più probabile (a parità, quella con meno selezioni).
export const TARGET_TOL = 0.08;
export function proposeAt(pool, { target, n = null, count = 3, ...rest } = {}) {
  const lo = target * (1 - TARGET_TOL), hi = target * (1 + TARGET_TOL);
  if (n) return propose(pool, { ...rest, n, mode: 'target', lo, hi, count });
  let left = pool;
  const out = [];
  for (let k = 0; k < count; k++) {
    let best = null;
    for (let m = 2; m <= 5; m++) {
      const s = propose(left, { ...rest, n: m, mode: 'target', lo, hi, count: 1 })[0];
      if (s && (!best || s.p > best.p + 1e-12)) best = s;
    }
    if (!best) break;
    out.push(best);
    const used = new Set(best.legs.map(legId));
    left = left.filter((x) => !used.has(legId(x)));
  }
  return out;
}
