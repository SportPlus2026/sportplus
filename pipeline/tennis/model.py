"""Tennis: forza dei giocatori (Elo per superficie) e modello punto-per-punto.

1) Elo: un punteggio generale e uno per superficie per ogni giocatore/giocatrice; la previsione usa
   una media dei due. Si aggiorna dopo ogni partita regolare (niente ritiri né walkover).
2) Dal 50/50 al punteggio: ogni giocatore vince un punto al servizio con probabilità s0 ± δ
   (s0: media del circuito sulla superficie). δ si sceglie in modo che la probabilità di vittoria
   (al meglio dei 3 set) sia quella dell'Elo. Da lì, giocando i punti uno per uno (game, tie-break,
   set, partita) si ricavano tutte le probabilità: vincitore, set, giochi totali, handicap giochi,
   primo set, tie-break. Al meglio dei 5 set la stessa forza dà più vantaggio al più forte.
"""
from __future__ import annotations
import math
from functools import lru_cache

# ── 1. Elo ────────────────────────────────────────────────────
# Parametri scelti sulle partite 2023 – giugno 2024 e verificati su luglio 2024 – dicembre 2026 (tennis/backtest.py)
ELO = {'k': 150.0, 'offset': 5.0, 'shape': 0.2, 'blend': 0.7, 'start': 1500.0, 'mov': 0.3}
# punti vinti al servizio in media (s0) e variabilità della forma del giorno (sigma), per circuito e superficie
POINTS = {('M', 'clay'): (0.60, 0.04), ('M', 'grass'): (0.68, 0.06), ('M', 'hard'): (0.67, 0.06),
          ('W', 'clay'): (0.58, 0.06), ('W', 'grass'): (0.61, 0.06), ('W', 'hard'): (0.55, 0.06)}
SIGMA5 = 0.05    # al meglio dei 5 set (Slam maschili)


class Elo:
    def __init__(self, params=None):
        self.p = {**ELO, **(params or {})}
        self.r, self.n = {}, {}          # (giocatore) e (giocatore, superficie)

    def _k(self, n):
        return self.p['k'] / ((n + self.p['offset']) ** self.p['shape'])

    def rating(self, pid, surf):
        b = self.p['blend']
        return b * self.r.get(pid, self.p['start']) + (1 - b) * self.r.get((pid, surf), self.p['start'])

    def prob(self, a, b, surf):
        """Probabilità che vinca a (al meglio dei 3 set)."""
        return 1 / (1 + 10 ** ((self.rating(b, surf) - self.rating(a, surf)) / 400))

    def played(self, pid):
        return self.n.get(pid, 0)

    def update(self, a, b, surf, a_won: bool, share=None):
        """share: quota di giochi vinti da a (se 'mov' > 0 conta anche il margine, non solo chi ha vinto)."""
        w = self.p.get('mov', 0.0) if share is not None else 0.0
        for ka, kb in ((a, b), ((a, surf), (b, surf))):
            ra, rb = self.r.get(ka, self.p['start']), self.r.get(kb, self.p['start'])
            e = 1 / (1 + 10 ** ((rb - ra) / 400))
            s = (1 - w) * (1.0 if a_won else 0.0) + w * (share if share is not None else 0.0)
            self.r[ka] = ra + self._k(self.n.get(ka, 0)) * (s - e)
            self.r[kb] = rb + self._k(self.n.get(kb, 0)) * ((1 - s) - (1 - e))
            self.n[ka] = self.n.get(ka, 0) + 1
            self.n[kb] = self.n.get(kb, 0) + 1


# ── 2. Punti → game → set → partita ───────────────────────────
def hold(p):
    """Probabilità di tenere il servizio vincendo ogni punto con probabilità p."""
    q = 1 - p
    deuce = p * p / (1 - 2 * p * q)
    return p ** 4 * (1 + 4 * q + 10 * q * q) + 20 * p ** 3 * q ** 3 * deuce


def tiebreak(pa, pb):
    """A batte per primo (1 punto), poi si alterna ogni 2. Vince chi arriva a 7 con 2 di scarto."""
    @lru_cache(None)
    def f(i, j):
        if i == 7 and j <= 5:
            return 1.0
        if j == 7 and i <= 5:
            return 0.0
        if i == 6 and j == 6:
            # da 6-6: ogni coppia di punti ha un servizio a testa
            w, l = pa * (1 - pb), (1 - pa) * pb
            return w / (w + l)
        k = i + j
        a_serves = (k % 4) in (0, 3)
        p = pa if a_serves else 1 - pb
        return p * f(i + 1, j) + (1 - p) * f(i, j + 1)
    return f(0, 0)


def set_dist(ha, hb, ta):
    """Punteggi finali di un set con A al servizio nel primo game.
    ha, hb: probabilità di tenere il servizio; ta: A vince il tie-break (A batte per primo).
    → {(giochi A, giochi B): probabilità}"""
    out = {}
    states = {(0, 0): 1.0}
    while states:
        nxt = {}
        for (i, j), pr in states.items():
            if i == 6 and j == 6:
                out[(7, 6)] = out.get((7, 6), 0) + pr * ta
                out[(6, 7)] = out.get((6, 7), 0) + pr * (1 - ta)
                continue
            a_serves = (i + j) % 2 == 0
            pw = ha if a_serves else 1 - hb
            for (ni, nj), q in (((i + 1, j), pw), ((i, j + 1), 1 - pw)):
                done = (ni >= 6 and ni - nj >= 2) or (nj >= 6 and nj - ni >= 2)
                if done:
                    out[(ni, nj)] = out.get((ni, nj), 0) + pr * q
                else:
                    nxt[(ni, nj)] = nxt.get((ni, nj), 0) + pr * q
        states = nxt
    return out


class Match:
    """Tutte le probabilità di una partita da (sa, sb) = punti vinti al servizio da A e da B."""

    def __init__(self, sa, sb, best_of=3):
        self.sa, self.sb, self.bo = sa, sb, best_of
        ha, hb = hold(sa), hold(sb)
        # set con A o B al servizio per primo
        self.sets = {'A': set_dist(ha, hb, tiebreak(sa, sb)),
                     'B': {(j, i): p for (i, j), p in set_dist(hb, ha, tiebreak(sb, sa)).items()}}

    def p_set(self, first):
        return sum(p for (i, j), p in self.sets[first].items() if i > j)

    def p_win(self):
        """Vittoria di A (chi serve per primo: metà e metà)."""
        need = 3 if self.bo == 5 else 2

        @lru_cache(None)
        def f(a, b, first):
            if a == need:
                return 1.0
            if b == need:
                return 0.0
            tot = 0.0
            for (i, j), p in self.sets[first].items():
                nf = first if (i + j) % 2 == 0 else ('B' if first == 'A' else 'A')
                tot += p * (f(a + 1, b, nf) if i > j else f(a, b + 1, nf))
            return tot
        return 0.5 * (f(0, 0, 'A') + f(0, 0, 'B'))

    def joint(self):
        """Distribuzione completa: {(set A, set B, giochi A, giochi B, tie-break giocati, A vince il 1° set): p}."""
        need = 3 if self.bo == 5 else 2
        out = {}
        for first0 in ('A', 'B'):
            states = {(0, 0, 0, 0, 0, None, first0): 0.5}
            while states:
                nxt = {}
                for (a, b, ga, gb, tb, s1, first), pr in states.items():
                    for (i, j), p in self.sets[first].items():
                        na, nb = (a + 1, b) if i > j else (a, b + 1)
                        key = (na, nb, ga + i, gb + j, tb + (1 if i + j == 13 else 0), (i > j) if s1 is None else s1)
                        if na == need or nb == need:
                            out[key] = out.get(key, 0) + pr * p
                        else:
                            nf = first if (i + j) % 2 == 0 else ('B' if first == 'A' else 'A')
                            k2 = key + (nf,)
                            nxt[k2] = nxt.get(k2, 0) + pr * p
                states = nxt
        return out


def solve_delta(p_target, s0, lo=-0.3, hi=0.3):
    """δ tale che (s0+δ, s0−δ) dia la probabilità di vittoria voluta al meglio dei 3."""
    p_target = min(max(p_target, 0.005), 0.995)
    for _ in range(40):
        mid = (lo + hi) / 2
        if Match(min(s0 + mid, 0.97), max(s0 - mid, 0.2), 3).p_win() < p_target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# ── 3. Mercati ────────────────────────────────────────────────
GAME_LINES = {3: [18.5, 19.5, 20.5, 21.5, 22.5, 23.5, 24.5], 5: [33.5, 35.5, 36.5, 37.5, 38.5, 39.5, 41.5]}
HANDICAPS = [1.5, 2.5, 3.5, 4.5, 5.5, 6.5]


def markets(m: Match):
    """Probabilità dei mercati (dal punto di vista di A; per B: complementi). Chiavi senza punti ('o21_5')."""
    j = m.joint()
    k = lambda x: str(x).replace('.', '_')
    out = {'win': 0.0, 'set1': 0.0, 'tb': 0.0, 'sets': {}, 'total': {}, 'hcp': {}, 'sets_over': {}}
    exp_games = 0.0
    need = 3 if m.bo == 5 else 2
    for (a, b, ga, gb, tb, s1, *_), p in j.items():
        if a == need:
            out['win'] += p
        if s1:
            out['set1'] += p
        if tb:
            out['tb'] += p
        out['sets'][f'{a}-{b}'] = out['sets'].get(f'{a}-{b}', 0) + p
        n, d = ga + gb, ga - gb
        exp_games += p * n
        for L in GAME_LINES[m.bo]:
            if n > L:
                out['total'][k(L)] = out['total'].get(k(L), 0) + p
        for H in HANDICAPS:      # A −H: vince se d > H ; A +H: vince se d > −H
            if d > H:
                out['hcp']['m' + k(H)] = out['hcp'].get('m' + k(H), 0) + p
            if d > -H:
                out['hcp']['p' + k(H)] = out['hcp'].get('p' + k(H), 0) + p
        if a + b > need:          # set totali oltre il minimo (2,5 al meglio dei 3; 3,5 al meglio dei 5)
            out['sets_over'][k(need + 0.5)] = out['sets_over'].get(k(need + 0.5), 0) + p
    for L in GAME_LINES[m.bo]:
        out['total'].setdefault(k(L), 0.0)
    for H in HANDICAPS:
        out['hcp'].setdefault('m' + k(H), 0.0); out['hcp'].setdefault('p' + k(H), 0.0)
    out['sets_over'].setdefault(k(need + 0.5), 0.0)
    out['expGames'] = exp_games
    return out


# Nodi e pesi di Gauss-Hermite (media su una forma del giorno distribuita normalmente)
GH = [(-2.8570, 0.000397), (-2.0201, 0.004946), (-1.2672, 0.033469), (-0.6151, 0.143103), (0.0, 0.272924),
      (0.6151, 0.143103), (1.2672, 0.033469), (2.0201, 0.004946), (2.8570, 0.000397)]
_W = sum(w for _, w in GH)
GH = [(z * math.sqrt(2), w / _W) for z, w in GH]


class Table:
    """Mercati precalcolati su una griglia di δ (per s0 e formato). Con sigma > 0 la forza del giorno
    varia attorno a δ (normale con deviazione sigma): partite più spesso a senso unico, come nella realtà.
    Dalla probabilità di vittoria (al meglio dei 3) ai mercati, per interpolazione."""
    STEP, MAX = 0.0025, 0.40

    def __init__(self, s0, best_of=3, sigma=0.0, base=None):
        self.s0, self.bo, self.sigma = s0, best_of, sigma
        n = int(round(self.MAX / self.STEP))
        self.deltas = [i * self.STEP for i in range(-n, n + 1)]
        self.base = base or {}
        if not base:
            self.base['p3'] = [Match(min(s0 + d, 0.995), max(s0 - d, 0.005), 3).p_win() for d in self.deltas]
            self.base['mk'] = {}
        self.inner = 0.25      # δ medio usato (la forma del giorno aggiunge fino a ±3 sigma)
        m = int(round(self.inner / self.STEP))
        self.mdeltas = [i * self.STEP for i in range(-m, m + 1)]
        self.p3 = [self._mixp(d) for d in self.mdeltas]

    def with_sigma(self, sigma, best_of=None):
        """Stessa griglia (stesso s0), altra sigma o formato: riusa i calcoli già fatti quando possibile."""
        if best_of is None or best_of == self.bo:
            return Table(self.s0, self.bo, sigma, self.base)
        return Table(self.s0, best_of, sigma)

    def _idx(self, d):
        x = (min(max(d, -self.MAX), self.MAX) + self.MAX) / self.STEP
        i = min(int(x), len(self.deltas) - 2)
        return i, x - i

    def _p3at(self, d):
        i, t = self._idx(d)
        a = self.base['p3']
        return a[i] + (a[i + 1] - a[i]) * t

    def _mixp(self, d):
        if not self.sigma:
            return self._p3at(d)
        return sum(w * self._p3at(d + self.sigma * z) for z, w in GH)

    def _mk(self, i):
        mk = self.base['mk']
        if i not in mk:
            d = self.deltas[i]
            mk[i] = markets(Match(min(self.s0 + d, 0.995), max(self.s0 - d, 0.005), self.bo))
        return mk[i]

    def _mkat(self, d):
        i, t = self._idx(d)
        return _mix(self._mk(i), self._mk(i + 1), t)

    def delta(self, p):
        """δ medio per una probabilità di vittoria al meglio dei 3 (interpolazione lineare)."""
        ps, ds = self.p3, self.mdeltas
        if p <= ps[0]:
            return ds[0]
        if p >= ps[-1]:
            return ds[-1]
        lo, hi = 0, len(ps) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if ps[mid] < p:
                lo = mid
            else:
                hi = mid
        t = (p - ps[lo]) / (ps[hi] - ps[lo])
        return ds[lo] + t * (ds[hi] - ds[lo])

    def markets(self, p3):
        d = self.delta(p3)
        if not self.sigma:
            return self._mkat(d)
        out = None
        for z, w in GH:
            m = self._mkat(d + self.sigma * z)
            out = _scale(m, w) if out is None else _add(out, _scale(m, w))
        return out


_TABLES = {}


def table(g, surf, best_of=3):
    """Tabella dei mercati per circuito, superficie e formato (costruita una volta sola)."""
    key = (g, surf, best_of)
    if key not in _TABLES:
        s0, sg = POINTS.get((g, surf), POINTS[(g, 'hard')])
        base = _TABLES.setdefault((g, surf, 'base'), Table(s0, 3))
        _TABLES[key] = base.with_sigma(SIGMA5 if best_of == 5 else sg, best_of)
    return _TABLES[key]


def _scale(a, w):
    return {k: _scale(v, w) for k, v in a.items()} if isinstance(a, dict) else a * w


def _add(a, b):
    return {k: _add(a[k], b.get(k, 0.0 if not isinstance(a[k], dict) else {})) for k in a} if isinstance(a, dict) else a + b


def _mix(a, b, t):
    if isinstance(a, dict):
        return {k: _mix(a[k], b.get(k, 0.0 if not isinstance(a[k], dict) else {}), t) for k in a}
    return a + (b - a) * t


def p3_for(p_win, g, surf, best_of):
    """Probabilità "al meglio dei 3" che dà la probabilità di vittoria voluta nel formato della partita
    (per usare le quote di uno Slam maschile, al meglio dei 5)."""
    if best_of == 3:
        return p_win
    T = table(g, surf, best_of)
    lo, hi = 0.005, 0.995
    for _ in range(40):
        mid = (lo + hi) / 2
        if T.markets(mid)['win'] < p_win:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2
