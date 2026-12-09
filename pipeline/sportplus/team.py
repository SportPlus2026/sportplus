"""Mercati di squadra NBA: vincente, handicap e totale punti.

Modello: rendimento offensivo e difensivo per 100 possessi e ritmo di ogni
squadra (con un po' di "media di lega" all'inizio, ripresa dalla stagione
precedente), vantaggio del campo, seconda partita in due giorni. Ne escono
punti attesi delle due squadre → scarto e totale attesi, con una dispersione
misurata sulle partite passate. Le probabilità finali uniscono modello e
mercato con il peso che, sulle partite passate, ha dato le previsioni migliori.
Tutti i numeri (TEAM_PARAMS) vengono da pipeline/backtest_team.py.
"""
from __future__ import annotations
import math

# Tarati con pipeline/backtest_team.py su 1.235 partite 2025-26 e verificati sulle 342
# della stagione in corso (mai viste in taratura). Risultato: il modello NON migliora
# i prezzi di chiusura DraftKings in nessun mercato (peso migliore = 0 sia in taratura
# sia in verifica). Quindi la probabilità mostrata è quella del mercato senza margine;
# il modello resta solo come punteggio previsto, a titolo informativo.
TEAM_PARAMS = {
    'k': 4.0, 'decay': 0.96, 'prior_games': 6.0, 'prior_keep': 0.6,
    'hca': 1.7, 'b2b': 1.5,
    'sd_margin': 14.56,  # deviazione dello scarto finale attorno alla previsione
    'sd_total': 18.91,   # deviazione del totale punti
    'w_spread': 0.0, 'w_total': 0.0, 'w_ml': 0.0,
}


def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


class Ratings:
    """Rendimento delle squadre aggiornato partita dopo partita (solo partite già giocate)."""

    def __init__(self, params=None, prior: 'Ratings | None' = None):
        self.P = dict(TEAM_PARAMS, **(params or {}))
        self.t: dict[str, dict] = {}
        self.lg = {'pts': 0.0, 'poss': 0.0, 'games': 0}
        if prior is not None:
            self._seed(prior)

    def _seed(self, prior):
        """Inizio stagione: ogni squadra parte dalla stagione precedente, avvicinata alla media."""
        lg_rtg, lg_pace = prior.league()
        g, keep = self.P['prior_games'], self.P['prior_keep']
        if g <= 0:
            return
        for tid in prior.t:
            off, de, pace = prior.team(tid)
            off = lg_rtg + keep * (off - lg_rtg); de = lg_rtg + keep * (de - lg_rtg); pace = lg_pace + keep * (pace - lg_pace)
            poss = pace * g
            self.t[tid] = {'pf': off * poss / 100, 'xf': poss, 'pa': de * poss / 100, 'xa': poss, 'n': g}

    def league(self):
        if self.lg['poss'] <= 0:
            return 112.0, 99.0
        return 100 * self.lg['pts'] / self.lg['poss'], self.lg['poss'] / max(1, 2 * self.lg['games'])

    def team(self, tid):
        lg_rtg, lg_pace = self.league()
        k = self.P['k']
        s = self.t.get(tid, {'pf': 0, 'xf': 0, 'pa': 0, 'xa': 0, 'n': 0})
        off = 100 * (s['pf'] + k * lg_pace * lg_rtg / 100) / (s['xf'] + k * lg_pace)
        de = 100 * (s['pa'] + k * lg_pace * lg_rtg / 100) / (s['xa'] + k * lg_pace)
        pace = (0.5 * (s['xf'] + s['xa']) + k * lg_pace) / (s['n'] + k)
        return off, de, pace

    def add(self, game):
        """Aggiunge una partita finita (formato archivio: teams {id: {pts, poss, opp}})."""
        d = self.P['decay']
        for tid, me in game['teams'].items():
            opp = game['teams'][me['opp']]
            s = self.t.setdefault(tid, {'pf': 0.0, 'xf': 0.0, 'pa': 0.0, 'xa': 0.0, 'n': 0.0})
            for key in s:
                s[key] *= d
            s['pf'] += me['pts']; s['xf'] += me['poss']; s['pa'] += opp['pts']; s['xa'] += opp['poss']; s['n'] += 1
            self.lg['pts'] += me['pts']; self.lg['poss'] += me['poss']
        self.lg['games'] += 1

    def predict(self, home, away, b2b_home=False, b2b_away=False):
        """Punti attesi (casa, trasferta)."""
        lg_rtg, lg_pace = self.league()
        oh, dh, ph = self.team(home)
        oa, da, pa = self.team(away)
        poss = ph * pa / lg_pace
        h = poss * oh * da / lg_rtg / 100 + self.P['hca'] / 2
        a = poss * oa * dh / lg_rtg / 100 - self.P['hca'] / 2
        h -= self.P['b2b'] * b2b_home
        a -= self.P['b2b'] * b2b_away
        return h, a


def p_cover(mu_margin, line_home, sd):
    """Probabilità che la squadra di casa copra l'handicap (es. -3.5) → (vince, rimborso)."""
    # scarto finale intero: correzione di continuità; rimborso solo con linee intere
    thr = -line_home
    if abs(thr - round(thr)) < 1e-9:
        win = 1 - ncdf((thr + 0.5 - mu_margin) / sd)
        push = ncdf((thr + 0.5 - mu_margin) / sd) - ncdf((thr - 0.5 - mu_margin) / sd)
        return win, push
    return 1 - ncdf((thr - mu_margin) / sd), 0.0


def p_over_total(mu_total, line, sd):
    if abs(line - round(line)) < 1e-9:
        win = 1 - ncdf((line + 0.5 - mu_total) / sd)
        push = ncdf((line + 0.5 - mu_total) / sd) - ncdf((line - 0.5 - mu_total) / sd)
        return win, push
    return 1 - ncdf((line - mu_total) / sd), 0.0


def p_home_win(mu_margin, sd):
    # nessun pareggio nel basket (supplementari): metà della massa sullo 0 a testa
    return 1 - ncdf((0 - mu_margin) / sd)


def no_vig(a, b):
    if not a or not b:
        return None
    ia, ib = 1 / a, 1 / b
    return ia / (ia + ib)


def blend(p_model, p_market, w):
    return p_model if p_market is None else w * p_model + (1 - w) * p_market


def min_odds(p):
    return math.floor(100 / p + 0.5) / 100 if p and p > 0 else None


def team_markets(r: Ratings, home, away, odds, b2b_home=False, b2b_away=False):
    """Mercati di squadra di una partita, pronti per l'app.

    Per ogni mercato: linea, probabilità finale di ciascun lato (modello + mercato),
    quota minima e prezzo di riferimento. Le probabilità di un mercato sommano a 1
    (al netto del rimborso con linee intere)."""
    P = r.P
    h, a = r.predict(home, away, b2b_home, b2b_away)
    mu_m, mu_t = h - a, h + a
    out = {'proj': {'home': round(h, 1), 'away': round(a, 1), 'margin': round(mu_m, 1), 'total': round(mu_t, 1)}}
    o = odds or {}
    pm = p_home_win(mu_m, P['sd_margin'])
    pk = no_vig(o.get('mlHome'), o.get('mlAway'))
    p = blend(pm, pk, P['w_ml'])
    out['ml'] = side_pair(p, 1 - p, o.get('mlHome'), o.get('mlAway'), None, pm)
    if o.get('spreadLine') is not None:
        L = o['spreadLine']
        win, push = p_cover(mu_m, L, P['sd_margin'])
        lose = 1 - win - push
        pk = no_vig(o.get('spreadHomeOdds'), o.get('spreadAwayOdds'))
        pmh = win / (win + lose) if win + lose > 0 else 0.5    # senza rimborso
        p = blend(pmh, pk, P['w_spread'])
        out['spread'] = side_pair(p, 1 - p, o.get('spreadHomeOdds'), o.get('spreadAwayOdds'), L, pmh, push)
    if o.get('totalLine') is not None:
        T = o['totalLine']
        win, push = p_over_total(mu_t, T, P['sd_total'])
        lose = 1 - win - push
        pmo = win / (win + lose) if win + lose > 0 else 0.5
        pk = no_vig(o.get('overOdds'), o.get('underOdds'))
        p = blend(pmo, pk, P['w_total'])
        out['total'] = side_pair(p, 1 - p, o.get('overOdds'), o.get('underOdds'), T, pmo, push)
    return out


def ninv(p):
    """Inversa della normale standard (bisezione: precisa a 1e-10)."""
    lo, hi = -10.0, 10.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if ncdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def market_mean(line, p_first, sd, kind):
    """Scarto (o totale) atteso dal mercato: quello che rende la sua linea equa al prezzo senza margine.
    kind 'spread': line = handicap casa, p_first = prob. casa copre; 'total': p_first = prob. Over."""
    z = ninv(p_first)
    return (-line + sd * z) if kind == 'spread' else (line + sd * z)


def side_pair(p1, p2, o1, o2, line, p_model, push=0.0):
    r = lambda x: None if x is None else round(x, 4)
    return {'line': line, 'p': [r(p1), r(p2)], 'pModel': r(p_model), 'push': r(push),
            'minOdds': [min_odds(round(p1, 4)), min_odds(round(p2, 4))], 'odds': [o1, o2]}


def team_board(r: 'Ratings', home, away, odds, b2b_home=False, b2b_away=False):
    """Quello che va nell'app per una partita: punteggio previsto (informativo) e, per ogni mercato
    con prezzi, probabilità senza margine, quota minima e media del mercato (per le linee alternative)."""
    P = r.P
    h, a = r.predict(home, away, b2b_home, b2b_away)
    out = {'proj': {'home': round(h, 1), 'away': round(a, 1)}, 'sd': {'margin': P['sd_margin'], 'total': P['sd_total']}}
    o = odds or {}
    pk = no_vig(o.get('mlHome'), o.get('mlAway'))
    if pk is not None:
        out['ml'] = side_pair(pk, 1 - pk, o['mlHome'], o['mlAway'], None, None)
    pk = no_vig(o.get('spreadHomeOdds'), o.get('spreadAwayOdds'))
    if pk is not None and o.get('spreadLine') is not None:
        out['spread'] = side_pair(pk, 1 - pk, o['spreadHomeOdds'], o['spreadAwayOdds'], o['spreadLine'], None)
        out['spread']['mean'] = round(market_mean(o['spreadLine'], pk, P['sd_margin'], 'spread'), 3)
    pk = no_vig(o.get('overOdds'), o.get('underOdds'))
    if pk is not None and o.get('totalLine') is not None:
        out['total'] = side_pair(pk, 1 - pk, o['overOdds'], o['underOdds'], o['totalLine'], None)
        out['total']['mean'] = round(market_mean(o['totalLine'], pk, P['sd_total'], 'total'), 3)
    return out
