// Registro delle giocate: salvataggio rapido, schedina, pagina Giocate.
import { doc, setDoc, updateDoc, deleteDoc, collection, query, orderBy, limit, onSnapshot, getDoc, serverTimestamp } from '../vendor/firebase.js';
import { auth, db } from './fb.js';
import { h, fill, toast } from './lib/dom.js';
import { MARKETS } from './lib/calc.js';
import { sideProb } from './lib/teammk.js';
import { stats, profitSeries, profitOf, comboOdds, possibleWin, bySite, siteOf } from './lib/betstats.js';
import { dayLabel, currentSlate, shiftDay } from './nba.js';
import { dateLabel } from './lib/dates.js';

const num = (x, d = 2) => (x == null || Number.isNaN(x) ? '—' : Number(x).toLocaleString('it-IT', { minimumFractionDigits: d, maximumFractionDigits: d }));
const eur = (x) => (x == null ? '—' : Number(x).toLocaleString('it-IT', { style: 'currency', currency: 'EUR' }));
const parseNum = (v) => { const x = parseFloat(String(v ?? '').replace(',', '.')); return Number.isFinite(x) ? x : null; };
const uid = () => auth.currentUser?.uid;

// ── Profilo: siti, ultima puntata, capitale iniziale ─────────
let profile = null;
export async function loadProfile() {
  if (profile) return profile;
  try { const s = await getDoc(doc(db, 'users', uid())); profile = s.exists() ? s.data() : {}; } catch { profile = {}; }
  profile.sites = profile.sites || [];
  return profile;
}
async function saveProfile(patch) {
  Object.assign(profile, patch);
  await setDoc(doc(db, 'users', uid()), { ...patch, updatedAt: serverTimestamp() }, { merge: true });
}

// ── Schedina in costruzione (resta sul telefono) ─────────────
const SLIP_KEY = 'sp-slip';
let slip = (() => { try { return JSON.parse(localStorage.getItem(SLIP_KEY) || '[]'); } catch { return []; } })();
let onSlipChange = () => {};
function saveSlip() { try { localStorage.setItem(SLIP_KEY, JSON.stringify(slip)); } catch { /* ignora */ } onSlipChange(); }
export function setSlipListener(fn) { onSlipChange = fn; }
export function slipBar(ctx) {
  if (!slip.length) return null;
  return h('button', { class: 'bt-slipbar', onclick: () => openSlipSheet(ctx) },
    h('span', {}, `Schedina · ${slip.length} ${slip.length === 1 ? 'selezione' : 'selezioni'}`),
    h('b', {}, `quota ${num(comboOdds(slip))}`), h('span', { class: 'bt-open' }, 'Apri'));
}

// Selezione di una giocata dal tabellone
function legFrom({ side, p, g, market, line, prob, odds, leg }) {
  if (leg) return leg;   // mercati di squadra: selezione già pronta
  return { ...(g.game.league === 'euroleague' ? { sport: 'euroleague' } : {}), gameId: g.game.id, playerId: p.id, name: p.name, team: p.team, opp: p.opp, market, line, side,
    odds: odds || null, prob: prob ?? null, gameLabel: `${g.game.away.abbr} @ ${g.game.home.abbr}` };
}
const signed = (x) => (x > 0 ? '+' : '') + num(x, 1);
const betDay = (b) => (['soccer', 'tennis'].includes((b.legs || [])[0]?.sport) ? dateLabel(b.date) : dayLabel(b.date));
const betDate = (ctx) => (ctx.state.sport === 'calcio' ? ctx.state.sdate : ctx.state.sport === 'tennis' ? ctx.state.tdate : ctx.state.date);
export const legText = (l) => {
  if (l.sport === 'soccer' || l.sport === 'tennis') return l.label || 'Selezione';
  if (l.team === true) {
    if (l.market === 'ml') return `${l.name} vincente`;
    if (l.market === 'spread') return `${l.name} ${signed(l.line)} handicap`;
    return `${l.side === 'over' ? 'Over' : 'Under'} ${num(l.line, 1)} punti totali`;
  }
  return `${l.name} ${l.side === 'over' ? 'Over' : 'Under'} ${num(l.line, 1)} ${MARKETS[l.market]?.[1] || l.market}`;
};
const legKey = (l) => (l.sport === 'tennis' ? ['tennis', l.gameId, l.kind, l.side, l.line, l.key].join('|') : l.sport === 'soccer' ? ['calcio', l.gameId, l.kind, l.key, l.side, l.line, l.scope, l.playerId].join('|')
  : [l.gameId, l.team === true ? 'squadra' : l.playerId, l.market, l.team === true ? l.side : ''].join('|'));

// Mercati di squadra: vincente, handicap (casa/trasferta), totale (Over/Under), con linea modificabile
export function openTeamBet(ctx, game, market, side) {
  const b = game.team;
  const first = side === 'home' || side === 'over';
  const m = market === 'ml' ? b.ml : b[market];
  const line0 = market === 'ml' ? null : market === 'spread' && !first ? -m.line : m.line;
  const name = market === 'total' ? `${game.away.abbr} @ ${game.home.abbr}` : (side === 'home' ? game.home.abbr : game.away.abbr);
  const leg = { gameId: game.id, team: true, name, market, side, line: line0, gameLabel: `${game.away.abbr} @ ${game.home.abbr}`,
    odds: m.odds[first ? 0 : 1] || null, prob: sideProb(b, market, side, line0) };
  const sel = { leg, prob: leg.prob, odds: leg.odds };
  if (market !== 'ml') {
    sel.editor = (onChange) => {
      const val = h('b', { class: 'bt-line' });
      const draw = () => { val.textContent = market === 'spread' ? signed(leg.line) : num(leg.line, 1); };
      const step = (d) => { leg.line = Math.round((leg.line + d) * 2) / 2; leg.prob = sel.prob = sideProb(b, market, side, leg.line);
        if (leg.line !== line0) { leg.odds = null; sel.odds = null; } else { leg.odds = sel.odds = m.odds[first ? 0 : 1] || null; }
        draw(); onChange(); };
      draw();
      return h('div', { class: 'sp-field' }, market === 'spread' ? 'Handicap' : 'Linea del totale',
        h('div', { class: 'bt-stepper' }, h('button', { class: 'sp-btn', 'aria-label': 'Meno mezzo punto', onclick: () => step(-0.5) }, '−'), val,
          h('button', { class: 'sp-btn', 'aria-label': 'Più mezzo punto', onclick: () => step(0.5) }, '+')));
    };
  }
  return openBetSheet(ctx, sel);
}

// ── Foglio che sale dal basso ────────────────────────────────
function sheet(title, build) {
  const prev = document.activeElement;
  const ov = h('div', { class: 'ap-menu', onclick: (e) => { if (e.target === ov) close(); } });
  const box = h('div', { class: 'ap-sheet bt-sheet', role: 'dialog', 'aria-modal': 'true', 'aria-label': title });
  function close() { ov.remove(); prev?.focus?.(); }
  ov.append(box); document.body.append(ov);
  build(box, close);
  return close;
}

function siteChips(state, onChange) {
  const wrap = h('div', { class: 'bt-chips' });
  const draw = () => fill(wrap,
    [...profile.sites, 'Altro'].map((s) => h('button', { class: 'vw-chip sq', 'aria-pressed': String(state.site === s), onclick: () => { state.site = s; draw(); onChange(); } }, s)),
    h('button', { class: 'vw-chip sq', onclick: async () => {
      const name = (prompt('Nome del sito (lo scrivi tu, resta salvato sul tuo account):') || '').trim().slice(0, 24);
      if (!name || profile.sites.includes(name)) return;
      await saveProfile({ sites: [...profile.sites, name].slice(0, 12) });
      state.site = name; draw(); onChange();
    } }, '+ Sito'));
  draw();
  return wrap;
}

function stakeChips(state, onChange) {
  const wrap = h('div', { class: 'bt-chips' });
  const input = h('input', { class: 'sp-input bt-small', inputmode: 'decimal', 'aria-label': 'Puntata in euro', value: state.stake ? num(state.stake) : '',
    oninput: () => { state.stake = parseNum(input.value); draw(); onChange(); } });
  const draw = () => {
    const opts = [5, 10, 20, 50];
    fill(wrap, opts.map((v) => h('button', { class: 'vw-chip sq', 'aria-pressed': String(state.stake === v),
      onclick: () => { state.stake = v; input.value = num(v); draw(); onChange(); } }, `${v} €`)),
    profile.lastStake && !opts.includes(profile.lastStake) ? h('button', { class: 'vw-chip sq', 'aria-pressed': String(state.stake === profile.lastStake),
      onclick: () => { state.stake = profile.lastStake; input.value = num(profile.lastStake); draw(); onChange(); } }, `Ultima ${num(profile.lastStake)} €`) : null);
  };
  draw();
  return [wrap, h('label', { class: 'sp-field' }, 'Puntata (€)', input)];
}

async function saveBet(bet) {
  const ref = doc(collection(db, 'users', uid(), 'bets'));
  await setDoc(ref, { ...bet, status: 'open', payout: null, manual: false, createdAt: serverTimestamp() });
  await saveProfile({ lastSite: bet.site || null, lastStake: bet.stake });
}

// Salvataggio rapido dalla scheda giocatore
export async function openBetSheet(ctx, sel) {
  await loadProfile();
  const leg = legFrom(sel);
  const st = { site: profile.lastSite || null, stake: profile.lastStake || null, odds: sel.odds || null };
  sheet('Salva giocata', (box, close) => {
    const oddsIn = h('input', { class: 'sp-input bt-odds', inputmode: 'decimal', 'aria-label': 'Quota', placeholder: 'es. 1,85', value: st.odds ? num(st.odds) : '' });
    const info = h('div', { class: 'bt-info' });
    const title = h('h2', {}, legText(leg));
    const sub = h('div', { class: 'bt-sub' });
    const drawHead = () => {
      title.textContent = legText(leg);
      sub.textContent = `${leg.gameLabel} · ${leg.sport === 'soccer' ? dateLabel(ctx.state.sdate) : leg.sport === 'tennis' ? dateLabel(ctx.state.tdate) : dayLabel(ctx.state.date)}${sel.prob != null ? ` · probabilità ${Math.round(sel.prob * 100)}% · quota minima ${num(Math.floor(100 / sel.prob + 0.5) / 100)}` : ''}`;
    };
    const upd = () => {
      drawHead();
      st.odds = parseNum(oddsIn.value);
      const evv = st.odds && sel.prob != null ? sel.prob * st.odds - 1 : null;
      fill(info,
        h('div', {}, h('small', {}, 'Vincita possibile'), h('b', {}, st.stake && st.odds ? eur(possibleWin(st.stake, st.odds)) : '—')),
        h('div', {}, h('small', {}, 'Valore atteso'), h('b', { style: { color: evv == null ? '' : evv >= 0 ? 'var(--over)' : 'var(--under)' } },
          evv == null ? '—' : `${evv >= 0 ? '+' : ''}${num(evv * 100, 1)}%`)));
    };
    oddsIn.addEventListener('input', upd);
    const check = () => {
      if (!st.odds || st.odds <= 1) { toast('Scrivi la quota (maggiore di 1).'); return false; }
      if (!st.stake || st.stake <= 0) { toast('Scegli la puntata.'); return false; }
      return true;
    };
    fill(box,
      title, sub,
      sel.editor ? sel.editor(() => { oddsIn.value = sel.odds ? num(sel.odds) : ''; upd(); }) : null,
      h('div', { class: 'sp-field' }, 'Sito', siteChips(st, upd)),
      h('label', { class: 'sp-field' }, 'Quota', oddsIn),
      ...stakeChips(st, upd),
      info,
      h('div', { class: 'bt-actions' },
        h('button', { class: 'sp-btn', onclick: () => {
          leg.odds = parseNum(oddsIn.value);
          if (!leg.odds || leg.odds <= 1) return toast('Scrivi la quota di questa selezione.');
          if (slip.some((l) => legKey(l) === legKey(leg))) return toast('Selezione già nella schedina.');
          slip.push({ ...leg }); saveSlip(); close(); toast('Aggiunta alla schedina.');
        } }, '+ Schedina'),
        h('button', { class: 'sp-btn over', onclick: async (e) => {
          if (!check()) return;
          e.target.disabled = true;
          try {
            await saveBet({ kind: 'single', date: betDate(ctx), site: st.site, stake: st.stake, odds: st.odds,
              legs: [{ ...leg, odds: st.odds }], desc: legText(leg) });
            close(); toast('Giocata salvata.');
          } catch { e.target.disabled = false; toast('Salvataggio non riuscito: controlla la connessione.'); }
        } }, 'Salva giocata')));
    upd();
  });
}

// Schedina proposta (sezione Schedine): sostituisce la schedina in corso e apre il salvataggio
export function openSlipWith(ctx, legs) {
  slip = legs.map((l) => ({ ...l }));
  saveSlip();
  openSlipSheet(ctx);
}

function openSlipSheet(ctx) {
  loadProfile().then(() => sheet('Schedina', (box, close) => {
    const st = { site: profile.lastSite || null, stake: profile.lastStake || null };
    const oddsIn = h('input', { class: 'sp-input bt-odds', inputmode: 'decimal', 'aria-label': 'Quota totale' });
    const info = h('div', { class: 'bt-info' });
    const legsBox = h('div', { class: 'bt-legs' });
    const upd = () => {
      const o = parseNum(oddsIn.value);
      fill(info, h('div', {}, h('small', {}, 'Quota totale'), h('b', {}, num(o))),
        h('div', {}, h('small', {}, 'Vincita possibile'), h('b', {}, st.stake && o ? eur(possibleWin(st.stake, o)) : '—')));
    };
    const drawLegs = () => {
      oddsIn.value = num(comboOdds(slip));
      fill(legsBox, slip.map((l, i) => h('div', { class: 'bt-leg' }, h('span', {}, legText(l), h('small', {}, ` · ${num(l.odds)}`)),
        h('button', { class: 'sp-link', 'aria-label': 'Togli selezione', onclick: () => { slip.splice(i, 1); saveSlip(); if (!slip.length) close(); else { drawLegs(); upd(); } } }, 'Togli'))));
    };
    oddsIn.addEventListener('input', upd);
    drawLegs();
    fill(box,
      h('h2', {}, `Schedina · ${slip.length} selezioni`), legsBox,
      h('label', { class: 'sp-field' }, 'Quota totale (prodotto delle quote, puoi correggerla)', oddsIn),
      h('div', { class: 'sp-field' }, 'Sito', siteChips(st, upd)),
      ...stakeChips(st, upd), info,
      h('div', { class: 'bt-actions' },
        h('button', { class: 'sp-btn danger', onclick: () => { slip = []; saveSlip(); close(); } }, 'Svuota'),
        h('button', { class: 'sp-btn over', onclick: async (e) => {
          const o = parseNum(oddsIn.value);
          if (slip.length < 2) return toast('Una schedina ha almeno 2 selezioni.');
          if (!o || o <= 1) return toast('Quota totale non valida.');
          if (!st.stake) return toast('Scegli la puntata.');
          e.target.disabled = true;
          try {
            await saveBet({ kind: 'multi', date: betDate(ctx), site: st.site, stake: st.stake, odds: o, legs: slip,
              desc: slip.length === 2 ? 'Doppia' : `Multipla da ${slip.length}` });
            slip = []; saveSlip(); close(); toast('Schedina salvata.');
          } catch { e.target.disabled = false; toast('Salvataggio non riuscito.'); }
        } }, 'Salva schedina')));
    upd();
  }));
}

// ── Pagina Giocate ───────────────────────────────────────────
let unsub = null;
export function renderBets(box, ctx) {
  if (unsub) { unsub(); unsub = null; }
  const tab = ctx.state.betsTab || 'open';
  fill(box, h('div', { class: 'vw-msg' }, h('div', { class: 'sp-spinner', style: { margin: '0 auto' } })));
  loadProfile().then(() => {
    unsub = onSnapshot(query(collection(db, 'users', uid(), 'bets'), orderBy('createdAt', 'desc'), limit(500)), (snap) => {
      if (!box.isConnected) { unsub?.(); unsub = null; return; }
      const bets = snap.docs.map((d) => ({ id: d.id, ...d.data() }));
      drawBets(box, ctx, bets, tab);
    }, () => fill(box, h('div', { class: 'sp-card vw-msg' }, 'Non riesco a leggere le giocate.')));
  });
}

function drawBets(box, ctx, bets, tab) {
  const caps = profile.siteCapital || {};
  const sites = bySite(bets, caps, profile.sites);
  let site = ctx.state.betsSite || null;
  if (site && !sites.some((x) => x.site === site)) site = ctx.state.betsSite = null;
  const all = bets;
  bets = site ? bets.filter((b) => siteOf(b) === site) : bets;
  const s = stats(bets, site ? caps[site] || 0 : profile.bankrollStart || 0);
  const series = profitSeries(bets);
  const shown = bets.filter((b) => (tab === 'open' ? b.status === 'open' : b.status !== 'open'));
  const redraw = () => drawBets(box, ctx, all, ctx.state.betsTab || 'open');
  fill(box,
    sites.length > 1 || (sites.length === 1 && site) ? h('div', { class: 'vw-row bt-sites', role: 'tablist', 'aria-label': 'Sito' },
      h('button', { class: 'vw-chip', 'aria-pressed': String(!site), onclick: () => { ctx.state.betsSite = null; redraw(); } }, 'Tutti i siti'),
      sites.map((x) => h('button', { class: 'vw-chip', 'aria-pressed': String(site === x.site), onclick: () => { ctx.state.betsSite = x.site; redraw(); } }, x.site))) : null,
    site ? h('div', { class: 'bt-site-h' }, h('b', {}, site), h('span', {}, 'bilancio solo delle giocate su questo sito')) : null,
    h('div', { class: 'bt-kpis' },
      kpi('Bankroll', eur(s.bankroll)), kpi('Profitto', (s.profit >= 0 ? '+' : '') + eur(s.profit), s.profit >= 0 ? 'var(--over)' : 'var(--under)'),
      kpi('Rendimento', s.roi == null ? '—' : `${s.roi >= 0 ? '+' : ''}${num(s.roi * 100, 1)}%`, s.roi == null ? '' : s.roi >= 0 ? 'var(--over)' : 'var(--under)'),
      kpi('Vincenti', s.winRate == null ? '—' : `${Math.round(s.winRate * 100)}%`)),
    series.length > 1 ? chart(series) : null,
    h('div', { class: 'bt-row2' },
      site ? h('button', { class: 'sp-btn', onclick: () => setCapital(site).then(redraw) }, caps[site] ? `Capitale su ${site} ${eur(caps[site])}` : `Imposta capitale su ${site}`)
        : h('button', { class: 'sp-btn', onclick: () => setCapital().then(redraw) }, profile.bankrollStart ? `Capitale iniziale ${eur(profile.bankrollStart)}` : 'Imposta capitale iniziale'),
      h('button', { class: 'sp-btn', onclick: () => openManual(ctx) }, '+ Giocata a mano')),
    !site && sites.length > 1 ? siteTable(sites, (x) => { ctx.state.betsSite = x; redraw(); }) : null,
    h('div', { class: 'ap-seg', style: { gridTemplateColumns: 'repeat(2, minmax(0, 1fr))' } },
      h('button', { 'aria-pressed': String(tab === 'open'), onclick: () => { ctx.state.betsTab = 'open'; drawBets(box, ctx, all, 'open'); } }, `Aperte (${s.openCount})`),
      h('button', { 'aria-pressed': String(tab !== 'open'), onclick: () => { ctx.state.betsTab = 'closed'; drawBets(box, ctx, all, 'closed'); } }, `Storico (${s.closedCount})`)),
    shown.length ? shown.map((b) => betCard(b, ctx)) : h('div', { class: 'sp-card vw-msg' },
      tab === 'open' ? 'Nessuna giocata aperta. Per salvarne una tocca una probabilità nella scheda di una partita o di un giocatore, un consigliato oppure una schedina.' : 'Ancora nessuna giocata chiusa.'));
}

function kpi(label, value, color) {
  return h('div', { class: 'sp-card bt-kpi' }, h('small', {}, label), h('b', { style: color ? { color } : {} }, value));
}

function chart(series) {
  const W = 330, H = 90, vals = series.map((x) => x.value), mn = Math.min(0, ...vals), mx = Math.max(0, ...vals), span = mx - mn || 1;
  const y = (v) => (H - 8) - ((v - mn) / span) * (H - 16);
  const pts = series.map((x, i) => `${(i * W / (series.length - 1)).toFixed(1)},${y(x.value).toFixed(1)}`).join(' ');
  const last = vals[vals.length - 1];
  const svg = `<svg role="img" aria-label="Profitto nel tempo: ultimo valore ${eur(last)}" width="100%" height="${H}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
    <line x1="0" y1="${y(0)}" x2="${W}" y2="${y(0)}" stroke="rgba(255,255,255,0.18)" stroke-dasharray="4 4"/>
    <polyline points="${pts}" fill="none" stroke="${last >= 0 ? '#3DFF9A' : '#FF4D6D'}" stroke-width="2.5" stroke-linejoin="round"/></svg>`;
  return h('div', { class: 'sp-card bt-chart' }, h('div', { class: 'bt-sub' }, `Profitto nel tempo · ${dayLabel(series[0].date)} → ${dayLabel(series[series.length - 1].date)}`), h('div', { html: svg }));
}

const STATUS = { open: ['Aperta', 'none'], won: ['Vinta', 'active'], lost: ['Persa', 'expired'], void: ['Rimborsata', 'soon'], cashout: ['Cashout', 'soon'] };

function betCard(b, ctx) {
  const ref = doc(db, 'users', uid(), 'bets', b.id);
  const [label, cls] = STATUS[b.status] || ['?', 'none'];
  const close = (status, payout) => updateDoc(ref, { status, payout, manual: true, settledAt: serverTimestamp(), settledBy: 'utente' })
    .then(() => toast('Giocata aggiornata.')).catch(() => toast('Aggiornamento non riuscito.'));
  const legs = b.legs || [];
  return h('div', { class: 'sp-card bt-card' },
    h('div', { class: 'bt-top' },
      h('div', { style: { flex: '1', minWidth: '0' } },
        h('div', { class: 'bt-title' }, b.kind === 'single' && legs[0] ? legText(legs[0]) : b.desc || 'Giocata'),
        h('div', { class: 'bt-sub' }, [betDay(b), b.site, b.kind === 'single' && legs[0] ? legs[0].gameLabel : null].filter(Boolean).join(' · '))),
      h('span', { class: `sp-pill ${cls}` }, label)),
    b.kind !== 'single' && legs.length ? h('div', { class: 'bt-legs' }, legs.map((l) => h('div', { class: 'bt-leg' },
      h('span', {}, legText(l), h('small', {}, ` · ${num(l.odds)}`)),
      h('span', { class: `bt-res ${l.result || ''}` }, { won: 'vinta', lost: 'persa', void: 'annullata' }[l.result] || '')))) : null,
    h('div', { class: 'bt-money' },
      `${eur(b.stake)} × ${num(b.oddsSettled || b.odds)} = ${eur(possibleWin(b.stake, b.oddsSettled || b.odds))}`,
      b.status !== 'open' ? h('b', { style: { color: profitOf(b) >= 0 ? 'var(--over)' : 'var(--under)' } }, `  ${profitOf(b) >= 0 ? '+' : ''}${eur(profitOf(b))}`) : null),
    b.note ? h('div', { class: 'bt-sub' }, b.note) : null,
    b.status === 'open' ? h('div', { class: 'bt-actions4' },
      h('button', { class: 'sp-btn sm ok', onclick: () => close('won', possibleWin(b.stake, b.odds)) }, 'Vinta'),
      h('button', { class: 'sp-btn sm danger', onclick: () => close('lost', 0) }, 'Persa'),
      h('button', { class: 'sp-btn sm', onclick: () => close('void', b.stake) }, 'Rimb.'),
      h('button', { class: 'sp-btn sm warn', onclick: () => {
        const v = parseNum(prompt('Importo incassato con il cashout (€):') || '');
        if (v == null || v < 0) return;
        close('cashout', v);
      } }, 'Cashout'))
      : h('div', { class: 'bt-actions4' },
        h('button', { class: 'sp-btn sm', onclick: () => updateDoc(ref, { status: 'open', payout: null, manual: true }).then(() => toast('Riaperta: ora la chiudi tu.')) }, 'Riapri'),
        h('button', { class: 'sp-btn sm danger', onclick: () => { if (confirm('Eliminare questa giocata?')) deleteDoc(ref).then(() => toast('Eliminata.')); } }, 'Elimina')));
}

async function setCapital(site) {
  const cur = site ? profile.siteCapital?.[site] : profile.bankrollStart;
  const v = parseNum(prompt(site ? `Capitale iniziale su ${site} (€):` : 'Capitale iniziale (€):', cur ? num(cur) : '') || '');
  if (v == null || v < 0) return;
  const r = Math.round(v * 100) / 100;
  await saveProfile(site ? { siteCapital: { ...(profile.siteCapital || {}), [site]: r } } : { bankrollStart: r });
  toast('Capitale salvato.');
}

// Bilancio sito per sito: giocate, profitto, rendimento, saldo; tocco → solo quel sito
function siteTable(sites, pick) {
  return h('div', { class: 'sp-card bt-sitetab' },
    h('div', { class: 'bt-st-h' }, h('span', {}, 'Sito'), h('span', {}, 'Giocate'), h('span', {}, 'Profitto'), h('span', {}, 'Rend.'), h('span', {}, 'Saldo')),
    sites.map((x) => h('button', { class: 'bt-st-r', onclick: () => pick(x.site), 'aria-label': `${x.site}: dettaglio` },
      h('b', {}, x.site), h('span', {}, `${x.n}${x.openCount ? ` (${x.openCount} aperte)` : ''}`),
      h('span', { class: x.profit > 0 ? 'up' : x.profit < 0 ? 'dn' : '' }, `${x.profit >= 0 ? '+' : ''}${eur(x.profit)}`),
      h('span', {}, x.roi == null ? '—' : `${x.roi >= 0 ? '+' : ''}${num(x.roi * 100, 1)}%`),
      h('span', {}, x.capital ? eur(x.bankroll) : '—'))));
}

// Giocata scritta a mano (anche di un giorno passato: "giocata dimenticata")
function openManual(ctx) {
  loadProfile().then(() => sheet('Giocata a mano', (box, close) => {
    const st = { site: profile.lastSite || null, stake: profile.lastStake || null, date: currentSlate() };
    const desc = h('input', { class: 'sp-input', placeholder: 'es. Mitchell Over 24,5 Punti', maxlength: '120', 'aria-label': 'Descrizione' });
    const oddsIn = h('input', { class: 'sp-input bt-odds', inputmode: 'decimal', placeholder: 'es. 1,85', 'aria-label': 'Quota' });
    const note = h('input', { class: 'sp-input', placeholder: 'Facoltativa', maxlength: '200', 'aria-label': 'Nota' });
    const dates = h('div', { class: 'bt-chips' });
    // il calendario mostra la data italiana della notte delle partite (giornata NBA + 1)
    const dateIn = h('input', { class: 'sp-input', type: 'date', 'aria-label': 'Notte delle partite', value: shiftDay(st.date, 1),
      onchange: () => { if (dateIn.value) st.date = shiftDay(dateIn.value, -1); drawDates(); } });
    const drawDates = () => fill(dates, [0, -1, -2].map((n) => {
      const d = shiftDay(currentSlate(), n);
      return h('button', { class: 'vw-chip sq', 'aria-pressed': String(st.date === d), onclick: () => { st.date = d; dateIn.value = shiftDay(d, 1); drawDates(); } },
        (n === 0 ? 'Stanotte · ' : '') + dayLabel(d));
    }));
    drawDates();
    fill(box,
      h('h2', {}, 'Giocata a mano'),
      h('div', { class: 'bt-sub' }, 'Per le giocate dei giorni passati puoi anche scegliere la data in alto nelle schermate e prenderle dal tabellone di quel giorno.'),
      h('label', { class: 'sp-field' }, 'Descrizione', desc),
      h('div', { class: 'sp-field' }, 'Notte delle partite', dates), dateIn,
      h('div', { class: 'sp-field' }, 'Sito', siteChips(st, () => {})),
      h('label', { class: 'sp-field' }, 'Quota', oddsIn), ...stakeChips(st, () => {}),
      h('label', { class: 'sp-field' }, 'Nota', note),
      h('div', { class: 'bt-actions' }, h('button', { class: 'sp-btn', onclick: close }, 'Annulla'),
        h('button', { class: 'sp-btn over', onclick: async (e) => {
          const o = parseNum(oddsIn.value);
          if (!desc.value.trim()) return toast('Scrivi la descrizione.');
          if (!o || o <= 1) return toast('Quota non valida.');
          if (!st.stake) return toast('Scegli la puntata.');
          e.target.disabled = true;
          try {
            await saveBet({ kind: 'manual', date: st.date, site: st.site, stake: st.stake, odds: o, legs: [], desc: desc.value.trim(), note: note.value.trim() || null });
            close(); toast('Giocata salvata: la chiudi tu con Vinta / Persa.');
          } catch { e.target.disabled = false; toast('Salvataggio non riuscito.'); }
        } }, 'Salva')));
  }));
}
