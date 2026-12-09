import test from 'node:test';
import assert from 'node:assert/strict';
import { itDetail, itRound } from '../app/js/lib/livetext.js';
test('stato in diretta in italiano', () => {
  assert.equal(itDetail('HT'), 'Intervallo'); assert.equal(itDetail('FT'), 'Finale'); assert.equal(itDetail("63'"), "63'");
  assert.equal(itDetail("90'+3'"), "90'+3'"); assert.equal(itDetail('2nd Set'), '2° set'); assert.equal(itDetail('3rd set'), '3° set');
  assert.equal(itDetail('Rain Delay'), 'Pausa pioggia'); assert.equal(itDetail('Postponed'), 'Rinviata'); assert.equal(itDetail(''), '');
  assert.equal(itDetail('Q3 4:12'), '3° quarto 4:12'); assert.equal(itDetail('End of 3rd'), 'Fine 3° quarto'); assert.equal(itDetail('Halftime'), 'Intervallo');
  assert.equal(itDetail('OT 2:01'), 'supplementare 2:01'); assert.equal(itDetail('2OT 0:30'), '2° supplementare 0:30');
  assert.equal(itDetail('Scheduled'), 'Da giocare'); assert.equal(itDetail('Suspended'), 'Sospesa');
});

test('turni del tennis in italiano', () => {
  assert.equal(itRound('Round 1'), '1° turno'); assert.equal(itRound('Quarterfinal'), 'Quarti di finale'); assert.equal(itRound('Final'), 'Finale');
  assert.equal(itRound('Qualifying 2nd Round'), 'Qualificazioni, 2° turno'); assert.equal(itRound('Qualifying Final'), 'Ultimo turno di qualificazione');
  assert.equal(itRound(''), ''); assert.equal(itRound('Group Stage'), 'Fase a gironi');
});
