import test from 'node:test';
import assert from 'node:assert/strict';
import { layout, lines, kit, lateral } from '../app/js/lib/pitch.js';

const xi = (spec) => spec.map((pos, i) => ({ pos, fp: String(i + 1), n: pos }));
const rowsOf = (out) => {
  const by = new Map();
  for (const p of out) by.set(p.y, [...(by.get(p.y) || []), p]);
  return [...by.entries()].sort((a, b) => a[0] - b[0]).map(([, ps]) => ps.sort((a, b) => a.x - b.x).map((p) => p.pos));
};

test('3-4-2-1 vero (Genoa): due trequartisti dietro la punta', () => {
  const out = layout('3-4-2-1', xi(['G', 'CD', 'CD-L', 'CD-R', 'CM-L', 'CM-R', 'LM', 'RM', 'F', 'CF-L', 'CF-R']));
  assert.deepEqual(rowsOf(out), [['G'], ['CD-L', 'CD', 'CD-R'], ['LM', 'CM-L', 'CM-R', 'RM'], ['CF-L', 'CF-R'], ['F']]);
});
test('4-2-3-1 e 3-5-2', () => {
  assert.deepEqual(rowsOf(layout('4-2-3-1', xi(['G', 'RB', 'CD-R', 'CD-L', 'LB', 'CM-L', 'CM-R', 'RM', 'AM', 'LM', 'F']))),
    [['G'], ['LB', 'CD-L', 'CD-R', 'RB'], ['CM-L', 'CM-R'], ['LM', 'AM', 'RM'], ['F']]);
  assert.deepEqual(rowsOf(layout('3-5-2', xi(['G', 'CD', 'CD-L', 'CD-R', 'CM-L', 'CM-R', 'AM', 'LM', 'RM', 'CF-L', 'CF-R']))),
    [['G'], ['CD-L', 'CD', 'CD-R'], ['LM', 'CM-L', 'AM', 'CM-R', 'RM'], ['CF-L', 'CF-R']]);
});
test('modulo mancante: linee dai ruoli; 11 giocatori sempre', () => {
  const out = layout(null, xi(['G', 'LB', 'CD-L', 'CD-R', 'RB', 'LM', 'CM-L', 'CM-R', 'RM', 'CF-L', 'CF-R']));
  assert.equal(out.length, 11);
  assert.deepEqual(rowsOf(out), [['G'], ['LB', 'CD-L', 'CD-R', 'RB'], ['LM', 'CM-L', 'CM-R', 'RM'], ['CF-L', 'CF-R']]);
  assert.deepEqual(lines('4-4-2'), [4, 4, 2]); assert.equal(lines('4-4'), null); assert.equal(lines('x'), null);
  assert.ok(out.every((p) => p.x > 0 && p.x < 100 && p.y > 0 && p.y < 100));
});
test('lati e colori della maglia', () => {
  assert.equal(lateral('LB'), -2); assert.equal(lateral('CD-R'), 1); assert.equal(lateral('AM'), 0);
  const k = kit('#08305d', '#ffffff');
  assert.equal(k.body, '#08305d'); assert.equal(k.text, '#ffffff'); assert.equal(k.gk, '#F2C230');
  assert.equal(kit('#ffffff', '#fffffe').text, '#0B0F14');        // numero illeggibile → scuro
  assert.equal(kit('#ffe600', null).gk, '#1F7A3A');               // squadra in giallo → portiere in verde
  assert.equal(kit(null, null).body, '#2A3644');
});
