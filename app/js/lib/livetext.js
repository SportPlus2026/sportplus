// Stato della partita in diretta: ESPN lo scrive in inglese, nell'app va in italiano.
const SET = { 1: '1°', 2: '2°', 3: '3°', 4: '4°', 5: '5°' };
export function itDetail(s) {
  const t = String(s || '').trim();
  if (!t) return '';
  if (/^(HT|Half ?time|Halftime)$/i.test(t)) return 'Intervallo';
  if (/^(FT|Full ?time|Final|AET|FT-Pens|Final\/Pens)$/i.test(t)) return 'Finale';
  if (/^(ET|Extra Time)$/i.test(t)) return 'Supplementari';
  if (/penalt|pens/i.test(t)) return 'Rigori';
  if (/rain/i.test(t)) return 'Pausa pioggia';
  if (/delay|suspend/i.test(t)) return 'Sospesa';
  if (/postpon/i.test(t)) return 'Rinviata';
  if (/cancel/i.test(t)) return 'Annullata';
  if (/scheduled/i.test(t)) return 'Da giocare';
  const q = t.match(/^Q(\d)\s+(.*)$/i);                                   // NBA: "Q3 4:12"
  if (q) return `${q[1]}° quarto ${q[2]}`;
  const endq = t.match(/^End of (\d)(st|nd|rd|th)( Quarter)?$/i);
  if (endq) return `Fine ${endq[1]}° quarto`;
  const ot = t.match(/^(\d?)OT\s*(.*)$/);
  if (ot) return `${ot[1] ? ot[1] + '° ' : ''}supplementare${ot[2] ? ' ' + ot[2] : ''}`;
  const set = t.match(/^(\d)(st|nd|rd|th) Set$/i);
  if (set) return `${SET[set[1]] || set[1] + '°'} set`;
  if (/^(Start|Warm|In Progress)/i.test(t)) return 'In corso';
  return t;   // minuti ("63'", "90'+3'") e tutto il resto restano come sono
}

// Turni del tennis
const ROUNDS = { 'Quarterfinal': 'Quarti di finale', 'Semifinal': 'Semifinale', 'Final': 'Finale', 'Group Stage': 'Fase a gironi',
  'Qualifying Final': 'Ultimo turno di qualificazione', 'Bronze Medal Match': 'Finale per il bronzo', 'Gold Medal Match': 'Finale per l’oro' };
export function itRound(r) {
  const t = String(r || '').trim();
  if (ROUNDS[t]) return ROUNDS[t];
  let m = t.match(/^Round (\d+)$/i);
  if (m) return `${m[1]}° turno`;
  m = t.match(/^Qualifying (\d)(st|nd|rd|th) Round$/i);
  if (m) return `Qualificazioni, ${m[1]}° turno`;
  if (/^Round of 16$/i.test(t)) return 'Ottavi di finale';
  return t;
}
