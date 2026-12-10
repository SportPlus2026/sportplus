// Campetto: dove mettere gli 11 titolari dato il modulo ("4-2-3-1") e il ruolo ESPN di ognuno (G, CD-L, RB, CM-R, AM, F...).
// I giocatori si ordinano dalla difesa all'attacco (profondità del ruolo) e si dividono in linee come dice il modulo;
// dentro la linea da sinistra a destra. y: 0 = propria porta, 100 = porta avversaria; x: 0 = sinistra, 100 = destra.

const DEPTH = { G: 0, GK: 0, SW: 0.8, D: 1, CD: 1, 'CD-L': 1, 'CD-R': 1, LB: 1.1, RB: 1.1, LWB: 1.6, RWB: 1.6,
  DM: 2, 'DM-L': 2, 'DM-R': 2, M: 2.6, CM: 2.6, 'CM-L': 2.6, 'CM-R': 2.6, RCM: 2.6, LCM: 2.6, SUB: 2.6, LM: 2.7, RM: 2.7,
  AM: 3.3, 'AM-L': 3.3, 'AM-R': 3.3, SS: 3.8, LW: 3.6, RW: 3.6, CF: 4, 'CF-L': 4, 'CF-R': 4, RCF: 4, LCF: 4, LF: 4.2, RF: 4.2, F: 4.5, ST: 4.5, FW: 4.5 };

export function depth(pos) {
  return DEPTH[pos] ?? 2.6;
}

export function lateral(pos) {
  const p = String(pos || '');
  if (/-L$/.test(p)) return -1;
  if (/-R$/.test(p)) return 1;
  if (/^L/.test(p)) return /^LCM|^LCF/.test(p) ? -1 : -2;
  if (/^R/.test(p)) return /^RCM|^RCF/.test(p) ? 1 : 2;
  return 0;
}

export function lines(formation) {
  const ns = String(formation || '').split('-').map(Number);
  return ns.length >= 2 && ns.every((n) => Number.isInteger(n) && n > 0) && ns.reduce((a, b) => a + b, 0) === 10 ? ns : null;
}

// xi: [{pos, fp, ...}] (11 titolari). Restituisce gli stessi oggetti con x, y.
export function layout(formation, xi) {
  const fp = (p) => Number(p.fp) || 99;
  const gk = xi.filter((p) => depth(p.pos) === 0).sort((a, b) => fp(a) - fp(b)).slice(0, 1);
  const rest = xi.filter((p) => !gk.includes(p)).sort((a, b) => depth(a.pos) - depth(b.pos) || lateral(a.pos) - lateral(b.pos) || fp(a) - fp(b));
  let ls = lines(formation);
  if (!ls || ls.reduce((a, b) => a + b, 0) !== rest.length) {
    // modulo assente o non coerente: linee dalle profondità
    ls = [];
    let prev = null;
    for (const p of rest) {
      const d = Math.round(depth(p.pos));
      if (d !== prev) { ls.push(0); prev = d; }
      ls[ls.length - 1] += 1;
    }
  }
  const out = gk.map((p) => ({ ...p, x: 50, y: 7 }));
  let i = 0;
  ls.forEach((n, li) => {
    const row = rest.slice(i, i + n).sort((a, b) => lateral(a.pos) - lateral(b.pos) || fp(a) - fp(b));
    i += n;
    const y = 24 + (li * 68) / Math.max(1, ls.length - 1);
    row.forEach((p, j) => out.push({ ...p, x: Math.round(((j + 1) * 100) / (n + 1)), y: Math.round(ls.length === 1 ? 50 : y) }));
  });
  return out;
}

// Colori leggibili: numero sulla maglia chiaro o scuro a seconda del colore
export function luminance(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ''));
  if (!m) return 0;
  const n = parseInt(m[1], 16);
  const c = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}
const contrast = (a, b) => { const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

export function kit(color, alt) {
  const body = /^#[0-9a-f]{6}$/i.test(color || '') ? color : '#2A3644';
  let text = /^#[0-9a-f]{6}$/i.test(alt || '') ? alt : null;
  if (!text || contrast(body, text) < 2.2) text = luminance(body) > 0.4 ? '#0B0F14' : '#FFFFFF';
  // portiere: maglia diversa (gialla, o verde se la squadra veste già giallo/chiaro)
  const gk = luminance(body) > 0.45 ? '#1F7A3A' : '#F2C230';
  return { body, text, gk, gkText: luminance(gk) > 0.4 ? '#0B0F14' : '#FFFFFF' };
}
