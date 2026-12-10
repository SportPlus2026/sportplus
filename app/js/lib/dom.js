// Piccoli aiuti per costruire l'interfaccia senza framework.

// Crea un elemento: h('div', { class: 'x', onclick: fn }, 'testo', figlio)
export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v === null || v === undefined) continue;
    if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (k === 'style' && typeof v === 'object') Object.assign(el.style, v);
    else if (k === 'html') el.innerHTML = v; // solo per markup statico scritto da noi
    else el.setAttribute(k, v === true ? '' : String(v));
  }
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export function $(sel, root = document) { return root.querySelector(sel); }

export function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); return el; }

let toastTimer;
export function toast(msg, ms = 3200) {
  let el = document.getElementById('sp-toast');
  if (!el) { el = h('div', { id: 'sp-toast', class: 'sp-toast', role: 'status', 'aria-live': 'polite' }); document.body.append(el); }
  el.textContent = msg; el.classList.remove('sp-hidden');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.add('sp-hidden'), ms);
}

// Formati italiani
export const fmtEuro = (n) => new Intl.NumberFormat('it-IT', { style: 'currency', currency: 'EUR' }).format(n || 0);
export const fmtDateTime = (d) => d ? new Intl.DateTimeFormat('it-IT', { timeZone: 'Europe/Rome', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).format(d) : '';

// Logo Sport+ (approvato): S a tratto continuo con il + in alto a destra.
export function logoSvg(size = 32, glow = false) {
  const w = Math.round(size * 122 / 112);
  const style = glow ? ' style="filter: drop-shadow(0 0 12px rgba(34,211,238,0.55))"' : '';
  return `<svg aria-hidden="true" width="${w}" height="${size}" viewBox="0 0 122 112" fill="none"${style}><path d="M104 4 V28 M92 16 H116" stroke="#3DFF9A" stroke-width="${size < 48 ? 10 : 7}" stroke-linecap="round"/><path d="M78 24 C72 12 60 8 48 8 C30 8 20 18 20 30 C20 44 34 50 50 55 C66 60 80 66 80 82 C80 96 68 104 50 104 C36 104 24 98 18 86" stroke="#E8FBFF" stroke-width="${size < 48 ? 16.5 : 15.5}" stroke-linecap="round"/></svg>`;
}

// Svuota un contenitore e inserisce i figli (anche liste, anche annidate; salta i vuoti).
export function fill(el, ...children) {
  clear(el);
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}
