"""Calcio: mercati dei giocatori (gol, tiri, tiri in porta, cartellino, falli).

Per ogni giocatore: quanto produce ogni 90 minuti (partite recenti più pesanti), avvicinato
alla media del suo ruolo quando ha giocato poco. Valore atteso nella partita = ritmo per
90' × minuti attesi / 90 × (facoltativo) quanto la sua squadra dovrebbe produrre in quella
partita rispetto al solito. Probabilità con la distribuzione di Poisson.
Le probabilità valgono "se gioca titolare" (i minuti attesi sono quelli da titolare).
Numeri da pipeline/soccer/backtest_players.py.
"""
from __future__ import annotations
import math
from datetime import datetime

from .parse import PCOLS

I = {c: k for k, c in enumerate(PCOLS)}
PSTATS = {'g': 'Gol', 'sh': 'Tiri', 'sot': 'Tiri in porta', 'yc': 'Cartellino', 'fo': 'Falli', 'a': 'Assist'}
# Tarati su 488.000 prestazioni di titolari in 40 campionati (backtest_players.py): il modello
# batte la media del ruolo su gol, assist, tiri, tiri in porta e falli; sul cartellino il vantaggio è minimo.
# 'scale' corregge la leggera sovrastima misurata (circa 3%: i titolari a volte escono prima).
PLAYER_PARAMS = {'half_life_days': 240.0, 'team_power': 0.0, 'start_minutes': 80.0,
                 'prior_minutes': {'g': 1800.0, 'a': 1800.0, 'sh': 450.0, 'sot': 900.0, 'yc': 1800.0, 'fo': 450.0},
                 'scale': {'g': 0.97, 'a': 0.98, 'sh': 0.98, 'sot': 0.97, 'yc': 0.96, 'fo': 0.97}}


def role(pos: str | None) -> str:
    p = (pos or '').upper()
    if p in ('G', 'GK'):
        return 'POR'
    if p.startswith(('CD', 'D', 'LB', 'RB', 'CB', 'SW', 'LWB', 'RWB')):
        return 'DIF'
    if p.startswith(('F', 'CF', 'ST', 'LF', 'RF', 'LW', 'RW', 'SS')):
        return 'ATT'
    if p in ('SUB', ''):
        return '?'
    return 'CEN'


def _t(iso):
    return datetime.fromisoformat(iso.replace('Z', '+00:00')).timestamp() / 86400


class PlayerRates:
    """Accumulatori con peso che cresce nel tempo (2^(giorni/emivita)): aggiungere partite è immediato
    e il peso relativo tra partite vecchie e nuove è quello del decadimento."""

    def __init__(self, params=None):
        self.P = dict(PLAYER_PARAMS, **(params or {}))
        self.p = {}          # id → {'min': , stat: , 'role':, 'starts': [minuti ultime partite da titolare]}
        self.roles = {}      # ruolo → {'min':, stat:}
        self.t0 = None

    def _w(self, t):
        if self.t0 is None:
            self.t0 = t
        return 2.0 ** ((t - self.t0) / self.P['half_life_days'])

    def add(self, match):
        w = self._w(_t(match['date']))
        for row in match.get('players') or []:
            mins = (row[I['min_out']] or 0) - (row[I['min_in']] or 0)
            if mins <= 0:
                continue
            pid = row[I['id']]
            r = role(row[I['pos']]) if row[I['start']] else None
            x = self.p.setdefault(pid, {'min': 0.0, 'role': None, 'starts': [], 'name': row[I['name']], 'team': None})
            if r:
                x['role'] = r
            x['name'] = row[I['name']]
            x['team'] = match[row[I['side']]]['id']
            x['min'] += w * mins
            if row[I['start']]:
                x['starts'] = (x['starts'] + [mins])[-10:]
            rl = x['role'] or '?'
            y = self.roles.setdefault(rl, {'min': 0.0})
            y['min'] += w * mins
            for s in PSTATS:
                v = row[I[s]]
                if v is None:
                    continue
                x[s] = x.get(s, 0.0) + w * v
                y[s] = y.get(s, 0.0) + w * v

    def per90(self, pid, s):
        x = self.p.get(pid)
        rl = (x or {}).get('role') or '?'
        y = self.roles.get(rl) or self.roles.get('?') or {'min': 1.0}
        prior = 90 * y.get(s, 0.0) / max(y['min'], 1.0)
        k = self.P['prior_minutes'][s] if isinstance(self.P['prior_minutes'], dict) else self.P['prior_minutes']
        if not x:
            return prior
        # minuti "pesati" riportati alla scala attuale: i pesi si cancellano nel rapporto
        return 90 * (x.get(s, 0.0) + prior * k / 90 * self._scale()) / (x['min'] + k * self._scale())

    def _scale(self):
        # le partite fittizie (k minuti) valgono come partite di "adesso": peso attuale
        return 2.0 ** ((self._now - self.t0) / self.P['half_life_days']) if self.t0 is not None else 1.0

    def at(self, iso):
        self._now = _t(iso)
        return self

    def expected_minutes(self, pid):
        x = self.p.get(pid) or {}
        st = x.get('starts') or []
        return sum(st) / len(st) if len(st) >= 3 else self.P['start_minutes']

    def expected(self, pid, s, team_factor=1.0):
        mins = self.expected_minutes(pid)
        sc = (self.P.get('scale') or {}).get(s, 1.0)
        return sc * self.per90(pid, s) * mins / 90 * (team_factor ** self.P['team_power'])


def p_at_least(mu, n):
    """P(valore >= n) con Poisson."""
    return 1 - sum(math.exp(-mu) * mu ** k / math.factorial(k) for k in range(n))


# Calibrazione misurata sulle 488.000 prestazioni (backtest_players.py): (probabilità del modello, frequenza reale) in %.
# La probabilità mostrata è quella reale corrispondente, per interpolazione: così "80%" vuol dire davvero 80%.
CALIBRATION = {
    'g>=1': [(0, 0), (4.4, 4.5), (14.1, 13.9), (24.1, 23.1), (33.4, 35.2), (43.3, 50.2)],
    'a>=1': [(0, 0), (4.9, 5.1), (12.7, 11.9), (22.5, 23.1), (33.2, 43.4)],
    'sh>=1': [(0, 0), (0.4, 1.5), (16.4, 26.0), (25.9, 29.2), (35.2, 35.3), (45.0, 41.7), (55.0, 50.0), (65.0, 60.2), (75.1, 71.5), (84.9, 79.7), (92.8, 90.1)],
    'sh>=2': [(0, 0), (3.8, 5.7), (14.6, 14.6), (24.8, 23.5), (34.8, 34.3), (45.0, 43.6), (54.8, 50.9), (64.5, 60.2), (74.1, 70.5), (83.5, 81.2), (92.8, 92.5)],
    'sh>=3': [(0, 0), (2.6, 3.5), (14.5, 16.3), (24.8, 25.0), (34.6, 33.1), (44.3, 43.0), (54.2, 53.3), (63.9, 61.6), (73.8, 71.3), (84.2, 87.2)],
    'sot>=1': [(0, 0), (3.8, 5.2), (14.6, 14.3), (24.8, 21.9), (34.6, 34.0), (45.0, 42.8), (54.5, 52.1), (63.9, 62.6), (73.2, 72.9), (83.0, 85.6)],
    'sot>=2': [(0, 0), (2.5, 2.9), (14.4, 14.7), (23.9, 24.0), (33.7, 35.6), (43.5, 44.8)],
    'yc>=1': [(0, 0), (6.7, 9.3), (14.7, 15.8), (22.6, 22.4), (32.1, 21.0)],
    'fo>=1': [(0, 0), (1.2, 2.5), (36.2, 42.6), (45.9, 47.6), (55.4, 55.3), (64.9, 63.5), (74.4, 71.5), (83.3, 77.9), (91.6, 85.5)],
    'fo>=2': [(0, 0), (2.0, 4.5), (15.7, 17.8), (24.9, 25.0), (34.5, 33.1), (44.3, 40.2), (53.9, 46.5), (63.5, 53.1), (73.3, 66.9)],
}


def calibrated(key, p):
    """Probabilità corretta con la calibrazione misurata. Oltre l'ultimo punto misurato: si tiene
    la stessa differenza dell'ultimo punto (mai più alta della probabilità del modello)."""
    pts = CALIBRATION.get(key)
    if not pts or p is None:
        return p
    x = p * 100
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            return (y0 + (y1 - y0) * (x - x0) / (x1 - x0)) / 100 if x1 > x0 else y0 / 100
    xl, yl = pts[-1]
    return max(0.0, min(p, (x - (xl - yl)) / 100))
