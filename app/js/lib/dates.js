// Date e orari delle giornate NBA (funzioni pure, provate nei test).

// Le giornate NBA seguono il calendario di New York.
export function nyToday(now = new Date()) {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit' }).format(now);
}

export function shiftDay(iso, days) {
  const d = new Date(iso + 'T12:00:00Z');
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

// Data di calendario: "mar 8 dic"
export function dateLabel(iso) {
  const d = new Date(iso + 'T12:00:00Z');
  return new Intl.DateTimeFormat('it-IT', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' }).format(d).replace('.', '');
}

// Una giornata NBA (data di New York) si gioca in Italia nella notte successiva:
// la giornata dell'8 dicembre va in campo tra le 01:00 e le 04:30 di mercoledì 9.
// Nell'app la giornata si chiama con la data italiana di quella notte.
export const dayLabel = (iso) => dateLabel(shiftDay(iso, 1));

// Giornata da mostrare adesso: fino alle 10 del mattino (ora italiana) quella
// della notte appena passata, poi quella della notte che arriva.
export function currentSlate(now = new Date()) {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Rome', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', hourCycle: 'h23' })
    .formatToParts(now).map((x) => [x.type, x.value]));
  const rome = `${p.year}-${p.month}-${p.day}`;
  return Number(p.hour) >= 10 ? rome : shiftDay(rome, -1);
}

// Orario di inizio in ora italiana: "01:30"
export function tipTime(isoUtc) {
  return new Intl.DateTimeFormat('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }).format(new Date(isoUtc));
}
export function tipDay(isoUtc) {
  return new Intl.DateTimeFormat('it-IT', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'Europe/Rome' }).format(new Date(isoUtc)).replace('.', '');
}
