"""Tennis: lettura del tabellone ESPN (ATP e WTA, solo singolari).

Una partita compatta:
  {'id', 'd': inizio ISO, 'g': 'M'|'W', 't': id torneo, 'r': turno, 'bo': 3|5, 'st': stato ESPN,
   'state': 'pre'|'in'|'post', 'a': giocatore 1, 'b': giocatore 2, 'w': 1|2|None (vincitore),
   's': [[giochi a, giochi b, tie-break a, tie-break b], ...]}
Giocatore: {'id', 'n': nome, 'sn': nome breve, 'c': paese, 'seed'}.
Il giocatore 1 è quello che ESPN mette per primo (order 1).
"""
from __future__ import annotations

SITE = 'https://site.api.espn.com/apis/site/v2/sports/tennis'
TOURS = ('atp', 'wta')
SINGLES = {'mens-singles': 'M', 'womens-singles': 'W'}
DONE_OK = 'STATUS_FINAL'
RETIRED = ('STATUS_RETIRED',)
WALKOVER = ('STATUS_WALKOVER', 'STATUS_FORFEIT', 'STATUS_DEFAULT')


def _num(x):
    try:
        return int(round(float(x)))
    except (TypeError, ValueError):
        return None


def player(c):
    a = c.get('athlete') or {}
    seed = (c.get('curatedRank') or {}).get('current')
    return {'id': str(c.get('id') or ''), 'n': a.get('displayName') or a.get('fullName') or '?', 'sn': a.get('shortName') or a.get('displayName') or '?',
            'c': ((a.get('flag') or {}).get('alt') or ''), 'seed': seed if isinstance(seed, int) and 0 < seed < 99 else None}


def sets_of(ca, cb):
    la, lb = ca.get('linescores') or [], cb.get('linescores') or []
    out = []
    for x, y in zip(la, lb):
        ga, gb = _num(x.get('value')), _num(y.get('value'))
        if ga is None or gb is None:
            break
        out.append([ga, gb, _num(x.get('tiebreak')), _num(y.get('tiebreak'))])
    return out


def compact(c, tid=None):
    slug = ((c.get('type') or {}).get('slug'))
    g = SINGLES.get(slug)
    cs = sorted(c.get('competitors') or [], key=lambda x: x.get('order') or 0)
    if not g or len(cs) != 2:
        return None
    st = ((c.get('status') or {}).get('type') or {})
    w = 1 if cs[0].get('winner') else 2 if cs[1].get('winner') else None
    bo = _num(((c.get('format') or {}).get('regulation') or {}).get('periods')) or 3
    return {'id': str(c.get('id')), 'd': c.get('date') or c.get('startDate'), 'g': g, 't': str(c.get('tournamentId') or tid or ''),
            'r': ((c.get('round') or {}).get('displayName') or ''), 'bo': 5 if bo == 5 else 3,
            'st': st.get('name'), 'state': st.get('state'), 'detail': st.get('shortDetail') or '',
            'a': player(cs[0]), 'b': player(cs[1]), 'w': w, 's': sets_of(cs[0], cs[1])}


def parse_scoreboard(sb):
    """Tabellone → (partite di singolare, tornei {id: {name, venue, major, start, end}})."""
    matches, tours = [], {}
    for ev in (sb or {}).get('events') or []:
        tid = None
        for gr in ev.get('groupings') or []:
            for c in gr.get('competitions') or []:
                m = compact(c, tid)
                if m:
                    matches.append(m)
                    tid = tid or m['t']
                    tours.setdefault(m['t'], {'name': ev.get('name') or '', 'venue': ((ev.get('venue') or {}).get('displayName') or ''),
                                              'major': bool(ev.get('major')), 'event': ev.get('id'), 'start': ev.get('date'), 'end': ev.get('endDate')})
    return matches, tours


def is_valid_result(m):
    """Partita finita regolarmente, con il punteggio completo (niente ritiri né walkover)."""
    if m.get('st') != DONE_OK or m.get('w') not in (1, 2) or not m.get('s'):
        return False
    won = [0, 0]
    for ga, gb, *_ in m['s']:
        if ga > gb:
            won[0] += 1
        elif gb > ga:
            won[1] += 1
    need = 3 if m['bo'] == 5 else 2
    return max(won) == need and won[m['w'] - 1] == need
