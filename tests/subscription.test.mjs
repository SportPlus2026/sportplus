import test from 'node:test';
import assert from 'node:assert/strict';
import {
  addMonths, expiryDay, computePlan, renewalStart, statusOf,
  lastDayFromExpiresAt, romeMidnight, normalizeEmail, isValidEmail, formatDay
} from '../app/js/lib/subscription.js';

const D = (y, m, d) => ({ y, m, d });

test('addMonths: fine mese e anni', () => {
  assert.deepEqual(addMonths(D(2027, 1, 31), 1), D(2027, 2, 28));
  assert.deepEqual(addMonths(D(2028, 1, 31), 1), D(2028, 2, 29)); // bisestile
  assert.deepEqual(addMonths(D(2026, 12, 8), 1), D(2027, 1, 8));
  assert.deepEqual(addMonths(D(2026, 11, 30), 3), D(2027, 2, 28));
  assert.deepEqual(addMonths(D(2026, 12, 8), 12), D(2027, 12, 8));
});

test('expiryDay: inizio + mesi − 1 giorno', () => {
  assert.deepEqual(expiryDay(D(2026, 12, 8), 1), D(2027, 1, 7));
  assert.deepEqual(expiryDay(D(2026, 12, 8), 3), D(2027, 3, 7));
  assert.deepEqual(expiryDay(D(2026, 12, 8), 6), D(2027, 6, 7));
  assert.deepEqual(expiryDay(D(2026, 12, 8), 12), D(2027, 12, 7));
  assert.deepEqual(expiryDay(D(2027, 1, 1), 1), D(2027, 1, 31));
  assert.deepEqual(expiryDay(D(2027, 3, 1), 1), D(2027, 3, 31));
});

test('romeMidnight: ora solare e legale', () => {
  assert.equal(romeMidnight(D(2027, 1, 8)).toISOString(), '2027-01-07T23:00:00.000Z'); // UTC+1
  assert.equal(romeMidnight(D(2027, 7, 8)).toISOString(), '2027-07-07T22:00:00.000Z'); // UTC+2
  // giorno del cambio ora (28 mar 2027): mezzanotte è ancora UTC+1
  assert.equal(romeMidnight(D(2027, 3, 28)).toISOString(), '2027-03-27T23:00:00.000Z');
  assert.equal(romeMidnight(D(2027, 10, 31)).toISOString(), '2027-10-30T22:00:00.000Z');
});

test('computePlan: accesso fino a fine giornata di scadenza', () => {
  const p = computePlan('mensile', D(2026, 12, 8));
  assert.deepEqual(p.lastDay, D(2027, 1, 7));
  assert.equal(p.expiresAt.toISOString(), '2027-01-07T23:00:00.000Z'); // 00:00 dell'8 gen a Roma
  assert.deepEqual(lastDayFromExpiresAt(p.expiresAt), D(2027, 1, 7));
  const a = computePlan('annuale', D(2027, 3, 15));
  assert.deepEqual(a.lastDay, D(2028, 3, 14));
  assert.deepEqual(lastDayFromExpiresAt(a.expiresAt), D(2028, 3, 14));
  assert.throws(() => computePlan('settimanale', D(2027, 1, 1)));
});

test('renewalStart: non si perdono giorni', () => {
  assert.deepEqual(renewalStart(D(2027, 1, 7), D(2027, 1, 3)), D(2027, 1, 8)); // ancora attivo
  assert.deepEqual(renewalStart(D(2027, 1, 7), D(2027, 1, 7)), D(2027, 1, 8)); // scade oggi
  assert.deepEqual(renewalStart(D(2027, 1, 7), D(2027, 1, 20)), D(2027, 1, 20)); // già scaduto
});

test('statusOf: etichette', () => {
  const sub = { status: 'active', expiresAt: computePlan('mensile', D(2026, 12, 8)).expiresAt };
  assert.equal(statusOf(sub, new Date('2026-12-10T12:00:00Z')).key, 'active');
  assert.equal(statusOf(sub, new Date('2027-01-04T12:00:00Z')).label, 'Scade tra 3 gg');
  assert.equal(statusOf(sub, new Date('2027-01-06T12:00:00Z')).label, 'Scade domani');
  assert.equal(statusOf(sub, new Date('2027-01-07T22:59:00Z')).label, 'Scade oggi'); // 23:59 a Roma
  assert.equal(statusOf(sub, new Date('2027-01-07T23:00:00Z')).key, 'expired');      // 00:00 a Roma
  assert.equal(statusOf({ ...sub, status: 'suspended' }).key, 'suspended');
  assert.equal(statusOf(null).key, 'none');
});

test('email', () => {
  assert.equal(normalizeEmail('  Mario.Rossi@Gmail.COM '), 'mario.rossi@gmail.com');
  assert.ok(isValidEmail('a.b@dominio.it'));
  assert.ok(!isValidEmail('a.b@dominio'));
  assert.ok(!isValidEmail('senza chiocciola'));
  assert.equal(formatDay(D(2027, 1, 7)), '07/01/2027');
});
