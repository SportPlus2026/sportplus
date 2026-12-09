// Finestra dell'assistente "Chiedi".
import { h, fill } from './lib/dom.js';
import { answer, EXAMPLES as NBA_EXAMPLES } from './lib/ask.js';
import { answerSoccer, answerTennis, SOCCER_EXAMPLES, TENNIS_EXAMPLES } from './lib/asksport.js';
import { loadDay, loadAllGames, loadVerification, loadIndex, dayLabel } from './nba.js';
import { liveDay, loadSoccerVerification, loadSoccerMatch } from './soccer.js';
import { tennisLiveDay, loadTennisVerification } from './tennis.js';
import { dateLabel } from './lib/dates.js';

// Per ogni sport: dati del giorno, risposta, esempi, intestazione
const SPORT = {
  nba: { label: 'NBA', date: (st) => st.date, head: dayLabel, examples: NBA_EXAMPLES, answer,
    load: async (date) => {
      const [day, verification, index] = await Promise.all([loadDay(date), loadVerification().catch(() => null), loadIndex().catch(() => [])]);
      return { date, day, games: day ? await loadAllGames(date, day) : [], verification, index };
    } },
  calcio: { label: 'Calcio', date: (st) => st.sdate, head: dateLabel, examples: SOCCER_EXAMPLES, answer: answerSoccer, placeholder: 'es. over 2,5 Serie A',
    load: async (date) => ({ date, day: await liveDay(date), verification: await loadSoccerVerification().catch(() => null) }) },
  tennis: { label: 'Tennis', date: (st) => st.tdate, head: dateLabel, examples: TENNIS_EXAMPLES, answer: answerTennis, placeholder: 'es. Sinner',
    load: async (date) => ({ date, day: await tennisLiveDay(date), verification: await loadTennisVerification().catch(() => null) }) }
};

const history = []; // resta finché l'app è aperta
let histDate = null;

export function openAsk(ctx) {
  const S = SPORT[ctx.state.sport] || SPORT.nba;
  const EXAMPLES = S.examples, answerFn = S.answer;
  const date = S.date(ctx.state);
  if (histDate !== S.label + date) { history.length = 0; histDate = S.label + date; }
  const prev = document.activeElement;
  const ov = h('div', { class: 'ap-menu', onclick: (e) => { if (e.target === ov) close(); } });
  const box = h('div', { class: 'ap-sheet ak-sheet', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Chiedi' });
  const list = h('div', { class: 'ak-list', 'aria-live': 'polite' });
  const chips = h('div', { class: 'ak-chips' });
  const input = h('input', { class: 'sp-input', type: 'text', placeholder: S.placeholder || 'es. Castle over 16,5 punti', 'aria-label': 'Domanda', maxlength: '160', enterkeyhint: 'send' });
  const form = h('form', { class: 'ak-form', onsubmit: (e) => { e.preventDefault(); ask(input.value); } }, input,
    h('button', { class: 'sp-btn primary', type: 'submit', 'aria-label': 'Invia' }, 'Invia'));
  function close() { ov.remove(); document.removeEventListener('keydown', esc); prev?.focus?.(); }
  const esc = (e) => { if (e.key === 'Escape') close(); };
  document.addEventListener('keydown', esc);
  fill(box, h('div', { class: 'ak-head' }, h('b', {}, 'Chiedi'), h('span', { class: 'bt-sub' }, `${S.label} · ${S.head(date)}`),
    h('button', { class: 'sp-link ak-clear', onclick: () => { history.length = 0; draw(); input.focus(); } }, 'Svuota'),
    h('button', { class: 'sp-link', onclick: close, 'aria-label': 'Chiudi' }, 'Chiudi')), list, chips, form);
  ov.append(box); document.body.append(ov);
  const clearBtn = box.querySelector('.ak-clear');

  let data = null;
  const ready = S.load(date).then((d) => { data = d; }).catch(() => { data = null; });

  const bubble = (who, content) => fill(h('div', { class: `ak-msg ${who}` }), content);
  function render(r) {
    return [r.text.map((t) => h('p', {}, t)),
      r.items.length ? h('div', { class: 'ak-items' }, r.items.map((it) => it.open
        ? h('button', { class: 'ak-item', onclick: () => { close(); if (it.open.sport === 'tennis') ctx.openTMatch(it.open.id); else ctx.openMatch(it.open.id); } },
          h('b', {}, it.label), it.sub ? h('small', {}, it.sub) : null)
        : it.player
        ? h('button', { class: 'ak-item', onclick: () => { close(); if (it.player.date && it.player.date !== ctx.state.date) ctx.openPlayerOn(it.player.date, it.player.gameId, it.player.playerId, it.player.market); else ctx.openPlayer(it.player.gameId, it.player.playerId, it.player.market); } },
          h('b', {}, it.label), it.sub ? h('small', {}, it.sub) : null)
        : h('div', { class: 'ak-item' }, h('b', {}, it.label), it.sub ? h('small', {}, it.sub) : null))) : null];
  }
  function draw(chipList) {
    clearBtn.hidden = !history.length;
    fill(list, history.length ? history.map((m) => bubble(m.who, m.who === 'me' ? m.text : render(m.r)))
      : bubble('bot', render(answerFn('aiuto', data || {}))));
    fill(chips, (chipList || EXAMPLES).map((c) => h('button', { class: 'vw-chip', type: 'button', onclick: () => ask(c) }, c)));
    list.scrollTop = list.scrollHeight;
  }
  async function ask(text) {
    text = String(text || '').trim();
    if (!text) return;
    input.value = '';
    history.push({ who: 'me', text });
    draw([]);
    await ready;
    let r = data ? answerFn(text, data) : null;
    if (r?.needBoards) {   // giocatori di calcio: servono le schede delle partite (lette una volta)
      const ms = (data.day?.leagues || []).flatMap((l) => l.matches).filter((m) => m.state === 'pre');
      const docs = await Promise.all(ms.map((m) => loadSoccerMatch(date, m.id).catch(() => null)));
      data.boards = Object.fromEntries(ms.map((m, i) => [m.id, docs[i]]).filter(([, d]) => d));
      r = answerFn(text, data);
    }
    r = r || { text: ['Non riesco a leggere i dati: controlla la connessione e riprova.'], items: [], chips: [] };
    history.push({ who: 'bot', r });
    draw(r.chips && r.chips.length ? r.chips : EXAMPLES);
  }
  draw();
  setTimeout(() => input.focus(), 50);
}
