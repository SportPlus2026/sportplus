import test from 'node:test';
import assert from 'node:assert/strict';
import { resolveAccess, authErrorMessage, mailtoLink } from '../app/js/lib/access.js';

const now = new Date('2026-12-10T12:00:00Z');
const user = { email: 'a@b.it', emailVerified: true };
const future = new Date('2027-01-07T23:00:00Z');
const past = new Date('2026-12-01T23:00:00Z');

test('chi non ha fatto login vede il login', () => {
  assert.equal(resolveAccess({ user: null }).screen, 'login');
});

test('email non verificata: schermata di verifica (anche se admin)', () => {
  assert.equal(resolveAccess({ user: { ...user, emailVerified: false }, isAdmin: true, now }).screen, 'verify');
});

test('admin entra anche senza abbonamento', () => {
  assert.deepEqual(resolveAccess({ user, isAdmin: true, sub: null, now }), { screen: 'app', role: 'admin' });
});

test('abbonamento: attivo, scaduto, sospeso, assente', () => {
  assert.equal(resolveAccess({ user, sub: { status: 'active', expiresAt: future }, now }).role, 'user');
  assert.equal(resolveAccess({ user, sub: { status: 'active', expiresAt: past }, now }).reason, 'expired');
  assert.equal(resolveAccess({ user, sub: { status: 'suspended', expiresAt: future }, now }).reason, 'suspended');
  assert.equal(resolveAccess({ user, sub: null, now }).reason, 'none');
  assert.equal(resolveAccess({ user, sub: { status: 'active' }, now }).reason, 'expired'); // dato rotto → bloccato
  // scadenza esattamente adesso = già scaduto (come nelle regole: expiresAt > now)
  assert.equal(resolveAccess({ user, sub: { status: 'active', expiresAt: now }, now }).reason, 'expired');
});

test('messaggi di errore in italiano e link email', () => {
  assert.match(authErrorMessage('auth/invalid-credential'), /non corrette/);
  assert.match(authErrorMessage('qualcosa/di-nuovo'), /errore/);
  assert.equal(mailtoLink('x@y.it', 'Rinnovo Sport+'), 'mailto:x@y.it?subject=Rinnovo%20Sport%2B');
});
