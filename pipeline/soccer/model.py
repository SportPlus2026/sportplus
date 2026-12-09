"""Calcio: modello dei gol (Poisson con correzione Dixon-Coles) e mercati che ne derivano.

Forza di attacco e difesa di ogni squadra stimata sulle partite già giocate del suo
campionato, con le più recenti che pesano di più e un po' di "media di lega" per chi
ha poche partite. Dai gol attesi delle due squadre esce la tabella di tutti i
risultati possibili (0-0, 1-0, ...): da lì 1X2, doppia chance, Over/Under, Gol/NoGol,
gol per squadra, handicap. Il primo tempo usa la quota di gol del primo tempo misurata
nel campionato. I numeri (SOCCER_PARAMS) vengono da pipeline/soccer/backtest.py.
"""
from __future__ import annotations
import math
from datetime import datetime

SOCCER_PARAMS = {
    'half_life_days': 180.0,   # dopo quanti giorni una partita pesa la metà
    'prior_games': 5.0,        # partite "di media lega" aggiunte a ogni squadra
    'rho': -0.08,              # correzione Dixon-Coles dei risultati bassi (0-0, 1-0, 0-1, 1-1)
    'max_goals': 10,
    'iters': 30,
}


def _days(a: str, b: str) -> float:
    fa = datetime.fromisoformat(a.replace('Z', '+00:00'))
    fb = datetime.fromisoformat(b.replace('Z', '+00:00'))
    return (fb - fa).total_seconds() / 86400


class GoalRatings:
    """Attacco/difesa per squadra con decadimento nel tempo. fit(matches, quando) usa solo partite precedenti."""

    def __init__(self, params=None):
        self.P = dict(SOCCER_PARAMS, **(params or {}))
        self.att, self.dfn, self.home_adv, self.base, self.n = {}, {}, 1.0, 1.35, {}
        self.ht_share = 0.44

    def fit(self, matches: list[dict], when: str):
        P = self.P
        past = [m for m in matches if m['date'] < when and m.get('score')]
        if not past:
            return self
        hl = P['half_life_days']
        w = [0.5 ** (_days(m['date'], when) / hl) for m in past]
        teams = {m['home']['id'] for m in past} | {m['away']['id'] for m in past}
        att = {t: 1.0 for t in teams}; dfn = {t: 1.0 for t in teams}
        sw = sum(w)
        hg = sum(wi * m['score'][0] for wi, m in zip(w, past)) / sw
        ag = sum(wi * m['score'][1] for wi, m in zip(w, past)) / sw
        base = math.sqrt(max(hg, 0.1) * max(ag, 0.1))
        home = math.sqrt(max(hg, 0.1) / max(ag, 0.1))
        k = P['prior_games']
        for _ in range(P['iters']):
            # attacco: gol fatti / gol attesi con attacco 1 (più partite fittizie a 1)
            num = {t: k for t in teams}; den = {t: k for t in teams}
            for wi, m in zip(w, past):
                h, a = m['home']['id'], m['away']['id']
                hf = 1.0 if m.get('neutral') else home
                num[h] += wi * m['score'][0]; den[h] += wi * base * hf * dfn[a]
                num[a] += wi * m['score'][1]; den[a] += wi * base / hf * dfn[h]
            att = {t: num[t] / den[t] for t in teams}
            num = {t: k for t in teams}; den = {t: k for t in teams}
            for wi, m in zip(w, past):
                h, a = m['home']['id'], m['away']['id']
                hf = 1.0 if m.get('neutral') else home
                num[a] += wi * m['score'][0]; den[a] += wi * base * hf * att[h]
                num[h] += wi * m['score'][1]; den[h] += wi * base / hf * att[a]
            dfn = {t: num[t] / den[t] for t in teams}
            # normalizza: media geometrica 1
            ga = math.exp(sum(math.log(v) for v in att.values()) / len(att))
            gd = math.exp(sum(math.log(v) for v in dfn.values()) / len(dfn))
            att = {t: v / ga for t, v in att.items()}; dfn = {t: v / gd for t, v in dfn.items()}
            # aggiorna base e campo
            eh = sum(wi * att[m['home']['id']] * dfn[m['away']['id']] for wi, m in zip(w, past)) / sw
            ea = sum(wi * att[m['away']['id']] * dfn[m['home']['id']] for wi, m in zip(w, past)) / sw
            base = math.sqrt(max(hg, 0.1) / eh * max(ag, 0.1) / ea)
            home = math.sqrt((max(hg, 0.1) / eh) / (max(ag, 0.1) / ea))
        self.att, self.dfn, self.base, self.home_adv = att, dfn, base, home
        self.n = {t: 0 for t in teams}
        for m in past:
            self.n[m['home']['id']] += 1; self.n[m['away']['id']] += 1
        tot = [(m['ht'], m['score']) for m in past if m.get('ht')]
        if len(tot) >= 30:
            g_ht = sum(h[0] + h[1] for h, _ in tot); g = sum(s[0] + s[1] for _, s in tot)
            self.ht_share = g_ht / g if g else 0.44
        return self

    def expected(self, home_id, away_id, neutral=False):
        """Gol attesi (casa, trasferta). Squadre sconosciute = media di lega."""
        hf = 1.0 if neutral else self.home_adv
        lh = self.base * hf * self.att.get(home_id, 1.0) * self.dfn.get(away_id, 1.0)
        la = self.base / hf * self.att.get(away_id, 1.0) * self.dfn.get(home_id, 1.0)
        return lh, la


def pois(k, lam):
    return math.exp(-lam) * lam ** k / math.factorial(k)


def score_matrix(lh, la, rho=None, max_goals=10):
    rho = SOCCER_PARAMS['rho'] if rho is None else rho
    M = [[pois(i, lh) * pois(j, la) for j in range(max_goals + 1)] for i in range(max_goals + 1)]
    # Dixon-Coles: correzione dei risultati bassi
    M[0][0] *= max(1 - lh * la * rho, 0); M[0][1] *= max(1 + lh * rho, 0)
    M[1][0] *= max(1 + la * rho, 0); M[1][1] *= max(1 - rho, 0)
    s = sum(map(sum, M))
    return [[x / s for x in row] for row in M]


def markets(M):
    """Tutti i mercati dei gol dalla tabella dei risultati."""
    n = len(M)
    cells = [(i, j, M[i][j]) for i in range(n) for j in range(n)]
    p = lambda f: sum(x for i, j, x in cells if f(i, j))
    out = {'1': p(lambda i, j: i > j), 'X': p(lambda i, j: i == j), '2': p(lambda i, j: i < j)}
    out.update({'1X': out['1'] + out['X'], 'X2': out['X'] + out['2'], '12': out['1'] + out['2']})
    out['gg'] = p(lambda i, j: i > 0 and j > 0)
    for L in (0.5, 1.5, 2.5, 3.5, 4.5, 5.5):
        out[f'o{L}'] = p(lambda i, j: i + j > L)
    for L in (0.5, 1.5, 2.5, 3.5):
        out[f'h_o{L}'] = p(lambda i, j: i > L); out[f'a_o{L}'] = p(lambda i, j: j > L)
    out['exp'] = {'home': sum(i * x for i, j, x in cells), 'away': sum(j * x for i, j, x in cells)}
    return out


def match_probs(r: GoalRatings, home_id, away_id, neutral=False):
    lh, la = r.expected(home_id, away_id, neutral)
    full = markets(score_matrix(lh, la, r.P['rho'], r.P['max_goals']))
    s = r.ht_share
    half = markets(score_matrix(lh * s, la * s, r.P['rho'] * 0.5, 8))
    return {'lh': lh, 'la': la, 'ft': full, 'ht': half}


def no_vig3(o1, ox, o2):
    if not (o1 and ox and o2):
        return None
    t = 1 / o1 + 1 / ox + 1 / o2
    return (1 / o1 / t, 1 / ox / t, 1 / o2 / t)


def no_vig2(a, b):
    if not (a and b):
        return None
    return (1 / a) / (1 / a + 1 / b)


def implied_goals(p1, pX, p2, p_over=None, line=2.5, total_guess=2.6, rho=None):
    """Gol attesi (casa, trasferta) che riproducono i prezzi del mercato senza margine:
    1X2 fissa lo squilibrio tra le squadre, l'Over/Under (se c'è) il totale.
    Da questi si ricavano i mercati che il riferimento non quota (Gol/NoGol, gol per squadra, primo tempo...)."""
    rho = SOCCER_PARAMS['rho'] if rho is None else rho

    def with_total(T):
        # squilibrio: bisezione su d = lh - la perché P(1) - P(2) torni
        target = p1 - p2
        lo, hi = -T + 0.02, T - 0.02
        for _ in range(28):
            d = (lo + hi) / 2
            M = markets(score_matrix((T + d) / 2, (T - d) / 2, rho, 9))
            if M['1'] - M['2'] < target:
                lo = d
            else:
                hi = d
        d = (lo + hi) / 2
        return (T + d) / 2, (T - d) / 2

    if p_over is None:
        # senza Over/Under: il totale si sceglie perché il pareggio torni
        lo, hi = 0.6, 6.0
        for _ in range(26):
            T = (lo + hi) / 2
            lh, la = with_total(T)
            if markets(score_matrix(lh, la, rho, 9))['X'] > pX:
                lo = T
            else:
                hi = T
        return with_total((lo + hi) / 2)
    lo, hi = 0.6, 6.0
    for _ in range(26):
        T = (lo + hi) / 2
        lh, la = with_total(T)
        if markets(score_matrix(lh, la, rho, 9))[f'o{line}'] < p_over:
            lo = T
        else:
            hi = T
    return with_total((lo + hi) / 2)
