"""Calcio: angoli, cartellini, tiri, tiri in porta, falli (totali e per squadra).

Per ogni squadra: quanto ne produce e quanto ne concede, rispetto alla media del
campionato in casa / in trasferta, con le partite recenti che pesano di più e un po'
di media di lega per chi ha poche partite. Valore atteso = media di lega × produzione
della squadra × concessione dell'avversaria. La dispersione (binomiale negativa) è
misurata sulle partite passate di ogni statistica. Numeri da pipeline/soccer/backtest_stats.py.
"""
from __future__ import annotations
import math
from datetime import datetime

STATS = {'cor': 'Angoli', 'yc': 'Cartellini gialli', 'sh': 'Tiri', 'sot': 'Tiri in porta', 'fo': 'Falli'}
# Tarati su 22.000 partite di 40 campionati (backtest_stats.py, stima settimanale solo sul passato):
# con questi valori il modello batte la semplice media di lega in tutte e cinque le statistiche
# (log-loss sulle linee comuni) ed è ben calibrato su cartellini, tiri, tiri in porta e falli;
# sugli angoli il vantaggio è piccolo e le probabilità molto basse/alte vanno prese con cautela.
# Provato (11 dic 2026, 21.358 partite): rendimento separato in casa / in trasferta per squadra → peggio
# su tutte e cinque le statistiche (troppo rumore): si tiene il rendimento complessivo.
STAT_PARAMS = {'half_life_days': 120.0, 'prior_games': 15.0, 'power': 0.6,
               # dispersione k della binomiale negativa (var = mu + mu²/k); 1e9 = Poisson
               'k_total': {'cor': 50.0, 'yc': 1e9, 'sh': 1e9, 'sot': 1e9, 'fo': 1e9},
               'k_team': {'cor': 12.0, 'yc': 1e9, 'sh': 1e9, 'sot': 1e9, 'fo': 1e9}}


def _days(a, b):
    fa = datetime.fromisoformat(a.replace('Z', '+00:00')); fb = datetime.fromisoformat(b.replace('Z', '+00:00'))
    return (fb - fa).total_seconds() / 86400


class StatRatings:
    def __init__(self, params=None):
        self.P = dict(STAT_PARAMS, **(params or {}))
        self.lg, self.f, self.a = {}, {}, {}

    def fit(self, matches, when):
        P = self.P
        past = [m for m in matches if m['date'] < when and m.get('stats')]
        self.n = len(past)
        if not past:
            return self
        w = [0.5 ** (_days(m['date'], when) / P['half_life_days']) for m in past]
        sw = sum(w)
        k = P['prior_games']
        for s in STATS:
            have = [(wi, m) for wi, m in zip(w, past) if m['stats']['home'].get(s) is not None and m['stats']['away'].get(s) is not None]
            if len(have) < 30:
                continue
            sws = sum(wi for wi, _ in have)
            lh = sum(wi * m['stats']['home'][s] for wi, m in have) / sws
            la = sum(wi * m['stats']['away'][s] for wi, m in have) / sws
            self.lg[s] = (max(lh, 0.05), max(la, 0.05))
            # produzione e concessione relative (1 = media), pesate e con partite fittizie a 1
            fn, fd, an, ad = {}, {}, {}, {}
            for wi, m in have:
                for side, opp, base_f, base_a in (('home', 'away', self.lg[s][0], self.lg[s][1]), ('away', 'home', self.lg[s][1], self.lg[s][0])):
                    t = m[side]['id']
                    fn[t] = fn.get(t, 0) + wi * (m['stats'][side].get(s) or 0); fd[t] = fd.get(t, 0) + wi * base_f
                    an[t] = an.get(t, 0) + wi * (m['stats'][opp].get(s) or 0); ad[t] = ad.get(t, 0) + wi * base_a
            self.f[s] = {t: (fn[t] + k) / (fd[t] + k) for t in fn}
            self.a[s] = {t: (an[t] + k) / (ad[t] + k) for t in an}
        return self

    def expected(self, s, home, away):
        lh, la = self.lg.get(s, (0, 0))
        f, a = self.f.get(s, {}), self.a.get(s, {})
        q = (self.P.get('power') or {}).get(s, 1.0) if isinstance(self.P.get('power'), dict) else (self.P.get('power') or 1.0)
        return lh * (f.get(home, 1.0) * a.get(away, 1.0)) ** q, la * (f.get(away, 1.0) * a.get(home, 1.0)) ** q


def nb_pmf(n, mu, k):
    """Binomiale negativa con media mu e dispersione k (k grande = Poisson)."""
    if mu <= 0:
        return 1.0 if n == 0 else 0.0
    if k > 1e6:
        return math.exp(-mu) * mu ** n / math.factorial(n)
    p = k / (k + mu)
    return math.exp(math.lgamma(n + k) - math.lgamma(k) - math.lgamma(n + 1) + k * math.log(p) + n * math.log(1 - p))


def p_over(mu, line, k):
    """P(valore > linea) (linea con mezzo punto) e P(valore == linea) per linee intere."""
    top = int(math.floor(line))
    cdf = sum(nb_pmf(i, mu, k) for i in range(top + 1))
    if abs(line - round(line)) < 1e-9:
        eq = nb_pmf(top, mu, k)
        return 1 - cdf, eq
    return 1 - cdf, 0.0


def stat_lines(mu, k, n=5):
    """Linee tipiche attorno al valore atteso (mezzo punto) e loro probabilità Over."""
    c = math.floor(mu) + 0.5
    lines = [c + d for d in range(-(n // 2), n // 2 + 1) if c + d > 0]
    return [(L, p_over(mu, L, k)[0]) for L in lines]
