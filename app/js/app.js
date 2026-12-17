// App Sport+: login, controllo abbonamento e guscio con le 5 schede.
import { h, $, clear, toast, logoSvg, fill } from './lib/dom.js';
import { BLOCK_MESSAGES, authErrorMessage, mailtoLink } from './lib/access.js';
import { isValidEmail, normalizeEmail, formatDay, lastDayFromExpiresAt } from './lib/subscription.js';
import { CONTACT_EMAIL } from '../firebase-config.js';
import { renderHome, renderGames, renderProps, renderPlayer, renderVerify as renderVerification, dateBar } from './screens.js';
import { currentSlate, loadLive, setLeague } from './nba.js';
import { syncLines } from './lines.js';
import { pushState, enablePush, disablePush, refreshPush, KINDS } from './push.js';
import { doc, getDoc, setDoc, serverTimestamp } from '../vendor/firebase.js';
import { db, auth } from './fb.js';
import { openAsk } from './askui.js';
import { renderTennisHome, renderTennisDay, renderTennisMatch, renderTennisPlayers, renderTennisVerify, tennisDateBar, tennisLiveDay } from './tennis.js';
import { renderSlips } from './slipsui.js';
import { liveDay, renderSoccerHome, renderSoccerDay, renderSoccerMatch, renderSoccerPlayers, renderSoccerVerify, soccerDateBar, romeToday } from './soccer.js';
import { renderBets, openBetSheet, openTeamBet, slipBar, setSlipListener } from './betsui.js';
import {
  watchAccess, loginWithGoogle, loginWithEmail, registerWithEmail, resetPassword,
  resendVerification, recheckVerification, logout, redirectResult
} from './session.js';

const root = $('#root');
let pendingNotice = null;   // messaggio da mostrare sulla prossima schermata di login
let state = {
  sport: 'nba', tab: 'home', view: 'tabs', date: currentSlate(), sdate: romeToday(), smatch: null, tdate: romeToday(), tmatch: null,
  props: { game: 'all', group: 'Principali', market: 'pts', search: '', onlyStar: false },
  player: null
};
let synced = false;

redirectResult().catch((e) => { pendingNotice = { kind: 'err', text: authErrorMessage(e.code) }; });

watchAccess((acc) => {
  if (acc.notice) pendingNotice = { kind: 'warn', text: acc.notice };
  switch (acc.screen) {
    case 'loading': return renderLoading();
    case 'login': return renderLogin();
    case 'verify': return renderVerify(acc.user);
    case 'blocked': return renderBlocked(acc);
    case 'app': return renderApp(acc);
  }
});

// ── Schermate ───────────────────────────────────────────────
function renderLoading() {
  clear(root).append(h('div', { class: 'ap-center' }, h('div', { class: 'sp-spinner', role: 'status', 'aria-label': 'Caricamento' })));
}

function brand(title, sub) {
  return h('div', { class: 'ap-brand' },
    h('div', { html: logoSvg(88, true) }),
    h('h1', {}, title),
    sub ? h('p', {}, sub) : null);
}

function busy(btn, on, label) {
  btn.disabled = on;
  if (label) btn.textContent = on ? 'Attendi…' : label;
}

function renderLogin(mode = 'login') {
  const notice = pendingNotice; pendingNotice = null;
  const msg = h('div', { class: notice ? `sp-note ${notice.kind}` : 'sp-hidden', role: 'alert' }, notice?.text || '');
  const show = (kind, text) => { msg.className = `sp-note ${kind}`; msg.textContent = text; };

  const email = h('input', { class: 'sp-input', type: 'email', autocomplete: 'email', inputmode: 'email', placeholder: 'nome@email.it', required: true });
  const pw = h('input', { class: 'sp-input', type: 'password', autocomplete: mode === 'login' ? 'current-password' : 'new-password', minlength: 8, required: true });
  const pw2 = h('input', { class: 'sp-input', type: 'password', autocomplete: 'new-password', minlength: 8 });

  const googleBtn = h('button', { type: 'button', class: 'sp-btn block ap-google', onclick: async () => {
    busy(googleBtn, true);
    try { await loginWithGoogle(); } catch (e) { show('err', authErrorMessage(e.code)); }
    busy(googleBtn, false);
  } }, h('span', { html: '<svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true"><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z"/><path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-7.9l-6.5 5C9.5 39.6 16.2 44 24 44z"/><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"/></svg>' }), 'Accedi con Google');

  const submit = h('button', { type: 'submit', class: 'sp-btn primary block' }, mode === 'login' ? 'Entra' : 'Crea la password');
  const form = h('form', { class: 'ap-form sp-card', novalidate: true, onsubmit: async (ev) => {
    ev.preventDefault();
    const e = normalizeEmail(email.value);
    if (!isValidEmail(e)) return show('err', 'Scrivi un indirizzo email valido.');
    if (pw.value.length < 8) return show('err', 'La password deve avere almeno 8 caratteri.');
    if (mode === 'register' && pw.value !== pw2.value) return show('err', 'Le due password non coincidono.');
    const label = submit.textContent; busy(submit, true, label);
    try {
      if (mode === 'login') await loginWithEmail(e, pw.value);
      else await registerWithEmail(e, pw.value);
    } catch (err) { show('err', authErrorMessage(err.code)); busy(submit, false, label); }
  } },
    googleBtn,
    h('div', { class: 'ap-or' }, 'oppure con email'),
    h('label', { class: 'sp-field' }, 'Email', email),
    h('label', { class: 'sp-field' }, mode === 'login' ? 'Password' : 'Scegli una password (almeno 8 caratteri)', pw),
    mode === 'register' ? h('label', { class: 'sp-field' }, 'Ripeti la password', pw2) : null,
    mode === 'login' ? h('div', { class: 'ap-row' },
      h('span'),
      h('button', { type: 'button', class: 'sp-link', onclick: async () => {
        const e = normalizeEmail(email.value);
        if (!isValidEmail(e)) return show('warn', 'Scrivi la tua email qui sopra, poi premi di nuovo "Password dimenticata".');
        try { await resetPassword(e); show('ok', 'Se esiste un account con questa email, ti abbiamo mandato il link per scegliere una nuova password.'); }
        catch (err) { show('err', authErrorMessage(err.code)); }
      } }, 'Password dimenticata?')) : null,
    submit,
    h('button', { type: 'button', class: 'sp-btn block', onclick: () => renderLogin(mode === 'login' ? 'register' : 'login') },
      mode === 'login' ? 'Primo accesso? Crea la password' : 'Ho già la password: entra'));

  clear(root).append(h('div', { class: 'ap-auth' },
    brand(mode === 'login' ? 'Accedi a Sport+' : 'Crea la tua password', 'NBA · Calcio · Tennis'),
    msg, form,
    h('p', { class: 'ap-foot' }, 'Non hai ancora accesso? ',
      h('a', { href: mailtoLink(CONTACT_EMAIL, 'Richiesta accesso Sport+') }, 'Scrivici a ' + CONTACT_EMAIL))));
}

function renderVerify(user) {
  const msg = h('div', { class: 'sp-note warn' },
    `Ti abbiamo mandato un link di conferma a ${user.email}. Aprilo (controlla anche la cartella Spam), poi torna qui e premi "Ho confermato".`);
  const check = h('button', { class: 'sp-btn primary block', onclick: async () => {
    busy(check, true, 'Ho confermato');
    const ok = await recheckVerification().catch(() => false);
    if (ok) location.reload();
    else { msg.className = 'sp-note err'; msg.textContent = 'L’email non risulta ancora confermata. Apri il link che ti abbiamo mandato e riprova.'; busy(check, false, 'Ho confermato'); }
  } }, 'Ho confermato');
  clear(root).append(h('div', { class: 'ap-auth' },
    brand('Conferma la tua email'), msg, check,
    h('button', { class: 'sp-btn block', onclick: async () => {
      try { await resendVerification(); toast('Link inviato di nuovo.'); } catch (e) { toast(authErrorMessage(e.code)); }
    } }, 'Invia di nuovo il link'),
    h('button', { class: 'sp-link', onclick: logout }, 'Esci e usa un altro account')));
}

function renderBlocked(acc) {
  const m = BLOCK_MESSAGES[acc.reason] || BLOCK_MESSAGES.none;
  const extra = acc.reason === 'expired' && acc.expiresAt ? ` Scadenza: ${formatDay(lastDayFromExpiresAt(acc.expiresAt))}.` : '';
  const body = `Email con cui accedo: ${acc.user.email}\nDurata scelta (mensile, trimestrale, semestrale, annuale): `;
  clear(root).append(h('div', { class: 'ap-auth' },
    brand(m.title),
    h('div', { class: 'sp-note warn' }, m.text + extra),
    h('div', { class: 'sp-note', style: { background: 'rgba(255,255,255,0.04)', border: '1px solid var(--line)' } },
      'Hai fatto l’accesso come ', h('strong', {}, acc.user.email)),
    h('a', { class: 'sp-btn primary block', href: mailtoLink(CONTACT_EMAIL, m.subject, body) },
      acc.reason === 'expired' ? 'Rinnova via email' : 'Scrivici'),
    h('button', { class: 'sp-btn block', onclick: () => location.reload() }, 'Ho rinnovato: ricontrolla'),
    h('button', { class: 'sp-link', onclick: logout }, 'Esci e usa un altro account')));
}

// ── App ─────────────────────────────────────────────────────
const TABS = [
  { id: 'home', label: 'Home', icon: 'M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z' },
  { id: 'partite', label: 'Partite', icon: 'M4 5h16v14H4z M4 10h16 M9 5v14' },
  { id: 'props', label: 'Props', icon: 'M4 20V10 M10 20V4 M16 20v-7 M22 20H2' },
  { id: 'giocate', label: 'Giocate', icon: 'M6 3h12v18l-6-4-6 4z' },
  { id: 'verifica', label: 'Verifica', icon: 'M20 6L9 17l-5-5' }
];
const SPORTS = [['nba', 'NBA'], ['eurolega', 'Eurolega'], ['calcio', 'Calcio'], ['tennis', 'Tennis']];
const BASKET = new Set(['nba', 'eurolega']);
const svg = (d, s = 22) => `<svg aria-hidden="true" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg>`;

// Home e Partite si aggiornano da sole quando cambiano i punteggi live
// (solo con l'app aperta e nessuna finestra sopra).
let liveTimer = null, liveSeen = '', liveKey = '';
function watchLive(acc) {
  if (liveTimer) return;
  liveTimer = setInterval(async () => {
    if (document.visibilityState !== 'visible' || document.querySelector('.ap-menu, .bt-sheet')) return;
    const soccer = state.sport === 'calcio' && (state.view === 'match' || (state.view === 'tabs' && ['home', 'partite'].includes(state.tab)));
    const nba = state.sport === 'nba' && state.view === 'tabs' && ['home', 'partite'].includes(state.tab);
    const tennis = state.sport === 'tennis' && (state.view === 'tmatch' || (state.view === 'tabs' && ['home', 'partite'].includes(state.tab)));
    if (!soccer && !nba && !tennis) return;
    if (document.activeElement?.tagName === 'INPUT') return;   // non si ridisegna mentre si scrive
    try {
      let sig;
      const key = soccer ? 'c' + state.sdate : tennis ? 't' + state.tdate : 'n' + state.date;
      if (tennis) {
        const day = await tennisLiveDay(state.tdate);
        sig = JSON.stringify((day?.tournaments || []).flatMap((t) => t.matches.map((m) => [m.id, m.state, m.s, m.w])));
      } else if (soccer) {
        const day = await liveDay(state.sdate);
        sig = JSON.stringify((day?.leagues || []).flatMap((l) => l.matches.map((m) => [m.id, m.state, m.detail, m.home.score, m.away.score])));
      } else {
        const live = await loadLive(state.date);
        sig = JSON.stringify(live.scores?.games || {});
      }
      if (key === liveKey && sig !== liveSeen) renderApp(acc);   // stesso giorno, risultati cambiati
      liveSeen = sig; liveKey = key;
    } catch { /* riprova al prossimo giro */ }
  }, 60e3);
}

// NBA ed Eurolega usano le stesse schermate: cambiando sport si cambia cartella dei dati e giornata.
function switchSport(id) {
  if (state.sport === id) return;
  state.dates ||= {};
  if (BASKET.has(state.sport)) state.dates[state.sport] = state.date;
  if (BASKET.has(id)) {
    state.date = state.dates[id] || (id === 'eurolega' ? romeToday() : currentSlate());
    state.props.game = 'all'; state.player = null;
  }
  state.sport = id;
}

function renderApp(acc) {
  if (!synced) { synced = true; syncLines(); refreshPush(); watchLive(acc); }
  setLeague(state.sport === 'eurolega' ? 'euroleague' : 'nba');
  const inPlayer = state.view === 'player' && state.player;
  const tab = TABS.find((t) => t.id === state.tab);
  const content = h('section', { style: { display: 'flex', flexDirection: 'column', gap: '12px' } });
  const rerender = () => renderApp(acc);
  const ctx = {
    state, rerender,
    setDate: (d) => { state.date = d; rerender(); },
    openPlayer: (gameId, playerId, market) => { state.player = { gameId, playerId, market }; state.view = 'player'; window.scrollTo(0, 0); rerender(); },
    openPlayerOn: (date, gameId, playerId, market) => { state.date = date; ctx.openPlayer(gameId, playerId, market); },
    openProps: (gameId) => { state.props.game = gameId; state.tab = 'props'; state.view = 'tabs'; window.scrollTo(0, 0); rerender(); },
    openBetSheet: (sel) => openBetSheet(ctx, sel),
    openTeamBet: (g, market, side) => openTeamBet(ctx, g, market, side),
    setSDate: (d) => { state.sdate = d; rerender(); },
    openMatch: (id) => { state.smatch = { id }; state.ssection = 'esito'; state.view = 'match'; window.scrollTo(0, 0); rerender(); },
    setTDate: (d) => { state.tdate = d; rerender(); },
    openTMatch: (id) => { state.tmatch = { id }; state.tsection = 'esito'; state.view = 'tmatch'; window.scrollTo(0, 0); rerender(); },
    goTab: (t) => { state.tab = t; state.view = 'tabs'; window.scrollTo(0, 0); rerender(); },
    openSlips: () => { state.view = 'slips'; window.scrollTo(0, 0); rerender(); }
  };

  let showDate = true;
  const inMatch = (state.sport === 'calcio' && state.view === 'match' && state.smatch) || (state.sport === 'tennis' && state.view === 'tmatch' && state.tmatch);
  const inTMatch = state.sport === 'tennis' && state.view === 'tmatch' && state.tmatch;
  const inSlips = state.view === 'slips';
  if (inSlips) { renderSlips(content, ctx); showDate = false; }
  else if (state.sport === 'calcio') {
    if (inMatch) { renderSoccerMatch(content, ctx); showDate = false; }
    else if (state.tab === 'home') renderSoccerHome(content, ctx);
    else if (state.tab === 'partite') renderSoccerDay(content, ctx);
    else if (state.tab === 'props') renderSoccerPlayers(content, ctx);
    else if (state.tab === 'giocate') { renderBets(content, ctx); showDate = false; }
    else if (state.tab === 'verifica') { renderSoccerVerify(content, ctx); showDate = false; }
  } else if (state.sport === 'tennis') {
    if (inTMatch) { renderTennisMatch(content, ctx); showDate = false; }
    else if (state.tab === 'home') renderTennisHome(content, ctx);
    else if (state.tab === 'partite') renderTennisDay(content, ctx);
    else if (state.tab === 'props') renderTennisPlayers(content, ctx);
    else if (state.tab === 'giocate') { renderBets(content, ctx); showDate = false; }
    else if (state.tab === 'verifica') { renderTennisVerify(content, ctx); showDate = false; }
  } else if (inPlayer) {
    renderPlayer(content, ctx);
  } else if (state.tab === 'home') renderHome(content, ctx);
  else if (state.tab === 'partite') renderGames(content, ctx);
  else if (state.tab === 'props') renderProps(content, ctx);
  else if (state.tab === 'giocate') { renderBets(content, ctx); showDate = false; }
  else if (state.tab === 'verifica') { renderVerification(content, ctx); showDate = false; }
  else {
    content.append(h('div', { class: 'sp-card ap-empty' }, h('h2', {}, tab.label),
      'Sezione non disponibile.'));
  }

  const slipBox = h('div');
  const drawSlip = () => { slipBox.replaceChildren(...[slipBar(ctx)].filter(Boolean)); };
  setSlipListener(drawSlip); drawSlip();
  const back = h('button', { class: 'ap-icon', 'aria-label': 'Indietro', onclick: () => { state.view = 'tabs'; rerender(); } },
    h('span', { html: svg('M15 18l-6-6 6-6', 20) }));
  clear(root).append(
    h('div', { class: 'ap-shell' },
      h('header', { class: 'ap-top' },
        inPlayer || inMatch || inSlips ? back : h('span', { html: logoSvg(28) }),
        h('h1', {}, inSlips ? 'Schedine' : inPlayer ? 'Giocatore' : inMatch ? 'Partita' : (state.sport === 'calcio' || state.sport === 'tennis') && state.tab === 'props' ? 'Giocatori' : tab.label),
        h('button', { class: 'ap-ask', onclick: () => openAsk(ctx) },
          h('span', { html: svg('M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z', 18) }), 'Chiedi'),
        h('button', { class: 'ap-icon', 'aria-label': 'Account', onclick: () => openMenu(acc) },
          h('span', { html: svg('M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M4 21a8 8 0 0 1 16 0', 20) }))),
      inPlayer || inMatch || inSlips ? null : h('div', { class: 'ap-seg', role: 'group', 'aria-label': 'Sport' },
        SPORTS.map(([id, label]) => h('button', { 'aria-pressed': String(state.sport === id), onclick: () => { switchSport(id); state.view = 'tabs'; rerender(); } }, label))),
      showDate && !inPlayer ? (state.sport === 'calcio' ? soccerDateBar(ctx) : state.sport === 'tennis' ? tennisDateBar(ctx) : dateBar(ctx)) : null,
      state.view === 'tabs' && state.tab === 'home' ? h('button', { class: 'sp-card sl-entry', onclick: () => ctx.openSlips() },
        h('span', { class: 'ic', html: svg('M6 3h12v18l-3-2-3 2-3-2-3 2z M9 8h6 M9 12h6', 20) }),
        h('span', { class: 't' }, h('b', {}, 'Schedine'), h('small', {}, 'Combina NBA, calcio e tennis: l’algoritmo propone le giocate')),
        h('span', { class: 'go', 'aria-hidden': 'true' }, '›')) : null,
      content),
    slipBox,
    h('nav', { class: 'ap-tabs', 'aria-label': 'Sezioni' },
      TABS.map((t) => h('button', { 'aria-current': !inPlayer && !inMatch && !inSlips && t.id === state.tab ? 'page' : false,
        onclick: () => { state.tab = t.id; state.view = 'tabs'; window.scrollTo(0, 0); rerender(); } },
        h('span', { html: svg(t.icon) }), t.label))));
}

function openMenu(acc) {
  const close = () => overlay.remove();
  const scad = acc.role === 'user' && acc.expiresAt ? `Abbonamento valido fino al ${formatDay(lastDayFromExpiresAt(acc.expiresAt))}` : 'Amministratore';
  const notif = h('div', { class: 'nt-box' });
  const overlay = h('div', { class: 'ap-menu', onclick: (e) => { if (e.target === overlay) close(); } },
    h('div', { class: 'ap-sheet', role: 'dialog', 'aria-label': 'Account' },
      h('div', { class: 'who' }, acc.user.email), h('div', { class: 'who' }, scad),
      notif,
      acc.role === 'admin' ? h('a', { class: 'sp-btn primary block', href: '/admin/' }, 'Apri la dashboard admin') : null,
      h('button', { class: 'sp-btn block', onclick: async () => { close(); await logout(); } }, 'Esci'),
      h('button', { class: 'sp-btn block', onclick: close }, 'Chiudi')));
  document.body.append(overlay);
  drawNotif(notif);
}

// Notifiche: attivazione sul telefono + scelta dei tipi (salvata sull'account)
async function drawNotif(box) {
  const userRef = doc(db, 'users', auth.currentUser.uid);
  let prefs = {};
  try { prefs = (await getDoc(userRef)).data()?.notify || {}; } catch { /* default: tutte */ }
  const st = await pushState();
  const MSG = {
    'ios-home': 'Su iPhone le notifiche arrivano solo con l\u2019app aggiunta alla schermata Home: in Safari tocca Condividi → "Aggiungi a Home", poi apri Sport+ da lì.',
    unsupported: 'Questo browser non riceve notifiche. Usa Chrome su Android o l\u2019app aggiunta alla Home su iPhone.',
    denied: 'Le notifiche sono bloccate per Sport+. Riattivale dalle impostazioni del telefono (Notifiche → Sport+ o del browser), poi riapri l\u2019app.'
  };
  const toggle = h('button', { class: `sp-btn block ${st === 'on' ? '' : 'primary'}`, disabled: !(st === 'on' || st === 'off'),
    onclick: async () => {
      toggle.disabled = true;
      try {
        if (st === 'on') { await disablePush(); toast('Notifiche disattivate su questo telefono.'); }
        else {
          const r = await enablePush();
          toast(r === 'on' ? 'Notifiche attive su questo telefono.' : r === 'denied' ? 'Permesso negato: riattivalo dalle impostazioni.' : 'Notifiche non attivate.');
        }
      } catch { toast('Non riesco ad attivare le notifiche: riprova tra poco.'); }
      drawNotif(box);
    } }, st === 'on' ? 'Disattiva le notifiche su questo telefono' : 'Attiva le notifiche');
  fill(box,
    h('div', { class: 'nt-title' }, 'Notifiche', h('span', { class: `sp-pill ${st === 'on' ? 'active' : 'none'}` }, st === 'on' ? 'Attive' : 'Spente')),
    MSG[st] ? h('div', { class: 'who' }, MSG[st]) : null,
    st === 'on' || st === 'off' ? toggle : null,
    st === 'on' ? KINDS.map(([k, label]) => h('label', { class: 'nt-row' },
      h('input', { type: 'checkbox', checked: prefs[k] !== false, onchange: async (e) => {
        prefs[k] = e.target.checked;
        try { await setDoc(userRef, { notify: Object.fromEntries(KINDS.map(([x]) => [x, prefs[x] !== false])), updatedAt: serverTimestamp() }, { merge: true }); toast('Preferenze salvate.'); }
        catch { e.target.checked = !e.target.checked; toast('Salvataggio non riuscito.'); }
      } }), label)) : null);
}
