// Schedine: l'utente sceglie sport, competizioni, numero di selezioni, stile e finestra; l'algoritmo (lib/slips.js)
// propone fino a 3 schedine. Per ogni selezione si scrive la quota del proprio sito: l'app calcola quota totale e valore.
import { h, fill, toast } from './lib/dom.js';
import { nbaPool, eligible, propose, proposeAt, minOdds, TARGET_TOL } from './lib/slips.js';
import { loadDay as loadNbaDay, loadAllGames, currentSlate, shiftDay } from './nba.js';
import { loadSoccerDay } from './soccer.js';
import { loadTennisDay } from './tennis.js';
import { openSlipWith } from './betsui.js';
import { doc, getDoc } from '../vendor/firebase.js';
import { db } from './fb.js';

const pct = (p) => `${Math.round(p * 100)}%`;
const num2 = (x) => (x == null ? '—' : Number(x).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const parse = (s) => { const v = parseFloat(String(s || '').replace(',', '.')); return Number.isFinite(v) ? v : null; };
const time = (iso) => new Intl.DateTimeFormat('it-IT', { weekday: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }).format(new Date(iso));
const romeDay = (d) => new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Rome' }).format(d);
export const SPORT_LABEL = { nba: 'NBA', calcio: 'Calcio', tennis: 'Tennis' };
export const STYLES = [['safe', 'Più sicura', null], ['t23', 'Quota 2–3', [2, 3]], ['t35', 'Quota 3–5', [3, 5]], ['t510', 'Quota 5–10', [5, 10]], ['custom', 'Quota a scelta', null]];
// quote del menu "Quota a scelta"
export const TARGETS = [1.5, 1.75, 2, 2.25, 2.5, 2.75, 3, 3.5, 4, 4.5, 5, 6, 7, 8, 10, 12, 15, 20];
const WINDOWS = [[12, 'Prossime 12 ore'], [24, 'Prossime 24 ore'], [48, 'Prossime 48 ore']];

// Tutte le selezioni dei prossimi due giorni (si leggono una volta ogni pochi minuti)
let poolCache = null;
export async function loadPool(force = false) {
  if (!force && poolCache && Date.now() - poolCache.t < 4 * 60e3) return poolCache.v;
  const now = new Date();
  const days = [romeDay(now), romeDay(new Date(now.getTime() + 864e5)), romeDay(new Date(now.getTime() + 2 * 864e5))];
  const slates = [...new Set([currentSlate(), shiftDay(currentSlate(), 1)])];
  const safe = (pr) => pr.catch(() => null);
  const [soccer, tennis, nba] = await Promise.all([
    Promise.all(days.map((d) => safe(loadSoccerDay(d)))),
    Promise.all(days.map((d) => safe(loadTennisDay(d)))),
    Promise.all(slates.map(async (d) => { const day = await safe(loadNbaDay(d)); return day ? nbaPool(day, await safe(loadAllGames(d, day)) || []) : []; }))]);
  const all = [...soccer.flatMap((x) => x?.pool || []), ...tennis.flatMap((x) => x?.pool || []), ...nba.flat()];
  const seen = new Set();
  const v = all.filter((x) => { const k = `${x.sport}|${x.matchId}|${x.label}`; if (seen.has(k)) return false; seen.add(k); return true; });
  poolCache = { t: Date.now(), v };
  return v;
}

// Schedine del giorno (fissate dal server alle 11 e verificate a partite finite)
async function loadDaily() {
  const get = async (...p) => { try { const x = await getDoc(doc(db, ...p)); return x.exists() ? x.data() : null; } catch { return null; } };
  const [day, verif] = await Promise.all([get('sports', 'slips', 'days', romeDay(new Date())), get('sports', 'slips', 'meta', 'verification')]);
  return { day, verif };
}
const RES = { won: ['✓', 'won'], lost: ['✗', 'lost'], void: ['↩', 'void'] };
function dailyCard(ctx, daily) {
  const slips = daily.day?.slips || [];
  const t = daily.verif?.['30']?.total;
  return h('div', { class: 'sp-card sl-daily' },
    h('div', { class: 'sl-head' }, h('b', {}, 'Schedine del giorno'), h('span', {}, 'fissate alle 11, verificate')),
    slips.length ? slips.map((s) => (!s.result && s.legs.every((x) => new Date(x.start) - Date.now() > 10 * 60e3)
      ? slipCard(ctx, { ...s, ev: s.bookOdds ? s.p * s.bookOdds - 1 : null }, s.name)
      : h('div', { class: 'sl-dslip' },
        h('div', { class: 'top' }, h('b', {}, s.name), h('span', {}, `probabilità ${pct(s.p)} · quota minima ${num2(s.minOdds)}`),
          s.result ? h('span', { class: `bt-res ${s.result}` }, { won: 'vinta', lost: 'persa', void: 'annullata' }[s.result]) : h('span', { class: 'bt-res' }, 'in corso')),
        s.legs.map((x) => h('div', { class: 'sl-dleg' }, h('span', { class: `sl-tag ${x.sport}` }, SPORT_LABEL[x.sport]),
          h('span', { class: 'l' }, `${x.label} · ${x.match} · ${time(x.start)}`), h('span', { class: `r ${RES[x.result]?.[1] || ''}` }, RES[x.result]?.[0] || pct(x.p)))))))
      : h('div', { class: 'sub' }, 'Le schedine di oggi si fissano alle 11.'),
    h('div', { class: 'sub' }, t?.n ? `Ultimi 30 giorni: ${t.won} schedine riuscite su ${t.n} (${pct(t.rate)}); probabilità media prevista ${pct(t.expected)}.` : 'Verifica: ancora nessuna schedina conclusa.'));
}

export function renderSlips(box, ctx) {
  const st = (ctx.state.slips ||= { sports: ['nba', 'calcio', 'tennis'], groups: null, n: 3, style: 'safe', windowH: 24, showGroups: false, target: 4 });
  st.target ||= 4;
  fill(box, h('div', { class: 'vw-msg' }, h('div', { class: 'sp-spinner', style: { margin: '0 auto' } })));
  Promise.all([loadPool(), loadDaily().catch(() => ({}))]).then(([pool, daily]) => draw(box, ctx, st, pool, daily))
    .catch((e) => { console.error(e); fill(box, h('div', { class: 'sp-card vw-msg' }, 'Non riesco a leggere le partite. Riprova tra poco.')); });
}

function draw(box, ctx, st, pool, daily = {}) {
  const now = new Date();
  const base = eligible(pool, { now, windowH: st.windowH });
  const sports = new Set(st.sports);
  // competizioni disponibili (dello sport scelto, con partite nella finestra)
  const groups = new Map();
  for (const x of base) if (sports.has(x.sport)) {
    const g = groups.get(x.group) || { id: x.group, name: x.groupName, sport: x.sport, matches: new Set() };
    g.matches.add(x.matchId); groups.set(x.group, g);
  }
  const chosenGroups = st.groups ? new Set(st.groups.filter((g) => groups.has(g))) : null;
  const style = STYLES.find((s) => s[0] === st.style);
  const mixOn = st.mix !== false && sports.size > 1;
  const custom = st.style === 'custom';
  if (!custom && st.n === 'auto') st.n = 3;
  const filters = { now, windowH: st.windowH, sports, groups: chosenGroups && chosenGroups.size ? chosenGroups : null, mix: mixOn ? true : null };
  const slips = custom ? proposeAt(pool, { ...filters, target: st.target, n: st.n === 'auto' ? null : st.n, count: 3 }) : propose(pool, { ...filters, n: st.n,
    mode: style[2] ? 'target' : 'safe', lo: style[2]?.[0], hi: style[2]?.[1], count: 3 });
  const redraw = () => draw(box, ctx, st, pool, daily);
  const chip = (on, label, onclick) => h('button', { class: 'vw-chip', 'aria-pressed': String(on), onclick }, label);

  const nMatches = new Set(base.filter((x) => sports.has(x.sport)).map((x) => x.sport + x.matchId)).size;
  fill(box,
    dailyCard(ctx, daily),
    h('div', { class: 'vw-h2' }, h('h2', {}, 'Crea la tua'), h('span', {}, 'scegli e l’algoritmo propone')),
    h('div', { class: 'sp-card sl-opts' },
      h('div', { class: 'sl-row' }, h('small', {}, 'Sport'), h('div', { class: 'vw-row' }, Object.entries(SPORT_LABEL).map(([k, l]) => chip(sports.has(k), l, () => {
        st.sports = sports.has(k) ? st.sports.filter((x) => x !== k) : [...st.sports, k];
        if (!st.sports.length) st.sports = [k];
        redraw();
      }))), sports.size > 1 ? h('div', { class: 'vw-row' }, chip(mixOn, 'Mescola gli sport', () => { st.mix = !mixOn; redraw(); }),
        h('span', { class: 'sl-hint' }, mixOn ? 'almeno una giocata per ogni sport scelto' : 'le più probabili, di qualsiasi sport')) : null),
      h('div', { class: 'sl-row' }, h('small', {}, 'Competizioni'),
        h('div', { class: 'vw-row' }, chip(!chosenGroups || !chosenGroups.size, 'Tutte', () => { st.groups = null; redraw(); }),
          h('button', { class: 'sp-link', onclick: () => { st.showGroups = !st.showGroups; redraw(); } }, st.showGroups ? 'Chiudi elenco' : `Scegli (${groups.size})`)),
        st.showGroups ? h('div', { class: 'vw-row sl-groups' }, [...groups.values()].sort((a, b) => b.matches.size - a.matches.size || a.name.localeCompare(b.name)).map((g) =>
          chip(!!chosenGroups?.has(g.id), `${g.name} · ${g.matches.size}`, () => {
            const cur = new Set(st.groups || []);
            cur.has(g.id) ? cur.delete(g.id) : cur.add(g.id);
            st.groups = cur.size ? [...cur] : null; redraw();
          }))) : null),
      h('div', { class: 'sl-row' }, h('small', {}, 'Stile'), h('div', { class: 'vw-row' }, STYLES.map(([k, l]) => chip(st.style === k, l, () => {
        if (k === 'custom' && st.style !== 'custom') st.n = 'auto';
        st.style = k; redraw();
      })))),
      custom ? h('div', { class: 'sl-row sl-target' }, h('small', {}, 'Quota che vuoi'),
        h('div', { class: 'sl-target-in' },
          h('select', { class: 'sp-input vw-sel', 'aria-label': 'Quota che vuoi', onchange: (e) => { st.target = Number(e.target.value); redraw(); } },
            TARGETS.map((q) => h('option', { value: String(q), selected: q === st.target }, num2(q)))),
          h('span', {}, `l’algoritmo cerca la schedina migliore con quota minima tra ${num2(st.target * (1 - TARGET_TOL))} e ${num2(st.target * (1 + TARGET_TOL))}`))) : null,
      h('div', { class: 'sl-row' }, h('small', {}, 'Selezioni'), h('div', { class: 'vw-row' },
        custom ? chip(st.n === 'auto', 'Automatico', () => { st.n = 'auto'; redraw(); }) : null,
        [2, 3, 4, 5].map((n) => chip(st.n === n, String(n), () => { st.n = n; redraw(); })))),
      h('div', { class: 'sl-row' }, h('small', {}, 'Quando'), h('div', { class: 'vw-row' }, WINDOWS.map(([w, l]) => chip(st.windowH === w, l, () => { st.windowH = w; redraw(); })))),
      h('div', { class: 'sub' }, `${nMatches} partite utilizzabili${chosenGroups && chosenGroups.size ? ` (${chosenGroups.size} competizioni scelte)` : ''}`)),
    slips.length ? slips.map((s, i) => slipCard(ctx, s, i)) : h('div', { class: 'sp-card vw-msg' },
      nMatches < (st.n === 'auto' ? 2 : st.n) ? `Servono almeno ${st.n === 'auto' ? 2 : st.n} partite diverse: allarga la finestra, aggiungi sport o competizioni, oppure scegli meno selezioni.`
        : custom ? `Nessuna schedina con quota vicina a ${num2(st.target)}: prova un’altra quota${st.n === 'auto' ? '' : ' o un altro numero di selezioni'}.`
          : 'Nessuna combinazione nella fascia di quota scelta: prova un’altra quota o un altro numero di selezioni.'),
    custom && slips.length ? h('p', { class: 'vw-tm-note' }, 'Schedine create su tua richiesta: non entrano nella Verifica (lì contano solo le schedine del giorno).') : null,
    h('p', { class: 'vw-tm-note' }, 'Una selezione per partita, solo mercati verificati sulle partite passate (o con la quota di riferimento del mercato). La probabilità della schedina è il prodotto delle probabilità: più selezioni = meno probabilità. Scrivi le quote del tuo sito: conviene solo se la quota totale supera la quota minima. Nessuna schedina è sicura.'));
}

function slipCard(ctx, s, i) {
  const title = typeof i === 'string' ? i : `Schedina ${i + 1}`;
  const odds = s.legs.map((x) => x.odds || null);
  const total = h('b', {});
  const verdict = h('div', { class: 'sl-verdict' });
  const upd = () => {
    const all = odds.every((o) => o && o > 1);
    const t = all ? odds.reduce((a, o) => a * o, 1) : null;
    total.textContent = t ? num2(t) : '—';
    if (!t) { fill(verdict, 'Scrivi la quota del tuo sito per ogni selezione.'); verdict.className = 'sl-verdict'; return; }
    const ev = s.p * t - 1;
    verdict.className = `sl-verdict ${ev >= 0 ? 'ok' : 'no'}`;
    fill(verdict, ev >= 0 ? `Conviene: valore atteso +${Math.round(ev * 100)}% (quota ${num2(t)} sopra la minima ${num2(s.minOdds)})`
      : `Non conviene: valore atteso ${Math.round(ev * 100)}% (quota ${num2(t)} sotto la minima ${num2(s.minOdds)})`);
  };
  const real = s.style === 'real';
  const card = h('div', { class: `sp-card sl-card${typeof i === 'string' ? ' daily' : ''}${real ? ' sl-real' : ''}` },
    real ? h('div', { class: 'sl-real-badge' }, '★ Quote reali già inserite') : null,
    h('div', { class: 'sl-head' }, h('b', { class: real ? 'sl-glow' : '' }, title), h('span', {}, `probabilità ${pct(s.p)} · quota minima ${num2(s.minOdds)}`)),
    s.legs.map((x, j) => h('div', { class: 'sl-leg' },
      h('div', { class: 'l' }, h('span', { class: `sl-tag ${x.sport}` }, SPORT_LABEL[x.sport]), h('b', {}, x.label), x.star ? h('span', { style: { color: 'var(--warn)' } }, ' ★') : null,
        h('small', {}, `${x.match} · ${x.groupName} · ${time(x.start)}`),
        h('small', {}, `probabilità ${pct(x.p)} · quota minima ${num2(minOdds(x.p))}${x.odds ? ` · ${x.book} ${num2(x.odds)}` : ''}`)),
      h('input', { class: 'sp-input sl-odds', inputmode: 'decimal', 'aria-label': `Quota ${x.label}`, placeholder: 'quota', value: odds[j] ? num2(odds[j]) : '',
        oninput: (e) => { odds[j] = parse(e.target.value); upd(); } }))),
    h('div', { class: 'sl-total' }, h('span', {}, 'Quota totale'), total),
    verdict,
    s.bookOdds ? h('div', { class: 'sub' }, `Con le quote reali (${[...new Set(s.legs.map((x) => x.book).filter(Boolean))].join(', ')}) la schedina paga ${num2(s.bookOdds)}: valore ${s.ev >= 0 ? '+' : ''}${Math.round(s.ev * 100)}%. Sul tuo sito la quota può essere diversa: correggila nelle caselle.`) : null,
    h('button', { class: 'sp-btn over block', onclick: () => {
      if (!odds.every((o) => o && o > 1)) return toast('Scrivi la quota di ogni selezione (maggiore di 1).');
      openSlipWith(ctx, s.legs.map((x, j) => ({ ...x.leg, label: x.leg.label || x.label, odds: odds[j], prob: x.p })));
    } }, 'Salva nel registro'));
  upd();
  return card;
}
