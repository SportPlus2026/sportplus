// Assistente "Chiedi": capisce domande scritte in italiano con regole fisse
// (nessun servizio esterno, nessun costo) e risponde con i dati del giorno.
// Funzione pura: answer(domanda, dati) → { text, items, chips }.
import { MARKETS, SHORT, evaluate } from './calc.js';

export const norm = (s) => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
  .replace(/[’'`]/g, ' ').replace(/[^a-z0-9.,+★@ ]/g, ' ').replace(/@/g, ' @ ').replace(/\s+/g, ' ').trim();
const has = (q, re) => re.test(q);
const pct = (x) => (x == null ? '—' : `${Math.round(x * 100)}%`);
const n1 = (x) => (x == null ? '—' : Number(x).toLocaleString('it-IT', { maximumFractionDigits: 1 }));
const n2 = (x) => (x == null ? '—' : Number(x).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const time = (iso) => new Intl.DateTimeFormat('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }).format(new Date(iso));

export const EXAMPLES = ['Over consigliati di oggi', 'Partite di stasera', 'Chi è assente?', 'Probabilità più alte'];

// ── Mercati: parole → chiave (prima le combinazioni più lunghe) ──
const MARKET_WORDS = [
  [/punti\s*\+?\s*(e\s*)?rimbalzi\s*\+?\s*(e\s*)?assist|\bpra\b|p\s*\+\s*r\s*\+\s*a/, 'pra'],
  [/punti\s*\+?\s*(e\s*)?rimbalzi|\bp\s*\+\s*r\b|\bpr\b/, 'pr'],
  [/punti\s*\+?\s*(e\s*)?assist|\bp\s*\+\s*a\b|\bpa\b/, 'pa'],
  [/rimbalzi\s*\+?\s*(e\s*)?assist|\br\s*\+\s*a\b|\bra\b/, 'ra'],
  [/rubate\s*\+?\s*(e\s*)?stoppate|recuperi\s*\+?\s*(e\s*)?stoppate/, 'sb'],
  [/(punti|pts).{0,6}(1|primo)\s*(q|quarto)|(1|primo)\s*(q|quarto).{0,6}punti/, 'q1pts'],
  [/rimbalzi.{0,6}(1|primo)\s*(q|quarto)|(1|primo)\s*(q|quarto).{0,6}rimbalzi/, 'q1reb'],
  [/assist.{0,6}(1|primo)\s*(q|quarto)|(1|primo)\s*(q|quarto).{0,6}assist/, 'q1ast'],
  [/triple\s*tentat|tiri\s*da\s*3\s*tentat/, 'tpa'],
  [/\btriple\b|\btripl[ae]\b|tiri\s*da\s*(3|tre)|\b3\s*punti\b/, 'tpm'],
  [/tiri\s*da\s*(2|due)\s*tentat/, 'fg2a'], [/tiri\s*da\s*(2|due)/, 'fg2m'],
  [/liberi\s*tentat/, 'fta'], [/liberi/, 'ftm'],
  [/tiri\s*(dal campo\s*)?tentat/, 'fga'], [/tiri\s*(dal campo\s*)?(segnat|realizzat)/, 'fgm'],
  [/rubate|recuperi/, 'stl'], [/stoppate/, 'blk'],
  [/\bpunti\b|\bpts\b/, 'pts'], [/rimbalz/, 'reb'], [/\bassist/, 'ast']
];
export function findMarket(q) {
  for (const [re, k] of MARKET_WORDS) if (re.test(q)) return k;
  return null;
}

// Numeri: "quota 1,85" / "a 1.85" → quota; il resto → linea
export function findNumbers(q) {
  let odds = null, line = null;
  const m = q.match(/(?:quota|quotato|quotata|@)\s*(?:a\s*)?(\d+(?:[.,]\d+)?)/);
  if (m) odds = parseFloat(m[1].replace(',', '.'));
  const rest = (m ? q.replace(m[0], ' ') : q).replace(/\b1\s*(q|quarto|°)\b/g, ' ');
  const nums = [...rest.matchAll(/(?<![a-z0-9])(\d+(?:[.,]\d+)?)(?![a-z0-9])/g)].map((x) => parseFloat(x[1].replace(',', '.')));
  // "1q"/"primo quarto" non sono linee: i numeri attaccati a lettere sono già esclusi
  for (const v of nums) { if (line == null && v < 200) line = v; }
  if (odds != null && !(odds > 1 && odds < 100)) odds = null;
  return { line, odds };
}

// ── Giocatori: nome completo, oppure cognome (o nome) come parola intera ──
export function findPlayers(q, games) {
  const words = new Set(q.split(' '));
  const full = [], partial = [];
  for (const g of games) for (const p of g.players) {
    const nm = norm(p.name);
    const parts = nm.split(' ').filter((w) => w.length >= 3 && !['jr.', 'sr.', 'iii', 'jr', 'sr'].includes(w));
    if (nm.length >= 5 && q.includes(nm)) full.push({ g, p });
    else if (parts.length && parts.slice(1).some((w) => words.has(w))) partial.push({ g, p, score: parts.filter((w) => words.has(w)).length });
    else if (parts[0] && words.has(parts[0]) && parts[0].length >= 4) partial.push({ g, p, score: 0.5 });
  }
  if (full.length) return full;
  const best = Math.max(0, ...partial.map((x) => x.score));
  return partial.filter((x) => x.score === best);
}

// ── Squadre: sigla, città o soprannome ──
const AMBIGUOUS = new Set(['la', 'no', 'ny', 'gs', 'sa', 'min', 'was', 'phi', 'det', 'mem']);
const word = (q, w) => new RegExp(`(^| )${w.replace(/[.+*?^$()[\]{}|\\]/g, '\\$&')}( |$)`).test(q);
export function findTeams(q, games, raw = '') {
  const out = new Map();
  const rawWords = new Set(String(raw).split(/[^A-Za-z]+/));
  for (const g of games) for (const t of [g.game.home, g.game.away]) {
    const ab = norm(t.abbr);
    const city = norm(t.name).replace(norm(t.short), '').trim();
    const abbrHit = word(q, ab) && (!AMBIGUOUS.has(ab) || rawWords.has(t.abbr.toUpperCase()));
    if (abbrHit || word(q, norm(t.short)) || (city.length >= 4 && word(q, city))) out.set(t.abbr, { team: t, g });
  }
  return [...out.values()];
}

// ── Glossario ──
const GLOSSARY = [
  [/proiezion/, 'Proiezione', 'È il valore che ci aspettiamo dal giocatore stasera: media pesata delle ultime 5, 10 partite e della stagione, unita alla media in casa o in trasferta, poi corretta per il ritmo delle due squadre, la difesa avversaria (anche per ruolo), gli assenti importanti della sua squadra e la seconda partita in due giorni.'],
  [/quota minima/, 'Quota minima', 'È la quota sotto la quale la giocata non conviene: 1 diviso la probabilità. Se la probabilità è 60%, la quota minima è 1,67. Se il tuo sito paga di più, la giocata ha valore.'],
  [/valore atteso|\bev\b/, 'Valore atteso', 'Dice quanto rende in media una giocata ripetuta tante volte: probabilità × quota − 1. +5% significa che, a lungo andare, ogni 100 € giocati ne tornano in media 105. Sotto zero la giocata non conviene.'],
  [/\bdvp\b|difesa (contro|per) ruolo|difesa avversaria/, 'DvP', 'Classifica di quanto la difesa avversaria concede al ruolo del giocatore (guardie, ali, centri), su 100 possessi: 30ª = concede di più (favorevole all’Over), 1ª = concede di meno.'],
  [/stell|★|suggerit|consigliat.*(come|perche)|come.*(sceg|consigli)/, 'Over ★', 'Un Over diventa ★ solo se passa tutti i controlli: probabilità almeno 55% con valore atteso almeno +4% sulla linea di riferimento (65% se la linea è stimata), proiezione sopra la linea, Over riuscito in almeno 6 delle ultime 10 e nel 55% della stagione, difesa avversaria non tra le migliori, giocatore non in dubbio e almeno 8 partite giocate. Al massimo una ★ per giocatore.'],
  [/\bl5\b|\bl10\b|\bl20\b|ultime (5|10|20)/, 'L5 · L10', 'Percentuale di volte in cui il giocatore ha superato la linea nelle ultime 5 o 10 partite giocate. "Stag" è la stessa cosa sull’intera stagione.'],
  [/linea stimata/, 'Linea stimata', 'Quando non c’è una linea di riferimento la stimiamo dalla proiezione (il mezzo punto sotto). In quel caso per la ★ serve una probabilità più alta, 65%.'],
  [/probabilita.*(come|calcol)|come.*calcol/, 'Probabilità', 'Parte da quante volte il giocatore ha superato la linea nelle ultime 20 partite, riscalate sulla proiezione di stasera e unite a una curva normale; il risultato è tarato su oltre 25.000 casi passati e poi unito al prezzo di riferimento del mercato (65% mercato, 35% modello).'],
  [/bankroll|rendimento|\broi\b/, 'Bilancio', 'Bankroll = capitale iniziale + profitto delle giocate chiuse. Rendimento = profitto diviso il totale puntato (le giocate rimborsate non contano).'],
  [/schedina|multipla|doppia/, 'Schedina', 'Nella scheda di un giocatore tocca "Gioca Over" o "Gioca Under", scrivi la quota e premi "+ Schedina". La quota totale è il prodotto delle quote; puoi correggerla se il tuo sito la calcola diversamente.']
];
function glossary(q) {
  for (const [re, title, text] of GLOSSARY) if (re.test(q)) return { text: [`${title}: ${text}`], items: [], chips: EXAMPLES.slice(0, 2) };
  return null;
}

const STAR_ASK = /consigliat|suggerit|stell|★|over del giorno|cosa (gioco|giocare|mi consigli)|giocate (di oggi|di stasera|del giorno)|pronostic/;
const TOP_ASK = /(piu|alte?|maggior|migliori?).{0,12}(probabil|sicur|over|under)|(probabil|sicur).{0,12}(piu|alte)|\bmigliori\b/;
const ABS_ASK = /assent|infortun|\bout\b|fuori|in dubbio|indisponibil|chi (manca|non gioca)/;
const GAMES_ASK = /partit|stasera|programma|calendario|chi gioca|a che ora|orari|match/;
const VERIFY_ASK = /verifica|com.*andat|risultati.*(suggerit|consigliat|stell)|quante.*(prese|vinte|riuscit)|percentuale di riuscita/;
const HELP_ASK = /^(aiuto|help|ciao|cosa (sai|puoi) fare|come funzion[ai] (l assistente|chiedi))/;
const EXPLAIN_ASK = /cos e|cosa (vuol dire|significa|e)|come funziona|come si calcol|come calcol|spiega|perche|come (scegliete|sceglie|si sceglie|decidete|decide|si decide|nasce|nascono|funzionano)|criteri|regole/;

export function answer(question, data) {
  const q = norm(question);
  const { day, games = [], verification = null } = data || {};
  if (!q || has(q, HELP_ASK)) return help();

  // domande "che cos'è…": prima del resto, ma solo se non si parla di un giocatore
  const players = findPlayers(q, games);
  if (has(q, EXPLAIN_ASK) && !players.length) { const gl = glossary(q); if (gl) return gl; }

  if (!day || !day.games?.length) {
    if (has(q, VERIFY_ASK)) return verify(verification);
    const gl = glossary(q); if (gl) return gl;
    return { text: ['Per questa data non ci sono partite NBA. Scegli un altro giorno con le frecce in alto.'], items: [], chips: ['Come funziona la proiezione?'] };
  }

  if (has(q, VERIFY_ASK)) return verify(verification);
  if (players.length > 1 && players.length <= 6 && !players.every((x) => x.p.id === players[0].p.id)) {
    return { text: ['Ho trovato più giocatori con questo nome. Quale intendi?'],
      items: players.map(({ g, p }) => ({ label: p.name, sub: `${p.team} ${p.home ? 'vs' : '@'} ${p.opp}`, player: { gameId: g.game.id, playerId: p.id, market: findMarket(q) || firstMarket(p) } })),
      chips: [] };
  }
  if (players.length >= 1) return playerAnswer(q, players[0], data);
  // giocatore che non gioca in questa giornata: dati stagionali dall'elenco di tutta la lega
  if (data.index?.length && !has(q, EXPLAIN_ASK)) {
    const lp = findPlayers(q, [{ game: {}, players: data.index }]);
    if (lp.length === 1 || (lp.length > 1 && lp.every((x) => x.p.id === lp[0].p.id))) return leagueAnswer(lp[0].p);
  }

  const teams = findTeams(q, games, question);
  const market = findMarket(q);
  if (has(q, ABS_ASK)) return absences(day, teams);
  if (has(q, STAR_ASK)) return stars(day, games, market);
  if (has(q, TOP_ASK) || (market && !teams.length)) return top(games, market, /under/.test(q) ? 'under' : 'over', teams);
  if (teams.length) return teamAnswer(teams, day);
  if (has(q, GAMES_ASK)) return gamesList(day);
  const gl = glossary(q); if (gl) return gl;
  return { text: ['Non ho capito la domanda. Prova a scrivere il nome di un giocatore con mercato e linea (es. "Mitchell over 24,5 punti"), oppure tocca un esempio.'], items: [], chips: EXAMPLES };
}

function leagueAnswer(x) {
  const text = [`${x.name} (${x.team}) non gioca in questa giornata. Stagione: ${x.gp} partite, ${n1(x.min)} minuti, ${n1(x.pts)} punti, ${n1(x.reb)} rimbalzi, ${n1(x.ast)} assist, ${n1(x.tpm)} triple a partita.`];
  if (x.last?.length) text.push('Ultime: ' + x.last.slice(0, 3).map((r) => `${r[2]} pt contro ${r[1]}`).join(', ') + '.');
  return { text, items: x.next ? [{ label: `Prossima partita contro ${x.next.opp}`, sub: 'Apri la scheda', player: { gameId: x.next.gameId, playerId: x.id, market: 'pts', date: x.next.date } }] : [],
    chips: [] };
}

function help() {
  return { text: ['Ciao! Rispondo con i dati della giornata che hai scelto. Puoi chiedermi:',
    '• un giocatore con mercato e linea: "Castle over 16,5 punti", anche con la tua quota ("quota 1,90")',
    '• gli Over consigliati ★, le probabilità più alte (anche per mercato: "migliori triple")',
    '• le partite, gli assenti di una squadra, com’è andata la verifica',
    '• cosa vuol dire proiezione, quota minima, valore atteso, DvP'], items: [], chips: EXAMPLES };
}

const firstMarket = (p) => (p.markets.pts ? 'pts' : Object.keys(p.markets)[0]);

function playerAnswer(q, { g, p }, data) {
  const st = (p.status || '').toLowerCase();
  const out = st === 'out';
  let mk = findMarket(q);
  if (!mk && /stell|★|perche|consigli/.test(q)) mk = p.bestStar || firstMarket(p);
  const { line: askedLine, odds } = findNumbers(q);
  if (out) return { text: [`${p.name} (${p.team}) è fuori per questa partita.`], items: [], chips: [`Assenti ${p.team}`] };
  if (mk && !p.markets[mk]) return { text: [`Per ${p.name} non ho il mercato ${SHORT[mk]} (troppe poche partite con quel dato).`], items: [], chips: [] };
  if (!mk) {
    // nessun mercato: riepilogo dei mercati principali
    const keys = ['pts', 'reb', 'ast', 'pra', 'tpm'].filter((k) => p.markets[k]);
    const rows = keys.map((k) => { const m = p.markets[k]; const r = evaluate(p, k, m.line);
      const over = r.p >= 0.5;
      return { label: `${SHORT[k]} ${n1(m.line)}${m.lineSource === 'dk' ? '' : ' (stimata)'}`, sub: `proiezione ${n1(m.projection)} · ${over ? 'Over' : 'Under'} ${pct(over ? r.p : r.under)} · quota min. ${n2(over ? r.minOdds : r.minOddsUnder)}${p.bestStar === k ? ' · ★' : ''}`,
        player: { gameId: g.game.id, playerId: p.id, market: k } }; });
    return { text: [`${p.name} · ${p.team} ${p.home ? 'vs' : '@'} ${p.opp} · ${n1(p.min)} min di media${st && st !== 'active' ? ' · in dubbio' : ''}. Tocca un mercato per la scheda completa.`], items: rows,
      chips: [`${p.name} punti`, `${p.name} rimbalzi`] };
  }
  const m = p.markets[mk];
  const line = askedLine != null ? Math.round(askedLine * 2) / 2 : m.line;
  const userOdds = odds != null ? odds : null;
  const r = evaluate(p, mk, line, { overOdds: userOdds });
  const wantUnder = /\bunder\b|sotto|\bmeno di\b/.test(q);
  const pSide = wantUnder ? r.under : r.p;
  const minO = wantUnder ? r.minOddsUnder : r.minOdds;
  const side = wantUnder ? 'Under' : 'Over';
  const refNote = m.dk ? (line === m.dk.line ? 'linea di riferimento' : `linea di riferimento ${n1(m.dk.line)}`) : 'linea stimata, nessun riferimento di mercato';
  const text = [
    `${p.name} ${side} ${n1(line)} ${MARKETS[mk][1]} (${p.team} ${p.home ? 'vs' : '@'} ${p.opp}): probabilità ${pct(pSide)}, quota minima ${n2(minO)}.`,
    `Proiezione ${n1(m.projection)} · ${refNote}. Superata in ${pct(r.rates.L5)} delle ultime 5, ${pct(r.rates.L10)} delle ultime 10, ${pct(r.rates.season)} della stagione${r.h2hGames ? `, ${pct(r.rates.h2h)} contro ${p.opp} (${r.h2hGames})` : ''}.`
  ];
  if (m.dvp) text.push(`Difesa ${p.opp} contro il suo ruolo: ${m.dvp.rank}ª (${m.dvp.label.toLowerCase()}).`);
  if (userOdds != null) {
    const evv = pSide * userOdds - 1;
    text.push(`Con la tua quota ${n2(userOdds)} il valore atteso è ${evv >= 0 ? '+' : ''}${n1(evv * 100)}%: ${evv >= 0.04 ? 'la giocata ha valore' : evv >= 0 ? 'margine minimo' : 'la quota è troppo bassa, non conviene'}.`);
  }
  if (!wantUnder) {
    if (p.bestStar === mk && p.bestSide === 'under' && line === m.line) text.push('★ L’Under è una delle giocate consigliate di oggi.');
    else if (p.bestStar === mk && p.bestSide !== 'under' && (line === m.line || r.star)) text.push('★ È uno degli Over consigliati di oggi.');
    else if (r.fails.length) text.push(`Non è ★ perché: ${r.fails.join(', ')}.`);
  }
  if (st && st !== 'active') text.push('Attenzione: il giocatore è in dubbio, controlla prima dell’inizio.');
  return { text, items: [{ label: `Apri la scheda di ${p.name}`, sub: `${SHORT[mk]} · linea ${n1(line)}`, player: { gameId: g.game.id, playerId: p.id, market: mk } }], chips: [] };
}

function stars(day, games, market) {
  let picks = day.picks || [];
  if (market) picks = picks.filter((x) => x.market === market);
  if (!picks.length) return { text: [market ? `Oggi nessuna giocata ★ su ${SHORT[market]}.` : 'Oggi nessuna giocata supera tutti i controlli per la ★. Meglio non forzare: guarda le probabilità più alte o le giocate con la tua quota.'],
    items: [], chips: ['Probabilità più alte', 'Come scegliete le ★?'] };
  // prima quelle con linea di riferimento (per valore), poi quelle su linea stimata (per probabilità)
  const items = picks.slice().sort((a, b) => (b.ev != null) - (a.ev != null) || (b.ev ?? 0) - (a.ev ?? 0) || b.p - a.p).map((x) => ({
    label: `${x.name} ${x.side === 'under' ? 'Under' : 'Over'} ${n1(x.line)} ${SHORT[x.market]}`,
    sub: `${x.team} contro ${x.opp} · probabilità ${pct(x.p)} · quota minima ${n2(x.minOdds)} · ${x.ev != null ? `valore ${x.ev >= 0 ? '+' : ''}${n1(x.ev * 100)}%` : 'linea stimata'}`,
    player: { gameId: x.gameId, playerId: x.playerId, market: x.market } }));
  return { text: [`${picks.length} giocate ★ ${market ? 'su ' + SHORT[market] + ' ' : ''}per ${games.length ? 'questa giornata' : 'oggi'}. Giocali solo se il tuo sito paga almeno la quota minima.`], items, chips: ['Come scegliete le ★?'] };
}

function top(games, market, side, teams) {
  const want = new Set(teams.map((t) => t.team.abbr));
  const rows = [];
  for (const g of games) for (const p of g.players) {
    if ((p.status || '').toLowerCase() === 'out') continue;
    if (want.size && !want.has(p.team)) continue;
    for (const [k, m] of Object.entries(p.markets)) {
      if (market && k !== market) continue;
      if (!m.dk || m.p == null) continue; // solo linee con riferimento di mercato
      const ps = side === 'over' ? m.p : 1 - m.p;
      rows.push({ g, p, k, m, ps });
    }
  }
  rows.sort((a, b) => b.ps - a.ps);
  const best = rows.slice(0, 8);
  if (!best.length) return { text: [`Nessuna linea di riferimento ${market ? 'su ' + SHORT[market] : ''} per questa giornata.`], items: [], chips: EXAMPLES.slice(0, 2) };
  return {
    text: [`${side === 'over' ? 'Over' : 'Under'} con la probabilità più alta${market ? ' su ' + SHORT[market] : ''}${want.size ? ' per ' + [...want].join(', ') : ''} (solo linee di riferimento). Probabilità alta non vuol dire valore: confronta sempre la tua quota con la quota minima.`],
    items: best.map(({ g, p, k, m, ps }) => ({ label: `${p.name} ${side === 'over' ? 'Over' : 'Under'} ${n1(m.line)} ${SHORT[k]}`,
      sub: `${p.team} ${p.home ? 'vs' : '@'} ${p.opp} · ${pct(ps)} · quota minima ${n2(Math.floor(100 / ps + 0.5) / 100)}${(p.bestSide || 'over') === side && p.bestStar === k ? ' · ★' : ''}`,
      player: { gameId: g.game.id, playerId: p.id, market: k } })),
    chips: side === 'over' ? ['Migliori under'] : ['Probabilità più alte']
  };
}

function absences(day, teams) {
  const want = new Set(teams.map((t) => t.team.abbr));
  const list = (day.absences || []).filter((a) => !want.size || want.has(a.team));
  if (!list.length) return { text: [want.size ? `Nessun assente importante per ${[...want].join(', ')}.` : 'Nessun assente importante in questa giornata.'], items: [], chips: [] };
  return { text: [`Assenti e in dubbio${want.size ? ' per ' + [...want].join(', ') : ''} (giocatori con almeno 20 minuti di media):`],
    items: list.map((a) => ({ label: `${a.name} · ${a.team}`, sub: `${a.status === 'Out' ? 'Fuori' : 'In dubbio'} · ${n1(a.ppg)} punti, ${n1(a.mpg)} min di media` })), chips: [] };
}

function gameLine(gm) {
  const g = gm.game || gm;
  const base = `${g.away.abbr} @ ${g.home.abbr}`;
  if (g.state === 'post' || g.completed) return { label: base, sub: `Finale ${g.away.score}-${g.home.score}` };
  if (g.state === 'in') return { label: base, sub: `In corso ${g.away.score}-${g.home.score}` };
  const extra = [];
  if (g.odds?.spreadHome != null) extra.push(`${g.home.abbr} ${g.odds.spreadHome > 0 ? '+' : ''}${n1(g.odds.spreadHome)}`);
  if (g.odds?.total != null) extra.push(`totale ${n1(g.odds.total)}`);
  return { label: base, sub: [`ore ${time(g.date)}`, ...extra].join(' · ') };
}

function gamesList(day) {
  return { text: [`${day.games.length} ${day.games.length === 1 ? 'partita' : 'partite'} (orari italiani):`], items: day.games.map(gameLine), chips: ['Over consigliati di oggi', 'Chi è assente?'] };
}

function teamAnswer(teams, day) {
  const items = [];
  for (const { team } of teams) {
    const g = day.games.find((x) => x.home.abbr === team.abbr || x.away.abbr === team.abbr);
    if (g) items.push(gameLine(g));
  }
  return { text: [`${teams.map((t) => t.team.name).join(', ')}:`], items, chips: teams.map((t) => `Assenti ${t.team.abbr}`).concat(teams.map((t) => `Migliori over ${t.team.abbr}`)).slice(0, 4) };
}

function verify(v) {
  const t = v?.['30']?.total;
  if (!t || !t.n) return { text: ['Non ci sono ancora suggerimenti verificati: li controlliamo il giorno dopo ogni giornata.'], items: [], chips: [] };
  const all = v.tutto?.total;
  return { text: [`Ultimi 30 giorni: ${t.won} Over ★ riusciti su ${t.n} (${pct(t.rate)}).${all && all.n !== t.n ? ` Da sempre: ${all.won} su ${all.n} (${pct(all.rate)}).` : ''} Il dettaglio giorno per giorno è nella sezione Verifica.`], items: [], chips: [] };
}
