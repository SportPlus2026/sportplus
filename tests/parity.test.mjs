// Confronto tra il modello Python (server) e quello JavaScript (telefono):
// devono dare gli stessi numeri su 400 casi casuali.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { normCdf, pOverModel, pOverFinal, minOdds, starFails } from '../app/js/lib/props.js';

const cases = JSON.parse(readFileSync(new URL('./fixtures/parity_cases.json', import.meta.url)));
const close = (a, b, msg) => {
  if (a == null || b == null) return assert.equal(a, b, msg);
  assert.ok(Math.abs(a - b) < 1e-12, `${msg}: ${a} ≠ ${b}`);
};

test(`stessi risultati di Python su ${cases.length} casi`, () => {
  assert.ok(cases.length >= 400);
  for (const [i, c] of cases.entries()) {
    c.cdf.forEach((v, k) => close(normCdf((k - 30) / 7), v, `cdf caso ${i}`));
    const pm = pOverModel(c.recent, c.line, c.proj, c.base, c.sd);
    close(pm, c.pModel, `pModel caso ${i}`);
    const pml = c.mkt ? pOverModel(c.recent, c.mkt.line, c.proj, c.base, c.sd) : null;
    close(pml, c.pModelAtMkt, `pModelAtMkt caso ${i}`);
    const fin = pOverFinal(pm, c.mkt, c.line, pml);
    close(fin.p, c.final.p, `p finale caso ${i}`);
    assert.equal(fin.source, c.final.source);
    assert.equal(minOdds(fin.p), c.minOdds, `quota minima caso ${i}`);
    assert.deepEqual(starFails(c.starIn), c.starFails, `stella caso ${i}`);
  }
});
