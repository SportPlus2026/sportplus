// Date delle giornate NBA viste dall'Italia.
import test from 'node:test';
import assert from 'node:assert/strict';
import { dayLabel, dateLabel, currentSlate, tipTime, tipDay, nyToday } from '../app/js/lib/dates.js';

test('la giornata NBA si chiama con la data italiana della notte', () => {
  assert.equal(dayLabel('2026-12-08'), 'mer 9 dic');   // partite tra l'01:00 e le 03:30 di mercoledì
  assert.equal(dayLabel('2026-12-31'), 'ven 1 gen');
  assert.equal(dateLabel('2026-12-08'), 'mar 8 dic');
});

test('orari delle partite in ora italiana (anche con ora legale)', () => {
  assert.equal(tipTime('2026-12-09T00:00Z'), '01:00'); assert.equal(tipDay('2026-12-09T00:00Z'), 'mer 9 dic');
  assert.equal(tipTime('2026-12-09T02:30Z'), '03:30');
  assert.equal(tipTime('2026-12-25T17:00Z'), '18:00'); assert.equal(tipDay('2026-12-25T17:00Z'), 'ven 25 dic'); // partita di Natale nel pomeriggio
  assert.equal(tipTime('2027-04-01T23:30Z'), '01:30'); assert.equal(tipDay('2027-04-01T23:30Z'), 'ven 2 apr');   // ora legale
});

test('giornata mostrata adesso: fino alle 10 la notte passata, poi quella che arriva', () => {
  assert.equal(currentSlate(new Date('2026-12-09T07:18:00Z')), '2026-12-08'); // mer 08:18 → notte appena passata
  assert.equal(currentSlate(new Date('2026-12-09T08:59:00Z')), '2026-12-08'); // 09:59
  assert.equal(currentSlate(new Date('2026-12-09T09:00:00Z')), '2026-12-09'); // 10:00 → stanotte (gio 10, 01:00)
  assert.equal(currentSlate(new Date('2026-12-09T22:30:00Z')), '2026-12-09'); // 23:30
  assert.equal(currentSlate(new Date('2026-12-10T01:00:00Z')), '2026-12-09'); // 02:00 durante le partite
  assert.equal(currentSlate(new Date('2027-04-02T07:30:00Z')), '2027-04-01'); // ora legale: 09:30
  assert.equal(dayLabel(currentSlate(new Date('2026-12-09T07:18:00Z'))), 'mer 9 dic');
  assert.equal(nyToday(new Date('2026-12-09T03:00:00Z')), '2026-12-08');
});
