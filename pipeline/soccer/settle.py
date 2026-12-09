"""Calcio: esito di una selezione a partita finita (stesse regole per giocate e verifica dei consigliati).

Selezione: {'sport': 'soccer', 'gameId', 'kind': 'goals'|'goals_ht'|'stat'|'player', 'key', 'side', 'line',
            'scope': 'total'|'home'|'away' (solo statistiche), 'playerId' (solo giocatori)}
Restituisce (esito, valore): esito 'won' | 'lost' | 'void' | None (partita non ancora in archivio).
"""
from .parse import PCOLS

I = {c: k for k, c in enumerate(PCOLS)}


def goal_value(key, h, a):
    if key in ('1', 'X', '2', '1X', 'X2', '12'):
        res = '1' if h > a else 'X' if h == a else '2'
        return 1 if res in key else 0
    if key == 'gg':
        return 1 if h > 0 and a > 0 else 0
    if key.startswith('h_o'):
        return h
    if key.startswith('a_o'):
        return a
    if key.startswith('o'):
        return h + a
    return None


def settle(leg, match):
    if match is None:
        return None, None
    import re
    kind, key, side = leg.get('kind'), re.sub(r'(\d)_(\d)', r'\1.\2', str(leg.get('key'))), leg.get('side')
    if kind in ('goals', 'goals_ht'):
        sc = match.get('score') if kind == 'goals' else match.get('ht')
        if not sc:
            return ('void', None) if kind == 'goals_ht' else (None, None)   # parziale non disponibile: rimborso
        v = goal_value(key, sc[0], sc[1])
        if key in ('1', 'X', '2', '1X', 'X2', '12', 'gg'):
            ok = v == 1 if side in ('yes', None) else v == 0
            return ('won' if ok else 'lost'), v
        line = float(key.split('o', 1)[1]) if leg.get('line') is None else float(leg['line'])
        if v == line:
            return 'void', v
        return ('won' if (v > line) == (side in ('yes', 'over')) else 'lost'), v
    if kind == 'stat':
        st = match.get('stats')
        sc = leg.get('scope') or 'total'
        vals = None if not st else [st['home'].get(key), st['away'].get(key)]
        if not vals or None in vals:
            return 'void', None    # dato non disponibile: si rimborsa (la giocata si può chiudere a mano)
        v = vals[0] + vals[1] if sc == 'total' else vals[0] if sc == 'home' else vals[1]
        line = float(leg['line'])
        if v == line:
            return 'void', v
        return ('won' if (v > line) == (side == 'over') else 'lost'), v
    if kind == 'player':
        row = next((p for p in match.get('players') or [] if p[I['id']] == leg.get('playerId')), None)
        if row is None:
            return 'void', None    # non ha giocato: rimborso
        v = row[I[key]]
        if v is None:
            return 'void', None
        n = float(leg['line'])
        if side in ('over', 'atleast', None):
            return ('won' if v >= n else 'lost'), v
        return ('won' if v < n else 'lost'), v
    return None, None
