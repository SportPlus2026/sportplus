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
