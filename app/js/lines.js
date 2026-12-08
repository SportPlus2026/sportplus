// Linee e quote scritte dall'utente: restano salvate (sul telefono e sul suo account).
import { doc, setDoc, deleteDoc, getDocs, collection, serverTimestamp } from '../vendor/firebase.js';
import { auth, db } from './fb.js';

const KEY = 'sp-lines';
let mem = null;
function all() {
  if (mem) return mem;
  try { mem = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch { mem = {}; }
  return mem;
}
function flush() { try { localStorage.setItem(KEY, JSON.stringify(mem)); } catch { /* memoria piena o non disponibile */ } }
const id = (date, pid, mk) => `${date}_${pid}_${mk}`;

export function getLine(date, pid, mk) { return all()[id(date, pid, mk)] || null; }

const timers = {};
export function saveLine(date, pid, mk, v) {
  const k = id(date, pid, mk);
  all()[k] = { ...v };
  flush();
  // salvataggio sull'account (con un attimo di ritardo: niente scritture a ogni tocco)
  clearTimeout(timers[k]);
  timers[k] = setTimeout(() => {
    const u = auth.currentUser;
    if (!u) return;
    const data = { line: v.line, updatedAt: serverTimestamp() };
    if (v.over) data.over = v.over;
    if (v.under) data.under = v.under;
    setDoc(doc(db, 'users', u.uid, 'lines', k), data).catch(() => {});
  }, 1200);
}

export function resetLine(date, pid, mk) {
  const k = id(date, pid, mk);
  delete all()[k];
  flush();
  clearTimeout(timers[k]);
  const u = auth.currentUser;
  if (u) deleteDoc(doc(db, 'users', u.uid, 'lines', k)).catch(() => {});
}

// All'avvio: recupera le linee salvate sull'account (es. scritte da un altro dispositivo).
export async function syncLines() {
  const u = auth.currentUser;
  if (!u) return;
  try {
    const snap = await getDocs(collection(db, 'users', u.uid, 'lines'));
    const m = all();
    snap.forEach((d) => { const x = d.data(); m[d.id] = { line: x.line, over: x.over || null, under: x.under || null }; });
    flush();
  } catch { /* senza rete restano quelle del telefono */ }
}
