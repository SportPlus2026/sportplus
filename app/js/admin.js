// Dashboard admin: abbonamenti, pagamenti, admin, registro attività, stato dei dati di NBA, calcio e tennis.
import {
  onAuthStateChanged, doc, getDoc, collection, query, where, orderBy, limit, onSnapshot,
  writeBatch, serverTimestamp, Timestamp
} from '../vendor/firebase.js';
import { auth, db } from './fb.js';
import { h, $, clear, toast, logoSvg, fmtEuro, fmtDateTime } from './lib/dom.js';
import {
  PLANS, computePlan, accessEndsAt, romeMidnight, renewalStart, todayRome, statusOf,
  lastDayFromExpiresAt, formatDay, normalizeEmail, isValidEmail
} from './lib/subscription.js';
import { CONTACT_EMAIL } from '../firebase-config.js';
import { sportStatus } from './lib/datastatus.js';
import { currentSlate, dayLabel, dateLabel } from './lib/dates.js';

const root = $('#root');
const S = { me: null, subs: [], payments: [], admins: [], log: [], view: 'utenti', filter: 'tutti', search: '' };
let unsubs = [];

// ── Accesso ─────────────────────────────────────────────────
onAuthStateChanged(auth, async (user) => {
  unsubs.forEach((u) => u()); unsubs = [];
  if (!user) return gate('Accedi con il tuo account admin.', true);
  const email = normalizeEmail(user.email);
  let ok = false;
  if (user.emailVerified) { try { ok = (await getDoc(doc(db, 'admins', email))).exists(); } catch { ok = false; } }
  if (!ok) return gate(`L'account ${user.email} non è un amministratore.`, true);
  S.me = email;
  listen();
});

function gate(text, withLogin) {
  clear(root).append(h('div', { class: 'dsh-center' },
    h('div', { html: logoSvg(72, true) }), h('h1', {}, 'Sport+ Admin'), h('p', { style: { color: 'var(--muted)' } }, text),
    withLogin ? h('a', { class: 'sp-btn primary', href: '/app/' }, 'Vai all’accesso') : null));
}

function listen() {
  const since = Timestamp.fromDate(new Date(Date.now() - 30 * 86400000));
  const err = () => toast('Impossibile leggere i dati: controlla la connessione.');
  unsubs.push(onSnapshot(collection(db, 'subscriptions'), (snap) => {
    S.subs = snap.docs.map((d) => {
      const x = d.data();
      return { ...x, id: d.id, startAt: x.startAt?.toDate?.(), expiresAt: x.expiresAt?.toDate?.(), updatedAt: x.updatedAt?.toDate?.() };
    });
    render();
  }, err));
  unsubs.push(onSnapshot(query(collection(db, 'payments'), where('at', '>=', since), orderBy('at', 'desc')), (snap) => {
    S.payments = snap.docs.map((d) => ({ ...d.data(), id: d.id })); render();
  }, err));
  unsubs.push(onSnapshot(collection(db, 'admins'), (snap) => { S.admins = snap.docs.map((d) => d.id).sort(); render(); }, err));
  unsubs.push(onSnapshot(query(collection(db, 'auditLog'), orderBy('at', 'desc'), limit(40)), (snap) => {
    S.log = snap.docs.map((d) => ({ ...d.data(), at: d.data().at?.toDate?.() })); render();
  }, err));
}

// ── Scrittura (sempre insieme alla riga del registro) ───────
async function commit(ops, audit) {
  const b = writeBatch(db);
  ops(b);
  b.set(doc(collection(db, 'auditLog')), { by: S.me, at: serverTimestamp(), action: audit.action, target: audit.target, details: audit.details || '' });
  await b.commit();
}

// ── Interfaccia ─────────────────────────────────────────────
function render() {
  const nav = h('nav', { class: 'dsh-nav sp-card', 'aria-label': 'Sezioni admin' },
    h('div', { class: 'brand' }, h('span', { html: logoSvg(26) }), 'Sport+ Admin'),
    [['utenti', 'Utenti e abbonamenti'], ['dati', 'Stato dati e consigliati'], ['admin', 'Admin e collaboratori'], ['registro', 'Registro attività']].map(([id, label]) =>
      h('button', { 'aria-current': S.view === id ? 'page' : false, onclick: () => { S.view = id; render(); } }, label)),
    h('a', { href: '/app/' }, 'Apri l’app'),
    h('button', { onclick: () => auth.signOut() }, 'Esci'),
    h('div', { class: 'me' }, S.me));
  const main = h('main', { class: 'dsh-main' });
  try {
    if (S.view === 'utenti') renderUsers(main);
    if (S.view === 'admin') renderAdmins(main);
    if (S.view === 'registro') renderLog(main);
    if (S.view === 'dati') renderData(main);
  } catch (e) {
    // Se qualcosa va storto lo mostriamo, invece di lasciare la pagina vuota.
    clear(main).append(h('div', { class: 'sp-note err' }, 'Errore nella dashboard: ' + (e && e.message ? e.message : String(e))));
    console.error(e);
  }
  clear(root).append(h('div', { class: 'dsh-page' }, nav, main));
}

function renderUsers(main) {
  const now = new Date();
  const rows = S.subs.map((s) => ({ ...s, st: statusOf(s, now) }));
  const count = (k) => rows.filter((r) => r.st.key === k).length;
  const cash = S.payments.reduce((t, p) => t + (Number(p.amount) || 0), 0);

  main.append(
    h('div', { class: 'dsh-head' }, h('h1', {}, 'Utenti e abbonamenti'),
      h('button', { class: 'sp-btn primary', onclick: () => openForm('new') }, '+ Abilita email')),
    h('div', { class: 'dsh-kpis' },
      kpi('Abbonati attivi', count('active') + count('soon'), `su ${rows.length} registrati`, 'var(--over)'),
      kpi('In scadenza (7 giorni)', count('soon'), 'da contattare', 'var(--warn)'),
      kpi('Scaduti o sospesi', count('expired') + count('suspended'), 'accesso bloccato', 'var(--under)'),
      kpi('Incassato ultimi 30 giorni', fmtEuro(cash), S.payments.length === 1 ? '1 pagamento registrato' : `${S.payments.length} pagamenti registrati`, 'var(--text-hi)')));

  const q = S.search.trim().toLowerCase();
  const filtered = rows
    .filter((r) => S.filter === 'tutti' || (S.filter === 'attivi' && (r.st.key === 'active' || r.st.key === 'soon'))
      || (S.filter === 'scadenza' && r.st.key === 'soon') || (S.filter === 'bloccati' && (r.st.key === 'expired' || r.st.key === 'suspended')))
    .filter((r) => !q || r.id.includes(q))
    .sort((a, b) => (a.expiresAt?.getTime() || 0) - (b.expiresAt?.getTime() || 0));

  const search = h('input', { class: 'sp-input', type: 'search', placeholder: 'Cerca per email', value: S.search, 'aria-label': 'Cerca per email',
    oninput: (e) => { S.search = e.target.value; const pos = e.target.selectionStart; render(); const el = $('input[type=search]'); el.focus(); el.setSelectionRange(pos, pos); } });
  const chips = [['tutti', 'Tutti'], ['attivi', 'Attivi'], ['scadenza', 'In scadenza'], ['bloccati', 'Scaduti / sospesi']].map(([id, l]) =>
    h('button', { class: 'dsh-chip', 'aria-pressed': String(S.filter === id), onclick: () => { S.filter = id; render(); } }, l));

  const body = filtered.length ? h('div', { class: 'dsh-tablewrap' }, h('table', { class: 'dsh-table' },
    h('thead', {}, h('tr', {}, ['Email', 'Piano', 'Scadenza', 'Stato', 'Ultimo importo', 'Azioni'].map((t) => h('th', {}, t)))),
    h('tbody', {}, filtered.map((r) => h('tr', {},
      h('td', { class: 'em' }, r.id),
      h('td', {}, PLANS[r.plan]?.label || 'Personalizzato'),
      h('td', {}, r.expiresAt ? formatDay(lastDayFromExpiresAt(r.expiresAt)) : '—'),
      h('td', {}, h('span', { class: `sp-pill ${r.st.key}` }, r.st.label)),
      h('td', {}, r.amount != null ? `${fmtEuro(r.amount)}${r.method ? ' · ' + r.method : ''}` : '—'),
      h('td', {}, h('div', { class: 'dsh-actions' },
        h('button', { class: 'sp-btn sm ok', onclick: () => openForm('renew', r) }, 'Rinnova'),
        h('button', { class: 'sp-btn sm', onclick: () => openForm('edit', r) }, 'Modifica'),
        h('a', { class: 'sp-btn sm', href: reminderMail(r) }, 'Email'),
        r.status === 'suspended'
          ? h('button', { class: 'sp-btn sm warn', onclick: () => setStatus(r, 'active') }, 'Riattiva')
          : h('button', { class: 'sp-btn sm danger', onclick: () => setStatus(r, 'suspended') }, 'Sospendi'),
        h('button', { class: 'sp-btn sm danger', 'aria-label': `Elimina ${r.id}`, onclick: () => removeSub(r) }, 'Elimina'))))))))
    : h('div', { class: 'dsh-empty' }, rows.length ? 'Nessun utente corrisponde ai filtri.' : 'Nessun utente ancora: premi "+ Abilita email".');

  main.append(h('section', { class: 'dsh-panel sp-card' }, h('div', { class: 'dsh-tools' }, search, chips), body));
}

// ── Stato dati: un riquadro per sport ──
const romeToday = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Rome' }).format(new Date());
const get = async (...path) => { try { const x = await getDoc(doc(db, ...path)); return x.exists() ? x.data() : null; } catch { return null; } };
async function loadData() {
  const nbaDate = currentSlate(), today = romeToday();
  const [nd, nv, sd, sv, sl, ss, td, tv, tl, ts, nf, ou] = await Promise.all([
    get('sports', 'nba', 'days', nbaDate), get('sports', 'nba', 'meta', 'verification'),
    get('sports', 'soccer', 'days', today), get('sports', 'soccer', 'meta', 'verification'), get('sports', 'soccer', 'meta', 'live'), get('sports', 'soccer', 'meta', 'livestate'),
    get('sports', 'tennis', 'days', today), get('sports', 'tennis', 'meta', 'verification'), get('sports', 'tennis', 'meta', 'live'), get('sports', 'tennis', 'meta', 'livestate'),
    get('config', 'notify'), get('sports', 'odds', 'meta', 'usage')]);
  const now = new Date();
  S.data = { at: now, odds: ou, rows: [
    { label: 'NBA', when: dayLabel(nbaDate), ...sportStatus('nba', { day: nd, verification: nv, notified: nf?.picks }, now) },
    { label: 'Calcio', when: dateLabel(today), ...sportStatus('calcio', { day: sd, verification: sv, live: sl, livestate: ss, notified: nf?.picksSoccer }, now) },
    { label: 'Tennis', when: dateLabel(today), ...sportStatus('tennis', { day: td, verification: tv, live: tl, livestate: ts, notified: nf?.picksTennis }, now) }] };
  render();
}
function renderData(main) {
  main.append(h('div', { class: 'dsh-head' }, h('h1', {}, 'Stato dati e consigliati'),
    h('button', { class: 'sp-btn', onclick: () => { S.data = null; render(); } }, 'Aggiorna')));
  if (!S.data) { main.append(h('div', { class: 'dsh-center' }, h('div', { class: 'sp-spinner', role: 'status', 'aria-label': 'Caricamento' }))); loadData(); return; }
  const pct = (x) => (x == null ? '—' : `${Math.round(x * 100)}%`);
  main.append(h('div', { class: 'dsh-sports' }, S.data.rows.map((r) => h('div', { class: 'dsh-sport sp-card', 'data-sport': r.sport },
    h('div', { class: 'top' }, h('b', {}, r.label), h('span', { class: `sp-pill ${r.stale ? 'expired' : 'active'}` }, r.stale ? 'Da controllare' : 'Aggiornato')),
    h('div', { class: 'row' }, h('span', {}, 'Ultimo aggiornamento'), h('b', {}, r.updated ? `${fmtDateTime(r.updated)} (${r.ageH < 1 ? 'meno di un’ora fa' : `${Math.round(r.ageH)} ore fa`})` : 'nessun dato')),
    h('div', { class: 'row' }, h('span', {}, `Partite · ${r.when}`), h('b', {}, String(r.matches))),
    h('div', { class: 'row' }, h('span', {}, 'Consigliati del giorno'), h('b', {}, String(r.picks))),
    h('div', { class: 'row' }, h('span', {}, 'Verifica 30 giorni'), h('b', {}, r.verif ? `${r.verif.won} su ${r.verif.n} (${pct(r.verif.rate)})${r.verif.expected != null ? ` · previsto ${pct(r.verif.expected)}` : ''}` : 'ancora nessuno')),
    r.watching != null ? h('div', { class: 'row' }, h('span', {}, 'Fine partita: partite seguite'), h('b', {}, `${r.watching}${r.liveAt ? ` · ultimo giro ${fmtDateTime(r.liveAt)}` : ''}`)) : null,
    h('div', { class: 'row' }, h('span', {}, 'Notifica consigliati'), h('b', {}, r.notified ? `inviata per ${r.notified}` : 'mai inviata')),
    r.stale ? h('div', { class: 'sp-note warn' }, 'Nessun aggiornamento nelle ultime 18 ore: controlla su GitHub (Actions) che i lavori automatici non siano falliti o fermi per i minuti esauriti.') : null))),
    h('div', { class: 'dsh-sport sp-card', 'data-sport': 'odds', style: { marginTop: '14px' } },
      h('div', { class: 'top' }, h('b', {}, 'Quote reali (The Odds API, gratis)'),
        h('span', { class: `sp-pill ${S.data.odds ? (S.data.odds.remaining > 0 ? 'active' : 'expired') : 'none'}` }, S.data.odds ? (S.data.odds.remaining > 0 ? 'Attive' : 'Crediti finiti') : 'Non collegate')),
      S.data.odds ? [
        h('div', { class: 'row' }, h('span', {}, 'Crediti rimasti nel mese'), h('b', {}, `${S.data.odds.remaining} su 500`)),
        h('div', { class: 'row' }, h('span', {}, 'Spesi oggi / spendibili ancora oggi'), h('b', {}, `${S.data.odds.spentToday} / ${S.data.odds.today}`))]
        : h('div', { class: 'row' }, h('span', {}, 'Manca la chiave: aggiungi il segreto ODDS_API_KEY su GitHub (Settings → Secrets and variables → Actions).'))),
    h('p', { class: 's', style: { color: 'var(--muted)', fontSize: '13px' } }, `Letto alle ${fmtDateTime(S.data.at)}. I lavori automatici girano tre volte al giorno per sport; il giro di fine partita parte da solo quando serve.`));
}

function kpi(l, v, s, color) {
  return h('div', { class: 'dsh-kpi sp-card' }, h('span', { class: 'l' }, l), h('span', { class: 'v', style: { color } }, String(v)), h('span', { class: 's' }, s));
}

function reminderMail(r) {
  const last = r.expiresAt ? formatDay(lastDayFromExpiresAt(r.expiresAt)) : '';
  const body = `Ciao,\nil tuo abbonamento Sport+ (${PLANS[r.plan]?.label || 'personalizzato'}) ${statusOf(r).key === 'expired' ? 'è scaduto il' : 'scade il'} ${last}.\nPer rinnovarlo rispondi a questa email.\n\nSport+`;
  return `mailto:${r.id}?${new URLSearchParams({ subject: 'Il tuo abbonamento Sport+', body }).toString().replace(/\+/g, '%20')}&cc=${encodeURIComponent(CONTACT_EMAIL)}`;
}

// ── Modulo abbonamento ──────────────────────────────────────
const toDay = (v) => { const [y, m, d] = v.split('-').map(Number); return { y, m, d }; };
const toInput = ({ y, m, d }) => `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;

function openForm(mode, r) {
  const today = todayRome();
  const start = mode === 'renew' && r?.expiresAt ? renewalStart(lastDayFromExpiresAt(r.expiresAt), today)
    : mode === 'edit' && r?.startAt ? todayRome(r.startAt) : today;
  const plan0 = r?.plan && PLANS[r.plan] ? r.plan : (r?.plan === 'personalizzato' ? 'personalizzato' : 'mensile');

  const email = h('input', { class: 'sp-input', type: 'email', value: r?.id || '', placeholder: 'nome@email.it', readonly: mode !== 'new' });
  const plan = h('select', { class: 'sp-input' },
    Object.entries(PLANS).map(([k, p]) => h('option', { value: k, selected: k === plan0 }, `${p.label} · ${fmtEuro(p.price)}`)),
    h('option', { value: 'personalizzato', selected: plan0 === 'personalizzato' }, 'Personalizzato (scegli la scadenza)'));
  const startIn = h('input', { class: 'sp-input', type: 'date', value: toInput(start) });
  const endIn = h('input', { class: 'sp-input', type: 'date', value: mode === 'edit' && r?.expiresAt ? toInput(lastDayFromExpiresAt(r.expiresAt)) : '' });
  const amount = h('input', { class: 'sp-input', type: 'number', min: '0', step: '0.01', inputmode: 'decimal',
    value: mode === 'edit' ? (r?.amount ?? '') : (PLANS[plan0]?.price ?? '') });
  const method = h('select', { class: 'sp-input' }, ['Bonifico', 'PayPal', 'Contanti', 'Altro'].map((m) => h('option', { selected: r?.method === m }, m)));
  const note = h('input', { class: 'sp-input', type: 'text', maxlength: '500', value: r?.note || '', placeholder: 'Facoltativa' });
  const pay = h('input', { type: 'checkbox', checked: mode !== 'edit' });
  const calc = h('div', { class: 'dsh-calc' });
  const msg = h('div', { class: 'sp-hidden', role: 'alert' });
  const endWrap = h('label', { class: 'sp-field' }, 'Ultimo giorno valido', endIn);

  function lastDay() {
    if (plan.value === 'personalizzato' || mode === 'edit') return endIn.value ? toDay(endIn.value) : null;
    return startIn.value ? computePlan(plan.value, toDay(startIn.value)).lastDay : null;
  }
  function update() {
    const custom = plan.value === 'personalizzato' || mode === 'edit';
    endWrap.classList.toggle('sp-hidden', !custom);
    if (mode !== 'edit' && PLANS[plan.value] && document.activeElement !== amount) amount.value = PLANS[plan.value].price;
    const ld = lastDay();
    calc.textContent = ld ? `Accesso fino al ${formatDay(ld)} compreso (si blocca alle 00:00 del giorno dopo).` : 'Scegli l’ultimo giorno valido.';
  }
  [plan, startIn, endIn].forEach((el) => el.addEventListener('input', update));
  plan.addEventListener('change', update);

  const save = h('button', { class: 'sp-btn primary', onclick: async () => {
    const e = normalizeEmail(email.value);
    const fail = (t) => { msg.className = 'sp-note err'; msg.textContent = t; };
    if (!isValidEmail(e)) return fail('Scrivi un indirizzo email valido.');
    if (mode === 'new' && S.subs.some((s) => s.id === e)) return fail('Questa email è già abilitata: usa "Rinnova" o "Modifica".');
    if (!startIn.value) return fail('Scegli la data di inizio.');
    const ld = lastDay();
    if (!ld) return fail('Scegli l’ultimo giorno valido.');
    const startAt = romeMidnight(toDay(startIn.value));
    const expiresAt = accessEndsAt(ld);
    if (expiresAt <= startAt) return fail('L’ultimo giorno deve venire dopo la data di inizio.');
    const amt = amount.value === '' ? null : Math.round(Number(amount.value) * 100) / 100;
    if (amt !== null && (!Number.isFinite(amt) || amt < 0)) return fail('Importo non valido.');

    const data = { email: e, plan: plan.value, startAt: Timestamp.fromDate(startAt), expiresAt: Timestamp.fromDate(expiresAt),
      status: mode === 'edit' ? r.status : 'active', method: method.value, updatedBy: S.me, updatedAt: serverTimestamp() };
    if (amt !== null) data.amount = amt;
    if (note.value.trim()) data.note = note.value.trim();

    save.disabled = true;
    try {
      await commit((b) => {
        b.set(doc(db, 'subscriptions', e), data);
        if (pay.checked && amt !== null && amt > 0) {
          b.set(doc(collection(db, 'payments')), { email: e, plan: plan.value, amount: amt, method: method.value, at: serverTimestamp(), by: S.me });
        }
      }, { action: { new: 'abilitazione', renew: 'rinnovo', edit: 'modifica' }[mode], target: e,
        details: `${PLANS[plan.value]?.label || 'Personalizzato'} fino al ${formatDay(ld)}${amt ? ' · ' + fmtEuro(amt) : ''}` });
      close(); toast({ new: 'Email abilitata.', renew: 'Abbonamento rinnovato.', edit: 'Modifiche salvate.' }[mode]);
    } catch (err) {
      save.disabled = false;
      fail(err.code === 'permission-denied' ? 'Salvataggio rifiutato: controlla i dati e che il tuo account sia admin.' : 'Salvataggio non riuscito: controlla la connessione.');
    }
  } }, { new: 'Attiva abbonamento', renew: 'Rinnova', edit: 'Salva modifiche' }[mode]);

  const { close } = modal(h('div', {},
    h('h2', {}, { new: 'Abilita nuova email', renew: `Rinnova ${r?.id}`, edit: `Modifica ${r?.id}` }[mode]),
    mode === 'renew' ? h('p', { class: 'dsh-calc', style: { color: 'var(--muted)' } }, 'Il nuovo periodo parte dal giorno dopo la scadenza attuale: non si perdono giorni.') : null,
    h('label', { class: 'sp-field' }, 'Email dell’utente', email),
    h('label', { class: 'sp-field' }, 'Piano', plan),
    h('div', { class: 'dsh-grid2' }, h('label', { class: 'sp-field' }, 'Inizio', startIn), endWrap),
    calc,
    h('div', { class: 'dsh-grid2' }, h('label', { class: 'sp-field' }, 'Importo incassato (€)', amount), h('label', { class: 'sp-field' }, 'Metodo', method)),
    h('label', { class: 'sp-field' }, 'Nota', note),
    h('label', { class: 'dsh-check' }, pay, 'Registra questo importo negli incassi'),
    msg,
    h('div', { class: 'btns' }, h('button', { class: 'sp-btn', onclick: () => close() }, 'Annulla'), save)));
  update();
  if (mode === 'new') setTimeout(() => email.focus(), 50);
}

async function setStatus(r, status) {
  const ok = await confirmBox(status === 'suspended' ? `Sospendere ${r.id}?` : `Riattivare ${r.id}?`,
    status === 'suspended' ? 'L’utente perde subito l’accesso ai dati. Puoi riattivarlo quando vuoi.' : 'L’utente torna ad accedere fino alla scadenza.');
  if (!ok) return;
  const data = { email: r.id, plan: r.plan, startAt: Timestamp.fromDate(r.startAt), expiresAt: Timestamp.fromDate(r.expiresAt),
    status, updatedBy: S.me, updatedAt: serverTimestamp() };
  if (r.amount != null) data.amount = r.amount;
  if (r.method) data.method = r.method;
  if (r.note) data.note = r.note;
  try {
    await commit((b) => b.set(doc(db, 'subscriptions', r.id), data), { action: status === 'suspended' ? 'sospensione' : 'riattivazione', target: r.id });
    toast(status === 'suspended' ? 'Accesso sospeso.' : 'Accesso riattivato.');
  } catch { toast('Operazione non riuscita.'); }
}

async function removeSub(r) {
  const ok = await confirmBox(`Eliminare ${r.id}?`, 'L’email non sarà più abilitata. Le giocate dell’utente restano salvate e ritornano se lo riabiliti. Gli incassi registrati non vengono toccati.', 'Elimina');
  if (!ok) return;
  try { await commit((b) => b.delete(doc(db, 'subscriptions', r.id)), { action: 'eliminazione', target: r.id }); toast('Utente eliminato.'); }
  catch { toast('Operazione non riuscita.'); }
}

// ── Admin ───────────────────────────────────────────────────
function renderAdmins(main) {
  const email = h('input', { class: 'sp-input', type: 'email', placeholder: 'email@gmail.com', 'aria-label': 'Email del nuovo admin' });
  const add = h('button', { class: 'sp-btn primary', onclick: async () => {
    const e = normalizeEmail(email.value);
    if (!isValidEmail(e)) return toast('Scrivi un indirizzo email valido.');
    if (S.admins.includes(e)) return toast('È già un admin.');
    const ok = await confirmBox(`Rendere admin ${e}?`, 'Avrà tutti i tuoi poteri: abilitare, rinnovare, sospendere ed eliminare utenti, aggiungere e togliere admin.', 'Aggiungi');
    if (!ok) return;
    try { await commit((b) => b.set(doc(db, 'admins', e), { addedBy: S.me, addedAt: serverTimestamp() }), { action: 'nuovo admin', target: e }); toast('Admin aggiunto.'); }
    catch { toast('Operazione non riuscita.'); }
  } }, 'Aggiungi admin');

  main.append(h('div', { class: 'dsh-head' }, h('h1', {}, 'Admin e collaboratori')),
    h('section', { class: 'dsh-panel sp-card' },
      h('p', { style: { margin: 0, color: 'var(--muted)', fontSize: '13px' } }, 'Tutti gli admin hanno gli stessi poteri. Entrano con "Accedi con Google" usando questa email e non hanno bisogno di abbonamento.'),
      h('div', { class: 'dsh-tools' }, email, add),
      h('div', { class: 'dsh-list' }, S.admins.map((a) => h('div', { class: 'row' },
        h('span', {}, a, a === S.me ? h('span', { style: { color: 'var(--muted-2)' } }, ' (tu)') : null),
        a === S.me ? h('span') : h('button', { class: 'sp-btn sm danger', onclick: async () => {
          if (!(await confirmBox(`Togliere ${a} dagli admin?`, 'Perderà subito l’accesso alla dashboard.', 'Togli'))) return;
          try { await commit((b) => b.delete(doc(db, 'admins', a)), { action: 'admin rimosso', target: a }); toast('Admin rimosso.'); }
          catch { toast('Operazione non riuscita.'); }
        } }, 'Togli'))))));
}

function renderLog(main) {
  main.append(h('div', { class: 'dsh-head' }, h('h1', {}, 'Registro attività')),
    h('section', { class: 'dsh-panel sp-card' },
      S.log.length ? S.log.map((l) => h('div', { class: 'dsh-log' }, h('time', {}, fmtDateTime(l.at)), ` · ${l.by} · ${l.action} · ${l.target}${l.details ? ' · ' + l.details : ''}`))
        : h('div', { class: 'dsh-empty' }, 'Ancora nessuna attività.'),
      h('p', { style: { margin: 0, color: 'var(--muted-2)', fontSize: '12px' } }, 'Ultime 40 operazioni. Il registro non si può modificare né cancellare.')));
}

// ── Finestre ────────────────────────────────────────────────
function modal(content, onClose) {
  const prev = document.activeElement;
  const overlay = h('div', { class: 'dsh-modal', onclick: (e) => { if (e.target === overlay) close(); } },
    h('div', { class: 'dsh-dialog', role: 'dialog', 'aria-modal': 'true' }, content));
  const onKey = (e) => { if (e.key === 'Escape') close(); };
  function close() { overlay.remove(); document.removeEventListener('keydown', onKey); prev?.focus?.(); onClose?.(); }
  document.addEventListener('keydown', onKey);
  document.body.append(overlay);
  return { close };
}

function confirmBox(title, text, okLabel = 'Conferma') {
  return new Promise((resolve) => {
    let done = false;
    const finish = (v) => { if (!done) { done = true; close(); resolve(v); } };
    const okBtn = h('button', { class: 'sp-btn primary', onclick: () => finish(true) }, okLabel);
    const { close } = modal(h('div', {}, h('h2', {}, title), h('p', { style: { color: 'var(--text-2)', fontSize: '14px', lineHeight: '1.5' } }, text),
      h('div', { class: 'btns' }, h('button', { class: 'sp-btn', onclick: () => finish(false) }, 'Annulla'), okBtn)), () => finish(false));
    setTimeout(() => okBtn.focus(), 30);
  });
}
