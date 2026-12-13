// Test delle regole di sicurezza Firestore.
// Si eseguono con l'emulatore Firestore:
//   npx firebase emulators:exec --only firestore --project demo-sportplus "node --test rules.test.mjs"
import test, { before, after, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  initializeTestEnvironment, assertSucceeds, assertFails
} from '@firebase/rules-unit-testing';
import {
  doc, getDoc, setDoc, deleteDoc, serverTimestamp, Timestamp, addDoc, collection
} from 'firebase/firestore';

let env;
const ADMIN = 'admin@email.it';
const FUTURE = Timestamp.fromDate(new Date(Date.now() + 30 * 86400000));
const PAST = Timestamp.fromDate(new Date(Date.now() - 86400000));
const START = Timestamp.fromDate(new Date(Date.now() - 10 * 86400000));

const as = (uid, email, verified = true) =>
  env.authenticatedContext(uid, { email, email_verified: verified }).firestore();

before(async () => {
  env = await initializeTestEnvironment({
    projectId: 'demo-sportplus',
    firestore: { rules: readFileSync(new URL('../firestore.rules', import.meta.url), 'utf8') }
  });
});
after(async () => { await env.cleanup(); });

beforeEach(async () => {
  await env.clearFirestore();
  await env.withSecurityRulesDisabled(async (ctx) => {
    const db = ctx.firestore();
    await setDoc(doc(db, 'admins', ADMIN), { addedBy: 'console', addedAt: Timestamp.now() });
    await setDoc(doc(db, 'subscriptions', 'attivo@email.it'), { email: 'attivo@email.it', plan: 'mensile', startAt: START, expiresAt: FUTURE, status: 'active' });
    await setDoc(doc(db, 'subscriptions', 'scaduto@email.it'), { email: 'scaduto@email.it', plan: 'mensile', startAt: START, expiresAt: PAST, status: 'active' });
    await setDoc(doc(db, 'subscriptions', 'sospeso@email.it'), { email: 'sospeso@email.it', plan: 'mensile', startAt: START, expiresAt: FUTURE, status: 'suspended' });
    await setDoc(doc(db, 'sports/nba/boards/2026-12-08'), { ok: true });
    await setDoc(doc(db, 'users/u-scaduto/bets/b1'), { desc: 'vecchia giocata' });
  });
});

const sub = (email, extra = {}) => ({
  email, plan: 'mensile', startAt: START, expiresAt: FUTURE, status: 'active',
  amount: 19.9, method: 'Bonifico', updatedBy: ADMIN, updatedAt: serverTimestamp(), ...extra
});

test('dati sportivi: solo abbonati attivi e admin', async () => {
  const board = (db) => getDoc(doc(db, 'sports/nba/boards/2026-12-08'));
  await assertSucceeds(board(as('u1', 'attivo@email.it')));
  await assertSucceeds(board(as('u1', 'Attivo@Email.it'))); // maiuscole nel token
  await assertSucceeds(board(as('a', ADMIN)));
  await assertFails(board(as('u2', 'scaduto@email.it')));
  await assertFails(board(as('u3', 'sospeso@email.it')));
  await assertFails(board(as('u4', 'nessuno@email.it')));
  await assertFails(board(as('u5', 'attivo@email.it', false))); // email non verificata
  await assertFails(board(env.unauthenticatedContext().firestore()));
  await assertFails(setDoc(doc(as('u1', 'attivo@email.it'), 'sports/nba/boards/x'), { hack: 1 }));
  await assertFails(setDoc(doc(as('a', ADMIN), 'sports/nba/boards/x'), { hack: 1 }));
});

test('abbonamenti: utente legge solo il suo, solo admin scrive', async () => {
  const u = as('u1', 'attivo@email.it');
  await assertSucceeds(getDoc(doc(u, 'subscriptions', 'attivo@email.it')));
  await assertFails(getDoc(doc(u, 'subscriptions', 'scaduto@email.it')));
  await assertFails(setDoc(doc(u, 'subscriptions', 'attivo@email.it'), sub('attivo@email.it', { updatedBy: 'attivo@email.it' })));
  const a = as('a', ADMIN);
  await assertSucceeds(setDoc(doc(a, 'subscriptions', 'nuovo@email.it'), sub('nuovo@email.it')));
  await assertFails(setDoc(doc(a, 'subscriptions', 'Nuovo@email.it'), sub('Nuovo@email.it')));          // chiave non minuscola
  await assertFails(setDoc(doc(a, 'subscriptions', 'x@email.it'), sub('x@email.it', { plan: 'gratis' })));
  await assertFails(setDoc(doc(a, 'subscriptions', 'x@email.it'), sub('x@email.it', { expiresAt: PAST, startAt: FUTURE })));
  await assertFails(setDoc(doc(a, 'subscriptions', 'x@email.it'), sub('x@email.it', { updatedBy: 'altro@email.it' })));
  await assertFails(setDoc(doc(a, 'subscriptions', 'x@email.it'), sub('x@email.it', { extra: true })));
  await assertSucceeds(deleteDoc(doc(a, 'subscriptions', 'scaduto@email.it')));
});

test('admin: tutti uguali, ma non si può togliere se stessi', async () => {
  const a = as('a', ADMIN);
  await assertSucceeds(setDoc(doc(a, 'admins', 'collab@email.it'), { addedBy: ADMIN, addedAt: serverTimestamp() }));
  await assertFails(deleteDoc(doc(a, 'admins', ADMIN)));
  await assertSucceeds(deleteDoc(doc(a, 'admins', 'collab@email.it')));
  const u = as('u1', 'attivo@email.it');
  await assertFails(setDoc(doc(u, 'admins', 'attivo@email.it'), { addedBy: 'attivo@email.it', addedAt: serverTimestamp() }));
  await assertFails(setDoc(doc(as('n', ADMIN, false), 'admins', 'y@email.it'), { addedBy: ADMIN, addedAt: serverTimestamp() }));
});

test('registro attività: solo aggiunta, solo admin', async () => {
  const a = as('a', ADMIN);
  const ref = await assertSucceeds(addDoc(collection(a, 'auditLog'), { by: ADMIN, at: serverTimestamp(), action: 'rinnovo', target: 'attivo@email.it', details: 'mensile' }));
  await assertFails(deleteDoc(ref));
  await assertFails(addDoc(collection(as('u1', 'attivo@email.it'), 'auditLog'), { by: 'attivo@email.it', at: serverTimestamp(), action: 'x', target: 'y' }));
});

test('dati personali: solo il proprietario; scaduto legge ma non scrive', async () => {
  const u = as('u1', 'attivo@email.it');
  await assertSucceeds(setDoc(doc(u, 'users', 'u1'), { email: 'attivo@email.it', sites: ['Sito 1'] }));
  await assertSucceeds(setDoc(doc(u, 'users/u1/bets/b1'), { desc: 'Mitchell Over 24,5' }));
  await assertFails(getDoc(doc(as('u2', 'scaduto@email.it'), 'users/u1/bets/b1')));
  await assertFails(setDoc(doc(u, 'users', 'u1'), { email: 'x', ruolo: 'admin' })); // campo non ammesso
  const s = as('u-scaduto', 'scaduto@email.it');
  await assertSucceeds(getDoc(doc(s, 'users/u-scaduto/bets/b1')));
  await assertFails(setDoc(doc(s, 'users/u-scaduto/bets/b2'), { desc: 'nuova' }));
});

test('pagamenti: solo admin, importo valido, niente modifiche', async () => {
  const a = as('a', ADMIN);
  const pay = { email: 'attivo@email.it', plan: 'mensile', amount: 19.9, method: 'Bonifico', at: serverTimestamp(), by: ADMIN };
  const ref = await assertSucceeds(addDoc(collection(a, 'payments'), pay));
  await assertFails(addDoc(collection(a, 'payments'), { ...pay, amount: -5 }));
  await assertFails(addDoc(collection(a, 'payments'), { ...pay, amount: '19,90' }));
  await assertFails(setDoc(ref, { ...pay, amount: 1 }));
  await assertFails(addDoc(collection(as('u1', 'attivo@email.it'), 'payments'), { ...pay, by: 'attivo@email.it' }));
  await assertFails(getDoc(doc(as('u1', 'attivo@email.it'), 'payments', ref.id)));
  await assertSucceeds(deleteDoc(ref));
});

test('notifiche: token solo del proprietario, formato fisso; preferenze valide', async () => {
  const a = as('u-attivo', 'attivo@email.it');
  await assertSucceeds(setDoc(doc(a, 'users/u-attivo/pushTokens/tok-1'), { token: 'tok-1', platform: 'ios', updatedAt: serverTimestamp() }));
  await assertFails(setDoc(doc(a, 'users/u-attivo/pushTokens/tok-2'), { token: 'altro', platform: 'ios', updatedAt: serverTimestamp() }));
  await assertFails(setDoc(doc(a, 'users/u-attivo/pushTokens/tok-3'), { token: 'tok-3', platform: 'ios', admin: true }));
  await assertFails(setDoc(doc(a, 'users/u-altro/pushTokens/tok-4'), { token: 'tok-4', platform: 'web' }));
  await assertFails(getDoc(doc(as('u-altro', 'altro@email.it'), 'users/u-attivo/pushTokens/tok-1')));
  await assertFails(setDoc(doc(as('u-scaduto', 'scaduto@email.it'), 'users/u-scaduto/pushTokens/tok-5'), { token: 'tok-5', platform: 'web' }));
  await assertSucceeds(deleteDoc(doc(a, 'users/u-attivo/pushTokens/tok-1')));
  await assertSucceeds(setDoc(doc(a, 'users/u-attivo'), { notify: { picks: false, bets: true, expiry: true } }, { merge: true }));
  // capitale sito per sito (giocate divise per bookmaker)
  await assertSucceeds(setDoc(doc(a, 'users/u-attivo'), { siteCapital: { BGame: 100, EPlay: 50 } }, { merge: true }));
  await assertFails(setDoc(doc(a, 'users/u-attivo'), { siteCapital: 100 }, { merge: true }));
  await assertSucceeds(setDoc(doc(a, 'users/u-attivo'), { notify: { picks: true, picksSoccer: false, picksTennis: true, bets: true, expiry: true } }, { merge: true }));
  await assertFails(setDoc(doc(a, 'users/u-attivo'), { notify: { picks: false, admin: true } }, { merge: true }));
});
