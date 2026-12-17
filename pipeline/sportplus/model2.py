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


# ── Linee senza DraftKings: probabilità calibrata sul passato (pipeline/backtest_markets.py) ──
# Tarata su 580.755 casi (stagioni 2026 e 2027, tutte le linee dalla stimata in giù): p = sigmoide(a + b·logit(curva)
# + c·logit(quota nelle ultime 20)). Verifica sulla seconda metà di questa stagione: previsto e reale entro 1–3 punti.
# Identica in app/js/lib/props.js (pCal).
CAL = {"pts": [-0.2305, 2.0365, 0.3111], "reb": [-0.2491, 3.2253, 0.3722], "ast": [-0.2794, 2.816, 0.2751], "pr": [-0.1968, 1.9011, 0.3186], "pa": [-0.2042, 2.0062, 0.3064], "ra": [-0.2813, 3.2097, 0.3395], "pra": [-0.1726, 1.816, 0.3152], "q1pts": [-0.1594, 0.4352, 0.4787], "q1reb": [-0.2659, 0.9161, 0.1238], "q1ast": [-0.3043, 0.8852, 0.1359], "stl": [-0.2535, 0.7006, 0.3754], "blk": [-0.3049, 0.5021, 0.4997], "sb": [-0.2374, 2.2401, 0.319], "fga": [-0.1049, 0.8278, 0.2092], "fgm": [-0.1618, 0.8771, 0.1898], "fg2a": [-0.1488, 0.8536, 0.2047], "fg2m": [-0.2056, 0.8907, 0.1987], "tpa": [-0.1997, 0.942, 0.2238], "tpm": [-0.2746, 2.1198, 0.3333], "fta": [-0.2237, 0.4699, 0.474], "ftm": [-0.3003, 0.5831, 0.378]}
SAFE_P, SAFE_MAX = 0.90, 0.95   # giocate "sicure": nel test (seconda metà di questa stagione, 24+ minuti) 213 giocate → 91,5% vinte
SAFE_MARKETS = ('pts', 'reb', 'ast', 'pr', 'pa', 'ra', 'pra', 'tpm')


def _logit(p):
    p = min(0.995, max(0.005, p))
    return math.log(p / (1 - p))


def p_cal(mk: str, proj: float, sd: float, line: float, hit20: float | None, cal: dict | None = None) -> float | None:
    cal = CAL if cal is None else cal      # Eurolega: taratura sua (pipeline/euroleague/calib.py)
    if mk not in cal or proj is None or sd is None:
        return None
    a, b, c = cal[mk]
    h = 0.5 if hit20 is None else hit20
    x = a + b * _logit(p_line(proj, sd, line)) + c * _logit(0.05 + 0.9 * h)
    return min(0.99, max(0.01, 1 / (1 + math.exp(-x))))


# linea minima di una sicura: almeno metà della proiezione e mai sotto queste soglie (sotto i siti non la offrono
# e vincerebbe "per forza": nel test NBA con il limite 213 giocate al 91,5%, senza 270 al 94,8% ma su linee inutili)
SAFE_MIN_LINE = {'pts': 4.5, 'pr': 5.5, 'pa': 5.5, 'pra': 7.5, 'reb': 1.5, 'ast': 1.5, 'ra': 2.5, 'tpm': 0.5}


def safe_line(mk: str, proj: float, sd: float, start: float, vals: list[float], cal: dict | None = None) -> dict | None:
    """La linea più alta (dalla stimata in giù, un punto alla volta) con probabilità calibrata ≥ 90%, non sotto la linea minima."""
    if mk not in SAFE_MARKETS:
        return None
    line = start
    floor = max(SAFE_MIN_LINE[mk], 0.5 * proj)
    while line >= floor:
        last = vals[:20]
        h = sum(1 for v in last if v > line) / len(last) if last else None
        p = p_cal(mk, proj, sd, line, h, cal)
        if p is not None and p >= SAFE_P:
            # oltre il 95% la quota sarebbe sotto 1,05: nessun sito la paga, non serve
            return {'line': line, 'p': round(p, 4)} if p <= SAFE_MAX else None
        line -= 1
    return None
