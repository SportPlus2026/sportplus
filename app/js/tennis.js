// Tennis nell'app: giornata (per torneo), scheda partita (esito, giochi, forma), giocatori, consigliati, verifica.
import { doc, getDoc } from '../vendor/firebase.js';
import { db } from './fb.js';
import { h, fill } from './lib/dom.js';
import { dateLabel, shiftDay } from './lib/dates.js';
import { fetchLive, applyLive, liveTours } from './lib/tennislive.js';
import { itDetail, itRound } from './lib/livetext.js';

const num = (x, d = 1) => (x == null ? '—' : Number(x).toLocaleString('it-IT', { maximumFractionDigits: d }));
const odds = (x) => (x == null ? '—' : Number(x).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const pct = (p) => (p == null ? '—' : `${Math.round(p * 100)}%`);
export const minOdds = (p) => Math.floor(100 / p + 0.5) / 100;
const time = (iso) => new Intl.DateTimeFormat('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }).format(new Date(iso));
const fold = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const k_ = (x) => String(x).replace('.', '_');
export const SURF = { hard: 'Cemento', clay: 'Terra', grass: 'Erba' };
const SURF_COLOR = { hard: '#4DA3FF', clay: '#E07A3F', grass: '#3DDC84' };
export const LINES = { 3: [18.5, 19.5, 20.5, 21.5, 22.5, 23.5, 24.5], 5: [33.5, 35.5, 36.5, 37.5, 38.5, 39.5, 41.5] };
export const HCP = [1.5, 2.5, 3.5, 4.5, 5.5, 6.5];

// ── Dati ──
const cache = new Map();
async function cached(key, ttl, load) {
  const c = cache.get(key);
  if (c && Date.now() - c.t < ttl) return c.v;
  const v = await load();
  cache.set(key, { t: Date.now(), v });
  return v;
}
export const loadTennisDay = (date) => cached('td:' + date, 5 * 60e3, async () => {
  const s = await getDoc(doc(db, 'sports', 'tennis', 'days', date));
  return s.exists() ? s.data() : null;
});
const loadMatch = (date, id) => cached(`tm:${date}:${id}`, 5 * 60e3, async () => {
  const s = await getDoc(doc(db, 'sports', 'tennis', 'days', date, 'matches', id));
  return s.exists() ? s.data() : null;
});
export const loadTennisVerification = () => cached('tv', 10 * 60e3, async () => {
  const s = await getDoc(doc(db, 'sports', 'tennis', 'meta', 'verification'));
  return s.exists() ? s.data() : null;
});
const loadServerLive = () => cached('tl', 60e3, async () => {
  const s = await getDoc(doc(db, 'sports', 'tennis', 'meta', 'livestate'));
  return s.exists() ? s.data().scores || {} : {};
});
// Il tabellone del tennis è grande: dal telefono al massimo ogni 2 minuti
export async function tennisLiveDay(date) {
  const day = await loadTennisDay(date);
  if (!day) return null;
  const server = await loadServerLive().catch(() => ({}));
  const now = new Date();
  const espn = liveTours(day, now).length ? await cached('tle:' + date, 110e3, () => fetchLive(day, now)) : {};
  return applyLive(day, { ...server, ...espn });
}

// ── Elementi comuni ──
const surfChip = (s) => h('span', { class: 'vw-tag', style: { color: SURF_COLOR[s] || 'var(--text-2)', background: 'rgba(255,255,255,0.06)' } }, SURF[s] || s);
const name = (p) => `${p.sn || p.n}${p.seed ? ` (${p.seed})` : ''}`;
const setsText = (m) => (m.s || []).map((x) => `${x[0]}-${x[1]}${x[2] != null && x[3] != null ? `(${Math.min(x[2], x[3])})` : ''}`).join(' ');
const stateText = (m) => (m.state === 'in' ? 'IN CORSO' : m.state === 'post' ? (m.st === 'STATUS_RETIRED' ? 'Ritiro' : m.st === 'STATUS_WALKOVER' ? 'Walkover' : 'Finale') : time(m.d));
function loading(box) { fill(box, h('div', { class: 'vw-msg' }, h('div', { class: 'sp-spinner', style: { margin: '0 auto' } }))); }
function message(box, text) { fill(box, h('div', { class: 'sp-card vw-msg' }, text)); }
const note = (t) => h('p', { class: 'vw-tm-note' }, t);
const row = (title, ...cells) => h('div', { class: 'vw-tm-row', style: { gridTemplateColumns: `74px repeat(${cells.length}, minmax(0, 1fr))` } }, h('small', {}, title), ...cells);

export function tennisDateBar(ctx) {
  const d = ctx.state.tdate;
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Rome' }).format(new Date());
  return h('div', { class: 'vw-date', role: 'group', 'aria-label': 'Giorno' },
    h('button', { 'aria-label': 'Giorno precedente', onclick: () => ctx.setTDate(shiftDay(d, -1)) }, '‹'),
    h('span', {}, d === today ? `${dateLabel(d)} · Oggi` : dateLabel(d)),
    h('button', { 'aria-label': 'Giorno successivo', onclick: () => ctx.setTDate(shiftDay(d, 1)) }, '›'));
}

async function withDay(box, ctx, fn) {
  loading(box);
  try {
    const day = await tennisLiveDay(ctx.state.tdate);
    if (!day || !(day.tournaments || []).length) return message(box, 'Nessuna partita in questo giorno, oppure il programma non è ancora uscito (i tornei lo pubblicano di solito la sera prima).');
    await fn(day);
  } catch (e) { console.error(e); message(box, 'Non riesco a leggere i dati. Controlla la connessione e riprova.'); }
}

export function tennisLeg(m, sel) {
  return { sport: 'tennis', gameId: m.id, kind: sel.kind, side: sel.side, line: sel.line ?? null, key: sel.key || null,
    label: sel.label, name: sel.label, gameLabel: `${m.a.sn} – ${m.b.sn}`, prob: sel.p, odds: sel.odds || null };
}
function betCell(ctx, m, sel, title) {
  return h('button', { class: 'vw-tm', onclick: () => ctx.openBetSheet({ leg: tennisLeg(m, sel), prob: sel.p, odds: sel.odds || null }) },
    h('span', { class: 'l' }, title), h('b', {}, pct(sel.p)), h('small', {}, `min ${odds(minOdds(sel.p))}`));
}

// ── Home: consigliati ──
export function renderTennisHome(box, ctx) {
  withDay(box, ctx, (day) => {
    const byId = {};
    for (const t of day.tournaments) for (const m of t.matches) byId[m.id] = m;
    const n = Object.keys(byId).length;
    fill(box,
      h('div', { class: 'vw-h2' }, h('h2', {}, 'Consigliati'), h('span', {}, `${(day.picks || []).length} del giorno`)),
      (day.picks || []).length ? day.picks.map((p) => {
        const m = byId[p.matchId];
        return h('div', { class: 'sp-card sc-pick' },
          h('div', { style: { flex: '1', minWidth: '0' } },
            h('div', { class: 'nm' }, p.label),
            h('div', { class: 'sub' }, `${p.a} – ${p.b}${m ? ' · ' + stateText(m) : ''}`),
            h('div', { class: 'sub' }, `probabilità ${pct(p.p)} · quota minima ${odds(p.minOdds)}`)),
          h('div', { class: 'sc-pick-actions' },
            m && m.state === 'pre' ? h('button', { class: 'sp-btn sm over', onclick: () => ctx.openBetSheet({ leg: tennisLeg(m, p), prob: p.p }) }, 'Gioca') : null,
            h('button', { class: 'sp-btn sm', onclick: () => ctx.openTMatch(p.matchId) }, 'Partita')));
      }) : h('div', { class: 'sp-card vw-msg' }, day.tournaments.every((t) => t.special) ? 'Oggi solo tornei con formato speciale: niente consigliati.' : 'Oggi nessuna selezione supera i controlli.'),
      note('Vincente, 1° set, giochi totali e handicap giochi: per ogni partita la selezione più probabile tra quelle che sulle partite passate (oltre 8.000 consigliati) sono riuscite quanto previsto. Solo giocatori con almeno 20 partite in archivio. Gioca solo se il tuo sito paga più della quota minima.'),
      h('div', { class: 'sp-card vw-msg', style: { padding: '14px' } }, `${n} partite in ${day.tournaments.length} tabelloni · `,
        h('button', { class: 'sp-link', onclick: () => ctx.goTab('partite') }, 'Vedi tutte')));
  });
}

// ── Partite: per torneo ──
function matchRow(ctx, m) {
  const started = m.state !== 'pre';
  const pl = (p, side) => h('div', { class: m.w === side ? 'win' : '' }, h('span', {}, name(p), p.c ? h('small', {}, ` ${p.c}`) : null),
    started ? h('b', { class: 'tn-sets' }, (m.s || []).map((x) => (side === 1 ? x[0] : x[1])).join(' ')) : null);
  return h('button', { class: 'sc-row tn-row', onclick: () => ctx.openTMatch(m.id) },
    h('div', { class: 'sc-time' + (m.state === 'in' ? ' live' : '') }, m.state === 'pre' ? time(m.d) : m.state === 'in' ? 'LIVE' : 'Fin.'),
    h('div', { class: 'sc-teams' }, pl(m.a, 1), pl(m.b, 2)),
    m.p != null ? h('div', { class: 'tn-p' }, h('span', {}, pct(m.p)), h('span', {}, pct(1 - m.p))) : h('div', { class: 'tn-p' }));
}

export function renderTennisDay(box, ctx) {
  withDay(box, ctx, (day) => {
    const search = h('input', { class: 'sp-input', type: 'search', placeholder: 'Cerca giocatore o torneo', value: ctx.state.tennisSearch || '', 'aria-label': 'Cerca giocatore o torneo', style: { height: '44px' },
      oninput: (e) => { ctx.state.tennisSearch = e.target.value; draw(); } });
    const list = h('div', { style: { display: 'flex', flexDirection: 'column', gap: '12px' } });
    const draw = () => {
      const q = fold(ctx.state.tennisSearch || '');
      const groups = day.tournaments.map((t) => [t, t.matches.filter((m) => !q || fold(t.name).includes(q) || fold(m.a.n).includes(q) || fold(m.b.n).includes(q))]).filter(([, ms]) => ms.length);
      fill(list, groups.length ? groups.map(([t, ms]) => h('div', { class: 'sp-card sc-league' },
        h('div', { class: 'sc-league-h' }, h('span', {}, `${t.tour} · ${t.name}`), h('span', { style: { display: 'flex', gap: '6px', alignItems: 'center' } }, surfChip(t.surface), `${ms.length}`)),
        t.special ? h('div', { class: 'sub', style: { padding: '0 14px 8px', fontSize: '12px', color: 'var(--muted)' } }, 'Formato speciale: solo risultati, niente probabilità.') : null,
        ms.map((m) => matchRow(ctx, m)))) : h('div', { class: 'sp-card vw-msg' }, 'Nessuna partita.'));
    };
    fill(box, search, list);
    draw();
  });
}

// ── Scheda partita ──
export function renderTennisMatch(box, ctx) {
  loading(box);
  const { id } = ctx.state.tmatch;
  Promise.all([loadMatch(ctx.state.tdate, id), tennisLiveDay(ctx.state.tdate).catch(() => null)]).then(([doc_, day]) => {
    if (!doc_) return message(box, 'Partita non trovata.');
    const live = (day?.tournaments || []).flatMap((t) => t.matches).find((m) => m.id === id);
    const f = live ? { ...doc_.fixture, state: live.state, st: live.st, detail: live.detail, s: live.s, w: live.w } : doc_.fixture;
    const b = doc_.board;
    const sec = ctx.state.tsection || 'esito';
    const head = h('div', { class: 'sp-card sc-head' },
      h('div', { class: 'sub' }, `${f.tname}${f.r ? ' · ' + itRound(f.r) : ''}`),
      h('div', { style: { display: 'flex', justifyContent: 'center', gap: '6px' } }, surfChip(f.surf), h('span', { class: 'vw-tag', style: { color: 'var(--text-2)', background: 'rgba(255,255,255,0.06)' } }, `al meglio dei ${b?.bo || 3} set`)),
      h('div', { class: 'tn-head' },
        h('div', { class: f.w === 1 ? 'win' : '' }, h('b', {}, name(f.a)), h('small', {}, f.a.c || '')),
        h('div', { class: 'tn-mid' }, h('b', {}, f.state === 'pre' ? time(f.d) : setsText(f) || '—'), h('span', { class: f.state === 'in' ? 'live' : '' }, f.state === 'pre' ? dateLabel(new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Rome' }).format(new Date(f.d))) : `${stateText(f)}${f.state === 'in' && f.detail ? ' · ' + itDetail(f.detail) : ''}`)),
        h('div', { class: 'r' + (f.w === 2 ? ' win' : '') }, h('b', {}, name(f.b)), h('small', {}, f.b.c || ''))));
    const tabs = h('div', { class: 'ap-seg', style: { gridTemplateColumns: 'repeat(3, minmax(0, 1fr))' } },
      [['esito', 'Esito'], ['giochi', 'Giochi'], ['forma', 'Forma']].map(([k, l]) =>
        h('button', { 'aria-pressed': String(sec === k), onclick: () => { ctx.state.tsection = k; renderTennisMatch(box, ctx); } }, l)));
    let body;
    if (sec === 'forma') body = forma(f, doc_);
    else if (!b) body = h('div', { class: 'sp-card vw-msg' }, 'Formato speciale (set più corti): niente probabilità per questa partita.');
    else if (f.state !== 'pre') body = h('div', { class: 'sp-card vw-msg' }, f.state === 'in' ? 'Partita in corso: i mercati pre-partita non sono più giocabili.' : 'Partita finita.');
    else body = sec === 'esito' ? esito(ctx, f, b) : giochi(ctx, f, b);
    fill(box, head, tabs, body);
  }).catch((e) => { console.error(e); message(box, 'Non riesco a leggere la partita.'); });
}

function esito(ctx, f, b) {
  const A = f.a.sn, B = f.b.sn, need = b.bo === 5 ? 3 : 2;
  const s = (kind, side, p, label, extra = {}) => ({ kind, side, p, label, ...extra });
  const setKeys = Object.keys(b.sets).sort((x, y) => (Number(y[0]) - Number(y[2])) - (Number(x[0]) - Number(x[2])) || Number(y[0]) - Number(x[0]));
  return h('div', { class: 'sp-card vw-tm-box', style: { padding: '12px' } },
    b.src === 'mercato' ? h('div', { class: 'sub', style: { fontSize: '12px', color: 'var(--brand-hi)' } },
      `Quote di riferimento: ${b.book}. Migliori prezzi: ${A} ${num(b.odds?.a?.[0], 2)} (${b.odds?.a?.[1] || '—'}), ${B} ${num(b.odds?.b?.[0], 2)} (${b.odds?.b?.[1] || '—'}). Il nostro modello dava ${A} ${pct(b.pModel)}.`) : null,
    row('Vincente', betCell(ctx, f, s('win', 'a', b.win, `${A} vince`, { odds: b.odds?.a?.[0] }), A), betCell(ctx, f, s('win', 'b', 1 - b.win, `${B} vince`, { odds: b.odds?.b?.[0] }), B)),
    row('1° set', betCell(ctx, f, s('set1', 'a', b.set1, `${A} vince il 1° set`), A), betCell(ctx, f, s('set1', 'b', 1 - b.set1, `${B} vince il 1° set`), B)),
    row('Set', betCell(ctx, f, s('sets_over', 'yes', b.setsOver, `Almeno ${need + 1} set`), `${need + 1}+ set`), betCell(ctx, f, s('sets_over', 'no', 1 - b.setsOver, `Finisce in ${need} set`), `In ${need} set`)),
    row('Tie-break', betCell(ctx, f, s('tb', 'yes', b.tb, 'Almeno un tie-break'), 'Sì'), betCell(ctx, f, s('tb', 'no', 1 - b.tb, 'Nessun tie-break'), 'No')),
    h('div', { class: 'tn-exact' }, h('small', {}, 'Risultato esatto in set'),
      h('div', { class: 'sc-pm' }, setKeys.map((k) => {
        const [x, y] = k.split('-');
        return betCell(ctx, f, s('sets', null, b.sets[k], `Risultato ${Number(x) > Number(y) ? A : B} ${Math.max(x, y)}-${Math.min(x, y)}`, { key: k }), `${Number(x) > Number(y) ? A : B} ${Math.max(x, y)}-${Math.min(x, y)}`);
      }))),
    note(b.src === 'mercato' ? 'Vincente dalle quote reali senza margine; tutti gli altri mercati dal calcolo punto per punto partendo da quella probabilità. Ritiro o walkover: la selezione si rimborsa.'
      : 'Probabilità dal nostro modello: forza dei giocatori (Elo per superficie, su oltre 50.000 partite) e calcolo punto per punto. Verificate sulle partite passate: vincente, 1° set e risultato in set sono risultati calibrati. Ritiro o walkover: la selezione si rimborsa.'));
}

function giochi(ctx, f, b) {
  const A = f.a.sn, B = f.b.sn;
  const tot = (b.total && LINES[b.bo]) || [];
  return h('div', { class: 'sp-card vw-tm-box', style: { padding: '12px' } },
    h('div', { class: 'sub', style: { fontSize: '12.5px', color: 'var(--text-2)' } }, `Giochi attesi ${num(b.expGames)}`),
    tot.map((L) => {
      const p = b.total[k_(L)];
      return row(`Totale ${num(L)}`, betCell(ctx, f, { kind: 'total', side: 'over', line: L, p, label: `Over ${num(L)} giochi` }, `Over ${num(L)}`),
        betCell(ctx, f, { kind: 'total', side: 'under', line: L, p: 1 - p, label: `Under ${num(L)} giochi` }, `Under ${num(L)}`));
    }),
    h('div', { class: 'tn-exact' }, h('small', {}, 'Handicap giochi')),
    HCP.flatMap((H) => {
      const m = b.hcp['m' + k_(H)], pl = b.hcp['p' + k_(H)];
      return [
        row(`${A.split(' ').pop()} −${num(H)}`, betCell(ctx, f, { kind: 'hcp', side: 'a', line: -H, p: m, label: `${A} −${num(H)} giochi` }, `${A} −${num(H)}`),
          betCell(ctx, f, { kind: 'hcp', side: 'b', line: H, p: 1 - m, label: `${B} +${num(H)} giochi` }, `${B} +${num(H)}`)),
        row(`${B.split(' ').pop()} −${num(H)}`, betCell(ctx, f, { kind: 'hcp', side: 'b', line: -H, p: 1 - pl, label: `${B} −${num(H)} giochi` }, `${B} −${num(H)}`),
          betCell(ctx, f, { kind: 'hcp', side: 'a', line: H, p: pl, label: `${A} +${num(H)} giochi` }, `${A} +${num(H)}`))];
    }),
    note('Giochi totali e handicap: calibrati sulle partite passate (il modello tiene conto anche della forma del giorno, che rende le partite più spesso a senso unico).'));
}

function forma(f, d) {
  const side = (p, x) => h('section', { class: 'sp-card pl-sec' },
    h('h2', {}, name(p), h('span', { class: 'vw-tag', style: { color: 'var(--text-2)', background: 'rgba(255,255,255,0.06)' } }, `Elo ${x?.elo ?? '—'}`)),
    x ? h('div', { class: 'sub' }, `Ultimi 12 mesi ${x.year[0]}-${x.year[1]} · su ${SURF[f.surf]?.toLowerCase() || f.surf} ${x.surf[0]}-${x.surf[1]} · partite in archivio ${x.n}`) : null,
    (x?.last || []).map((r) => h('div', { class: 'bt-leg' }, h('span', {}, `${dateLabel(r.d)} · ${r.op}`, h('small', {}, ` · ${r.t}${r.r ? ', ' + itRound(r.r).toLowerCase() : ''}`)),
      h('span', { class: `bt-res ${r.w ? 'won' : 'lost'}` }, `${r.w ? 'V' : 'P'} ${r.s}`))),
    x && x.n < 20 ? note('Poche partite in archivio: probabilità meno sicure.') : null);
  const hh = d.h2h || { a: 0, b: 0, last: [] };
  return [
    h('section', { class: 'sp-card pl-sec' }, h('h2', {}, 'Precedenti', h('span', { class: 'vw-tag', style: { color: 'var(--text-2)', background: 'rgba(255,255,255,0.06)' } }, `${f.a.sn} ${hh.a} – ${hh.b} ${f.b.sn}`)),
      hh.last.length ? hh.last.map((r) => h('div', { class: 'bt-leg' }, h('span', {}, `${dateLabel(r.d)} · ${r.t}`, h('small', {}, ` · ${SURF[r.surf] || ''}`)),
        h('span', { class: `bt-res ${r.w ? 'won' : 'lost'}` }, `${r.w ? f.a.sn : f.b.sn} ${r.s}`))) : h('div', { class: 'sub' }, 'Nessun precedente in archivio (dal 2021).')),
    side(f.a, d.form?.a), side(f.b, d.form?.b)];
}

// ── Giocatori del giorno ──
export function renderTennisPlayers(box, ctx) {
  withDay(box, ctx, (day) => {
    const input = h('input', { class: 'sp-input', type: 'search', placeholder: 'Cerca giocatore (es. Sinner)', value: ctx.state.tennisPlayerSearch || '', 'aria-label': 'Cerca giocatore', style: { height: '44px' } });
    const list = h('div', { style: { display: 'flex', flexDirection: 'column', gap: '10px' } });
    const draw = () => {
      ctx.state.tennisPlayerSearch = input.value;
      const q = fold(input.value.trim());
      if (q.length < 3) return fill(list, h('div', { class: 'sp-card vw-msg' }, 'Scrivi almeno 3 lettere: cerco tra i giocatori in campo in questo giorno.'));
      const found = day.tournaments.flatMap((t) => t.matches.filter((m) => fold(m.a.n).includes(q) || fold(m.b.n).includes(q)).map((m) => [t, m]));
      fill(list, found.length ? found.map(([t, m]) => h('div', { class: 'sp-card sc-league' }, h('div', { class: 'sc-league-h' }, h('span', {}, `${t.tour} · ${t.name}`), surfChip(t.surface)), matchRow(ctx, m)))
        : h('div', { class: 'sp-card vw-msg' }, 'Nessun giocatore con questo nome in questo giorno.'));
    };
    input.addEventListener('input', draw);
    fill(box, input, list);
    draw();
  });
}

// ── Verifica dei consigliati ──
export function renderTennisVerify(box, ctx) {
  loading(box);
  loadTennisVerification().then((v) => {
    const per = ctx.state.verifyPeriod || '30';
    if (!v || !v[per]?.total?.n) return message(box, 'Ancora nessun consigliato verificato: si controllano a partita finita. Sulle partite passate (luglio 2024 – dicembre 2026) la regola dei consigliati è riuscita il 75% delle volte, con il 74% previsto.');
    const t = v[per].total;
    const KIND = { win: 'Vincente', set1: '1° set', total: 'Giochi totali', hcp: 'Handicap giochi' };
    fill(box,
      h('div', { class: 'vw-row' }, [['7', '7 giorni'], ['30', '30 giorni'], ['tutto', 'Tutto']].map(([k, l]) =>
        h('button', { class: 'vw-chip sq', 'aria-pressed': String(per === k), onclick: () => { ctx.state.verifyPeriod = k; renderTennisVerify(box, ctx); } }, l))),
      h('div', { class: 'sp-card', style: { padding: '16px' } },
        h('div', { style: { fontFamily: 'var(--display)', fontSize: '26px', fontWeight: '700', color: 'var(--over)' } }, `${t.won} su ${t.n} · ${pct(t.rate)}`),
        h('div', { class: 'sub' }, `consigliati riusciti; la probabilità media prevista era ${pct(t.expected)} (le due cifre devono essere vicine)`)),
      Object.entries(v[per].byKind).map(([k, x]) => h('div', { class: 'pl-dvp', style: { fontSize: '13px' } }, h('span', { class: 'nm' }, KIND[k] || k),
        h('div', { class: 'tr' }, h('i', { style: { width: (x.rate * 100) + '%', background: 'var(--over)' } })), h('b', { style: { width: '70px', textAlign: 'right' } }, `${pct(x.rate)} · ${x.won}/${x.n}`))),
      (v.days || []).slice().reverse().map((d) => h('div', { class: 'sp-card', style: { padding: '12px', display: 'flex', flexDirection: 'column', gap: '6px' } },
        h('b', { style: { fontSize: '13px' } }, dateLabel(d.date)),
        d.picks.map((p) => h('div', { class: 'bt-leg' }, h('span', {}, `${p.label} · ${p.a} – ${p.b}`),
          h('span', { class: `bt-res ${p.result || ''}` }, p.result ? ({ won: 'vinto', lost: 'perso', void: 'annullato' }[p.result]) : 'da giocare'))))));
  }).catch(() => message(box, 'Non riesco a leggere la verifica.'));
}
