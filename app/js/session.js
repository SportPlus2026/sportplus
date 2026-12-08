// Login, verifica dell'abbonamento e sessione unica per dispositivo.
import {
  onAuthStateChanged, signInWithPopup, signInWithRedirect, getRedirectResult, GoogleAuthProvider,
  signInWithEmailAndPassword, createUserWithEmailAndPassword, sendEmailVerification,
  sendPasswordResetEmail, signOut, doc, getDoc, setDoc, onSnapshot, serverTimestamp
} from '../vendor/firebase.js';
import { auth, db, isStandalone } from './fb.js';
import { resolveAccess } from './lib/access.js';
import { normalizeEmail } from './lib/subscription.js';

const provider = new GoogleAuthProvider();
provider.setCustomParameters({ prompt: 'select_account' });

// Su app installata e su iPhone il popup spesso è bloccato: si usa il reindirizzamento.
function preferRedirect() {
  const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  return isStandalone() || ios;
}

export async function loginWithGoogle() {
  if (preferRedirect()) return signInWithRedirect(auth, provider);
  try {
    return await signInWithPopup(auth, provider);
  } catch (e) {
    if (e.code === 'auth/popup-blocked' || e.code === 'auth/operation-not-supported-in-this-environment') {
      return signInWithRedirect(auth, provider);
    }
    throw e;
  }
}

// Errori del login con reindirizzamento (si leggono al rientro nella pagina).
export function redirectResult() {
  return getRedirectResult(auth).catch((e) => { throw e; });
}

export const loginWithEmail = (email, pw) => signInWithEmailAndPassword(auth, normalizeEmail(email), pw);

export async function registerWithEmail(email, pw) {
  const cred = await createUserWithEmailAndPassword(auth, normalizeEmail(email), pw);
  await sendEmailVerification(cred.user, { url: location.origin + '/app/' });
  return cred;
}

export const resendVerification = () => sendEmailVerification(auth.currentUser, { url: location.origin + '/app/' });
export const resetPassword = (email) => sendPasswordResetEmail(auth, normalizeEmail(email), { url: location.origin + '/app/' });

export async function logout() {
  stopWatchers();
  await signOut(auth);
}

// Ricontrolla se l'email è stata verificata (dopo il clic sul link).
export async function recheckVerification() {
  if (!auth.currentUser) return false;
  await auth.currentUser.reload();
  await auth.currentUser.getIdToken(true);
  return auth.currentUser.emailVerified;
}

// ── Stato di accesso ────────────────────────────────────────
let unsubs = [];
function stopWatchers() { unsubs.forEach((u) => u()); unsubs = []; }

async function readAccess(user) {
  const email = normalizeEmail(user.email);
  let isAdmin = false, sub = null;
  if (user.email && user.emailVerified) {
    try { isAdmin = (await getDoc(doc(db, 'admins', email))).exists(); } catch { isAdmin = false; }
    if (!isAdmin) {
      try {
        const s = await getDoc(doc(db, 'subscriptions', email));
        if (s.exists()) {
          const d = s.data();
          sub = { ...d, expiresAt: d.expiresAt?.toDate?.(), startAt: d.startAt?.toDate?.() };
        }
      } catch { sub = null; }
    }
  }
  return resolveAccess({ user, isAdmin, sub });
}

// Chiama onChange({ screen, role, reason, user }) ogni volta che lo stato cambia.
export function watchAccess(onChange) {
  return onAuthStateChanged(auth, async (user) => {
    stopWatchers();
    if (!user) return onChange({ screen: 'login' });
    onChange({ screen: 'loading', user });
    const access = await readAccess(user);
    onChange({ ...access, user });

    if (access.screen === 'app') {
      // Se l'admin sospende o la scadenza cambia, l'app lo sa subito.
      if (access.role === 'user') {
        const email = normalizeEmail(user.email);
        unsubs.push(onSnapshot(doc(db, 'subscriptions', email), async () => {
          const again = await readAccess(user);
          if (again.screen !== 'app') onChange({ ...again, user });
        }, () => {}));
        await claimSession(user, onChange);
      }
      // Controllo a ogni ritorno sull'app (es. scadenza passata a mezzanotte).
      const onVis = async () => {
        if (document.visibilityState !== 'visible') return;
        const again = await readAccess(user);
        if (again.screen !== 'app') onChange({ ...again, user });
      };
      document.addEventListener('visibilitychange', onVis);
      unsubs.push(() => document.removeEventListener('visibilitychange', onVis));
    }
  });
}

// Un abbonamento = un dispositivo alla volta. Se lo stesso account entra
// da un altro dispositivo, questo viene scollegato.
async function claimSession(user, onChange) {
  const key = 'sp-session-' + user.uid;
  let mine = null;
  try { mine = localStorage.getItem(key); } catch { /* memoria non disponibile */ }
  const ref = doc(db, 'users', user.uid);
  try {
    const cur = await getDoc(ref);
    if (!mine || cur.data()?.sessionId !== mine) {
      mine = crypto.randomUUID();
      try { localStorage.setItem(key, mine); } catch { /* ignora */ }
      await setDoc(ref, { email: normalizeEmail(user.email), sessionId: mine, updatedAt: serverTimestamp() }, { merge: true });
    }
  } catch { return; } // senza rete: si riprova al prossimo avvio
  unsubs.push(onSnapshot(ref, async (snap) => {
    const sid = snap.data()?.sessionId;
    if (sid && sid !== mine) {
      try { localStorage.removeItem(key); } catch { /* ignora */ }
      stopWatchers();
      await signOut(auth);
      onChange({ screen: 'login', notice: 'Hai fatto l’accesso da un altro dispositivo: qui sei stato scollegato.' });
    }
  }, () => {}));
}
