// Arrotondamento identico a round() di Python: sul valore binario esatto,
// e nei pareggi esatti (es. 1,78125 → 1,7812) verso la cifra pari.
export function pyRound(x, d) {
  if (!Number.isFinite(x)) return x;
  const neg = x < 0;
  const [i, f = ''] = Math.abs(x).toFixed(100).split('.');
  const keep = f.slice(0, d), rest = f.slice(d);
  let up;
  if (rest[0] > '5') up = true;
  else if (rest[0] < '5') up = false;
  else if (/[1-9]/.test(rest.slice(1))) up = true;
  else up = Number((i + keep).slice(-1)) % 2 === 1; // pareggio esatto: alla pari
  let n = BigInt(i + keep) + (up ? 1n : 0n);
  let s = n.toString().padStart(d + 1, '0');
  s = d ? s.slice(0, -d) + '.' + s.slice(-d) : s;
  const v = Number(s);
  return neg ? -v : v;
}
