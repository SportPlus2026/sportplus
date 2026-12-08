// Calcolo delle date di abbonamento.
// Regola: l'abbonamento parte dal giorno di inizio e vale fino al giorno
// di scadenza COMPRESO (ora italiana). L'accesso si blocca alle 00:00
// del giorno dopo la scadenza.

export const PLANS = {
  mensile:     { label: 'Mensile',     months: 1,  price: 19.90 },
  trimestrale: { label: 'Trimestrale', months: 3,  price: 54.90 },
  semestrale:  { label: 'Semestrale',  months: 6,  price: 99.90 },
  annuale:     { label: 'Annuale',     months: 12, price: 169.00 }
};

const TZ = 'Europe/Rome';

// Aggiunge N mesi a una data di calendario {y, m (1-12), d}.
// Se il giorno non esiste nel mese di arrivo (es. 31 gennaio + 1 mese),
// si usa l'ultimo giorno di quel mese.
export function addMonths({ y, m, d }, months) {
  const total = (y * 12 + (m - 1)) + months;
  const ny = Math.floor(total / 12);
  const nm = (total % 12) + 1;
  const last = new Date(Date.UTC(ny, nm, 0)).getUTCDate();
  return { y: ny, m: nm, d: Math.min(d, last) };
}

// Giorno di scadenza (compreso) = inizio + N mesi − 1 giorno.
// Es. inizio 8 dic 2026, mensile → scade il 7 gen 2027 (accesso fino a fine giornata).
export function expiryDay(start, months) {
  const end = addMonths(start, months);
  const dt = new Date(Date.UTC(end.y, end.m - 1, end.d));
  dt.setUTCDate(dt.getUTCDate() - 1);
  return { y: dt.getUTCFullYear(), m: dt.getUTCMonth() + 1, d: dt.getUTCDate() };
}

// Offset (in minuti) di Europe/Rome per un istante UTC.
function romeOffsetMinutes(utcMs) {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: TZ, hour12: false, year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit'
  }).formatToParts(new Date(utcMs));
  const get = (t) => Number(parts.find((p) => p.type === t).value);
  const asUtc = Date.UTC(get('year'), get('month') - 1, get('day'), get('hour') % 24, get('minute'), get('second'));
  return Math.round((asUtc - utcMs) / 60000);
}

// Istante UTC che corrisponde alle 00:00 ora italiana di un giorno.
export function romeMidnight({ y, m, d }) {
  const guess = Date.UTC(y, m - 1, d, 0, 0, 0);
  let off = romeOffsetMinutes(guess);
  let ms = guess - off * 60000;
  off = romeOffsetMinutes(ms); // ricalcolo vicino ai cambi d'ora
  return new Date(guess - off * 60000);
}

// Istante in cui l'accesso si blocca: 00:00 (Roma) del giorno dopo la scadenza.
export function accessEndsAt(lastDay) {
  const dt = new Date(Date.UTC(lastDay.y, lastDay.m - 1, lastDay.d));
  dt.setUTCDate(dt.getUTCDate() + 1);
  return romeMidnight({ y: dt.getUTCFullYear(), m: dt.getUTCMonth() + 1, d: dt.getUTCDate() });
}

// Calcolo completo per un piano.
export function computePlan(planKey, start) {
  const plan = PLANS[planKey];
  if (!plan) throw new Error('Piano sconosciuto: ' + planKey);
  const last = expiryDay(start, plan.months);
  return { startAt: romeMidnight(start), lastDay: last, expiresAt: accessEndsAt(last) };
}

// Rinnovo: il nuovo periodo parte dal giorno dopo la scadenza attuale se
// l'abbonamento è ancora valido (non si perdono giorni), altrimenti da oggi.
export function renewalStart(currentLastDay, today) {
  const cur = Date.UTC(currentLastDay.y, currentLastDay.m - 1, currentLastDay.d);
  const now = Date.UTC(today.y, today.m - 1, today.d);
  if (cur >= now) {
    const dt = new Date(cur);
    dt.setUTCDate(dt.getUTCDate() + 1);
    return { y: dt.getUTCFullYear(), m: dt.getUTCMonth() + 1, d: dt.getUTCDate() };
  }
  return today;
}

// Oggi (calendario italiano).
export function todayRome(now = new Date()) {
  const p = new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' })
    .format(now).split('-').map(Number);
  return { y: p[0], m: p[1], d: p[2] };
}

// Ultimo giorno valido a partire dall'istante di fine accesso.
export function lastDayFromExpiresAt(expiresAt) {
  const ms = expiresAt.getTime() - 1;
  return todayRome(new Date(ms));
}

// Stato da mostrare nell'admin.
export function statusOf(sub, now = new Date()) {
  if (!sub) return { key: 'none', label: 'Non abilitato' };
  if (sub.status === 'suspended') return { key: 'suspended', label: 'Sospeso' };
  if (sub.expiresAt.getTime() <= now.getTime()) return { key: 'expired', label: 'Scaduto' };
  const last = lastDayFromExpiresAt(sub.expiresAt);
  const t = todayRome(now);
  const days = Math.round((Date.UTC(last.y, last.m - 1, last.d) - Date.UTC(t.y, t.m - 1, t.d)) / 86400000);
  if (days <= 7) {
    const label = days === 0 ? 'Scade oggi' : days === 1 ? 'Scade domani' : `Scade tra ${days} gg`;
    return { key: 'soon', label, days };
  }
  return { key: 'active', label: 'Attivo', days };
}

export function formatDay({ y, m, d }) {
  return `${String(d).padStart(2, '0')}/${String(m).padStart(2, '0')}/${y}`;
}

export function normalizeEmail(e) {
  return String(e || '').trim().toLowerCase();
}

export function isValidEmail(e) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(normalizeEmail(e));
}
