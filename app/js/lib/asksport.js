// "Chiedi" per calcio e tennis: regole fisse sui dati del giorno (nessun servizio esterno).
// answerSoccer(domanda, dati) / answerTennis(domanda, dati) → { text, items, chips, needBoards? }
// Un elemento con open = { sport, id } apre la scheda della partita.
import { norm } from './ask.js';
import { itDetail, itRound } from './livetext.js';

const pct = (x) => (x == null ? '—' : `${Math.round(x * 100)}%`);
const n2 = (x) => (x == null ? '—' : Number(x).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const time = (iso) => new Intl.DateTimeFormat('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }).format(new Date(iso));
const minOdds = (p) => Math.floor(100 / p + 0.5) / 100;
const esc = (w) => w.replace(/[.+*?^$()[\]{}|\\]/g, '\\$&');
const word = (q, w) => !!w && new RegExp(`(^| )${esc(w)}( |$)`).test(q);
const has = (q, re) => re.test(q);

const HELP = /^(aiuto|help|ciao|cosa (sai|puoi) fare|come funzion[ai] (l assistente|chiedi))/;
const VERIFY = /verifica|com.*andat|quante.*(prese|vinte|riuscit)|percentuale di riuscita|risultati dei consigliati/;
const PICKS = /consigliat|suggerit|cosa (gioco|giocare|mi consigli)|giocate (di oggi|del giorno)|pronostic/;
const EXPLAIN = /cos e|cosa (vuol dire|significa|e)|come funziona|come si calcol|come calcol|spiega|perche|come (scegliete|sceglie|si sceglie|decidete|nascono)|criteri|regole/;
const GAMES = /partit|programma|calendario|chi gioca|orari|match|oggi|stasera/;

function glossary(q, list) {
  for (const [re, title, text] of list) if (re.test(q)) return { text: [`${title}: ${text}`], items: [], chips: [] };
  return null;
}

// ─────────────────────────── Calcio ───────────────────────────
export const SOCCER_EXAMPLES = ['Consigliati di oggi', 'Partite di Serie A', 'Over 2,5 più probabili', 'Favorite di oggi'];
const LEAGUE_ALIASES = [[/serie a\b/, 'ita.1'], [/serie b\b/, 'ita.2'], [/premier/, 'eng.1'], [/championship/, 'eng.2'], [/\bliga\b|laliga/, 'esp.1'],
  [/bundesliga/, 'ger.1'], [/ligue 1|ligue1/, 'fra.1'], [/champions/, 'uefa.champions'], [/europa league/, 'uefa.europa'],
  [/conference/, 'uefa.europa.conf'], [/eredivisie/, 'ned.1'], [/coppa italia/, 'ita.coppa_italia'], [/\bmls\b/, 'usa.1']];
const SOCCER_GLOSSARY = [
  [/quota minima/, 'Quota minima', 'È 1 diviso la probabilità: sotto quella quota la giocata non conviene. Probabilità 62% → quota minima 1,61.'],
  [/quote di riferimento|mercato|modello|fonte/, 'Fonte delle probabilità', 'Per esito e gol, quando la partita ha le quote di riferimento usiamo quelle senza margine (sulle partite passate nessun modello le ha migliorate). Senza quote usiamo il nostro modello sui gol, verificato e calibrato. Statistiche e giocatori sono sempre dal nostro modello.'],
  [/titolar|formazion/, 'Probabili titolari', 'Ricavati dalle ultime 5 partite di ogni squadra. Le probabilità dei giocatori valgono se partono titolari: se non giocano la selezione si rimborsa.'],
  [/consigliat|come (scegliete|sceglie)/, 'Consigliati', 'Le selezioni più probabili (tra 62% e 86%) dei mercati che hanno superato la verifica sulle partite passate: al massimo 2 per partita, 1 per giocatore e 4 per tipo; niente angoli, e niente gol dove il mercato quota già la partita.']
];

function soccerMatches(day) { return (day?.leagues || []).flatMap((l) => l.matches.map((m) => ({ ...m, leagueName: l.name, slug: l.slug }))); }
function soccerLine(m) {
  const vs = `${m.home.short || m.home.name} – ${m.away.short || m.away.name}`;
  const st = m.state === 'in' ? `in corso ${m.home.score ?? 0}-${m.away.score ?? 0}${m.detail ? ' (' + itDetail(m.detail) + ')' : ''}` : m.state === 'post' ? `finale ${m.home.score}-${m.away.score}` : `ore ${time(m.date)}`;
  return { label: vs, sub: `${m.leagueName} · ${st} · 1 ${pct(m.p['1'])} X ${pct(m.p.X)} 2 ${pct(m.p['2'])} · Over 2,5 ${pct(m.p.o2_5)} · Gol ${pct(m.p.gg)}${m.src === 'mercato' ? '' : ' · modello'}`,
    open: { sport: 'calcio', id: m.id } };
}
const STOP = new Set(['partite', 'partita', 'oggi', 'stasera', 'over', 'under', 'favorite', 'favorita', 'consigliati', 'probabili', 'probabile', 'come', 'quando', 'quanto', 'gioca', 'giocano', 'contro', 'campionato']);
export function findSoccerTeams(q, ms) {
  const out = [];
  const qw = q.split(' ').filter((w) => w.length >= 4 && !STOP.has(w));
  for (const m of ms) for (const t of [m.home, m.away]) {
    const names = [norm(t.name), norm(t.short)].filter((x) => x && x.length >= 3);
    // parole del nome (5+ lettere) e prima parola del nome breve; vale anche l'inizio ("juve" → Juventus, "inter" → Internazionale)
    const parts = [...norm(t.name).split(' ').filter((w) => w.length >= 5), norm(t.short).split(' ')[0]].filter((w) => w && w.length >= 4);
    const hit = names.some((n) => word(q, n)) || parts.some((w) => qw.some((x) => x === w || (x.length >= 4 && w.startsWith(x))));
    if (hit && !out.includes(m)) out.push(m);
  }
  return out;
}
function findLeagues(q, day) {
  const out = new Set();
  for (const l of day?.leagues || []) if (word(q, norm(l.name))) out.add(l.slug);
  for (const [re, slug] of LEAGUE_ALIASES) if (re.test(q) && (day?.leagues || []).some((l) => l.slug === slug)) out.add(slug);
  return out;
}

export function answerSoccer(question, data) {
  const q = norm(question);
  const { day, verification, boards } = data || {};
  if (!q || has(q, HELP)) return { text: ['Ciao! Rispondo con le partite di calcio del giorno scelto. Puoi chiedermi:',
    '• i consigliati, le favorite, gli Over 2,5 o il Gol più probabili (anche per campionato: "over Premier")',
    '• una squadra ("Inter") o un campionato ("partite di Serie A")',
    '• un giocatore tra i probabili titolari ("Lautaro")',
    '• com’è andata la verifica, cosa vuol dire quota minima o "quote di riferimento"'], items: [], chips: SOCCER_EXAMPLES };
  if (has(q, VERIFY)) {
    const t = verification?.['30']?.total;
    return { text: [t?.n ? `Ultimi 30 giorni: ${t.won} consigliati riusciti su ${t.n} (${pct(t.rate)}), con probabilità media prevista ${pct(t.expected)}. Il dettaglio è nella sezione Verifica.` : 'Ancora nessun consigliato di calcio verificato: si controllano a partita finita.'], items: [], chips: [] };
  }
  if (has(q, EXPLAIN)) { const g = glossary(q, SOCCER_GLOSSARY); if (g) return g; }
  const ms = soccerMatches(day);
  if (!ms.length) return { text: ['Per questo giorno non ci sono partite di calcio, oppure i dati non sono ancora pronti. Scegli un altro giorno con le frecce in alto.'], items: [], chips: [] };
  const leagues = findLeagues(q, day);
  const teams = findSoccerTeams(q, ms);
  let pool = leagues.size ? ms.filter((m) => leagues.has(m.slug)) : ms;
  if (teams.length) pool = teams;
  const where = leagues.size ? ` (${[...leagues].map((s) => day.leagues.find((l) => l.slug === s).name).join(', ')})` : '';
  const pre = pool.filter((m) => m.state === 'pre');

  if (has(q, PICKS)) {
    let picks = day.picks || [];
    if (leagues.size) picks = picks.filter((p) => leagues.has(p.league));
    if (teams.length) picks = picks.filter((p) => teams.some((m) => m.id === p.matchId));
    if (!picks.length) return { text: [`Nessun consigliato${where} per questo giorno.`], items: [], chips: ['Over 2,5 più probabili'] };
    return { text: [`${picks.length} consigliat${picks.length === 1 ? 'o' : 'i'}${where}. Gioca solo se il tuo sito paga almeno la quota minima.`],
      items: picks.map((p) => ({ label: p.label, sub: `${p.home} – ${p.away} · ${pct(p.p)} · quota minima ${n2(p.minOdds)}`, open: { sport: 'calcio', id: p.matchId } })),
      chips: ['Come scegliete i consigliati?'] };
  }
  const top = (key, label, f) => {
    const rows = pre.map((m) => [m, f(m)]).filter(([, p]) => p != null).sort((a, b) => b[1] - a[1]).slice(0, 8);
    if (!rows.length) return { text: [`Nessuna partita da giocare${where}.`], items: [], chips: [] };
    return { text: [`${label}${where}, dalle più probabili. Probabilità alta non vuol dire valore: confronta la quota del tuo sito con la quota minima.`],
      items: rows.map(([m, p]) => ({ ...soccerLine(m), label: `${soccerLine(m).label} · ${key(m)} ${pct(p)}`, sub: `${m.leagueName} · ore ${time(m.date)} · quota minima ${n2(minOdds(p))}${m.src === 'mercato' ? '' : ' · modello'}` })),
      chips: [] };
  };
  if (has(q, /\bunder\b/)) return top(() => 'Under 2,5', 'Under 2,5', (m) => (m.p.o2_5 == null ? null : 1 - m.p.o2_5));
  if (has(q, /\bover\b|tanti gol/)) return top(() => 'Over 2,5', 'Over 2,5', (m) => m.p.o2_5);
  if (has(q, /no ?gol|no goal/)) return top(() => 'No Gol', 'No Gol', (m) => (m.p.gg == null ? null : 1 - m.p.gg));
  if (has(q, /gol ?gol|entrambe segnano|\bgg\b|\bgoal\b|\bgol\b/)) return top(() => 'Gol', 'Gol (entrambe segnano)', (m) => m.p.gg);
  if (has(q, /favorit|vincent|vince|sicur|1x2|\bfisso\b/)) return top((m) => (m.p['1'] >= m.p['2'] ? `${m.home.short || m.home.name} vince` : `${m.away.short || m.away.name} vince`), 'Squadre favorite', (m) => Math.max(m.p['1'], m.p['2']));

  if (teams.length) return { text: [teams.length === 1 ? 'Ecco la partita (tocca per la scheda con tutti i mercati):' : 'Ho trovato queste partite:'], items: teams.map(soccerLine), chips: ['Consigliati di oggi'] };
  if (leagues.size) return { text: [`${pool.length} partite${where} (orari italiani):`], items: pool.map(soccerLine), chips: [`Over ${[...leagues].length === 1 ? day.leagues.find((l) => l.slug === [...leagues][0]).name : ''}`.trim()] };

  // giocatore tra i probabili titolari (servono le schede delle partite)
  const words = q.split(' ').filter((w) => w.length >= 4);
  if (words.length && !has(q, GAMES)) {
    if (!boards) return { needBoards: true, text: [], items: [], chips: [] };
    const found = [];
    for (const [id, b] of Object.entries(boards)) for (const side of ['home', 'away']) for (const p of b.players?.[side] || []) {
      const nm = norm(p.name);
      if (p.role === 'POR') continue;
      if ((nm.length >= 5 && q.includes(nm)) || nm.split(' ').filter((w) => w.length >= 4).some((w) => words.includes(w))) found.push({ id, b, side, p });
    }
    if (found.length) {
      return { text: [found.length === 1 ? `${found[0].p.name} (${found[0].b.fixture[found[0].side].short || found[0].b.fixture[found[0].side].name}), se parte titolare:` : 'Ho trovato questi giocatori tra i probabili titolari:'],
        items: found.slice(0, 6).map(({ id, b, side, p }) => ({ label: `${p.name} · ${b.fixture[side].short || b.fixture[side].name}`,
          sub: `tiro in porta ${pct(p.p?.sot_1)} · 2+ tiri ${pct(p.p?.sh_2)} · gol ${pct(p.p?.g_1)} · assist ${pct(p.p?.a_1)} · cartellino ${pct(p.p?.yc_1)}`,
          open: { sport: 'calcio', id } })), chips: [] };
    }
  }
  if (has(q, GAMES)) {
    const by = (day.leagues || []).map((l) => ({ label: l.name, sub: `${l.matches.length} partit${l.matches.length === 1 ? 'a' : 'e'} · ${l.area}` }));
    return { text: [`${ms.length} partite in ${by.length} competizioni. Chiedimi un campionato per l’elenco (es. "partite di Serie A").`], items: by.slice(0, 12), chips: ['Partite di Serie A', 'Partite di Premier League'] };
  }
  const g = glossary(q, SOCCER_GLOSSARY); if (g) return g;
  return { text: ['Non ho trovato né una squadra né un giocatore con questo nome tra le partite del giorno. Prova con un esempio.'], items: [], chips: SOCCER_EXAMPLES };
}

// ─────────────────────────── Tennis ───────────────────────────
export const TENNIS_EXAMPLES = ['Consigliati di oggi', 'Favoriti di oggi', 'Partite di oggi', 'Cos’è l’Elo?'];
const SURF = { hard: 'cemento', clay: 'terra', grass: 'erba' };
const TENNIS_GLOSSARY = [
  [/\belo\b/, 'Elo', 'Un punteggio di forza che sale quando un giocatore batte avversari forti e scende quando perde. Ne teniamo uno generale e uno per superficie (cemento, terra, erba), calcolati su oltre 50.000 partite dal 2021; la previsione usa una media dei due.'],
  [/superfic|terra|erba|cemento/, 'Superficie', 'Ogni giocatore ha un Elo per superficie: chi vince molto sulla terra è più forte lì. La superficie del torneo è scritta accanto al nome.'],
  [/handicap/, 'Handicap giochi', '"Sinner −3,5" vince se Sinner fa almeno 4 giochi più dell’avversario in tutta la partita; "+3,5" vince se non ne perde 4 o più di differenza.'],
  [/quota minima/, 'Quota minima', 'È 1 diviso la probabilità: sotto quella quota la giocata non conviene.'],
  [/ritir|walkover/, 'Ritiro o walkover', 'Se un giocatore si ritira o non si presenta, tutte le selezioni su quella partita si rimborsano.'],
  [/consigliat|come (scegliete|sceglie)|probabil.*calcol|come calcol/, 'Consigliati e probabilità', 'Dalla forza dei due giocatori (Elo per superficie) calcoliamo la partita punto per punto: vincente, set, giochi, handicap. I consigliati sono, per ogni partita, la selezione più probabile tra 62% e 80% su vincente, 1° set, giochi totali e handicap; solo giocatori con almeno 20 partite in archivio. Sulle partite passate sono riusciti il 75% delle volte, con il 74% previsto.']
];
function tennisMatches(day) { return (day?.tournaments || []).flatMap((t) => t.matches.map((m) => ({ ...m, tname: t.name, tour: t.tour, surface: t.surface, special: t.special }))); }
function tennisLine(m) {
  const vs = `${m.a.sn} – ${m.b.sn}`;
  const sets = (m.s || []).map((x) => `${x[0]}-${x[1]}`).join(' ');
  const st = m.state === 'in' ? `in corso ${sets}` : m.state === 'post' ? `finale ${sets}` : `ore ${time(m.d)}`;
  return { label: vs, sub: `${m.tour} ${m.tname} (${SURF[m.surface] || m.surface}) · ${itRound(m.r)} · ${st}${m.p != null ? ` · ${m.a.sn} ${pct(m.p)}, ${m.b.sn} ${pct(1 - m.p)}` : ''}`,
    open: { sport: 'tennis', id: m.id } };
}
export function findTennisPlayers(q, ms) {
  const words = new Set(q.split(' '));
  const out = [];
  for (const m of ms) for (const side of ['a', 'b']) {
    const p = m[side]; const nm = norm(p.n);
    const parts = nm.split(' ').filter((w) => w.length >= 4);
    if ((nm.length >= 5 && q.includes(nm)) || parts.slice(1).some((w) => words.has(w)) || (parts.length === 1 && words.has(parts[0]))) out.push({ m, side });
  }
  return out;
}

export function answerTennis(question, data) {
  const q = norm(question);
  const { day, verification } = data || {};
  if (!q || has(q, HELP)) return { text: ['Ciao! Rispondo con le partite di tennis del giorno scelto. Puoi chiedermi:',
    '• i consigliati o i favoriti del giorno',
    '• un giocatore ("Sinner") o un torneo ("partite di Brisbane")',
    '• com’è andata la verifica, cos’è l’Elo, come funziona l’handicap giochi'], items: [], chips: TENNIS_EXAMPLES };
  if (has(q, VERIFY)) {
    const t = verification?.['30']?.total;
    return { text: [t?.n ? `Ultimi 30 giorni: ${t.won} consigliati riusciti su ${t.n} (${pct(t.rate)}), con probabilità media prevista ${pct(t.expected)}.` : 'Ancora nessun consigliato di tennis verificato. Sulle partite passate (luglio 2024 – dicembre 2026) la regola è riuscita il 75% delle volte, con il 74% previsto.'], items: [], chips: [] };
  }
  if (has(q, EXPLAIN)) { const g = glossary(q, TENNIS_GLOSSARY); if (g) return g; }
  const ms = tennisMatches(day);
  if (!ms.length) return { text: ['Per questo giorno non ci sono partite di tennis, oppure il programma non è ancora uscito. Scegli un altro giorno con le frecce in alto.'], items: [], chips: ['Cos’è l’Elo?'] };
  const players = findTennisPlayers(q, ms);
  const tourns = (day.tournaments || []).filter((t) => norm(t.name).split(' ').filter((w) => w.length >= 5).some((w) => word(q, w)) || word(q, norm(t.name)));

  if (has(q, PICKS)) {
    const picks = day.picks || [];
    if (!picks.length) return { text: [ms.every((m) => m.special) ? 'Oggi solo tornei con formato speciale: niente consigliati.' : 'Oggi nessuna selezione supera i controlli.'], items: [], chips: ['Favoriti di oggi'] };
    return { text: [`${picks.length} consigliat${picks.length === 1 ? 'o' : 'i'}. Gioca solo se il tuo sito paga almeno la quota minima.`],
      items: picks.map((p) => ({ label: p.label, sub: `${p.a} – ${p.b} · ${pct(p.p)} · quota minima ${n2(p.minOdds)}`, open: { sport: 'tennis', id: p.matchId } })),
      chips: ['Come scegliete i consigliati?'] };
  }
  if (players.length) {
    const { m, side } = players[0];
    const me = m[side], op = m[side === 'a' ? 'b' : 'a'];
    const pm = m.p == null ? null : side === 'a' ? m.p : 1 - m.p;
    const text = players.length === 1 || players.every((x) => x.m.id === m.id)
      ? [`${me.n}${me.seed ? ` (testa di serie ${me.seed})` : ''} contro ${op.n}, ${m.tname} (${SURF[m.surface] || m.surface}), ${itRound(m.r).toLowerCase()}.`,
        m.state === 'pre' ? (pm != null ? `Probabilità di vittoria ${pct(pm)} (quota minima ${n2(minOdds(pm))}). Elo sulla superficie: ${me.elo ?? '—'} contro ${op.elo ?? '—'}.` : 'Formato speciale: niente probabilità.') : tennisLine(m).sub]
      : ['Ho trovato più giocatori con questo nome:'];
    return { text, items: players.slice(0, 6).map((x) => tennisLine(x.m)), chips: [] };
  }
  if (has(q, /favorit|sicur|vinc|probabil/)) {
    const rows = ms.filter((m) => m.state === 'pre' && m.p != null).map((m) => [m, Math.max(m.p, 1 - m.p)]).sort((a, b) => b[1] - a[1]).slice(0, 8);
    if (!rows.length) return { text: ['Nessuna partita da giocare con probabilità in questo giorno.'], items: [], chips: [] };
    return { text: ['Favoriti del giorno, dai più netti. Probabilità alta non vuol dire valore: confronta la quota con la quota minima.'],
      items: rows.map(([m, p]) => ({ ...tennisLine(m), label: `${m.p >= 0.5 ? m.a.sn : m.b.sn} vince · ${pct(p)}`, sub: `contro ${m.p >= 0.5 ? m.b.sn : m.a.sn} · ${m.tname} · ore ${time(m.d)} · quota minima ${n2(minOdds(p))}` })),
      chips: [] };
  }
  if (tourns.length) {
    const sel = ms.filter((m) => tourns.some((t) => t.name === m.tname));
    return { text: [`${sel.length} partite (orari indicativi: nel tennis molte partite sono «a seguire»):`], items: sel.map(tennisLine), chips: [] };
  }
  if (has(q, GAMES)) {
    return { text: [`${ms.length} partite in ${day.tournaments.length} tabelloni. Orari indicativi.`], items: ms.slice(0, 20).map(tennisLine), chips: ['Favoriti di oggi'] };
  }
  const g = glossary(q, TENNIS_GLOSSARY); if (g) return g;
  return { text: ['Non ho trovato né un giocatore né un torneo con questo nome tra le partite del giorno. Prova con un esempio.'], items: [], chips: TENNIS_EXAMPLES };
}
