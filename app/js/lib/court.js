// Campo da basket: dove mettere i 5 del quintetto. Ordine dei ruoli dal playmaker al centro, poi i posti classici
// in attacco: centro sotto canestro, ala grande in post, ala piccola e guardia sui lati, playmaker in punta.
// Coordinate sul campo intero (verticale): x 0–100 da sinistra, y 0–188 dall'alto (94 x 50 piedi, 1 piede = 2 unità).
// La squadra di casa attacca il canestro in basso, quella in trasferta quello in alto.

const RANK = { PG: 1, G: 1.5, SG: 2, GF: 2.5, SF: 3, F: 3.5, PF: 4, FC: 4.5, C: 5 };
// posti (metà campo in basso): [x, distanza dalla linea di fondo]
const SPOTS = [[50, 70], [82, 50], [18, 46], [74, 24], [50, 14]];   // PG, SG, SF, PF, C

export const rank = (pos) => RANK[String(pos || '').toUpperCase()] ?? 3;

export function courtSpots(five, side) {
  const order = five.map((p, i) => [p, i]).sort((a, b) => rank(a[0].pos) - rank(b[0].pos) || a[1] - b[1]).map(([p]) => p);
  return order.slice(0, 5).map((p, i) => {
    const [x, d] = SPOTS[i];
    return side === 'home' ? { ...p, x, y: 188 - d } : { ...p, x: 100 - x, y: d };
  });
}
