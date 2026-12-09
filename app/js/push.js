// Notifiche push sul telefono (Firebase Cloud Messaging, gratis).
// Il token del telefono si salva in users/{uid}/pushTokens/{token};
// le preferenze in users/{uid}.notify = { picks, picksSoccer, picksTennis, bets, expiry }.
import { getMessaging, getToken, deleteToken, isSupported, doc, setDoc, deleteDoc, serverTimestamp } from '../vendor/firebase.js';
import { app, auth, db, isStandalone } from './fb.js';
import { VAPID_KEY } from '../firebase-config.js';

const KEY = 'sp-push-token';
export const KINDS = [['picks', 'Consigliati NBA (Over ★)'], ['picksSoccer', 'Consigliati calcio'], ['picksTennis', 'Consigliati tennis'], ['bets', 'Giocata chiusa (vinta, persa, rimborsata)'], ['expiry', 'Abbonamento in scadenza']];
const isIOS = () => /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);

// Stato: 'on' | 'off' | 'denied' | 'ios-home' (serve l'app sulla Home) | 'unsupported'
export async function pushState() {
  if (isIOS() && !isStandalone()) return 'ios-home';
  if (!('Notification' in window) || !('serviceWorker' in navigator)) return 'unsupported';
  try { if (!(await isSupported())) return 'unsupported'; } catch { return 'unsupported'; }
  if (Notification.permission === 'denied') return 'denied';
  return Notification.permission === 'granted' && localStorage.getItem(KEY) ? 'on' : 'off';
}

async function currentToken() {
  const reg = await navigator.serviceWorker.ready;
  return getToken(getMessaging(app), { vapidKey: VAPID_KEY, serviceWorkerRegistration: reg });
}

async function store(token) {
  const old = localStorage.getItem(KEY);
  if (old && old !== token) await deleteDoc(doc(db, 'users', auth.currentUser.uid, 'pushTokens', old)).catch(() => {});
  await setDoc(doc(db, 'users', auth.currentUser.uid, 'pushTokens', token),
    { token, platform: isIOS() ? 'ios' : /android/i.test(navigator.userAgent) ? 'android' : 'web', updatedAt: serverTimestamp() });
  localStorage.setItem(KEY, token);
}

// Da chiamare dal tocco dell'utente (il permesso va chiesto da un gesto).
export async function enablePush() {
  const perm = await Notification.requestPermission();
  if (perm !== 'granted') return perm === 'denied' ? 'denied' : 'off';
  const token = await currentToken();
  if (!token) throw new Error('token');
  await store(token);
  return 'on';
}

export async function disablePush() {
  const t = localStorage.getItem(KEY);
  localStorage.removeItem(KEY);
  if (t) await deleteDoc(doc(db, 'users', auth.currentUser.uid, 'pushTokens', t)).catch(() => {});
  await deleteToken(getMessaging(app)).catch(() => {});
}

// All'avvio: se le notifiche sono attive, il token si rinnova da solo (può cambiare nel tempo).
export async function refreshPush() {
  try {
    if ((await pushState()) !== 'on') return;
    const t = await currentToken();
    if (t) await store(t);
  } catch { /* la prossima apertura riprova */ }
}

// Nuovo accesso con un altro account sullo stesso telefono: il token passa al nuovo utente.
export function forgetLocalToken() { localStorage.removeItem(KEY); }
