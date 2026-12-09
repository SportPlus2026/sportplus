"""Dati di tennis per i test nel browser: partite vere di Stoccolma rimesse "da giocare" l'8 dicembre,
tabelloni calcolati con i moduli del server."""
import copy, datetime as dt, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'pipeline'))
import run_tennis as RT
from tennis import parse as TP, board as TB

F = os.path.join(os.path.dirname(__file__), '..', 'fixtures', 'tennis')


def build(date):
    with open(os.path.join(F, 'scoreboard_atp_stockholm.json')) as f:
        sb = json.load(f)
    ms, tours = TP.parse_scoreboard(sb)
    tours['148'] = {**tours['148']}
    archive = [dict(m, surf='hard', tname=tours['148']['name']) for m in ms]
    elo, hist = RT.build(archive)
    now = dt.datetime(2026, 12, 8, 22, 0, tzinfo=dt.timezone.utc)
    fin = [m for m in ms if TP.is_valid_result(m)]
    times = ['2026-12-08T21:30Z', '2026-12-08T22:30Z', '2026-12-08T22:45Z', '2026-12-08T22:50Z']   # la prima è in corso (ESPN)
    sched = []
    for m, t in zip(fin[-4:], times):
        sched.append({**m, 'd': t, 'state': 'pre', 'st': 'STATUS_SCHEDULED', 'detail': 'Scheduled', 'w': None, 's': []})
    t = tours['148']
    docs, items, summ = {}, [], []
    for m in sched:
        ka, kb = 'M' + m['a']['id'], 'M' + m['b']['id']
        fa, fb = RT.form(elo, hist, ka, 'hard', now), RT.form(elo, hist, kb, 'hard', now)
        b = TB.match_board(elo.prob(ka, kb, 'hard'), 'M', 'hard', 3)
        items.append((m, b, 50, 50))
        docs[f'sports/tennis/days/{date}/matches/{m["id"]}'] = {'fixture': {**m, 'surf': 'hard', 'tname': t['name'], 'venue': t['venue']},
                                                              'board': b, 'form': {'a': fa, 'b': fb}, 'h2h': RT.h2h(hist, ka, m['b']['id'])}
        summ.append(RT.summary(m, t, b, fa, fb))
    picks = TB.day_picks(items)
    pool = [x for m, b, na, nb in items for x in TB.slip_pool(m, b, na, nb, t['name'], 'ATP')]
    docs[f'sports/tennis/days/{date}'] = {'date': date, 'picks': picks, 'pool': pool, 'tournaments': [
        {'id': '148', 'name': t['name'], 'venue': t['venue'], 'surface': 'hard', 'tour': 'ATP', 'major': False, 'special': False, 'matches': summ}]}
    docs['sports/tennis/meta/verification'] = {'30': {'total': {'n': 8, 'won': 6, 'rate': 0.75, 'expected': 0.74}, 'byKind': {'hcp': {'n': 8, 'won': 6, 'rate': 0.75}}},
                                               'days': [{'date': '2026-12-07', 'picks': [{'label': 'Sinner −3,5 giochi', 'a': 'J. Sinner', 'b': 'X', 'result': 'won'}]}]}
    # tabellone ESPN "in diretta" per la prima partita: 6-4 2-1
    live = copy.deepcopy(sb)
    ev = live['events'][0]
    for g in ev['groupings']:
        g['competitions'] = [c for c in g['competitions'] if c['id'] == sched[0]['id']]
    ev['groupings'] = [g for g in ev['groupings'] if g['competitions']]
    c = ev['groupings'][0]['competitions'][0]
    c['status']['type'] = {'name': 'STATUS_IN_PROGRESS', 'state': 'in', 'completed': False, 'shortDetail': '2nd Set'}
    cs = sorted(c['competitors'], key=lambda x: x['order'])
    cs[0]['linescores'] = [{'value': 6}, {'value': 2}]; cs[1]['linescores'] = [{'value': 4}, {'value': 1}]
    for x in cs:
        x.pop('winner', None)
    return docs, sched, picks, live
