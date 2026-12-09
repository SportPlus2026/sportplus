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


def set_ok(ga, gb):
    """Set normale: 6-0…6-4, 7-5, 7-6 (oppure set lungo senza tie-break, es. 8-6)."""
    hi, lo = max(ga, gb), min(ga, gb)
    return (hi == 6 and lo <= 4) or (hi == 7 and lo in (5, 6)) or (hi > 7 and hi - lo == 2 and lo >= 6)


def sets_won(m):
    won = [0, 0]
    for ga, gb, *_ in m.get('s') or []:
        if ga > gb:
            won[0] += 1
        elif gb > ga:
            won[1] += 1
    return won


def best_of(m):
    """3 o 5 set, ricavato dal punteggio (il formato ESPN non è affidabile)."""
    return 5 if max(sets_won(m)) == 3 else 3


def is_valid_result(m):
    """Partita finita regolarmente (niente ritiri né walkover), con un vincitore coerente col punteggio."""
    if m.get('st') != DONE_OK or m.get('w') not in (1, 2) or not m.get('s'):
        return False
    won = sets_won(m)
    return max(won) in (2, 3) and won[m['w'] - 1] == max(won) and min(won) < max(won)


def is_standard(m):
    """Risultato valido e tutti i set normali (niente super tie-break al posto del 3° set, niente formati speciali)."""
    return is_valid_result(m) and all(set_ok(ga, gb) for ga, gb, *_ in m['s'])
