// Schermate NBA ed Eurolega con i dati reali: Home, Partite, Props, scheda giocatore (stessi dati, cartelle diverse).
import { h, clear, fill, toast } from './lib/dom.js';
import { itDetail } from './lib/livetext.js';
import { withWithout, MARKETS, GROUPS, SHORT, evaluate, value, rowsFor, COL, vsOpponent, VS_STATS, logWithout, logWith, roleVsOpp, series, ddGame, ddSummary } from './lib/calc.js';
import { logoUrl } from './lib/teams.js';
import { courtSpots } from './lib/court.js';
import { loadIndex, loadDay, loadGame, loadAllGames, currentSlate, shiftDay, dayLabel, dateLabel, tipTime, tipDay, statusIt, league } from './nba.js';
import { getLine, saveLine, resetLine } from './lines.js';

const pct = (x) => (x == null ? '—' : Math.round(x * 100) + '%');
const num = (x, d = 1) => (x == null ? '—' : Number(x).toLocaleString('it-IT', { minimumFractionDigits: d, maximumFractionDigits: d }));
const odds = (x) => (x == null ? '—' : Number(x).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const evTxt = (x) => (x == null ? '—' : (x >= 0 ? '+' : '') + num(x * 100, 1) + '%');
const initials = (name) => (name || '?').split(/\s+/).filter(Boolean).map((w) => w[0]).slice(0, 2).join('').toUpperCase();
const rateCls = (x) => (x == null ? 'r-n' : x >= 0.6 ? 'r-g' : x < 0.45 ? 'r-r' : 'r-n');

// Foto ufficiale (NBA.com dal codice; Eurolega: indirizzo della foto ufficiale); altrimenti, o se non si carica, le iniziali.
const photoUrl = (id) => (!id ? null : /^\d+$/.test(String(id)) ? `https://cdn.nba.com/headshots/nba/latest/260x190/${id}.png`
  : /^https:\/\/media-cdn\.(cortextech\.io|incrowdsports\.com)\//.test(String(id)) ? String(id) : null);
function avatar(name, color, size = 40, nbaId = null) {
  const box = h('div', { class: 'vw-av', 'aria-hidden': 'true', style: { width: size + 'px', height: size + 'px', background: color || '#1F2A37', fontSize: Math.round(size / 3) + 'px' } }, initials(name));
  const src = photoUrl(nbaId);
  if (src) {
    const img = h('img', { alt: '', decoding: 'async', referrerpolicy: 'no-referrer', src });
    img.addEventListener('load', () => { box.textContent = ''; box.append(img); box.classList.add('ph'); });
    img.addEventListener('error', () => img.remove());
  }
  return box;
}

// Logo della squadra (NBA.com; Eurolega: stemma ufficiale arrivato con i dati); se non si carica restano sigla e colore.
const LOGOS = {};
function rememberLogos(games) {
  for (const g of games || []) for (const s of ['home', 'away']) if (g[s]?.logo) (LOGOS[league()] ||= {})[g[s].abbr] = g[s].logo;
}
function teamLogo(abbr, color, size = 36) {
  const box = h('div', { class: 'vw-av tl', 'aria-hidden': 'true', style: { width: size + 'px', height: size + 'px', background: color || '#1F2A37', fontSize: Math.round(size / 3.2) + 'px' } }, abbr || '?');
  const url = league() === 'nba' ? logoUrl(abbr) : LOGOS[league()]?.[abbr] || null;
  if (url) {
    const img = h('img', { alt: '', decoding: 'async', referrerpolicy: 'no-referrer', src: url });
    img.addEventListener('load', () => { box.textContent = ''; box.append(img); box.classList.add('lg'); });
    img.addEventListener('error', () => img.remove());
  }
  return box;
}

function teamColors(day) {
  const c = {};
  for (const g of day?.games || []) for (const s of ['home', 'away']) c[g[s].abbr] = g[s].color;
  return c;
}

export function dateBar(ctx) {
  const d = ctx.state.date;
  const label = d === currentSlate() ? `${dayLabel(d)} · Stanotte` : dayLabel(d);
  return h('div', { class: 'vw-date', role: 'group', 'aria-label': 'Giornata' },
    h('button', { 'aria-label': 'Giorno precedente', onclick: () => ctx.setDate(shiftDay(d, -1)) }, '‹'),
    h('span', {}, label),
    h('button', { 'aria-label': 'Giorno successivo', onclick: () => ctx.setDate(shiftDay(d, 1)) }, '›'));
}

function loading(box) { fill(box, h('div', { class: 'vw-msg' }, h('div', { class: 'sp-spinner', style: { margin: '0 auto' } }))); }
function message(box, text) { fill(box, h('div', { class: 'sp-card vw-msg' }, text)); }

async function withDay(box, ctx, fn) {
  loading(box);
  try {
    const day = await loadDay(ctx.state.date);
    if (!day || !(day.games || []).length) return message(box, `Nessuna partita ${league() === 'nba' ? 'NBA' : 'di Eurolega'} in questa giornata, oppure i dati non sono ancora pronti.`);
    rememberLogos(day.games);
    await fn(day);
  } catch (e) {
    console.error(e);
    message(box, 'Non riesco a leggere i dati. Controlla la connessione e riprova.');
  }
}

// ── Home ─────────────────────────────────────────────────────
export function renderHome(box, ctx) {
  withDay(box, ctx, (day) => {
    const colors = teamColors(day);
    const picks = day.picks || [];
    const el = day.league === 'euroleague';
    fill(box, 
      el ? null : h('div', { class: 'vw-h2' }, h('h2', {}, 'Giocate consigliate'), h('span', {}, picks.length ? `${picks.length} · 1 per giocatore` : '')),
      el ? h('div', { class: 'sp-card vw-msg vw-el-note' }, 'Eurolega: i siti di riferimento non pubblicano le linee dei giocatori, quindi niente ★. Le probabilità sono tarate sulle partite passate dell’Eurolega: guarda le sicure e i matchup, poi confronta con la quota del tuo sito.') :
      picks.length ? picks.map((p) => h('button', { class: 'sp-card vw-pick', onclick: () => ctx.openPlayer(p.gameId, p.playerId, p.market) },
        avatar(p.name, colors[p.team], 46, p.nbaId),
        h('div', { style: { flex: '1', minWidth: '0', display: 'flex', flexDirection: 'column', gap: '3px' } },
          h('div', { class: 'nm' }, p.name, ' ', h('span', { class: 'vw-star' }, '★')),
          h('div', { class: 'mk' }, `${p.side === 'under' ? 'Under' : 'Over'} ${num(p.line)} ${MARKETS[p.market][1]}`),
          h('div', { class: 'sub' }, `${p.team} vs ${p.opp} · quota min ${odds(p.minOdds)}`)),
        h('div', { style: { display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: '4px' } },
          h('span', { class: 'vw-prob' }, pct(p.p)), h('span', { class: 'sub' }, p.ev != null ? 'EV ' + evTxt(p.ev) : 'senza linea DK'))))
        : h('div', { class: 'sp-card vw-msg' }, 'Oggi nessuna giocata supera tutti i controlli. Meglio nessun suggerimento che uno sbagliato.'),
      safeSection(day, colors, ctx),
      bestMatchups(day, colors, ctx),
      h('div', { class: 'vw-h2' }, h('h2', {}, 'Assenze da tenere d’occhio')),
      (day.absences || []).length ? day.absences.slice(0, 12).map((a) => {
        const st = statusIt(a.status) || { label: a.status, cls: 'doubt' };
        return h('div', { class: 'sp-card vw-abs' }, h('span', { class: `vw-tag ${st.cls}` }, st.label.toUpperCase()),
          h('div', { style: { flex: '1', minWidth: '0' } }, h('div', { class: 'nm' }, `${a.name} · ${a.team}`),
            h('div', { class: 'sub' }, `${num(a.ppg)} punti · ${num(a.mpg, 0)} min a partita${a.detail ? ' · ' + a.detail : ''}${a.returnDate ? ' · rientro previsto ' + dateLabel(a.returnDate.slice(0, 10)) : ''}`)));
      }) : h('div', { class: 'sp-card vw-msg' }, 'Nessuna assenza importante segnalata.'));
  });
}

// Matchup migliori della serata: i ruoli che l'avversario concede di più (tutte le partite)
function bestMatchups(day, colors, ctx) {
  const all = (day.games || []).filter((g) => g.state !== 'post').flatMap((g) => (g.matchups || []).map((x) => ({ x, gid: g.id })))
    .sort((a, b) => b.x.diffPct - a.x.diffPct).slice(0, 8);
  if (!all.length) return null;
  return [h('div', { class: 'vw-h2' }, h('h2', {}, 'Matchup migliori'), h('span', {}, 'ruolo concesso di più dall’avversario')),
    h('div', { class: 'sp-card mt-card mt-home' }, all.map(({ x, gid }) => matchupRow(x, ctx, gid, colors)))];
}

// NBA sicure: linee basse che nel test sul passato hanno vinto circa 9 volte su 10.
// Rendono solo se il sito paga almeno la quota minima (di solito vanno bene come pezzi di schedina).
function safeSection(day, colors, ctx) {
  const safe = day.safe || [];
  if (!safe.length) return null;
  return [h('div', { class: 'vw-h2' }, h('h2', {}, `${day.league === 'euroleague' ? 'Eurolega' : 'NBA'} sicure`), h('span', {}, `${safe.length} · ~9 su 10 nel test`)),
    h('div', { class: 'sp-card vw-msg vw-safe-note' }, 'Linee basse che nel test sul passato hanno vinto circa 9 volte su 10. Giocale solo se il tuo sito paga almeno la quota minima: sotto quella si perde anche vincendo spesso.'),
    safe.map((p) => h('button', { class: 'sp-card vw-pick vw-safe', onclick: () => ctx.openPlayer(p.gameId, p.playerId, p.market) },
      avatar(p.name, colors[p.team], 46, p.nbaId),
      h('div', { style: { flex: '1', minWidth: '0', display: 'flex', flexDirection: 'column', gap: '3px' } },
        h('div', { class: 'nm' }, p.name, ' ', h('span', { class: 'vw-safe-tag' }, '✓')),
        h('div', { class: 'mk' }, `Over ${num(p.line)} ${MARKETS[p.market][1]}`),
        h('div', { class: 'sub' }, `${p.team} vs ${p.opp} · quota min ${odds(p.minOdds)}`)),
      h('span', { class: 'vw-prob' }, pct(p.p))))];
}

// ── Partite ──────────────────────────────────────────────────
export function renderGames(box, ctx) {
  withDay(box, ctx, (day) => {
    const stars = {};
    for (const p of day.picks || []) stars[p.gameId] = (stars[p.gameId] || 0) + 1;
    fill(box, day.games.map((g) => {
      const live = g.state === 'in', done = g.state === 'post';
      const mid = live || done ? `${g.away.score ?? 0} – ${g.home.score ?? 0}` : tipTime(g.date);
      const sub = live ? 'IN CORSO · ' + itDetail(g.detail) : done ? 'Finale' : tipDay(g.date);
      return h('div', { class: 'sp-card vw-game' },
        h('button', { class: 'vw-game-head', onclick: () => ctx.openProps(g.id), 'aria-label': `${g.away.short || g.away.abbr} contro ${g.home.short || g.home.abbr}: giocatori` },
          h('div', { class: 'vw-teams' },
            h('div', { class: 'vw-team' }, teamLogo(g.away.abbr, g.away.color, 38), g.away.short || g.away.abbr),
            h('div', { class: 'vw-score' }, h('b', {}, mid), h('span', { class: live ? 'live' : '' }, sub)),
            h('div', { class: 'vw-team r' }, g.home.short || g.home.abbr, teamLogo(g.home.abbr, g.home.color, 38))),
          h('div', { style: { display: 'flex', gap: '6px', flexWrap: 'wrap' } },
            g.away.b2b ? h('span', { class: 'vw-tag b2b' }, `${g.away.abbr} 2ª sera di fila`) : null,
            g.home.b2b ? h('span', { class: 'vw-tag b2b' }, `${g.home.abbr} 2ª sera di fila`) : null,
            stars[g.id] ? h('span', { class: 'vw-tag', style: { color: 'var(--over)', background: 'rgba(61,255,154,0.12)' } }, `★ ${stars[g.id]} Over consigliati`) : null)),
        h('div', { class: 'bk-btns' },
          g.home.five?.five?.length || g.away.five?.five?.length ? fiveToggle(g, ctx) : null,
          g.paceInfo || g.roleD || (g.matchups || []).length ? matchToggle(g, ctx) : null),
        g.state === 'pre' && g.league !== 'euroleague' ? teamMarkets(g, ctx) : null);
    }), h('p', { class: 'vw-msg', style: { padding: '4px 8px', fontSize: '12px' } }, 'Tocca una partita per vedere i giocatori.'));
  });
}

// ── Quintetti sul campo da basket ──
// metà campo (canestro in alto); l'altra è la stessa specchiata. Attributi diretti: niente stili da ereditare
const HALF = (flip) => {
  const y = (v) => (flip ? 188 - v : v);
  const sw = (dir) => (flip ? 1 - dir : dir);
  const L = 'fill="none" stroke="rgba(255,255,255,0.55)" stroke-width="0.6" vector-effect="non-scaling-stroke"';
  return `<rect x="34" y="${flip ? 149 : 1}" width="32" height="38" fill="rgba(0,229,255,0.12)" stroke="rgba(255,255,255,0.55)" stroke-width="0.6" vector-effect="non-scaling-stroke"/>
  <circle cx="50" cy="${y(39)}" r="12" ${L}/>
  <path d="M6 ${y(1)} V${y(28)} A47.5 47.5 0 0 ${sw(0)} 94 ${y(28)} V${y(1)}" ${L}/>
  <path d="M42 ${y(10.5)} A8 8 0 0 ${sw(0)} 58 ${y(10.5)}" ${L}/>
  <line x1="44" y1="${y(8)}" x2="56" y2="${y(8)}" stroke="#ff8a3d" stroke-width="1.4" vector-effect="non-scaling-stroke"/>
  <circle cx="50" cy="${y(10.5)}" r="1.6" fill="none" stroke="#ff8a3d" stroke-width="1.4" vector-effect="non-scaling-stroke"/>`;
};
const COURT_SVG = `<svg viewBox="0 0 100 188" preserveAspectRatio="none" aria-hidden="true">
  <rect x="1" y="1" width="98" height="186" rx="1.5" fill="none" stroke="rgba(255,255,255,0.55)" stroke-width="0.6" vector-effect="non-scaling-stroke"/>
  <line x1="1" y1="94" x2="99" y2="94" stroke="rgba(255,255,255,0.55)" stroke-width="0.6" vector-effect="non-scaling-stroke"/>
  <circle cx="50" cy="94" r="12" fill="none" stroke="rgba(255,255,255,0.55)" stroke-width="0.6" vector-effect="non-scaling-stroke"/>
  ${HALF(false)}${HALF(true)}</svg>`;

function courtCard(g, ctx, onPick) {
  const court = h('div', { class: 'bk-court', role: 'img', 'aria-label': `Quintetti probabili ${g.away.abbr} e ${g.home.abbr}` }, h('div', { class: 'bk-lines', html: COURT_SVG }));
  for (const side of ['away', 'home']) {
    const t = g[side];
    for (const p of courtSpots(t.five?.five || [], side)) {
      const st = p.status && p.status !== 'Active' ? statusIt(p.status) : null;
      const tok = h('button', { class: `bk-pl ${side}`, 'data-pid': String(p.id), style: { left: p.x + '%', top: (p.y / 188 * 100) + '%' },
        'aria-label': `${p.name}, ${t.abbr}${p.pos ? ', ' + p.pos : ''}: statistiche`, onclick: () => (onPick ? onPick(p) : ctx.openPlayer(g.id, p.id, 'pts')) },
        h('span', { class: 'bk-face', style: { borderColor: t.color || '#3a4656' } }, avatar(p.name, t.color, 40, p.nbaId),
          p.no ? h('i', { style: { background: t.color || '#1F2A37' } }, p.no) : null),
        h('span', { class: 'bk-nm' }, p.name.split(' ').slice(-1)[0]),
        st ? h('span', { class: `vw-tag ${st.cls} bk-st` }, st.label) : null);
      court.append(tok);
    }
  }
  const n = Math.max(g.home.five?.n || 0, g.away.five?.n || 0);
  return h('div', { class: 'bk-wrap' },
    h('div', { class: 'bk-teams' }, h('span', {}, teamLogo(g.away.abbr, g.away.color, 22), `${g.away.short || g.away.abbr} · attacca in alto`),
      h('span', {}, teamLogo(g.home.abbr, g.home.color, 22), `${g.home.short || g.home.abbr} · attacca in basso`)),
    court,
    h('p', { class: 'vw-tm-note' }, `Quintetti probabili: i più presenti da titolari nelle ultime ${n || 5} partite, senza chi stasera è fuori. Il quintetto ufficiale si conosce poco prima della palla a due. Tocca un giocatore per le sue statistiche.`));
}

function fiveToggle(g, ctx) {
  const open = !!ctx.state.openFive?.[g.id];
  const box = h('div', { class: 'bk-box' });
  const btn = h('button', { class: 'vw-chip bk-btn', 'aria-expanded': String(open), 'aria-pressed': String(open),
    onclick: () => {
      const st = (ctx.state.openFive ||= {});
      st[g.id] = !st[g.id];
      btn.setAttribute('aria-expanded', String(st[g.id])); btn.setAttribute('aria-pressed', String(st[g.id]));
      fill(box, st[g.id] ? courtCard(g, ctx, pick) : null);
    } }, '🏀 Quintetti');
  const pick = (p) => { ctx.state.props.scrollTo = p.id; ctx.state.props.search = ''; ctx.openProps(g.id); };
  if (open) box.append(courtCard(g, ctx, pick));
  return h('div', { class: 'bk-sec' }, btn, box);
}

// ── Ritmo e matchup ──
function matchToggle(g, ctx) {
  const open = !!ctx.state.openMatch?.[g.id];
  const box = h('div', { class: 'bk-box' });
  const btn = h('button', { class: 'vw-chip mt-btn', 'aria-expanded': String(open), 'aria-pressed': String(open),
    onclick: () => {
      const st = (ctx.state.openMatch ||= {});
      st[g.id] = !st[g.id];
      btn.setAttribute('aria-expanded', String(st[g.id])); btn.setAttribute('aria-pressed', String(st[g.id]));
      fill(box, st[g.id] ? matchCard(g, ctx) : null);
    } }, '⚡ Ritmo e matchup');
  if (open) box.append(matchCard(g, ctx));
  return h('div', { class: 'bk-sec' }, btn, box);
}

const ROLE_ROWS = [['G', 'Guardie'], ['F', 'Ali'], ['C', 'Centri']];
const MATCH_COLS = [['pts', 'Punti'], ['reb', 'Rimb.'], ['ast', 'Assist'], ['tpm', 'Triple']];
const rankCls = (r) => (r >= 20 ? 'good' : r <= 10 ? 'bad' : '');

function matchupRow(x, ctx, gameId, colors) {
  return h('button', { class: 'mt-row', onclick: () => ctx.openPlayer(gameId, x.playerId, x.market) },
    avatar(x.name, colors?.[x.team], 34, x.nbaId),
    h('span', { class: 'mt-who' }, h('b', {}, x.name), h('small', {}, `${x.team} · ${roleName(x.role, true)} contro ${x.opp}`)),
    h('span', { class: 'mt-what' }, h('b', {}, `${SHORT[x.market] || MARKETS[x.market][1]} +${num(x.diffPct, 0)}%`),
      h('small', {}, `${x.opp} concede ${num(x.perGame)}`), h('small', {}, `media ${num(x.leaguePerGame)} · ${x.rank}ª`)));
}

function matchCard(g, ctx) {
  const pi = g.paceInfo;
  const pace = pi ? h('div', { class: 'mt-pace' },
    [['away', g.away], ['home', g.home]].map(([k, t]) => h('div', {},
      h('small', {}, t.abbr), h('b', {}, num(pi[k].pace)), h('span', {}, `possessi · ${pi[k].rank}ª più veloce`))),
    h('div', { class: 'mt-exp' }, h('small', {}, 'Partita prevista'), h('b', {}, num(pi.expected)),
      h('span', {}, `${pi.expected >= pi.league ? '+' : ''}${num(pi.expected - pi.league)} sulla media (${num(pi.league)})`))) : null;
  const table = (def, att) => {
    const d = g.roleD?.[def.id];
    if (!d) return null;
    return h('div', { class: 'mt-tab' },
      h('div', { class: 'mt-cap' }, `Cosa concede ${def.abbr} ai ruoli di ${att.abbr}`),
      h('div', { class: 'mt-grid' },
        h('span', {}), MATCH_COLS.map(([, l]) => h('small', {}, l)),
        ROLE_ROWS.map(([r, l]) => [h('small', { class: 'mt-role' }, l),
          MATCH_COLS.map(([k]) => {
            const c = d[r]?.[k];
            return c ? h('span', { class: `mt-cell ${rankCls(c.rank)}`, title: `media lega ${num(c.lg)}` }, h('b', {}, num(c.v)), h('i', {}, `${c.rank}ª`)) : h('span', {}, '—');
          })])));
  };
  const ms = g.matchups || [];
  return h('div', { class: 'mt-card' }, pace,
    ms.length ? [h('div', { class: 'mt-cap' }, 'Matchup migliori'), ms.map((x) => matchupRow(x, ctx, g.id, { [g.home.abbr]: g.home.color, [g.away.abbr]: g.away.color }))]
      : h('div', { class: 'mt-cap' }, 'Nessun matchup nettamente favorevole stasera.'),
    table(g.home, g.away), table(g.away, g.home),
    h('p', { class: 'vw-tm-note' }, 'Possessi a partita in questa stagione. Concesso = media a partita a giocatori di quel ruolo; posizione 1–30: 30 = la squadra che concede di più (verde, matchup favorevole), 1 = la più dura (rosso).'));
}

const fold = (s) => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

// Giocatore trovato in tutta la lega: medie della stagione, ultime partite, prossima partita
function leagueCard(x, ctx) {
  const n1 = (v) => num(v);
  return h('div', { class: 'sp-card lg-card' },
    h('div', { class: 'lg-top' }, avatar(x.name, null, 46, x.nbaId),
      h('div', { style: { flex: '1', minWidth: '0' } }, h('div', { class: 'nm' }, x.name),
        h('div', { class: 'sub' }, `${x.team} · ${x.gp} partite · ${n1(x.min)} min`)),
      teamLogo(x.team, null, 30)),
    h('div', { class: 'lg-avg' }, [['Punti', x.pts], ['Rimbalzi', x.reb], ['Assist', x.ast], ['Triple', x.tpm]].map(([l, v]) => h('div', {}, h('b', {}, n1(v)), h('small', {}, l)))),
    x.last?.length ? h('div', { class: 'lg-last' }, h('small', {}, 'Ultime partite'),
      x.last.map((r) => h('span', {}, `${dateLabel(r[0]).replace(/^\S+ /, '')} vs ${r[1]}: ${r[2]} pt · ${r[3]} rb · ${r[4]} as`))) : null,
    x.next ? h('button', { class: 'sp-btn block', onclick: () => ctx.openPlayerOn(x.next.date, x.next.gameId, x.id, 'pts') },
      `Gioca ${dayLabel(x.next.date)} contro ${x.next.opp} · apri la scheda`) : h('div', { class: 'pl-fails' }, 'Nessuna partita nelle giornate già preparate.'));
}

// Con e senza i compagni (stagione in corso)
function mateSection(g, p, mk, line) {
  const rows = withWithout(p, mk, line, g.presence?.[p.teamId]).filter((r) => r.without.n > 0 && r.with.n > 0);
  if (!rows.length) return null;
  const cell = (x) => h('div', { class: 'ww-c' }, h('b', {}, num(x.avg)), h('small', {}, `Over ${x.over}/${x.n}`));
  const tag = (st) => (st === 'Out' ? h('span', { class: 'vw-tag out' }, 'Fuori stasera') : st && st !== 'Active' ? h('span', { class: 'vw-tag doubt' }, 'In dubbio') : null);
  return h('section', { class: 'sp-card pl-sec' },
    h('h2', {}, 'Con e senza i compagni'),
    h('div', { class: 'ww-row ww-head' }, h('span', {}), h('small', {}, 'Senza'), h('small', {}, 'Con')),
    rows.map((r) => h('div', { class: 'ww-row' }, h('span', { class: 'nm' }, r.name, ' ', tag(r.status)), cell(r.without), cell(r.with))),
    h('div', { class: 'pl-fails' }, `${MARKETS[mk][1]} di ${p.name} nelle partite di questa stagione in cui il compagno mancava o giocava; Over sulla linea ${num(line)}. Con poche partite è solo un indizio.`));
}

// Mercati di squadra della partita (solo prima dell'inizio): probabilità del mercato senza margine
function teamMarkets(g, ctx) {
  const b = g.team;
  if (!b || !(b.ml || b.spread || b.total)) {
    return h('p', { class: 'vw-tm-note' }, 'Vincente, handicap e totale: il mercato di riferimento non ha ancora pubblicato le quote di questa partita. Compaiono da sole appena escono (di solito il giorno della partita).');
  }
  const pct = (x) => `${Math.round(x * 100)}%`;
  const cell = (label, p, mo, onclick) => h('button', { class: 'vw-tm', onclick },
    h('span', { class: 'l' }, label), h('b', {}, pct(p)), h('small', {}, `min ${odds(mo)}`));
  const signed = (x) => (x > 0 ? '+' : '') + num(x);
  const row = (title, a, c) => h('div', { class: 'vw-tm-row' }, h('small', {}, title), a, c);
  return h('div', { class: 'vw-tm-box' },
    b.ml ? row('Vincente',
      cell(g.away.abbr, b.ml.p[1], b.ml.minOdds[1], () => ctx.openTeamBet(g, 'ml', 'away')),
      cell(g.home.abbr, b.ml.p[0], b.ml.minOdds[0], () => ctx.openTeamBet(g, 'ml', 'home'))) : null,
    b.spread ? row('Handicap',
      cell(`${g.away.abbr} ${signed(-b.spread.line)}`, b.spread.p[1], b.spread.minOdds[1], () => ctx.openTeamBet(g, 'spread', 'away')),
      cell(`${g.home.abbr} ${signed(b.spread.line)}`, b.spread.p[0], b.spread.minOdds[0], () => ctx.openTeamBet(g, 'spread', 'home'))) : null,
    b.total ? row('Totale punti',
      cell(`Over ${num(b.total.line)}`, b.total.p[0], b.total.minOdds[0], () => ctx.openTeamBet(g, 'total', 'over')),
      cell(`Under ${num(b.total.line)}`, b.total.p[1], b.total.minOdds[1], () => ctx.openTeamBet(g, 'total', 'under'))) : null,
    h('p', { class: 'vw-tm-note' }, 'Probabilità del mercato di riferimento senza margine: sulle partite passate nessun nostro modello le ha migliorate. Il valore lo trovi se il tuo sito paga più della quota minima.'));
}

// ── Props (il tabellone) ─────────────────────────────────────
export function renderProps(box, ctx) {
  const f = ctx.state.props;
  withDay(box, ctx, async (day) => {
    const games = await loadAllGames(ctx.state.date, day);
    const colors = teamColors(day);
    const draw = () => {
      const q = fold(f.search.trim());
      let rows = [];
      for (const g of games) {
        if (f.game !== 'all' && g.game.id !== f.game) continue;
        for (const p of g.players) {
          if (!p.markets[f.market]) continue;
          if (q && !fold(p.name).includes(q)) continue;
          rows.push({ g, p, m: p.markets[f.market] });
        }
      }
      if (f.onlyStar) rows = rows.filter((r) => r.p.bestStar === f.market);
      rows.sort((a, b) => (b.m.lineSource === 'dk') - (a.m.lineSource === 'dk') || (b.p.min || 0) - (a.p.min || 0));
      // ricerca in tutta la lega: chi non gioca in questa giornata
      const here = new Set(games.flatMap((g) => g.players.map((p) => p.id)));
      const league = q.length >= 3 && index ? index.filter((x) => !here.has(x.id) && fold(x.name).includes(q)).slice(0, 8) : [];
      const one = f.game !== 'all' ? games.find((x) => x.game.id === f.game) : null;
      fill(list, one && (one.game.home.five?.five?.length || one.game.away.five?.five?.length) ? h('div', { class: 'sp-card bk-props' }, courtCard(one.game, ctx, (pl) => goRow(pl, one))) : null,
        rows.length ? rows.slice(0, 120).map((r) => propRow(r, ctx, colors)) :
        h('div', { class: 'sp-card vw-msg' }, f.onlyStar ? 'Nessun Over suggerito su questo mercato.' : q.length >= 3 ? 'Nessun giocatore con questo nome in questa giornata.' : 'Nessun giocatore per questi filtri.'),
        league.length ? [h('div', { class: 'vw-h2' }, h('h2', {}, 'In tutta la lega'), h('span', {}, 'non giocano in questa giornata')), league.map((x) => leagueCard(x, ctx))] : null);
    };
    // dal campo da basket alla riga del giocatore (più in basso); se con questo mercato non c'è, la sua scheda
    const goRow = (pl, one) => {
      const el = list.querySelector(`.vw-prop[data-pid="${CSS.escape(String(pl.id))}"]`);
      if (!el) {
        const pp = one.players.find((x) => x.id === String(pl.id));
        if (!pp) return toast('Statistiche non disponibili per questo giocatore.');
        return ctx.openPlayer(one.game.id, pp.id, pp.markets[f.market] ? f.market : Object.keys(pp.markets)[0]);
      }
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      el.classList.remove('hl'); void el.offsetWidth; el.classList.add('hl');
    };
    const afterDraw = () => {
      if (!f.scrollTo) return;
      const pid = f.scrollTo; f.scrollTo = null;
      const one = games.find((x) => x.game.id === f.game);
      if (one) requestAnimationFrame(() => goRow({ id: pid }, one));
    };
    let index = null;
    loadIndex().then((x) => { index = x; if (f.search.trim().length >= 3) draw(); }).catch(() => {});
    const list = h('div', { style: { display: 'flex', flexDirection: 'column', gap: '10px' } });
    const groupMarkets = Object.keys(MARKETS).filter((k) => MARKETS[k][0] === f.group);
    fill(box, 
      h('div', { class: 'vw-filters' },
        h('select', { class: 'sp-input vw-sel', 'aria-label': 'Partita', onchange: (e) => { f.game = e.target.value; draw(); } },
          h('option', { value: 'all', selected: f.game === 'all' }, `Tutte le partite (${games.length})`),
          games.map((g) => h('option', { value: g.game.id, selected: f.game === g.game.id }, `${g.game.away.abbr} @ ${g.game.home.abbr}`))),
        h('div', { class: 'vw-row' }, GROUPS.map((gr) => h('button', { class: 'vw-chip', 'aria-pressed': String(f.group === gr),
          onclick: () => { f.group = gr; f.market = Object.keys(MARKETS).find((k) => MARKETS[k][0] === gr); ctx.rerender(); } }, gr))),
        h('div', { class: 'vw-row' }, groupMarkets.map((k) => h('button', { class: 'vw-chip sq', 'aria-pressed': String(f.market === k),
          onclick: () => { f.market = k; ctx.rerender(); } }, SHORT[k]))),
        h('div', { style: { display: 'flex', gap: '8px' } },
          h('input', { class: 'sp-input', type: 'search', placeholder: 'Cerca giocatore', value: f.search, 'aria-label': 'Cerca giocatore', style: { height: '44px' },
            oninput: (e) => { f.search = e.target.value; draw(); } }),
          h('button', { class: 'vw-chip', style: { height: '44px' }, 'aria-pressed': String(f.onlyStar), onclick: () => { f.onlyStar = !f.onlyStar; ctx.rerender(); } },
            h('span', { class: 'vw-star' }, '★'), ' Solo suggeriti'))),
      list);
    draw();
    afterDraw();
  });
}

function propRow({ g, p, m }, ctx, colors) {
  const mk = ctx.state.props.market;
  const saved = getLine(ctx.state.date, p.id, mk);
  let line = saved?.line ?? m.line;
  const body = h('div', { style: { display: 'contents' } });
  const card = h('div', { class: 'sp-card vw-prop', 'data-pid': String(p.id) });
  const paint = () => {
    const r = evaluate(p, mk, line, { overOdds: saved?.over || null });
    const over = r.p >= 0.5;
    // la stella è la stessa ovunque: quella del server sulla sua linea; se l'utente
    // sposta la linea resta solo se l'Over supera ancora tutti i controlli
    const underStar = p.bestStar === mk && p.bestSide === 'under' && line === m.line;
    const star = underStar || (p.bestStar === mk && p.bestSide !== 'under' && (line === m.line || r.star));
    card.classList.toggle('star', !!star);
    const st = statusIt(p.status);
    fill(body, 
      h('button', { class: 'top', onclick: () => ctx.openPlayer(g.game.id, p.id, mk) },
        avatar(p.name, colors[p.team], 40, p.nbaId),
        h('div', { style: { flex: '1', minWidth: '0' } },
          h('div', { style: { fontSize: '14px', fontWeight: '600', color: 'var(--text-hi)' } }, p.name, star ? h('span', { class: 'vw-star' }, underStar ? ' ★ Under' : ' ★') : null),
          h('div', { style: { fontSize: '11px', color: 'var(--muted-2)' } }, `${p.team} ${p.home ? 'vs' : '@'} ${p.opp} · ${p.role || p.pos || ''} · ${num(p.min)} min`,
            st ? h('span', { class: `vw-tag ${st.cls}`, style: { marginLeft: '6px' } }, st.label) : null)),
        h('span', { class: `vw-side ${over ? 'o' : 'u'}` }, `${over ? 'Over' : 'Under'} ${pct(over ? r.p : 1 - r.p)}`)),
      h('div', { class: 'vw-mid' },
        h('div', { class: 'vw-proj' }, h('small', {}, 'Proiezione'), h('b', {}, num(m.projection))),
        h('div', { class: 'vw-step' },
          h('button', { 'aria-label': 'Linea meno mezzo punto', onclick: () => { line = Math.max(0, line - 0.5); store(); } }, '−'),
          h('span', {}, num(line)),
          h('button', { 'aria-label': 'Linea più mezzo punto', onclick: () => { line += 0.5; store(); } }, '+')),
        h('div', { class: 'vw-dk' }, m.dk ? [`DK ${num(m.dk.line)}`, h('br'), `O ${odds(m.dk.over)} · U ${odds(m.dk.under)}`] : 'Linea stimata')),
      h('div', { class: 'vw-chips' },
        chip('L5', r.rates.L5), chip('L10', r.rates.L10), chip('Stag', r.rates.season), chip(`vs ${p.opp} (${r.h2hGames})`, r.rates.h2h),
        h('div', { class: `vw-rate ${m.dvp ? (m.dvp.rank >= 18 ? 'r-g' : m.dvp.rank <= 12 ? 'r-r' : 'r-n') : 'r-n'}` }, h('small', {}, 'DvP'), m.dvp ? m.dvp.rank + 'ª' : '—')));
  };
  const store = () => { saveLine(ctx.state.date, p.id, mk, { line }); paint(); };
  paint();
  card.append(body);
  return card;
}

// Contro l'avversario di stasera: medie in carriera contro quella squadra, confronto con la stagione, linea, ultimi incontri
function vsSection(p, mk, line) {
  const v = vsOpponent(p, mk, line);
  const head = h('h2', {}, `Contro ${p.opp}`, h('small', {}, v.n ? `${v.n} partite in carriera${v.thisSeason ? ` · ${v.thisSeason} in questa stagione` : ''}` : ''));
  if (!v.n) return h('section', { class: 'sp-card pl-sec vs-sec' }, head, h('div', { class: 'pl-fails' }, `${p.name} non ha mai giocato contro ${p.opp} nelle stagioni in archivio (dal ${league() === 'nba' ? '2021' : '2024'}).`));
  const diff = (a, b) => (a == null || b == null ? null : a - b);
  const sign = (d) => (d == null ? '' : `${d >= 0 ? '+' : '−'}${num(Math.abs(d))}`);
  const col = (d) => (d == null || Math.abs(d) < 0.05 ? 'var(--text-2)' : d > 0 ? 'var(--over)' : 'var(--under)');
  const mkd = diff(v.market.avg, v.market.seasonAvg);
  const rate = v.market.rate;
  return h('section', { class: 'sp-card pl-sec vs-sec' }, head,
    h('div', { class: 'vs-main' },
      h('div', {}, h('small', {}, `${MARKETS[mk][1]} contro ${p.opp}`), h('b', {}, num(v.market.avg)),
        h('span', { style: { color: col(mkd) } }, mkd == null ? '' : `${sign(mkd)} rispetto alla ${v.seasonLabel} (${num(v.market.seasonAvg)})`)),
      h('div', {}, h('small', {}, `Over ${num(line)}`), h('b', { style: { color: rate == null ? 'var(--text-2)' : rate >= 0.6 ? 'var(--over)' : rate <= 0.4 ? 'var(--under)' : 'var(--text-hi)' } },
        rate == null ? '—' : `${v.market.over} su ${v.market.n}`), h('span', {}, rate == null ? 'dato non disponibile' : `${pct(rate)} delle volte`))),
    h('div', { class: 'vs-grid' }, VS_STATS.map(([k, label]) => {
      const d = diff(v.avg[k], v.season[k]);
      return h('div', { class: 'vs-tile' }, h('small', {}, label), h('b', {}, num(v.avg[k])), h('span', { style: { color: col(d) } }, d == null ? '—' : `${sign(d)} vs ${v.seasonLabel}`));
    })),
    h('div', { class: 'vs-last' }, h('small', {}, 'Ultimi incontri'),
      v.last.map((x) => h('div', { class: 'vs-row' },
        h('span', {}, `${dateLabel(x.date)} · ${x.home ? 'in casa' : 'fuori'} · ${num(x.min, 0)} min`),
        h('span', { class: 'm' }, `${x.pts} pt · ${x.reb} rb · ${x.ast} as · ${x.tpm} tr`),
        h('b', { style: { color: x.v == null ? 'var(--muted)' : x.over ? 'var(--over)' : 'var(--under)' } }, x.v == null ? '—' : `${num(x.v)} ${x.over ? '✓' : '✗'}`)))),
    v.n < 5 ? h('div', { class: 'pl-fails' }, 'Poche partite contro questa squadra: è solo un indizio, la probabilità si basa su tutte le partite.') : null);
}

// Stesso ruolo contro l'avversario: cosa hanno fatto contro questa squadra i giocatori del suo ruolo, con la loro linea
// elenco giocatore per giocatore: chiuso, si apre con il pulsante (a fine stagione sarebbe lunghissimo)
let roleListOpen = false;
function roleList(rows, line) {
  const list = h('div', { class: 'vs-last rv-list', hidden: !roleListOpen },
    rows.map((x) => h('div', { class: 'vs-row rv-row' },
      h('span', {}, h('b', { class: `rv-mine ${x.overMine ? 'over' : 'under'}`, title: `Sulla tua linea ${num(line)}` }, x.overMine ? '✓' : '✗'), ' ',
        h('b', { class: 'nm' }, x.name), ` ${x.team} · ${dateLabel(x.date)}`),
      h('span', { class: 'm' }, x.line == null ? `fatto ${num(x.v)} · linea non disponibile` : `linea ${num(x.line)} · fatto ${num(x.v)}`),
      h('b', { class: `rv-res ${x.result || ''}` }, x.result === 'over' ? 'OVER' : x.result === 'under' ? 'UNDER' : x.result === 'push' ? 'PARI' : '—'))));
  const label = () => (roleListOpen ? 'Nascondi l’elenco' : `Vedi giocatore per giocatore (${rows.length})`);
  const btn = h('button', { class: 'rv-toggle', 'aria-expanded': String(roleListOpen),
    onclick: () => {
      roleListOpen = !roleListOpen;
      list.hidden = !roleListOpen;
      btn.setAttribute('aria-expanded', String(roleListOpen));
      btn.firstChild.textContent = label();
    } }, label(), h('i', { 'aria-hidden': 'true' }, '▾'));
  return [btn, list];
}

function roleSection(g, p, mk, line) {
  const rows = g.vsRole?.[p.teamId]?.[p.role];
  if (!rows) return null;
  const r = roleVsOpp(rows, mk, line, p.id);
  const who = roleName(p.role);
  const head = h('h2', {}, `${who[0].toUpperCase()}${who.slice(1)} contro ${p.opp}`, h('small', {}, 'questa stagione'));
  if (!r.n) return h('section', { class: 'sp-card pl-sec rv-sec' }, head, h('div', { class: 'pl-fails' }, `Nessun dato su questo mercato per le ${who} che hanno affrontato ${p.opp}.`));
  const mkName = MARKETS[mk][1].toLowerCase();
  return h('section', { class: 'sp-card pl-sec rv-sec' }, head,
    h('div', { class: `rv-big ${r.rate >= 0.6 ? 'good' : r.rate < 0.4 ? 'bad' : ''}` },
      h('b', {}, `${r.hitters} su ${r.n}`),
      h('span', {}, `${who} che contro ${p.opp} hanno fatto Over ${num(line)} ${mkName}: ${pct(r.rate)}`),
      h('small', {}, `${r.games} partite di ${p.opp} in questa stagione · media ${num(r.avg)} ${mkName}`)),
    h('div', { class: 'vs-main' },
      h('div', {}, h('small', {}, 'Over sulla loro linea'), h('b', {}, r.withLine ? `${r.overTheirs} su ${r.withLine}` : '—'),
        h('span', {}, r.withLine ? `${pct(r.overTheirs / r.withLine)} delle volte` : 'linee non disponibili')),
      h('div', {}, h('small', {}, `Sulla linea ${num(line)} di ${p.name.split(' ').slice(-1)[0]}`), h('b', {}, `${r.overMine} su ${r.n}`),
        h('span', {}, `media ${num(r.avg)} ${mkName}`))),
    roleList(r.rows, line),
    h('div', { class: 'pl-fails' }, `${MARKETS[mk][1]}: ${who} avversarie (con almeno 10 minuti) in tutte le partite di ${p.opp} di questa stagione. ✓ = Over sulla linea che hai scelto.${league() === 'nba' ? ' Linea = linea di riferimento DraftKings di quella partita.' : ''} Ruoli come li indica ${league() === 'nba' ? 'ESPN' : 'l’Eurolega'}: guardie, ali, centri.`));
}

function chip(label, v) {
  return h('div', { class: `vw-rate ${rateCls(v)}` }, h('small', {}, label), pct(v));
}

// ── Scheda giocatore ─────────────────────────────────────────
export function renderPlayer(box, ctx) {
  const st = ctx.state.player;
  loading(box);
  loadGame(ctx.state.date, st.gameId).then((g) => {
    const p = g?.players.find((x) => x.id === st.playerId);
    if (!p) return message(box, 'Giocatore non trovato in questa partita.');
    if (!p.markets[st.market]) st.market = Object.keys(p.markets)[0];
    const color = (g.game.home.id === p.teamId ? g.game.home : g.game.away).color;
    drawPlayer(box, ctx, g, p, color);
  }).catch((e) => { console.error(e); message(box, 'Non riesco a leggere i dati del giocatore.'); });
}

// Doppia doppia / tripla doppia: quante volte e con quali statistiche (ultime 5/10/20/50, stagione, testa a testa)
const DD_SAMPLES = [['L5', 'L5'], ['L10', 'L10'], ['L20', 'L20'], ['L50', 'L50'], ['season', 'Stagione'], ['H2H', 'H2H']];
function ddSection(p, st, redraw) {
  const kind = st.ddKind || 'dd';
  const sample = st.ddSample || 'L10';
  const sum = ddSummary(p.log, p.h2hLog);
  const name = kind === 'dd' ? 'Doppia doppia' : 'Tripla doppia';
  const cur = sum[kind][sample];
  const rows = sum.rows[sample];
  return h('section', { class: 'sp-card pl-sec dd-sec' },
    h('h2', {}, 'Doppia doppia e tripla doppia', h('small', {}, 'punti, rimbalzi, assist, rubate, stoppate')),
    h('div', { class: 'vw-row', role: 'group', 'aria-label': 'Tipo' }, [['dd', 'Doppia doppia (DD)'], ['td', 'Tripla doppia (TD)']].map(([k, l]) =>
      h('button', { class: 'vw-chip sq', 'aria-pressed': String(kind === k), onclick: () => { st.ddKind = k; redraw(); } }, l))),
    h('div', { class: 'vw-chips' }, DD_SAMPLES.map(([k, l]) => {
      const c = sum[kind][k];
      return h('button', { class: `vw-rate dd-chip ${c.rate == null ? 'r-n' : c.rate >= 0.6 ? 'r-g' : c.rate < 0.4 ? 'r-r' : 'r-n'}`, 'aria-pressed': String(sample === k),
        onclick: () => { st.ddSample = k; redraw(); } }, h('small', {}, k === 'H2H' ? `H2H (${c.n})` : l), c.n ? pct(c.rate) : '—');
    })),
    h('div', { class: `rv-big ${cur.rate >= 0.6 ? 'good' : cur.rate != null && cur.rate < 0.4 ? 'bad' : ''}` },
      h('b', {}, cur.n ? `${cur.w} su ${cur.n}` : '—'),
      h('span', {}, cur.n ? `${name}: ${pct(cur.rate)} delle partite (${DD_SAMPLES.find(([k]) => k === sample)[1]}${sample === 'H2H' ? ' contro ' + p.opp : ''})` : `Nessuna partita ${sample === 'H2H' ? 'contro ' + p.opp : ''} in archivio.`),
      cur.n && cur.rate > 0 ? h('small', {}, `Quota minima per giocare "${kind.toUpperCase()} sì" su questa frequenza: ${odds(1 / cur.rate)}. È una frequenza, non un modello tarato.`) : null),
    h('div', { class: 'vs-last dd-list' }, rows.map((r) => {
      const x = ddGame(r);
      const yes = x[kind];
      const top = x.tens.length ? x.tens : [];
      return h('div', { class: 'vs-row dd-row' },
        h('span', {}, h('b', { class: `rv-mine ${yes ? 'over' : 'under'}` }, yes ? `${kind.toUpperCase()} sì` : 'no'), ` ${dateLabel(r[COL.date])} ${r[COL.home] ? 'vs' : '@'} ${r[COL.opp]}`),
        h('span', { class: 'dd-what' }, top.length ? top.map((t) => `${num(t.v, 0)} ${t.l}`).join(' · ')
          : `${num(r[COL.pts] || 0, 0)} pt · ${num(r[COL.reb] || 0, 0)} rimb · ${num(r[COL.ast] || 0, 0)} ast`));
    })),
    h('div', { class: 'pl-fails' }, 'DD = almeno 10 in due statistiche; TD = almeno 10 in tre (tra punti, rimbalzi, assist, rubate, stoppate). Accanto a ogni partita: le statistiche in doppia cifra.'));
}

function drawPlayer(box, ctx, g, p, color) {
  const st = ctx.state.player;
  const mk = st.market;
  const m = p.markets[mk];
  const saved = getLine(ctx.state.date, p.id, mk) || {};
  const ui = { line: saved.line ?? m.line, over: saved.over ?? null, under: saved.under ?? null, filter: st.filter || 'all', sample: st.sample || 'L10', without: st.without || '', mateMode: st.mateMode || 'without' };
  const status = statusIt(p.status);
  const group = st.alt ? 'Altro' : MARKETS[mk][0];
  const out = h('div', { style: { display: 'flex', flexDirection: 'column', gap: '14px' } });
  // gruppi di mercati + "Altro" (doppia doppia / tripla doppia: si/no, non una linea)
  const groupRow = () => h('div', { class: 'vw-row' }, [...GROUPS, 'Altro'].map((gr) => h('button', { class: 'vw-chip', 'aria-pressed': String(group === gr),
    onclick: () => {
      st.alt = gr === 'Altro';
      if (!st.alt) st.market = Object.keys(MARKETS).find((k) => MARKETS[k][0] === gr && p.markets[k]) || st.market;
      drawPlayer(box, ctx, g, p, color);
    } }, gr)));
  if (st.alt) {
    fill(box, h('div', { style: { display: 'flex', flexDirection: 'column', gap: '14px' } },
      h('div', { class: 'pl-head' },
        avatar(p.name, color, 84, p.nbaId),
        h('div', { style: { display: 'flex', flexDirection: 'column', gap: '4px', minWidth: '0' } },
          h('h1', {}, p.name),
          h('span', { class: 'sub pl-vs' }, `${p.team} ${p.home ? 'vs' : '@'} ${p.opp}`),
          h('span', { class: 'sub' }, `${roleName(p.role, true)} · ${tipDay(g.game.date)} ${tipTime(g.game.date)}`))),
      groupRow(), ddSection(p, st, () => drawPlayer(box, ctx, g, p, color))));
    return;
  }

  const lineInput = h('input', { class: 'sp-input', inputmode: 'decimal', 'aria-label': 'Linea', value: num(ui.line) });
  const maxLine = Math.max(50, Math.ceil(Math.max(...(series => series.length ? series : [0])(rowsFor(p.log, mk).map((r) => value(r, mk)).filter((v) => v != null))) + 10));
  const range = h('input', { class: 'pl-range', type: 'range', min: '0', max: String(maxLine), step: '0.5', value: String(ui.line), 'aria-label': 'Cursore della linea' });
  const overIn = h('input', { class: 'sp-input', inputmode: 'decimal', placeholder: m.dk ? odds(m.dk.over) : 'es. 1,85', value: ui.over ? odds(ui.over) : '', 'aria-label': 'Quota Over' });
  const underIn = h('input', { class: 'sp-input', inputmode: 'decimal', placeholder: m.dk ? odds(m.dk.under) : 'es. 1,95', value: ui.under ? odds(ui.under) : '', 'aria-label': 'Quota Under' });
  const live = h('div', { style: { display: 'flex', flexDirection: 'column', gap: '14px' } });
  const parse = (v) => { const x = parseFloat(String(v).replace(',', '.')); return Number.isFinite(x) ? x : null; };
  const setLine = (v, from) => {
    v = Math.max(0, Math.round(v * 2) / 2);
    ui.line = v;
    if (from !== 'input') lineInput.value = num(v);
    if (from !== 'range') range.value = String(v);
    persist(); paint();
  };
  const persist = () => saveLine(ctx.state.date, p.id, mk, { line: ui.line, over: ui.over, under: ui.under });
  lineInput.addEventListener('change', () => { const v = parse(lineInput.value); if (v != null) setLine(v, 'input'); else lineInput.value = num(ui.line); });
  range.addEventListener('input', () => setLine(parseFloat(range.value), 'range'));
  overIn.addEventListener('change', () => { ui.over = parse(overIn.value); if (ui.over != null && ui.over <= 1) { ui.over = null; overIn.value = ''; toast('La quota deve essere maggiore di 1.'); } persist(); paint(); });
  underIn.addEventListener('change', () => { ui.under = parse(underIn.value); if (ui.under != null && ui.under <= 1) { ui.under = null; underIn.value = ''; toast('La quota deve essere maggiore di 1.'); } persist(); paint(); });

  const sourceEl = h('small', {});
  const source = () => (ui.line !== m.line ? 'mia' : m.lineSource === 'dk' ? 'DraftKings' : 'stimata (proiezione)');

  function paint() {
    sourceEl.textContent = 'Fonte: ' + source();
    const r = evaluate(p, mk, ui.line, { overOdds: ui.over, filter: ui.filter });
    const underOdds = ui.under || (m.dk && ui.line === m.dk.line ? m.dk.under : null);
    const evU = underOdds ? (1 - r.p) * underOdds - 1 : null;
    const bestOver = r.p >= 0.5;
    const samples = { L5: 5, L10: 10, L20: 20, L30: 30, L50: 50 };
    const pres = g.presence?.[p.teamId];
    const mates = (pres?.mates || []).filter((x) => x.id !== p.id);
    const withMode = ui.mateMode === 'with';
    const woLog = ui.without ? (withMode ? logWith : logWithout)(p, pres, ui.without) : null;
    const baseLog = woLog || p.log;
    const rows = rowsFor(ui.filter === 'all' ? baseLog : baseLog.filter((x) => x[COL.home] === (ui.filter === 'home' ? 1 : 0)), mk);
    const woMate = mates.find((x) => x.id === ui.without);
    const woVals = woLog ? series(rowsFor(woLog, mk), mk) : null;
    const chartRows = ui.sample === 'H2H' ? rowsFor(p.h2hLog, mk) : rows.slice(0, samples[ui.sample]);
    const vals = chartRows.map((x) => ({ v: value(x, mk), d: x[COL.date], o: x[COL.opp] })).filter((x) => x.v != null).reverse();
    const vmax = Math.max(ui.line * 1.4, ...vals.map((x) => x.v), 1);
    const above = vals.filter((x) => x.v > ui.line).length;
    // ridisegnare svuota la scheda per un attimo: senza questo la pagina torna in cima a ogni scelta
    const y = window.scrollY;
    const focusId = document.activeElement && live.contains(document.activeElement) ? document.activeElement.getAttribute('aria-label') : null;
    live.style.minHeight = live.offsetHeight + 'px';
    fill(live, 
      h('section', { class: 'sp-card pl-sec' },
        h('h2', {}, 'La giocata', p.bestStar === mk && p.bestSide === 'under' && ui.line === m.line ? h('small', { style: { color: 'var(--over)' } }, '★ Under suggerito')
          : p.bestStar === mk && p.bestSide !== 'under' && (ui.line === m.line || r.star) ? h('small', { style: { color: 'var(--over)' } }, '★ Over suggerito') : null),
        h('div', { class: 'pl-box' },
          h('div', { class: 'pl-ou' + (bestOver ? ' best' : '') },
            h('div', { class: 't', style: { color: 'var(--over)' } }, `OVER ${num(ui.line)}`),
            h('div', { class: 'p', style: { color: bestOver ? 'var(--over)' : 'var(--text-2)' } }, pct(r.p)),
            h('div', { class: 's' }, `Quota min ${odds(r.minOdds)}`),
            h('div', { class: 's', style: { color: r.ev == null ? 'var(--muted)' : r.ev >= 0 ? 'var(--over)' : 'var(--under)', fontWeight: '600' } },
              r.ev == null ? 'EV: scrivi la tua quota' : `EV ${evTxt(r.ev)} a ${odds(r.odds)}`)),
          h('div', { class: 'pl-ou' + (!bestOver ? ' best' : '') },
            h('div', { class: 't', style: { color: 'var(--under)' } }, `UNDER ${num(ui.line)}`),
            h('div', { class: 'p', style: { color: !bestOver ? 'var(--under)' : 'var(--text-2)' } }, pct(1 - r.p)),
            h('div', { class: 's' }, `Quota min ${odds(r.minOddsUnder)}`),
            h('div', { class: 's', style: { color: evU == null ? 'var(--muted)' : evU >= 0 ? 'var(--over)' : 'var(--under)', fontWeight: '600' } },
              evU == null ? 'EV: scrivi la tua quota' : `EV ${evTxt(evU)} a ${odds(underOdds)}`))),
        h('div', { class: 'vw-chips' },
          chip('L5', r.rates.L5), chip('L10', r.rates.L10), chip('L20', r.rates.L20), chip('L50', r.rates.L50),
          chip('Stagione', r.rates.season), chip(`H2H (${r.h2hGames})`, r.rates.h2h),
          chip(ui.filter === 'all' ? 'L30' : ui.filter === 'home' ? 'Casa L30' : 'Fuori L30', r.rates.L30),
          h('div', { class: `vw-rate ${m.dvp ? (m.dvp.rank >= 18 ? 'r-g' : m.dvp.rank <= 12 ? 'r-r' : 'r-n') : 'r-n'}` }, h('small', {}, 'DvP'), m.dvp ? m.dvp.rank + 'ª' : '—')),
        r.h2hGames > 0 && r.h2hGames < 20 ? h('div', { class: 'pl-fails' }, `Precedenti contro ${p.opp}: ${r.h2hGames} partite in carriera (meno di 20).`) : null,
        h('div', { class: 'pl-box' },
          h('button', { class: 'sp-btn over', onclick: () => ctx.openBetSheet({ side: 'over', p, g, market: mk, line: ui.line, prob: r.p, odds: ui.over || r.odds }) }, 'Gioca Over'),
          h('button', { class: 'sp-btn danger', onclick: () => ctx.openBetSheet({ side: 'under', p, g, market: mk, line: ui.line, prob: 1 - r.p, odds: underOdds }) }, 'Gioca Under')),
        g.game.league === 'euroleague' ? h('div', { class: 'pl-fails' }, 'Eurolega: niente ★ (i siti non pubblicano le linee dei giocatori). Probabilità tarata sulle partite passate dell’Eurolega.')
          : r.fails.length ? h('div', { class: 'pl-fails' }, 'Non è un Over suggerito: ' + r.fails.join(', ') + '.')
          : p.bestStar !== mk ? h('div', { class: 'pl-fails' }, `Supera i controlli, ma per ${p.name} il suggerimento è su ${SHORT[p.bestStar] || 'un altro mercato'} (al massimo uno per giocatore).`) : null),

      vsSection(p, mk, ui.line),
      roleSection(g, p, mk, ui.line),

      h('section', { class: 'sp-card pl-sec' },
        h('h2', {}, 'Ultime partite', h('small', {}, `${above}/${vals.length} sopra ${num(ui.line)}`)),
        h('div', { class: 'vw-row' }, [['all', 'Tutte'], ['home', 'Casa'], ['away', 'Trasferta']].map(([k, l]) =>
          h('button', { class: 'vw-chip sq', 'aria-pressed': String(ui.filter === k), onclick: () => { ui.filter = st.filter = k; paint(); } }, l))),
        h('div', { class: 'vw-row' }, ['L5', 'L10', 'L20', 'L30', 'L50', 'H2H'].map((k) =>
          h('button', { class: 'vw-chip sq', 'aria-pressed': String(ui.sample === k), onclick: () => { ui.sample = st.sample = k; paint(); } }, k))),
        mates.length ? h('div', { class: 'wo-mode vw-row', role: 'group', 'aria-label': 'Con o senza il compagno' },
          [['without', 'Senza il compagno'], ['with', 'Con il compagno']].map(([k, l]) =>
            h('button', { class: 'vw-chip sq', 'aria-pressed': String(ui.mateMode === k), onclick: () => { ui.mateMode = st.mateMode = k; paint(); } }, l))) : null,
        mates.length ? h('label', { class: 'wo-pick' }, h('span', {}, withMode ? 'Con il compagno' : 'Senza il compagno'),
          h('select', { class: 'sp-input vw-sel', 'aria-label': withMode ? 'Partite con il compagno' : 'Partite senza il compagno', onchange: (e) => { ui.without = st.without = e.target.value; paint(); } },
            h('option', { value: '' }, 'Nessuno (tutte le partite)'),
            mates.map((x) => h('option', { value: x.id, selected: ui.without === x.id }, `${x.name}${x.status === 'Out' ? ' · fuori stasera' : x.status && x.status !== 'Active' ? ' · in dubbio' : ''}`)))) : null,
        woMate ? h('div', { class: 'wo-sum' }, woVals.length
          ? `${withMode ? 'Con' : 'Senza'} ${woMate.name}: ${woVals.length} partite in questa stagione, media ${num(woVals.reduce((a, b) => a + b, 0) / woVals.length)}, Over ${num(ui.line)} in ${woVals.filter((v) => v > ui.line).length} su ${woVals.length}.${ui.sample === 'H2H' ? ' (Il grafico H2H mostra le partite contro l’avversario, senza questo filtro.)' : ''}`
          : `In questa stagione ${p.name} non ha mai giocato ${withMode ? 'insieme a' : 'senza'} ${woMate.name}.`) : null,
        vals.length ? h('div', { class: 'pl-chart', role: 'img', 'aria-label': `Grafico: ${above} partite su ${vals.length} sopra la linea` },
          h('div', { class: 'lineh', style: { bottom: (ui.line / vmax * 150) + 'px' } }),
          h('span', { class: 'linel', style: { bottom: (ui.line / vmax * 150 + 4) + 'px' } }, num(ui.line)),
          vals.map((x) => {
            const up = x.v > ui.line;
            return h('div', { class: 'bar', title: `${x.d} ${x.o}: ${x.v}` },
              h('span', { style: { color: up ? 'var(--over)' : 'var(--under)' } }, String(x.v)),
              h('i', { style: { height: Math.max(2, x.v / vmax * 150) + 'px', background: up ? 'rgba(61,255,154,0.75)' : 'rgba(255,77,109,0.75)' } }));
          })) : h('div', { class: 'vw-msg' }, 'Nessuna partita per questo filtro.'),
        h('div', { class: 'pl-fails' }, `Stagioni disponibili: ${(p.seasons || []).map((s) => `${Number(s) - 1}-${String(s).slice(2)}`).join(', ')}`)),

      m.dvp ? h('section', { class: 'sp-card pl-sec' },
        h('h2', {}, 'Difesa contro il ruolo', h('span', { class: `vw-tag ${m.dvp.rank >= 18 ? '' : m.dvp.rank <= 12 ? 'out' : 'doubt'}`,
          style: m.dvp.rank >= 18 ? { color: 'var(--over)', background: 'rgba(61,255,154,0.13)' } : {} }, m.dvp.label)),
        h('div', { style: { display: 'flex', alignItems: 'baseline', gap: '10px' } },
          h('span', { style: { fontFamily: 'var(--display)', fontSize: '34px', fontWeight: '700', color: m.dvp.rank >= 18 ? 'var(--over)' : m.dvp.rank <= 12 ? 'var(--under)' : 'var(--text-hi)' } }, m.dvp.rank + 'ª'),
          h('span', { style: { fontSize: '13px', lineHeight: '1.4', color: 'var(--text-2)' } },
            `${p.opp} concede ${num(m.dvp.perGame)} (${MARKETS[mk][1].toLowerCase()}) a partita ai ${roleName(p.role)}, ${m.dvp.diffPct >= 0 ? '+' : ''}${num(m.dvp.diffPct)}% rispetto alla media (${num(m.dvp.leaguePerGame)}).`)),
        Object.keys(MARKETS).filter((k) => MARKETS[k][0] === group && p.markets[k]?.dvp).map((k) => {
          const d = p.markets[k].dvp;
          const c = d.rank >= 18 ? 'var(--over)' : d.rank <= 12 ? 'var(--under)' : 'var(--text-2)';
          return h('div', { class: 'pl-dvp' }, h('span', { class: 'nm' }, SHORT[k]),
            h('div', { class: 'tr' }, h('i', { style: { width: (d.rank / 30 * 100) + '%', background: c } })),
            h('b', { style: { width: '34px', textAlign: 'right', color: c } }, d.rank + 'ª'));
        }),
        h('div', { class: 'pl-fails' }, '30ª = la difesa che concede di più a quel ruolo (favorevole all’Over).')) : null,

      mateSection(g, p, mk, ui.line),

      h('section', { class: 'sp-card pl-sec' },
        h('h2', {}, 'Perché'),
        why('Proiezione', `${num(m.projection)} ${MARKETS[mk][1].toLowerCase()}`, 'var(--over)'),
        why('Media stagionale', num(m.seasonAvg)),
        why('Ritmo previsto della partita', pctDiff(m.factors.pace)),
        why('Difesa avversaria (squadra + ruolo)', pctDiff(m.factors.defense)),
        why('Compagni assenti', m.factors.absence > 1 ? pctDiff(m.factors.absence) : 'nessun effetto'),
        why('Seconda partita in due sere', m.factors.b2b ? 'Sì (−3%)' : 'No'),
        why('Peso del bookmaker nella stima', m.dk ? '65% (linea DraftKings)' : league() === 'nba' ? 'nessuno: linea DraftKings assente' : 'nessuno: per l’Eurolega non ci sono linee')));
    live.style.minHeight = '';
    window.scrollTo(0, y);
    if (focusId) live.querySelector(`[aria-label="${CSS.escape(focusId)}"]`)?.focus({ preventScroll: true });
  }

  out.append(
    h('div', { class: 'pl-head' },
      avatar(p.name, color, 84, p.nbaId),
      h('div', { style: { display: 'flex', flexDirection: 'column', gap: '4px', minWidth: '0' } },
        h('h1', {}, p.name),
        h('span', { class: 'sub pl-vs' }, teamLogo(p.team, (p.home ? g.game.home : g.game.away).color, 22), `${p.team} ${p.home ? 'vs' : '@'} ${p.opp}`,
          teamLogo(p.opp, (p.home ? g.game.away : g.game.home).color, 22)),
        h('span', { class: 'sub' }, `${roleName(p.role, true)} · ${tipDay(g.game.date)} ${tipTime(g.game.date)}`),
        h('span', { class: 'sub' }, `${num(p.min)} min · media ${num(m.seasonAvg)} ${SHORT[mk].toLowerCase()}`,
          status ? h('span', { class: `vw-tag ${status.cls}`, style: { marginLeft: '6px' } }, status.label) : null))),
    groupRow(),
    h('div', { class: 'vw-row' }, Object.keys(MARKETS).filter((k) => MARKETS[k][0] === group && p.markets[k]).map((k) =>
      h('button', { class: 'vw-chip sq', 'aria-pressed': String(k === mk), onclick: () => { st.market = k; drawPlayer(box, ctx, g, p, color); } }, SHORT[k]))),
    h('section', { class: 'sp-card pl-sec' },
      h('h2', {}, 'Linea', sourceEl),
      h('div', { class: 'pl-line' },
        h('button', { 'aria-label': 'Meno mezzo punto', onclick: () => setLine(ui.line - 0.5) }, '−'), lineInput,
        h('button', { 'aria-label': 'Più mezzo punto', onclick: () => setLine(ui.line + 0.5) }, '+')),
      range,
      h('div', { class: 'pl-grid3' },
        h('label', { class: 'sp-field' }, 'Quota Over', overIn), h('label', { class: 'sp-field' }, 'Quota Under', underIn),
        h('button', { class: 'sp-btn', style: { height: '42px', fontSize: '12px' }, onclick: () => {
          ui.over = ui.under = null; overIn.value = underIn.value = ''; setLine(m.line); resetLine(ctx.state.date, p.id, mk); paint();
        } }, 'Ripristina')),
      m.dk ? h('div', { class: 'pl-fails' }, `DraftKings: ${num(m.dk.line)} · Over ${odds(m.dk.over)} · Under ${odds(m.dk.under)}`) : null),
    live);
  fill(box, out);
  paint();
}

function why(k, v, color) { return h('div', { class: 'pl-why' }, h('span', {}, k), h('span', { style: color ? { color } : {} }, v)); }
function pctDiff(f) { if (f == null) return '—'; const d = (f - 1) * 100; return Math.abs(d) < 0.5 ? 'nella media' : `${d > 0 ? '+' : ''}${num(d)}%`; }
function roleName(r, singular) {
  const map = { G: ['guardie', 'Guardia'], F: ['ali', 'Ala'], C: ['centri', 'Centro'] };
  return map[r] ? map[r][singular ? 1 : 0] : (singular ? 'Giocatore' : 'giocatori del ruolo');
}

// Pagella automatica: ogni tipo di consiglio e mercato, dall'inizio. Sospeso = dopo 30 giocate vince molto meno del promesso.
function reportCard(rep) {
  const rows = Object.entries(rep || {});
  if (!rows.length) return null;
  const kindName = (k) => { const [kind, , side] = k.split('|'); return kind === 'safe' ? 'Sicure' : side === 'under' ? '★ Under' : '★ Over'; };
  rows.sort((a, b) => (a[1].status === 'sospeso' ? -1 : 0) - (b[1].status === 'sospeso' ? -1 : 0) || b[1].n - a[1].n);
  return [h('div', { class: 'vw-h2' }, h('h2', {}, 'Pagella dei mercati'), h('span', {}, 'da sempre')),
    h('div', { class: 'sp-card rc-card' },
      rows.map(([k, x]) => h('div', { class: `rc-row ${x.status === 'sospeso' ? 'off' : ''}` },
        h('span', { class: 'rc-what' }, h('b', {}, `${kindName(k)} · ${SHORT[k.split('|')[1]] || k.split('|')[1]}`),
          h('small', {}, `vinte ${x.won} su ${x.n} (${pct(x.rate)}) · promesso ${pct(x.promised)}`)),
        h('span', { class: `rc-st ${x.status === 'sospeso' ? 'off' : x.status === 'attivo' ? 'on' : ''}` }, x.status))),
      h('p', { class: 'vw-tm-note' }, 'Ogni mercato viene giudicato dopo 30 giocate chiuse. Se vince più di 8 punti sotto la probabilità promessa (e non è un caso), viene sospeso: niente più ★ o sicure su quel mercato.'))];
}

// ── Verifica dei suggerimenti ────────────────────────────────
// Qualità delle giocate: rendimento alla quota vera, Over e Under, probabilità dette contro risultati
function verifyQuality(x) {
  const sides = Object.entries(x.bySide || {}).filter(([, s]) => s.n);
  const bands = (x.bands || []).filter((b) => b.n >= 3);
  if (!x.nOdds && !sides.length && !bands.length) return null;
  return h('div', { class: 'sp-card vq' },
    x.nOdds ? h('div', { class: 'vq-roi' }, h('small', {}, 'Rendimento alla quota DraftKings'),
      h('b', { class: x.roi >= 0 ? 'up' : 'dn' }, `${x.roi >= 0 ? '+' : ''}${num(x.roi * 100, 1)}%`),
      h('span', {}, `${x.nOdds} giocate con quota vera, 1 unità ciascuna`)) : null,
    sides.length ? h('div', { class: 'vq-sides' }, sides.map(([s, a]) => h('span', {}, `${s === 'over' ? 'Over' : 'Under'}: ${a.won}/${a.n} (${pct(a.rate)})`))) : null,
    bands.length ? [h('small', { class: 'vq-cap' }, 'Probabilità detta → risultato vero'),
      bands.map((b) => h('div', { class: 'vq-band' }, h('span', {}, `${Math.round(b.from * 100)}%${b.from >= 0.7 ? '+' : '–' + Math.round(b.from * 100 + 5) + '%'}`),
        h('div', { class: 'tr' }, h('i', { class: 'exp', style: { width: (b.expected * 100) + '%' } }), h('i', { class: 'real', style: { width: (b.real * 100) + '%' } })),
        h('b', {}, `${pct(b.real)} su ${b.n}`)))] : null);
}

export function renderVerify(box, ctx) {
  loading(box);
  import('./nba.js').then(({ loadVerification }) => loadVerification()).then((v) => {
    const period = ctx.state.verifyPeriod || '30';
    if (!v || !v[period]) return message(box, 'Ancora nessun suggerimento verificato. Ogni giorno registriamo le giocate ★ e a fine partita controlliamo com’è andata.');
    const t = v[period].total;
    const rate = t.rate;
    const circ = 2 * Math.PI * 40;
    const ring = `<svg role="img" aria-label="${rate == null ? 'nessun dato' : Math.round(rate * 100) + ' per cento riusciti'}" width="96" height="96" viewBox="0 0 96 96">
      <circle cx="48" cy="48" r="40" fill="none" stroke="rgba(255,255,255,0.1)" stroke-width="9"/>
      <circle cx="48" cy="48" r="40" fill="none" stroke="#3DFF9A" stroke-width="9" stroke-linecap="round" stroke-dasharray="${((rate || 0) * circ).toFixed(1)} ${circ.toFixed(1)}" transform="rotate(-90 48 48)"/></svg>`;
    const days = (v.days || []).slice().reverse();
    fill(box,
      h('div', { class: 'vw-row' }, [['7', '7 giorni'], ['30', '30 giorni'], ['tutto', 'Tutto']].map(([k, l]) =>
        h('button', { class: 'vw-chip sq', 'aria-pressed': String(period === k), onclick: () => { ctx.state.verifyPeriod = k; renderVerify(box, ctx); } }, l))),
      h('div', { class: 'sp-card', style: { padding: '18px', display: 'flex', alignItems: 'center', gap: '18px', borderColor: 'rgba(61,255,154,0.35)' } },
        h('div', { style: { position: 'relative', width: '96px', height: '96px', flexShrink: '0' } }, h('div', { html: ring }),
          h('div', { style: { position: 'absolute', inset: '0', display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: 'var(--display)', fontSize: '22px', fontWeight: '700', color: 'var(--over)' } }, pct(rate))),
        h('div', {}, h('div', { style: { fontSize: '13px', color: 'var(--muted)' } }, 'Giocate ★ suggerite'),
          h('div', { style: { fontFamily: 'var(--display)', fontSize: '22px', fontWeight: '700', color: 'var(--text-hi)' } }, `${t.won} su ${t.n}`),
          h('div', { style: { fontSize: '12px', color: 'var(--muted)' } }, 'riusciti (i giocatori non scesi in campo non contano)'))),
      verifyQuality(v[period]),
      v[period].safe && v[period].safe.n ? h('div', { class: 'sp-card vq' }, h('div', { class: 'vq-sides' },
        h('span', {}, `NBA sicure: ${v[period].safe.won}/${v[period].safe.n} (${pct(v[period].safe.rate)})`))) : null,
      h('div', { class: 'vw-h2' }, h('h2', {}, 'Per mercato')),
      Object.entries(v[period].byMarket).filter(([, x]) => x.n).sort((a, b) => b[1].n - a[1].n).map(([mk, x]) =>
        h('div', { class: 'pl-dvp', style: { fontSize: '13px' } }, h('span', { class: 'nm' }, SHORT[mk] || mk),
          h('div', { class: 'tr' }, h('i', { style: { width: (x.rate * 100) + '%', background: x.rate >= 0.55 ? 'var(--over)' : x.rate >= 0.5 ? 'var(--text-2)' : 'var(--under)' } })),
          h('b', { style: { width: '64px', textAlign: 'right' } }, `${pct(x.rate)} · ${x.won}/${x.n}`))),
      reportCard(v.report),
      h('div', { class: 'vw-h2' }, h('h2', {}, 'Giorno per giorno')),
      days.length ? days.map((d) => h('div', { class: 'sp-card', style: { padding: '12px', display: 'flex', flexDirection: 'column', gap: '6px' } },
        h('b', { style: { fontSize: '13px' } }, dayLabel(d.date)),
        d.picks.length ? d.picks.map((p) => h('div', { class: 'bt-leg' },
          h('span', {}, `${p.name} ${p.side === 'under' ? 'Under' : 'Over'} ${num(p.line)} ${SHORT[p.market] || p.market}`),
          h('span', { class: `bt-res ${{ vinto: 'won', perso: 'lost', 'non giocato': 'void' }[p.result] || ''}` },
            p.result ? `${p.result}${p.actual != null ? ' (' + num(p.actual, 0) + ')' : ''}` : 'da giocare'))) : h('span', { class: 'bt-sub' }, 'Nessun suggerimento.'),
        (d.safe || []).map((p) => h('div', { class: 'bt-leg' },
          h('span', {}, `✓ ${p.name} Over ${num(p.line)} ${SHORT[p.market] || p.market}`),
          h('span', { class: `bt-res ${{ vinto: 'won', perso: 'lost', 'non giocato': 'void' }[p.result] || ''}` },
            p.result ? `${p.result}${p.actual != null ? ' (' + num(p.actual, 0) + ')' : ''}` : 'da giocare')))))
        : null);
  }).catch(() => message(box, 'Non riesco a leggere la verifica.'));
}
