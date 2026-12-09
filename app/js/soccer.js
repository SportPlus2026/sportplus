// Calcio nell'app: giornata (per paese e competizione), scheda partita, giocatori, consigliati, verifica.
import { doc, getDoc } from '../vendor/firebase.js';
import { db } from './fb.js';
import { h, fill } from './lib/dom.js';
import { dateLabel, shiftDay } from './lib/dates.js';
import { pOverStat, playerProb, minOdds, statLines } from './lib/soccercalc.js';
import { fetchLive, applyLive, liveLeagues } from './lib/soccerlive.js';
import { itDetail } from './lib/livetext.js';

const num = (x, d = 1) => (x == null ? '—' : Number(x).toLocaleString('it-IT', { maximumFractionDigits: d }));
const odds = (x) => (x == null ? '—' : Number(x).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const pct = (p) => (p == null ? '—' : `${Math.round(p * 100)}%`);
const time = (iso) => new Intl.DateTimeFormat('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }).format(new Date(iso));
const fold = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
export const romeToday = (now = new Date()) => new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Rome', year: 'numeric', month: '2-digit', day: '2-digit' }).format(now);

export const AREAS = ['Italia', 'Europa', 'Inghilterra', 'Spagna', 'Germania', 'Francia', 'Resto d’Europa', 'Sudamerica', 'Nord America', 'Asia, Africa e Oceania', 'Altro'];
export const STAT_NAMES = { cor: 'Angoli', yc: 'Cartellini gialli', sh: 'Tiri', sot: 'Tiri in porta', fo: 'Falli' };
export const GOAL_LINES = ['0_5', '1_5', '2_5', '3_5', '4_5', '5_5'];

// ── Dati (in memoria per qualche minuto) ──
const cache = new Map();
async function cached(key, ttl, load) {
  const c = cache.get(key);
  if (c && Date.now() - c.t < ttl) return c.v;
  const v = await load();
  cache.set(key, { t: Date.now(), v });
  return v;
}
export const loadSoccerDay = (date) => cached('sd:' + date, 5 * 60e3, async () => {
  const s = await getDoc(doc(db, 'sports', 'soccer', 'days', date));
  return s.exists() ? s.data() : null;
});
export const loadSoccerMatch = (date, id) => cached(`sm:${date}:${id}`, 5 * 60e3, async () => {
  const s = await getDoc(doc(db, 'sports', 'soccer', 'days', date, 'matches', id));
  return s.exists() ? s.data() : null;
});
export const loadSoccerVerification = () => cached('sv', 10 * 60e3, async () => {
  const s = await getDoc(doc(db, 'sports', 'soccer', 'meta', 'verification'));
  return s.exists() ? s.data() : null;
});

// Risultati in diretta: ESPN dal telefono + quelli del giro di fine partita (server)
const loadServerLive = () => cached('sl', 60e3, async () => {
  const s = await getDoc(doc(db, 'sports', 'soccer', 'meta', 'livestate'));
  return s.exists() ? s.data().scores || {} : {};
});
export async function liveOf(day) {
  if (!day) return {};
  const server = await loadServerLive().catch(() => ({}));
  const now = new Date();
  const espn = liveLeagues(day, now).length ? await cached('le:' + day.date, 45e3, () => fetchLive(day, now)) : {};
  return { ...server, ...espn };
}
export async function liveDay(date) {
  const day = await loadSoccerDay(date);
  return day ? applyLive(day, await liveOf(day)) : null;
}

// ── Elementi comuni ──
function logo(team, size = 30) {
  const box = h('div', { class: 'sc-logo', 'aria-hidden': 'true', style: { width: size + 'px', height: size + 'px', background: team?.color || '#1F2A37', fontSize: Math.round(size / 3.2) + 'px' } }, (team?.abbr || '?').slice(0, 3));
  if (team?.logo && /^https:\/\/a\.espncdn\.com\//.test(team.logo)) {
    const img = h('img', { alt: '', decoding: 'async', referrerpolicy: 'no-referrer', src: team.logo });
    img.addEventListener('load', () => { box.textContent = ''; box.append(img); box.classList.add('lg'); });
    img.addEventListener('error', () => img.remove());
  }
  return box;
}
const srcChip = (src) => h('span', { class: `vw-tag ${src === 'mercato' ? '' : 'doubt'}`, style: src === 'mercato' ? { color: 'var(--brand-2, #00E5FF)', background: 'rgba(0,229,255,0.12)' } : {} },
  src === 'mercato' ? 'Quote di riferimento' : 'Modello');
function loading(box) { fill(box, h('div', { class: 'vw-msg' }, h('div', { class: 'sp-spinner', style: { margin: '0 auto' } }))); }
function message(box, text) { fill(box, h('div', { class: 'sp-card vw-msg' }, text)); }
const stateText = (m) => (m.state === 'in' ? `IN CORSO · ${itDetail(m.detail)}` : m.state === 'post' ? 'Finale' : time(m.date));
const scoreText = (m) => (m.state === 'pre' ? time(m.date) : `${num(m.home.score, 0)} – ${num(m.away.score, 0)}`);

export function soccerDateBar(ctx) {
  const d = ctx.state.sdate;
  const label = d === romeToday() ? `${dateLabel(d)} · Oggi` : dateLabel(d);
  return h('div', { class: 'vw-date', role: 'group', 'aria-label': 'Giorno' },
    h('button', { 'aria-label': 'Giorno precedente', onclick: () => ctx.setSDate(shiftDay(d, -1)) }, '‹'),
    h('span', {}, label),
    h('button', { 'aria-label': 'Giorno successivo', onclick: () => ctx.setSDate(shiftDay(d, 1)) }, '›'));
}

async function withDay(box, ctx, fn) {
  loading(box);
  try {
    const day = await liveDay(ctx.state.sdate);
    if (!day || !(day.leagues || []).length) return message(box, 'Nessuna partita in questo giorno, oppure i dati non sono ancora pronti (si preparano fino a 3 giorni avanti).');
    await fn(day);
  } catch (e) { console.error(e); message(box, 'Non riesco a leggere i dati. Controlla la connessione e riprova.'); }
}

// Una selezione di calcio pronta per il salvataggio
export function soccerLeg(match, sel) {
  return { sport: 'soccer', gameId: match.id, kind: sel.kind, key: sel.key, side: sel.side, line: sel.line ?? null, scope: sel.scope || null,
    playerId: sel.playerId || null, label: sel.label, name: sel.label, gameLabel: `${match.home.short || match.home.name} – ${match.away.short || match.away.name}`,
    prob: sel.p, odds: sel.odds || null };
}
function betCell(ctx, match, sel, title) {
  return h('button', { class: 'vw-tm', onclick: () => ctx.openBetSheet({ leg: soccerLeg(match, sel), prob: sel.p, odds: sel.odds || null }) },
    h('span', { class: 'l' }, title), h('b', {}, pct(sel.p)), h('small', {}, `min ${odds(minOdds(sel.p))}`));
}

// ── Home: consigliati ──
export function renderSoccerHome(box, ctx) {
  withDay(box, ctx, (day) => {
    const n = day.leagues.reduce((a, l) => a + l.matches.length, 0);
    const byId = {};
    for (const l of day.leagues) for (const m of l.matches) byId[m.id] = m;
    fill(box,
      h('div', { class: 'vw-h2' }, h('h2', {}, 'Consigliati'), h('span', {}, `${(day.picks || []).length} del giorno`)),
      (day.picks || []).length ? day.picks.map((p) => {
        const m = byId[p.matchId];
        const started = m && m.state !== 'pre';
        return h('div', { class: 'sp-card sc-pick' },
          h('div', { style: { flex: '1', minWidth: '0' } },
            h('div', { class: 'nm' }, p.label),
            h('div', { class: 'sub' }, `${p.home} – ${p.away}${m ? ' · ' + stateText(m) : ''}`),
            h('div', { class: 'sub' }, `probabilità ${pct(p.p)} · quota minima ${odds(p.minOdds)}`)),
          h('div', { class: 'sc-pick-actions' },
            m && !started ? h('button', { class: 'sp-btn sm over', onclick: () => ctx.openBetSheet({ leg: soccerLeg(m, { ...p, kind: p.kind, scope: 'total' }), prob: p.p }) }, 'Gioca') : null,
            h('button', { class: 'sp-btn sm', onclick: () => ctx.openMatch(p.matchId) }, 'Partita')));
      }) : h('div', { class: 'sp-card vw-msg' }, 'Oggi nessuna selezione supera i controlli.'),
      h('p', { class: 'vw-tm-note' }, 'Le più probabili tra i mercati che hanno superato la verifica sulle partite passate (tiri, tiri in porta, falli, cartellini, e i gol dove il mercato non quota). Probabilità calibrate. Non dicono se la quota del tuo sito conviene: gioca solo se paga più della quota minima.'),
      h('div', { class: 'sp-card vw-msg', style: { padding: '14px' } }, `${n} partite in ${day.leagues.length} competizioni · `,
        h('button', { class: 'sp-link', onclick: () => ctx.goTab('partite') }, 'Vedi tutte')));
  });
}

// ── Partite: per paese e competizione ──
export function renderSoccerDay(box, ctx) {
  withDay(box, ctx, (day) => {
    const q = fold(ctx.state.soccerSearch || '');
    const search = h('input', { class: 'sp-input', type: 'search', placeholder: 'Cerca squadra o competizione', value: ctx.state.soccerSearch || '', 'aria-label': 'Cerca squadra o competizione', style: { height: '44px' },
      oninput: (e) => { ctx.state.soccerSearch = e.target.value; draw(); } });
    const list = h('div', { style: { display: 'flex', flexDirection: 'column', gap: '12px' } });
    const draw = () => {
      const qq = fold(ctx.state.soccerSearch || '');
      const groups = AREAS.map((a) => [a, day.leagues.filter((l) => (l.area || 'Altro') === a)]).filter(([, ls]) => ls.length);
      fill(list, groups.map(([area, ls]) => {
        const leagues = ls.map((l) => [l, l.matches.filter((m) => !qq || fold(l.name).includes(qq) || fold(m.home.name).includes(qq) || fold(m.away.name).includes(qq))]).filter(([, ms]) => ms.length);
        if (!leagues.length) return null;
        return h('section', { class: 'sc-area' }, h('h2', { class: 'sc-area-h' }, area),
          leagues.map(([l, ms]) => h('div', { class: 'sp-card sc-league' }, h('div', { class: 'sc-league-h' }, l.name, h('span', {}, `${ms.length}`)),
            ms.map((m) => h('button', { class: 'sc-row', onclick: () => ctx.openMatch(m.id) },
              h('div', { class: 'sc-time' + (m.state === 'in' ? ' live' : '') }, m.state === 'pre' ? time(m.date) : m.state === 'in' ? (itDetail(m.detail) || 'LIVE') : (m.status === 'STATUS_POSTPONED' ? 'Rinv.' : 'Fin.')),
              h('div', { class: 'sc-teams' },
                h('div', {}, logo(m.home, 20), h('span', {}, m.home.short || m.home.name), m.state !== 'pre' ? h('b', {}, num(m.home.score, 0)) : null),
                h('div', {}, logo(m.away, 20), h('span', {}, m.away.short || m.away.name), m.state !== 'pre' ? h('b', {}, num(m.away.score, 0)) : null)),
              h('div', { class: 'sc-1x2' }, ['1', 'X', '2'].map((k) => h('span', {}, h('small', {}, k), pct(m.p[k])))))))));
      }), groups.length ? null : h('div', { class: 'sp-card vw-msg' }, 'Nessuna partita.'));
    };
    fill(box, search, list);
    draw();
  });
}

// ── Scheda partita ──
export function renderSoccerMatch(box, ctx) {
  loading(box);
  const { id } = ctx.state.smatch;
  Promise.all([loadSoccerMatch(ctx.state.sdate, id), liveDay(ctx.state.sdate).catch(() => null)]).then(([b, day]) => {
    if (!b) return message(box, 'Partita non trovata.');
    const now = (day?.leagues || []).flatMap((l) => l.matches).find((m) => m.id === id);
    const f = now ? { ...b.fixture, state: now.state, status: now.status, detail: now.detail, home: { ...b.fixture.home, score: now.home.score }, away: { ...b.fixture.away, score: now.away.score } } : b.fixture;
    const sec = ctx.state.ssection || 'esito';
    const head = h('div', { class: 'sp-card sc-head' },
      h('div', { class: 'sub' }, `${b.leagueName || ''}${f.venue ? ' · ' + f.venue : ''}`),
      h('div', { class: 'vw-teams' },
        h('div', { class: 'vw-team' }, logo(f.home, 40), f.home.short || f.home.name),
        h('div', { class: 'vw-score' }, h('b', {}, scoreText(f)), h('span', { class: f.state === 'in' ? 'live' : '' }, f.state === 'pre' ? dateLabel(new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Rome' }).format(new Date(f.date))) : stateText(f))),
        h('div', { class: 'vw-team r' }, f.away.short || f.away.name, logo(f.away, 40))),
      h('div', { style: { display: 'flex', gap: '6px', flexWrap: 'wrap', justifyContent: 'center' } }, srcChip(b.goals.src),
        b.modelScope && b.goals.src === 'modello' ? h('span', { class: 'vw-tag', style: { color: 'var(--muted)', background: 'rgba(255,255,255,0.06)' } }, `stime: ${b.modelScope === 'tutte le competizioni' ? 'tutte le competizioni' : 'campionato'}`) : null));
    const tabs = h('div', { class: 'ap-seg', style: { gridTemplateColumns: 'repeat(4, minmax(0, 1fr))' } },
      [['esito', 'Esito'], ['gol', 'Gol'], ['stat', 'Statistiche'], ['gioc', 'Giocatori']].map(([k, l]) =>
        h('button', { 'aria-pressed': String(sec === k), onclick: () => { ctx.state.ssection = k; renderSoccerMatch(box, ctx); } }, l)));
    const body = f.state !== 'pre' ? h('div', { class: 'sp-card vw-msg' }, f.state === 'in' ? 'Partita in corso: i mercati pre-partita non sono più giocabili.' : 'Partita finita.')
      : sec === 'esito' ? esito(ctx, f, b) : sec === 'gol' ? gol(ctx, f, b) : sec === 'stat' ? statistiche(ctx, f, b) : giocatori(ctx, f, b);
    fill(box, head, tabs, body);
  }).catch((e) => { console.error(e); message(box, 'Non riesco a leggere la partita.'); });
}

const row = (title, ...cells) => h('div', { class: 'vw-tm-row', style: { gridTemplateColumns: `74px repeat(${cells.length}, minmax(0, 1fr))` } }, h('small', {}, title), ...cells);
const note = (t) => h('p', { class: 'vw-tm-note' }, t);

function esito(ctx, f, b) {
  const g = b.goals.ft, ht = b.goals.ht;
  const s = (key, side, label, p, kind = 'goals') => ({ kind, key, side, p, label, odds: kind === 'goals' && key in { 1: 1, X: 1, 2: 1 } && b.goals.odds ? b.goals.odds[{ 1: 'home', X: 'draw', 2: 'away' }[key]] : null });
  const H = f.home.short || f.home.name, A = f.away.short || f.away.name;
  return h('div', { class: 'sp-card vw-tm-box', style: { padding: '12px' } },
    row('Esito', betCell(ctx, f, s('1', 'yes', `${H} vince`, g['1']), '1'), betCell(ctx, f, s('X', 'yes', 'Pareggio', g.X), 'X'), betCell(ctx, f, s('2', 'yes', `${A} vince`, g['2']), '2')),
    row('Doppia', betCell(ctx, f, s('1X', 'yes', 'Doppia chance 1X', g['1X']), '1X'), betCell(ctx, f, s('X2', 'yes', 'Doppia chance X2', g.X2), 'X2'), betCell(ctx, f, s('12', 'yes', 'Doppia chance 12', g['12']), '12')),
    row('1° tempo', betCell(ctx, f, s('1', 'yes', `1° tempo: ${H}`, ht['1'], 'goals_ht'), '1'), betCell(ctx, f, s('X', 'yes', '1° tempo: pareggio', ht.X, 'goals_ht'), 'X'), betCell(ctx, f, s('2', 'yes', `1° tempo: ${A}`, ht['2'], 'goals_ht'), '2')),
    note(b.goals.src === 'mercato' ? 'Probabilità delle quote di riferimento senza margine (sulle partite passate nessun nostro modello le ha migliorate). Il primo tempo si ricava dai gol attesi di quelle quote.'
      : 'Nessuna quota di riferimento per questa partita: probabilità dal nostro modello, verificato e calibrato sulle partite passate.'));
}

function gol(ctx, f, b) {
  const g = b.goals.ft, ht = b.goals.ht;
  const H = f.home.short || f.home.name, A = f.away.short || f.away.name;
  const ou = (key, line, p, prefix, kind = 'goals') => [betCell(ctx, f, { kind, key, side: 'yes', p, label: `${prefix}Over ${num(line)}` }, `Over ${num(line)}`),
    betCell(ctx, f, { kind, key, side: 'no', p: 1 - p, label: `${prefix}Under ${num(line)}` }, `Under ${num(line)}`)];
  return h('div', { class: 'sp-card vw-tm-box', style: { padding: '12px' } },
    GOAL_LINES.filter((k) => g['o' + k] != null).map((k) => row(`Gol ${num(Number(k.replace('_', '.')))}`, ...ou('o' + k, Number(k.replace('_', '.')), g['o' + k], 'Gol partita '))),
    row('Gol/NoGol', betCell(ctx, f, { kind: 'goals', key: 'gg', side: 'yes', p: g.gg, label: 'Gol (entrambe segnano)' }, 'Gol'), betCell(ctx, f, { kind: 'goals', key: 'gg', side: 'no', p: 1 - g.gg, label: 'No Gol' }, 'No Gol')),
    ['0_5', '1_5', '2_5'].map((k) => row(`${H} ${num(Number(k.replace('_', '.')))}`, ...ou('h_o' + k, Number(k.replace('_', '.')), g['h_o' + k], `Gol ${H} `))),
    ['0_5', '1_5', '2_5'].map((k) => row(`${A} ${num(Number(k.replace('_', '.')))}`, ...ou('a_o' + k, Number(k.replace('_', '.')), g['a_o' + k], `Gol ${A} `))),
    ['0_5', '1_5'].map((k) => row(`1° t. ${num(Number(k.replace('_', '.')))}`, ...ou('o' + k, Number(k.replace('_', '.')), ht['o' + k], '1° tempo ', 'goals_ht'))),
    note(`Gol attesi: ${H} ${num(b.goals.lh, 2)} · ${A} ${num(b.goals.la, 2)}.`));
}

function statistiche(ctx, f, b) {
  const H = f.home.short || f.home.name, A = f.away.short || f.away.name;
  return Object.entries(STAT_NAMES).filter(([s]) => b.stats[s]).map(([s, name]) => {
    const st = b.stats[s], mu = st.home + st.away;
    const cells = (scope, m, k, lines, prefix) => lines.map((L) => {
      const p = pOverStat(m, L, k)[0];
      return row(`${num(L)}`, betCell(ctx, f, { kind: 'stat', key: s, side: 'over', line: L, scope, p, label: `${prefix} Over ${num(L)}` }, `Over ${num(L)}`),
        betCell(ctx, f, { kind: 'stat', key: s, side: 'under', line: L, scope, p: 1 - p, label: `${prefix} Under ${num(L)}` }, `Under ${num(L)}`));
    });
    return h('section', { class: 'sp-card pl-sec' },
      h('h2', {}, name, h('span', { class: 'vw-tag', style: { color: 'var(--text-2)', background: 'rgba(255,255,255,0.06)' } }, `attesi ${num(mu)}`)),
      h('div', { class: 'sub' }, `${H} ${num(st.home)} · ${A} ${num(st.away)}`),
      cells('total', mu, st.k, statLines(mu, 5), name + ' partita'),
      h('details', {}, h('summary', {}, 'Per squadra'),
        cells('home', st.home, st.kTeam, statLines(st.home, 3), `${name} ${H}`), cells('away', st.away, st.kTeam, statLines(st.away, 3), `${name} ${A}`)),
      s === 'cor' ? note('Angoli: il modello batte di poco la media del campionato; le probabilità molto alte o molto basse sono meno affidabili.') : null);
  }).concat([note('Nessuna quota di riferimento per queste statistiche: probabilità dal nostro modello, verificato sulle partite passate.')]);
}

const PLAYER_MARKETS = [['sot', 1, 'In porta'], ['sh', 2, '2+ tiri'], ['g', 1, 'Gol'], ['a', 1, 'Assist'], ['fo', 1, 'Fallo'], ['yc', 1, 'Cartellino']];
function giocatori(ctx, f, b) {
  const team = (side) => {
    const T = f[side];
    const ps = (b.players[side] || []).filter((p) => p.role !== 'POR');
    return h('section', { class: 'sp-card pl-sec' }, h('h2', {}, T.short || T.name, h('span', { class: 'sub' }, 'probabili titolari')),
      ps.length ? ps.map((p) => h('div', { class: 'sc-player' },
        h('div', { class: 'nm' }, p.name, h('small', {}, ` · ${p.pos || ''} · titolare ${p.starts} · ~${p.mins}'`)),
        h('div', { class: 'sc-pm' }, PLAYER_MARKETS.map(([s, n, label]) => {
          const pr = p.p?.[`${s}_${n}`] ?? playerProb(p.exp[s], s, n);
          return betCell(ctx, f, { kind: 'player', key: s, side: 'over', line: n, playerId: p.id, p: pr, label: `${p.name}: ${label.toLowerCase()}${n > 1 ? '' : ''}` }, label);
        })))) : h('div', { class: 'sub' }, 'Formazione non ricavabile dalle ultime partite.'));
  };
  return [note('Probabilità se il giocatore parte titolare (probabili titolari dalle ultime 5 partite), calibrate sulle partite passate. Se non gioca la selezione si rimborsa.'), team('home'), team('away')];
}

// ── Giocatori del giorno (ricerca) ──
export function renderSoccerPlayers(box, ctx) {
  withDay(box, ctx, async (day) => {
    const ms = day.leagues.flatMap((l) => l.matches.filter((m) => m.state === 'pre'));
    const q = ctx.state.soccerPlayerSearch || '';
    const input = h('input', { class: 'sp-input', type: 'search', placeholder: 'Cerca giocatore (es. Lautaro)', value: q, 'aria-label': 'Cerca giocatore', style: { height: '44px' } });
    const list = h('div', { style: { display: 'flex', flexDirection: 'column', gap: '10px' } });
    let boards = null;
    const draw = async () => {
      const qq = fold(input.value.trim());
      ctx.state.soccerPlayerSearch = input.value;
      if (qq.length < 3) return fill(list, h('div', { class: 'sp-card vw-msg' }, `Scrivi almeno 3 lettere: cerco tra i probabili titolari delle ${ms.length} partite del giorno.`));
      if (!boards) {
        fill(list, h('div', { class: 'vw-msg' }, h('div', { class: 'sp-spinner', style: { margin: '0 auto' } })));
        boards = (await Promise.all(ms.map((m) => loadSoccerMatch(ctx.state.sdate, m.id).catch(() => null)))).filter(Boolean);
      }
      const found = [];
      for (const b of boards) for (const side of ['home', 'away']) for (const p of b.players?.[side] || []) if (p.role !== 'POR' && fold(p.name).includes(qq)) found.push([b, side, p]);
      fill(list, found.length ? found.slice(0, 20).map(([b, side, p]) => h('div', { class: 'sp-card sc-player', style: { padding: '12px' } },
        h('div', { class: 'nm' }, p.name, h('small', {}, ` · ${b.fixture[side].short || b.fixture[side].name} · ${b.fixture.home.short} – ${b.fixture.away.short} ${time(b.fixture.date)}`)),
        h('div', { class: 'sc-pm' }, PLAYER_MARKETS.map(([s, n, label]) => {
          const pr = p.p?.[`${s}_${n}`] ?? playerProb(p.exp[s], s, n);
          return betCell(ctx, b.fixture, { kind: 'player', key: s, side: 'over', line: n, playerId: p.id, p: pr, label: `${p.name}: ${label.toLowerCase()}` }, label);
        })))) : h('div', { class: 'sp-card vw-msg' }, 'Nessun probabile titolare con questo nome nelle partite del giorno.'));
    };
    input.addEventListener('input', () => draw());
    fill(box, input, list);
    draw();
  });
}

// ── Verifica dei consigliati ──
export function renderSoccerVerify(box, ctx) {
  loading(box);
  loadSoccerVerification().then((v) => {
    const per = ctx.state.verifyPeriod || '30';
    if (!v || !v[per]?.total?.n) return message(box, 'Ancora nessun consigliato verificato: si controllano a partita finita.');
    const t = v[per].total;
    const KIND = { player: 'Giocatori', goals: 'Gol', stat_yc: 'Cartellini', stat_sh: 'Tiri', stat_sot: 'Tiri in porta', stat_fo: 'Falli' };
    fill(box,
      h('div', { class: 'vw-row' }, [['7', '7 giorni'], ['30', '30 giorni'], ['tutto', 'Tutto']].map(([k, l]) =>
        h('button', { class: 'vw-chip sq', 'aria-pressed': String(per === k), onclick: () => { ctx.state.verifyPeriod = k; renderSoccerVerify(box, ctx); } }, l))),
      h('div', { class: 'sp-card', style: { padding: '16px' } },
        h('div', { style: { fontFamily: 'var(--display)', fontSize: '26px', fontWeight: '700', color: 'var(--over)' } }, `${t.won} su ${t.n} · ${pct(t.rate)}`),
        h('div', { class: 'sub' }, `consigliati riusciti; la probabilità media prevista era ${pct(t.expected)} (le due cifre devono essere vicine)`)),
      Object.entries(v[per].byKind).map(([k, x]) => h('div', { class: 'pl-dvp', style: { fontSize: '13px' } }, h('span', { class: 'nm' }, KIND[k] || k),
        h('div', { class: 'tr' }, h('i', { style: { width: (x.rate * 100) + '%', background: 'var(--over)' } })), h('b', { style: { width: '70px', textAlign: 'right' } }, `${pct(x.rate)} · ${x.won}/${x.n}`))),
      (v.days || []).slice().reverse().map((d) => h('div', { class: 'sp-card', style: { padding: '12px', display: 'flex', flexDirection: 'column', gap: '6px' } },
        h('b', { style: { fontSize: '13px' } }, dateLabel(d.date)),
        d.picks.map((p) => h('div', { class: 'bt-leg' }, h('span', {}, `${p.label} · ${p.home} – ${p.away}`),
          h('span', { class: `bt-res ${p.result || ''}` }, p.result ? ({ won: 'vinto', lost: 'perso', void: 'annullato' }[p.result] + (p.actual != null ? ` (${num(p.actual, 0)})` : '')) : 'da giocare'))))));
  }).catch(() => message(box, 'Non riesco a leggere la verifica.'));
}
