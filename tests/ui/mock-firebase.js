// Finto Firebase per i test dell'interfaccia: stesso elenco di funzioni della
// libreria vera, dati tenuti in memoria. Lo stato iniziale arriva da
// window.__MOCK = { user, docs: { 'percorso/doc': {...} } }.
const M = (window.__MOCK = window.__MOCK || {});
M.docs = M.docs || {};
M.writes = [];
const listeners = new Set();

export class Timestamp {
  constructor(ms) { this.ms = ms; }
  static fromDate(d) { return new Timestamp(d.getTime()); }
  static now() { return new Timestamp(Date.now()); }
  toDate() { return new Date(this.ms); }
  toMillis() { return this.ms; }
}
const revive = (v) => (v && typeof v === 'object' && '__ts' in v ? new Timestamp(v.__ts) : v);
for (const k of Object.keys(M.docs)) for (const f of Object.keys(M.docs[k])) M.docs[k][f] = revive(M.docs[k][f]);

export const serverTimestamp = () => Timestamp.now();
export const initializeApp = () => ({});
const auth = { currentUser: M.user || null, languageCode: 'it', signOut: () => signOut(auth) };
export const getAuth = () => auth;
export const setPersistence = async () => {};
export const indexedDBLocalPersistence = {}, browserLocalPersistence = {};
let authCb = [];
export function onAuthStateChanged(_a, cb) { authCb.push(cb); setTimeout(() => cb(auth.currentUser), 0); return () => { authCb = authCb.filter((c) => c !== cb); }; }
const fire = () => authCb.forEach((cb) => cb(auth.currentUser));
export class GoogleAuthProvider { setCustomParameters() {} }
export async function signInWithPopup() { M.calls = (M.calls || []).concat('google'); throw Object.assign(new Error('x'), { code: 'auth/popup-closed-by-user' }); }
export async function signInWithRedirect() { M.calls = (M.calls || []).concat('google-redirect'); }
export async function getRedirectResult() { return null; }
export async function signInWithEmailAndPassword(_a, email, pw) {
  if (pw !== 'password-giusta') throw Object.assign(new Error('x'), { code: 'auth/invalid-credential' });
  auth.currentUser = { uid: 'u-' + email, email, emailVerified: true, reload: async () => {}, getIdToken: async () => '' }; fire();
}
export async function createUserWithEmailAndPassword(_a, email) {
  auth.currentUser = { uid: 'u-' + email, email, emailVerified: false, reload: async () => {}, getIdToken: async () => '' }; fire();
  return { user: auth.currentUser };
}
export async function sendEmailVerification() { M.calls = (M.calls || []).concat('verify-mail'); }
export async function sendPasswordResetEmail(_a, email) { M.calls = (M.calls || []).concat('reset:' + email); }
export async function signOut() { auth.currentUser = null; fire(); }

export const initializeFirestore = () => ({});
export const persistentLocalCache = () => ({}), persistentSingleTabManager = () => ({});
let auto = 0;
export function collection(_db, ...p) { return { kind: 'coll', path: p.join('/') }; }
export function doc(base, ...p) {
  if (base && base.kind === 'coll') return { kind: 'doc', path: base.path + '/auto' + (++auto), id: 'auto' + auto };
  const path = p.join('/'); return { kind: 'doc', path, id: path.split('/').pop() };
}
export function query(c, ...cons) { return { kind: 'coll', path: c.path, cons }; }
export const where = (f, op, v) => ({ t: 'where', f, op, v });
export const orderBy = (f, d = 'asc') => ({ t: 'order', f, d });
export const limit = (n) => ({ t: 'limit', n });
const snapDoc = (path) => ({ id: path.split('/').pop(), exists: () => path in M.docs, data: () => M.docs[path] ? { ...M.docs[path] } : undefined });
const val = (x) => (x instanceof Timestamp ? x.ms : x);
function collSnap(q) {
  let ids = Object.keys(M.docs).filter((k) => k.startsWith(q.path + '/') && !k.slice(q.path.length + 1).includes('/'));
  for (const c of q.cons || []) {
    if (c.t === 'where' && c.op === '>=') ids = ids.filter((k) => val(M.docs[k][c.f]) >= val(c.v));
    if (c.t === 'order') ids.sort((a, b) => (val(M.docs[a][c.f]) - val(M.docs[b][c.f])) * (c.d === 'desc' ? -1 : 1));
    if (c.t === 'limit') ids = ids.slice(0, c.n);
  }
  return { docs: ids.map(snapDoc) };
}
export async function getDoc(ref) { if (M.deny && M.deny.includes(ref.path)) throw Object.assign(new Error('x'), { code: 'permission-denied' }); return snapDoc(ref.path); }
export async function getDocs(q) { return collSnap(q); }
export function onSnapshot(ref, cb) {
  const run = () => cb(ref.kind === 'doc' ? snapDoc(ref.path) : collSnap(ref));
  listeners.add(run); setTimeout(run, 0); return () => listeners.delete(run);
}
const notify = () => listeners.forEach((l) => l());
export async function setDoc(ref, data, opts) {
  M.docs[ref.path] = opts && opts.merge ? { ...(M.docs[ref.path] || {}), ...data } : { ...data };
  M.writes.push(['set', ref.path]); notify();
}
export async function updateDoc(ref, data) { return setDoc(ref, data, { merge: true }); }
export async function deleteDoc(ref) { delete M.docs[ref.path]; M.writes.push(['delete', ref.path]); notify(); }
export function writeBatch() {
  const ops = [];
  return {
    set: (r, d, o) => ops.push(() => { M.docs[r.path] = o && o.merge ? { ...(M.docs[r.path] || {}), ...d } : { ...d }; M.writes.push(['set', r.path]); }),
    delete: (r) => ops.push(() => { delete M.docs[r.path]; M.writes.push(['delete', r.path]); }),
    commit: async () => { ops.forEach((o) => o()); notify(); }
  };
}
// Notifiche (finte): il test controlla solo l'interfaccia e il salvataggio del token.
export const getMessaging = () => ({});
export async function isSupported() { return !M.noPush; }
export async function getToken() { M.calls = (M.calls || []).concat('push-token'); return 'tok-test-1'; }
export async function deleteToken() { M.calls = (M.calls || []).concat('push-delete'); return true; }
