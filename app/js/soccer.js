// Calcio nell'app: giornata (per paese e competizione), scheda partita, giocatori, consigliati, verifica.
import { doc, getDoc } from '../vendor/firebase.js';
import { db } from './fb.js';
import { h, fill, toast } from './lib/dom.js';
import { dateLabel, shiftDay } from './lib/dates.js';
import { pOverStat, playerProb, minOdds, statLines } from './lib/soccercalc.js';
import { fetchLive, applyLive, liveLeagues } from './lib/soccerlive.js';
import { itDetail } from './lib/livetext.js';
import { layout, kit } from './lib/pitch.js';
import { refFactor } from './lib/referee.js';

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
      (day.withdrawn || []).length ? h('div', { class: 'sp-card vw-msg sc-withdrawn' },
        h('b', {}, 'Ritirati: non partono titolari'),
        day.withdrawn.map((p) => h('div', { class: 'sub' }, `${p.label} · ${p.home} – ${p.away}`)),
        h('small', {}, 'Con la formazione ufficiale (circa un’ora prima) togliamo i consigliati sui giocatori in panchina: se entrano tardi, la giocata va quasi sempre persa o rimborsata.')) : null,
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
    const pre = f.state === 'pre';
    const closed = () => h('div', { class: 'sp-card vw-msg' }, f.state === 'in' ? 'Partita in corso: i mercati pre-partita non sono più giocabili.' : 'Partita finita.');
    const section = (k) => (k === 'squadre' ? squadre(ctx, f, b) : k === 'form' ? formazioni(ctx, f, b, goPlayer) : k === 'arbitro' ? arbitro(f, b, ctx)
      : k === 'gioc' ? giocatori(ctx, f, b, pre) : !pre ? closed()
      : k === 'esito' ? esito(ctx, f, b) : k === 'gol' ? gol(ctx, f, b) : statistiche(ctx, f, b));
    const bodyEl = h('div', { class: 'sc-body' }, section(sec));
    const tabs = h('div', { class: 'vw-row sc-tabs', role: 'tablist', 'aria-label': 'Sezioni della partita' },
      MATCH_TABS.map(([k, l]) => h('button', { class: 'vw-chip', role: 'tab', 'data-k': k, 'aria-pressed': String(sec === k), 'aria-selected': String(sec === k),
        onclick: () => {
          ctx.state.ssection = k;
          for (const t of tabs.children) { const on = t.dataset.k === k; t.setAttribute('aria-pressed', String(on)); t.setAttribute('aria-selected', String(on)); }
          keepScroll(bodyEl, () => fill(bodyEl, section(k)));
        } }, l)));
    // dal campetto alle statistiche del giocatore (sezione Giocatori, più in basso)
    function goPlayer(pid, name) {
      const has = ['home', 'away'].some((s) => [...(b.players[s] || []), ...(b.others?.[s] || [])].some((p) => p.id === pid && p.role !== 'POR'));
      if (!has) { toast(`${name}: ${['home', 'away'].some((s) => (b.lineups?.[s]?.xi || []).some((x) => x.id === pid && x.pos === 'G')) ? 'per i portieri non ci sono statistiche di tiri e falli' : 'statistiche non disponibili (nessuna presenza con dati nell’archivio)'}.`); return; }
      tabs.querySelector('[data-k="gioc"]').click();
      const el = bodyEl.querySelector(`.sc-player[data-id="${CSS.escape(pid)}"]`);
      if (!el) return;
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      el.classList.remove('hl'); void el.offsetWidth; el.classList.add('hl');
    }
    fill(box, head, pre ? topThree(ctx, f, b) : null, tabs, bodyEl);
    tabs.querySelector('[aria-pressed="true"]')?.scrollIntoView?.({ block: 'nearest', inline: 'center' });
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
  const keys = Object.keys(STAT_NAMES).filter((s) => b.stats[s]);
  const lines = (s, scope, mu, k, n, prefix) => statLines(mu, n).map((L) => {
    const p = pOverStat(mu, L, k)[0];
    return row(`${num(L)}`, betCell(ctx, f, { kind: 'stat', key: s, side: 'over', line: L, scope, p, label: `${prefix} Over ${num(L)}` }, `Over ${num(L)}`),
      betCell(ctx, f, { kind: 'stat', key: s, side: 'under', line: L, scope, p: 1 - p, label: `${prefix} Under ${num(L)}` }, `Under ${num(L)}`));
  });
  const statHead = (s, mu) => h('div', { class: 'sc-st-h' }, h('b', {}, STAT_NAMES[s]), h('span', {}, `attesi ${num(mu)}`));
  const total = h('section', { class: 'sp-card pl-sec' }, h('h2', {}, 'Partita', h('small', {}, 'totale delle due squadre')),
    keys.map((s) => { const st = b.stats[s], mu = st.home + st.away; return h('div', { class: 'sc-st' }, statHead(s, mu), lines(s, 'total', mu, st.k, 5, STAT_NAMES[s] + ' partita')); }));
  const team = (side) => {
    const T = f[side], N = side === 'home' ? H : A;
    return h('section', { class: 'sp-card pl-sec sc-team-sec' }, teamTitle(T, side === 'home' ? 'gioca in casa' : 'gioca in trasferta'),
      keys.map((s) => { const st = b.stats[s]; return h('div', { class: 'sc-st' }, statHead(s, st[side]), lines(s, side, st[side], st.kTeam, 3, `${STAT_NAMES[s]} ${N}`)); }));
  };
  return [total, team('home'), team('away'),
    note('Nessuna quota di riferimento per queste statistiche: probabilità dal nostro modello, verificato sulle partite passate. Angoli: il modello batte di poco la media del campionato, le probabilità molto alte o molto basse sono meno affidabili.')];
}

const MATCH_TABS = [['esito', 'Esito'], ['gol', 'Gol'], ['stat', 'Statistiche'], ['squadre', 'Squadre'], ['form', 'Formazioni'], ['gioc', 'Giocatori'], ['arbitro', 'Arbitro']];
// ridisegna una parte della pagina senza farla tornare in cima
function keepScroll(el, fn) {
  const y = window.scrollY;
  el.style.minHeight = el.offsetHeight + 'px';
  fn();
  el.style.minHeight = '';
  window.scrollTo(0, y);
}
const unavailable = (t) => h('div', { class: 'sp-card vw-msg' }, t || 'Dati non ancora disponibili per questa partita: arrivano con il prossimo aggiornamento.');
const teamTitle = (T, sub) => h('div', { class: 'sc-tt' }, logo(T, 34), h('div', {}, h('b', {}, T.short || T.name), sub ? h('small', {}, sub) : null));
const shortDate = (d) => new Intl.DateTimeFormat('it-IT', { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(new Date(d + 'T12:00:00Z'));

// giocatore fuori dalla formazione ufficiale (se è uscita)
const benched = (b, pid) => !!(pid && b.official && !['home', 'away'].some((s) => (b.official[s]?.xi || []).some((x) => x.id === pid)));

// ── Le 3 giocate della partita ──
function topThree(ctx, f, b) {
  const t = b.top || [];
  if (!t.length) return null;
  return h('section', { class: 'sp-card sc-top' },
    h('div', { class: 'sc-top-h' }, h('b', {}, 'Le 3 giocate'), h('small', {}, 'le più probabili di questa partita')),
    t.map((x, i) => h('div', { class: 'sc-top-row' },
      h('span', { class: 'n' }, String(i + 1)),
      h('div', { class: 'l' }, h('b', {}, x.label), h('small', {}, `probabilità ${pct(x.p)} · quota minima ${odds(x.minOdds)}`),
        benched(b, x.playerId) ? h('span', { class: 'vw-tag sc-bench' }, 'in panchina: meglio non giocarla') : null),
      h('button', { class: 'sp-btn sm over', onclick: () => ctx.openBetSheet({ leg: soccerLeg(f, { ...x, scope: x.kind === 'stat' ? 'total' : null }), prob: x.p }) }, 'Gioca'))),
    note('Tra tiri, tiri in porta, falli, cartellini e giocatori: stesse probabilità calibrate dei consigliati. Conviene solo se il tuo sito paga più della quota minima.'));
}

// ── Squadre: quanto producono e concedono ──
const TEAM_ROWS = [['g', 'Gol', 'segnati', 'subiti'], ['sh', 'Tiri', 'fatti', 'concessi'], ['sot', 'Tiri in porta', 'fatti', 'concessi'],
  ['cor', 'Angoli', 'battuti', 'concessi'], ['fo', 'Falli', 'commessi', 'subiti'], ['yc', 'Cartellini gialli', 'presi', 'avversari']];
const VENUES = [['all', 'Tutte'], ['home', 'In casa'], ['away', 'In trasferta']];

function vsAvg(v, avg) {
  if (v == null || !avg) return null;
  const r = v / avg;
  return r >= 1.1 ? h('i', { class: 'up', title: 'sopra la media del campionato' }, '▲') : r <= 0.9 ? h('i', { class: 'dn', title: 'sotto la media del campionato' }, '▼') : null;
}

function teamProfileCard(ctx, f, b, side) {
  const T = f[side], P = b.teams[side];
  const st = (ctx.state.steam ||= {});
  const box = h('section', { class: 'sp-card pl-sec sc-team-sec' });
  const draw = () => keepScroll(box, () => {
    const v = st[side] || side;
    const d = P[v] || { n: 0 };
    const lg = P.lgAvg || {};
    fill(box, teamTitle(T, side === 'home' ? 'gioca in casa' : 'gioca in trasferta'),
      h('div', { class: 'vw-row' }, VENUES.map(([k, l]) => h('button', { class: 'vw-chip sq', 'aria-pressed': String(v === k), onclick: () => { st[side] = k; draw(); } }, l))),
      d.n ? [
        h('div', { class: 'sc-prof' },
          h('div', { class: 'sc-prof-h' }, h('span', {}, ''), h('span', {}, 'Produce'), h('span', {}, 'Concede')),
          TEAM_ROWS.map(([k, name, a, c]) => h('div', { class: 'sc-prof-r' },
            h('span', { class: 'nm' }, name, lg[k] != null ? h('small', {}, `media camp. ${num(lg[k])}`) : null),
            h('span', { class: 'v' }, h('b', {}, num(d.for[k])), vsAvg(d.for[k], lg[k]), h('small', {}, a)),
            h('span', { class: 'v' }, h('b', {}, num(d.against[k])), vsAvg(d.against[k], lg[k]), h('small', {}, c))))),
        note(`${d.n === 1 ? 'Dati dell’ultima partita' : `Media a partita nelle ultime ${d.n} partite`}${v === 'home' ? ' in casa' : v === 'away' ? ' in trasferta' : ''} (tutte le competizioni). ▲▼ = oltre il 10% sopra o sotto la media del campionato.`),
        v === 'all' && P.last?.length ? h('div', { class: 'vs-last sc-last' }, h('small', { class: 'sc-cap' }, 'Ultime partite (fatti – concessi)'),
          P.last.map((r) => h('div', { class: 'vs-row' },
            h('span', { class: 'opp' }, h('b', {}, `${r[2] ? 'vs' : '@'} ${r[11] || r[1]}`), h('small', {}, ` · ${shortDate(r[0])} · ${r[2] ? 'in casa' : 'fuori'}`)),
            h('span', { class: 'm' }, `tiri ${num(r[5], 0)}–${num(r[6], 0)} · angoli ${num(r[7], 0)}–${num(r[8], 0)} · falli ${num(r[9], 0)}–${num(r[10], 0)}`),
            h('b', { class: r[3] > r[4] ? 'w' : r[3] < r[4] ? 'l' : '' }, `${num(r[3], 0)}–${num(r[4], 0)}`)))) : null]
        : note('Nessuna partita con statistiche in questo gruppo.'));
  });
  draw();
  return box;
}

function squadre(ctx, f, b) {
  if (!b.teams) return unavailable();
  return [teamProfileCard(ctx, f, b, 'home'), teamProfileCard(ctx, f, b, 'away'),
    note('Produce = quello che la squadra fa (tiri, angoli, falli commessi...). Concede = quello che fanno gli avversari contro di lei (tiri subiti, angoli concessi, falli subiti...).')];
}

// ── Formazioni: campetto con modulo, maglie e volti ──
const PHOTO_OK = /^https:\/\/(upload|thumb)\.wikimedia\.org\//;
const surname = (n) => { const p = String(n || '').trim().split(/\s+/); return p.length > 1 ? p.slice(1).join(' ') : p[0] || ''; };

function shirt(fillc, textc, no) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 40 40'); svg.setAttribute('class', 'sc-shirt'); svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', 'M14 3 L8 5 L1 12 L6 18 L9 15 L9 37 L31 37 L31 15 L34 18 L39 12 L32 5 L26 3 Q20 9 14 3 Z');
  path.setAttribute('fill', fillc); path.setAttribute('stroke', textc); path.setAttribute('stroke-width', '1.2'); path.setAttribute('stroke-opacity', '0.55');
  const t = document.createElementNS(ns, 'text');
  t.setAttribute('x', '20'); t.setAttribute('y', '28'); t.setAttribute('text-anchor', 'middle'); t.setAttribute('fill', textc);
  t.setAttribute('font-size', String(no && String(no).length > 1 ? 13 : 15)); t.setAttribute('font-weight', '800'); t.setAttribute('font-family', 'Inter, system-ui, sans-serif');
  t.textContent = no || '';
  svg.append(path, t);
  return svg;
}

export function playerFace(p, colors, size = 40) {
  const wrap = h('div', { class: 'sc-face', style: { width: size + 'px', height: size + 'px' } }, shirt(colors.body, colors.text, p.no));
  const ph = p.ph;
  // prima la foto libera (Commons), altrimenti quella di ESPN se c'è (se manca resta la maglia)
  const src = ph && PHOTO_OK.test(ph.u || '') ? ph.u : /^\d+$/.test(String(p.id || '')) ? `https://a.espncdn.com/i/headshots/soccer/players/full/${p.id}.png` : null;
  if (src) {
    const espn = src !== ph?.u;
    const img = h('img', { alt: '', decoding: 'async', referrerpolicy: 'no-referrer', src, title: espn ? 'Foto: ESPN' : `Foto: ${ph.a} · ${ph.l} · Wikimedia Commons` });
    img.addEventListener('load', () => { wrap.textContent = ''; wrap.classList.add('ph'); if (espn) wrap.classList.add('espn'); wrap.style.borderColor = colors.body; wrap.append(img, p.no ? h('span', { class: 'no', style: { background: colors.body, color: colors.text } }, p.no) : ''); });
    img.addEventListener('error', () => img.remove());
  }
  return wrap;
}

function pitchCard(f, side, lu, goPlayer) {
  const T = f[side];
  const k = kit(T.color, T.alt);
  const pos = layout(lu.f, lu.xi);
  return h('section', { class: 'sp-card pl-sec sc-team-sec' },
    teamTitle(T, lu.official ? `${lu.f ? 'modulo ' + lu.f + ' · ' : ''}formazione ufficiale` : `${lu.f ? 'modulo ' + lu.f + ' · ' : ''}ultima partita ${shortDate(lu.date)}${lu.opp ? ' contro ' + lu.opp : ''}`),
    h('div', { class: 'sc-pitch', role: 'group', 'aria-label': `Formazione ${T.short || T.name}${lu.f ? ' ' + lu.f : ''}` },
      h('i', { class: 'half' }), h('i', { class: 'circle' }), h('i', { class: 'box top' }), h('i', { class: 'box bot' }),
      pos.map((p) => {
        const gk = p.y < 15;
        const colors = gk ? { body: k.gk, text: k.gkText } : k;
        return h('button', { class: 'sc-pl', style: { left: p.x + '%', bottom: p.y + '%' }, 'aria-label': `${p.n}: statistiche`,
          onclick: () => goPlayer?.(p.id, p.n) }, playerFace(p, colors, 40), h('span', {}, surname(p.n)));
      })));
}

// formazione ufficiale (letta da ESPN poco prima del calcio d'inizio) con le foto già note dei giocatori
export function officialLineups(b) {
  if (!b.official) return null;
  const ph = new Map();
  for (const s of ['home', 'away']) {
    for (const x of b.lineups?.[s]?.xi || []) if (x.ph) ph.set(x.id, x.ph);
    for (const x of [...(b.players?.[s] || []), ...(b.others?.[s] || [])]) if (x.ph) ph.set(x.id, x.ph);
  }
  const out = {};
  for (const s of ['home', 'away']) {
    const o = b.official[s];
    out[s] = o ? { f: o.f, official: true, xi: o.xi.map((x) => (ph.has(x.id) ? { ...x, ph: ph.get(x.id) } : x)) } : null;
  }
  return out;
}

function formazioni(ctx, f, b, goPlayer) {
  const off = officialLineups(b);
  const L = off || b.lineups;
  if (!L || (!L.home && !L.away)) return unavailable(L ? 'Formazione non disponibile: ESPN non ha pubblicato lo schieramento delle ultime partite di queste squadre.' : null);
  const credits = ['home', 'away'].flatMap((s) => (L[s]?.xi || []).filter((p) => p.ph && PHOTO_OK.test(p.ph.u || '')).map((p) => p));
  return [
    note(off ? 'Formazioni ufficiali di questa partita. Maglie nei colori della squadra. Tocca un giocatore per le sue statistiche.'
      : 'Schieramento titolare dell’ultima partita di ogni squadra: la formazione ufficiale compare qui da sola appena esce (di solito un’ora prima). Maglie nei colori della squadra. Tocca un giocatore per le sue statistiche.'),
    ...['home', 'away'].map((s) => L[s] ? pitchCard(f, s, L[s], goPlayer) : h('div', { class: 'sp-card vw-msg' }, `${f[s].short || f[s].name}: formazione non disponibile.`)),
    credits.length ? h('details', { class: 'sc-credits' }, h('summary', {}, `Foto: Wikimedia Commons, licenze libere (${credits.length})`),
      credits.map((p) => h('div', {}, `${p.n}: ${p.ph.a} · ${p.ph.l}`, p.ph.p && /^https:\/\/commons\.wikimedia\.org\//.test(p.ph.p) ? [' · ', h('a', { href: p.ph.p, target: '_blank', rel: 'noopener' }, 'fonte')] : null))) : null];
}

// ── Arbitro ──
function arbitro(f, b, ctx) {
  if (!b.ref && b.refCovered !== false && (b.refList || []).length) return refPicker(f, b, ctx);
  const r = b.ref;
  if (!r) {
    return unavailable(b.refCovered === false
      ? 'Per questa competizione l’arbitro non è disponibile: la fonte gratuita copre le 12 competizioni principali (Serie A, Premier League, Liga, Bundesliga, Ligue 1, Champions League e altre).'
      : 'Arbitro non ancora comunicato dalla fonte: compare appena viene pubblicato.');
  }
  return refCard(f, b, r, 'Designazione da football-data.org.');
}

// Designazione non ancora arrivata: si sceglie l'arbitro (designato dall'AIA/federazione, letto sui giornali) dall'elenco
function refPicker(f, b, ctx) {
  const st = (ctx.state.sref ||= {});
  const wrap = h('div', { class: 'sc-refwrap' });
  const draw = () => keepScroll(wrap, () => {
    const pick = (b.refList || []).find((x) => x.name === st[f.id]);
    fill(wrap,
      h('section', { class: 'sp-card pl-sec' },
        h('h2', {}, 'Arbitro', h('small', {}, 'non ancora comunicato dalla fonte')),
        h('label', { class: 'wo-pick' }, h('span', {}, 'Se conosci la designazione, sceglilo per vedere le sue medie'),
          h('select', { class: 'sp-input vw-sel', 'aria-label': 'Scegli l’arbitro', onchange: (e) => { st[f.id] = e.target.value; draw(); } },
            h('option', { value: '' }, 'Scegli l’arbitro…'),
            b.refList.map((x) => h('option', { value: x.name, selected: x.name === st[f.id] }, `${x.name} (${x.n} partite)`)))),
        note(`${b.refList.length} arbitri che hanno diretto partite di questa competizione. La designazione ufficiale compare qui da sola appena la fonte la pubblica.`)),
      pick ? refCard(f, b, { ...pick, lgAvg: b.refAvg }, 'Arbitro scelto da te.') : null);
  });
  draw();
  return wrap;
}

function refEffect(b, r) {
  const part = (s, name) => {
    const st = b.stats?.[s];
    if (!st) return null;
    const base = (st.home + st.away) / (st.ref || 1);
    const fac = refFactor(r, r.lgAvg, s);
    return `${name} attesi ${num(base * fac)} (senza contare l’arbitro ${num(base)})`;
  };
  const parts = [part('fo', 'falli'), part('yc', 'gialli')].filter(Boolean);
  return parts.length ? h('div', { class: 'sc-refx' }, h('b', {}, 'Con questo arbitro'), h('span', {}, parts.join(' · '))) : null;
}

function refCard(f, b, r, source) {
  const lg = r.lgAvg || {};
  const tile = (label, v, avg, d = 1) => h('div', { class: 'vs-tile' }, h('small', {}, label), h('b', {}, v == null ? '—' : num(v, d)),
    avg != null && v != null ? h('span', { class: v > avg * 1.1 ? 'up' : v < avg * 0.9 ? 'dn' : '' }, `campionato ${num(avg, d)}`) : null);
  const t = b.teams || {};
  return h('section', { class: 'sp-card pl-sec sc-ref' },
    h('div', { class: 'sc-tt' }, h('div', { class: 'sc-ref-ic', 'aria-hidden': 'true' }, '⚑'), h('div', {}, h('b', {}, r.name), h('small', {}, `${r.nat ? r.nat + ' · ' : ''}${r.n ? `${r.n} partite dirette nel nostro archivio` : 'nessuna partita diretta nel nostro archivio'}`))),
    r.n ? h('div', { class: 'vs-grid' }, tile('Falli a partita', r.fo, lg.fo), tile('Gialli a partita', r.yc, lg.yc), tile('Rossi a partita', r.rc, lg.rc, 2)) : null,
    r.n && r.n < 5 ? note('Poche partite: medie indicative.') : null,
    r.n ? refEffect(b, r) : null,
    t.home && t.away ? note(`Falli commessi a partita: ${f.home.short || f.home.name} ${num(t.home.all?.for?.fo)}, ${f.away.short || f.away.name} ${num(t.away.all?.for?.fo)}. `
      + `Gialli: ${num(t.home.all?.for?.yc)} e ${num(t.away.all?.for?.yc)}.`) : null,
    note(`Medie (somma delle due squadre) delle partite dirette da questo arbitro nelle stagioni in archivio. ${source}`));
}

const PLAYER_MARKETS = [['sot', 1, 'In porta'], ['sh', 2, '2+ tiri'], ['g', 1, 'Gol'], ['a', 1, 'Assist'], ['fo', 1, 'Fallo'], ['yc', 1, 'Cartellino']];
const FORM_TILES = [['sh', 'Tiri'], ['sot', 'In porta'], ['fo', 'Falli fatti'], ['fs', 'Falli subiti'], ['yc', 'Gialli']];
function giocatori(ctx, f, b, pre = true) {
  const v = ctx.state.splayerVenue || 'all';
  const offIds = b.official ? new Set(['home', 'away'].flatMap((s) => (b.official[s]?.xi || []).map((x) => x.id))) : null;
  const team = (side) => {
    const T = f[side];
    const k = kit(T.color, T.alt);
    const ps = (b.players[side] || []).filter((p) => p.role !== 'POR');
    const others = (b.others?.[side] || []).filter((p) => p.role !== 'POR');
    const oppT = f[side === 'home' ? 'away' : 'home'];
    const oppName = oppT.short || oppT.name;
    const card = (p) => {
        const h2h = v === 'h2h';
        const fo = p.form?.[v];
        const last = h2h ? p.form?.h2h?.last || [] : p.form?.last || [];
        return h('div', { class: 'sc-player', 'data-id': p.id },
          h('div', { class: 'sc-ph' }, playerFace({ ...p, no: '' }, k, 36),
            h('div', { class: 'nm' }, p.name, h('small', { class: 'sc-pmeta' }, `${p.pos ? p.pos + ' · ' : ''}titolare ${p.starts} · ~${p.mins}'`),
              p.other ? h('span', { class: 'vw-tag sc-other' }, 'titolare nell’ultima partita') : null,
              offIds ? (offIds.has(p.id) ? h('span', { class: 'vw-tag sc-in' }, 'titolare ufficiale') : h('span', { class: 'vw-tag sc-bench' }, 'in panchina')) : null)),
          fo?.n ? h('div', { class: 'sc-form' }, FORM_TILES.map(([s, l]) => h('div', {}, h('small', {}, l), h('b', {}, num(fo[s])),
            h('span', {}, fo[s + '90'] != null ? `${num(fo[s + '90'])} /90'` : ''))))
            : p.form ? note(h2h ? (p.form.h2h ? `Nessun precedente contro ${oppName} nell’archivio.` : 'Testa a testa disponibile dal prossimo aggiornamento.') : 'Nessuna presenza con statistiche in questo gruppo.') : null,
          fo?.n ? note(`${fo.n === 1 ? '1 presenza' : fo.n + ' presenze'}${h2h ? ` contro ${oppName}` : ''} · ${num(fo.min, 0)}' di media`) : null,
          last.length ? h('details', { class: 'sc-plast', open: h2h },
            h('summary', {}, h2h ? (last.length === 1 ? `La partita contro ${oppName}` : `Le ${last.length} partite contro ${oppName}`) : last.length === 1 ? 'Ultima partita' : `Ultime ${last.length} partite`),
            h('div', { class: 'sc-plast-t' }, h('span', {}, ''), ...['Min', 'Tiri', 'Porta', 'F.fatti', 'F.subiti'].map((x) => h('small', {}, x)),
              last.map((r) => [h('span', { class: 'opp' }, h('b', {}, r[9] || r[1]), h('small', {}, `${shortDate(r[0])} · ${r[2] ? 'in casa' : 'fuori'}${r[8] ? ' · ' + '⚽'.repeat(Math.min(r[8], 3)) : ''}`)),
                ...[r[3], r[4], r[5], r[6], r[7]].map((x) => h('b', {}, num(x, 0)))]).flat())) : null,
          pre ? h('div', { class: 'sc-pm' }, PLAYER_MARKETS.map(([s, n, label]) => {
            const pr = p.p?.[`${s}_${n}`] ?? playerProb(p.exp[s], s, n);
            return betCell(ctx, f, { kind: 'player', key: s, side: 'over', line: n, playerId: p.id, p: pr, label: `${p.name}: ${label.toLowerCase()}` }, label);
          })) : null);
    };
    return h('section', { class: 'sp-card pl-sec sc-team-sec' }, teamTitle(T, 'probabili titolari'),
      ps.length ? ps.map(card) : h('div', { class: 'sub' }, 'Formazione non ricavabile dalle ultime partite.'),
      others.length ? [h('div', { class: 'sc-others-h' }, h('b', {}, 'Altri titolari dell’ultima partita'),
        h('small', {}, 'partiti titolari meno di 3 volte nelle ultime 5 (rientri, rotazioni, nuovi arrivi): non entrano nei consigliati')), others.map(card)] : null);
  };
  const hasForm = ['home', 'away'].some((s) => [...(b.players[s] || []), ...(b.others?.[s] || [])].some((p) => p.form));
  return [
    hasForm ? h('div', { class: 'vw-row' }, [...VENUES, ['h2h', 'Testa a testa']].map(([k, l]) => h('button', { class: 'vw-chip sq', 'aria-pressed': String(v === k),
      onclick: (e) => { ctx.state.splayerVenue = k; const sec = e.target.closest('.sc-body'); if (sec) keepScroll(sec, () => fill(sec, giocatori(ctx, f, b, pre))); } }, l))) : null,
    note(`${v === 'h2h' ? 'Testa a testa: medie a partita del giocatore contro la squadra che affronta stasera (ultime 10 sfide, tutte le stagioni e le competizioni)' : `Medie a partita nelle ultime 10 presenze${v === 'home' ? ' in casa' : v === 'away' ? ' in trasferta' : ''} (tutte le competizioni)`}; /90' = ogni 90 minuti giocati.${pre ? ' Probabilità se il giocatore parte titolare, calibrate sulle partite passate; se non gioca la selezione si rimborsa.' : ''}`),
    team('home'), team('away')];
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
      for (const b of boards) for (const side of ['home', 'away']) for (const p of [...(b.players?.[side] || []), ...(b.others?.[side] || [])]) if (p.role !== 'POR' && fold(p.name).includes(qq)) found.push([b, side, p]);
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
          h('span', { class: `bt-res ${p.result || ''}` }, p.result ? ({ won: 'vinto', lost: 'perso', void: 'annullato', withdrawn: 'ritirato (non titolare)' }[p.result] + (p.actual != null ? ` (${num(p.actual, 0)})` : '')) : 'da giocare'))))));
  }).catch(() => message(box, 'Non riesco a leggere la verifica.'));
}
