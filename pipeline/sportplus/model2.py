"""Modello NBA v2 per i mercati con linea DraftKings (punti, rimbalzi, assist, triple, combo, rubate, stoppate).

Tarato e verificato su 35.576 linee VERE di DraftKings della stagione in corso (pipeline/backtest_lines.py):
taratura su una metà delle partite, verifica sull'altra, e poi al contrario. Rispetto al modello precedente
le probabilità sono molto più fedeli (log-loss 0,692 contro 0,706–0,713) e non sono più troppo sicure.

Come funziona:
  1. rendimento al minuto nelle ultime 15 partite × minuti attesi (pesati sulle più recenti);
  2. compagni titolari fuori stasera: parte del loro volume va al giocatore;
  3. punti attesi della squadra secondo totale e spread della partita, rispetto alla sua media;
  4. partita a senso unico (spread ampio): i titolari giocano meno;
  5. seconda partita in due giorni: un po' meno;
  6. probabilità: curva normale con dispersione tarata per mercato, fusa a metà con il mercato
     (quota DraftKings senza margine se c'è; altrimenti la frequenza storica dell'Over su quel mercato,
     che sulle linee DraftKings è sotto il 50%: gli Under vincono un po' più spesso).

Le funzioni di probabilità esistono identiche in app/js/lib/props.js (test di parità)."""
from __future__ import annotations
import math

from .model import MARKETS, market_value, add_derived, norm_cdf

# tarati su tutte le 35.576 linee (backtest_lines.py con FULL=1, 11 dic 2026)
PARAMS = {'n': 15, 'decay': 0.88, 'mdecay': 0.8, 'abs': 1.0, 'team': 1.5, 'blow': 0.1, 'b2b': 0.97, 'wm': 0.5,
          'disp': {'pts': 4.6, 'reb': 4.6, 'ast': 3.5, 'tpm': 3.0, 'pa': 4.6, 'pr': 4.6, 'ra': 4.6, 'pra': 4.6,
                   'stl': 1.45, 'blk': 1.7, 'sb': 3.5},
          # frequenza dell'Over sulle linee DraftKings (stagione in corso)
          'prior': {'pts': 0.482, 'reb': 0.485, 'ast': 0.491, 'tpm': 0.480, 'pa': 0.476, 'pr': 0.479, 'ra': 0.488,
                    'pra': 0.475, 'stl': 0.457, 'blk': 0.450, 'sb': 0.470}}
MARKETS2 = set(PARAMS['disp'])
REGULAR_MIN = 24.0


def freed_by_absent(archive: list[dict], team_id: str, out_ids: set, recent: int = 10) -> dict:
    """Volume a partita (punti, rimbalzi, ..., minuti) dei titolari abituali fuori stasera:
    chi ha giocato in media almeno 24 minuti nelle ultime 10 partite della squadra (0 quando assente)."""
    games = sorted([g for g in archive if team_id in (g.get('teams') or {})], key=lambda g: (g['date'], g['id']), reverse=True)[:recent]
    if not games or not out_ids:
        return {}
    freed = {}
    for pid in out_ids:
        rows = [p for g in games for p in g['players'] if p['team'] == team_id and p['id'] == pid]
        if sum(r.get('min') or 0 for r in rows) / len(games) < REGULAR_MIN:
            continue
        played = [r for r in rows if (r.get('min') or 0) > 0][:10]
        for st in ('pts', 'reb', 'ast', 'tpm', 'stl', 'blk', 'min'):
            vals = [r.get(st) or 0 for r in played]
            if vals:
                freed[st] = freed.get(st, 0) + sum(vals) / len(vals)
    return freed


def project(rows: list[dict], mk: str, *, implied=None, team_avg_pts=None, spread=None, b2b=False, freed=None, prm=PARAMS):
    """Proiezione e dispersione per stasera. rows: partite del giocatore dalla più recente."""
    played = [r for r in rows if (r.get('min') or 0) > 0]
    pairs = [(r, market_value(add_derived(r), mk)) for r in played]
    pairs = [(r, v) for r, v in pairs if v is not None][:prm['n']]
    if len(pairs) < 8:
        return None
    w = [prm['decay'] ** i for i in range(len(pairs))]
    vals = [v for _, v in pairs]
    mins = [r['min'] for r, _ in pairs]
    rate = sum(wi * v for wi, v in zip(w, vals)) / sum(wi * m for wi, m in zip(w, mins))
    mw = [prm['mdecay'] ** i for i in range(len(pairs))]
    mexp = sum(a * b for a, b in zip(mw, mins)) / sum(mw)
    if freed and prm['abs'] > 0:
        share = min(1.0, mexp / 240 * 5)
        own = [r for r, _ in pairs[:10]]
        boost = 0.0
        for st in MARKETS[mk]:
            if st in freed and sum(r.get(st) or 0 for r in own) > 0:
                boost += prm['abs'] * freed[st] * share * 0.2
        base_total = sum(vals[:10]) / min(10, len(vals))
        rate *= 1 + (boost / base_total if base_total > 0 else 0)
    proj = rate * mexp
    if prm['team'] > 0 and implied and team_avg_pts:
        proj *= 1 + prm['team'] * (implied / team_avg_pts - 1)
    if prm['blow'] > 0 and spread is not None and mexp >= 24:
        proj *= 1 - prm['blow'] * max(0.0, abs(spread) - 6) / 10
    if b2b:
        proj *= prm['b2b']
    proj = max(proj, 0.0)
    sd = max(0.5, prm['disp'].get(mk, 1.3) * math.sqrt(max(proj, 0.1)))
    return {'projection': round(proj, 3), 'sd': round(sd, 3), 'minutes': round(mexp, 1)}


def _clip(p):
    return min(0.97, max(0.03, p))


def p_line(proj: float, sd: float, line: float) -> float:
    return 1 - norm_cdf((line - proj) / sd)


def p_over(line: float, v2: dict, dk: dict | None) -> float:
    """Probabilità finale dell'Over alla linea scelta (identica in props.js: pOverV2).
    v2: {projection, sd, wm, prior}; dk: linea DraftKings con pOverMarket (senza margine), se c'è.
    Con DraftKings il mercato è la sua quota, spostata come si sposta il modello se la linea è diversa."""
    pl = p_line(v2['projection'], v2['sd'], line)
    if dk and dk.get('pOverMarket') is not None:
        prior = _clip(dk['pOverMarket'] + pl - p_line(v2['projection'], v2['sd'], dk['line']))
    else:
        prior = v2['prior']
    return _clip(v2['wm'] * pl + (1 - v2['wm']) * prior)
