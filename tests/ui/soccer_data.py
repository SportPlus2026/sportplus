"""Dati di calcio per i test nel browser: tabelloni veri calcolati con i moduli del server
sulle partite di Serie A del campione (quote reali del 13 dicembre)."""
import copy, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'pipeline'))
from soccer import parse as SP, model as SM, stats_model as ST, players_model as PM, board as SB
from soccer.leagues import LEAGUES, AREA

F = os.path.join(os.path.dirname(__file__), '..', 'fixtures', 'soccer')
load = lambda n: json.load(open(os.path.join(F, n)))
OTHER = {}
BENCH = {}
PHOTO = {'u': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/t/test.png/120px-test.png', 'a': 'Mario Rossi', 'l': 'CC BY-SA 4.0',
         'p': 'https://commons.wikimedia.org/wiki/File:Test.png'}


def build(date):
    m1 = SP.compact_match(load('summary_ita1_401875017.json'), 'ita.1')
    m2 = SP.compact_match(load('summary_ita1_401875029.json'), 'ita.1')
    hist = [m1, m2]
    r = SM.GoalRatings().fit(hist, '2026-12-10T00:00Z')
    sr = ST.StatRatings({'prior_games': 1}).fit(hist * 20, '2026-12-10T00:00Z')
    rates = PM.PlayerRates(); rates.add(m1); rates.add(m2); rates.at('2026-12-10T00:00Z')
    fx = SP.parse_scoreboard(load('scoreboard_ita1_20261213.json'), 'ita.1')
    # una partita con le squadre del campione (Genoa-Torino) così ci sono anche i giocatori
    fx[0] = dict(fx[0], home=dict(fx[0]['home'], id=m1['home']['id'], name='Genoa', short='Genoa', abbr='GEN'),
                 away=dict(fx[0]['away'], id=m1['away']['id'], name='Torino', short='Torino', abbr='TOR'))
    # una partita iniziata da 45 minuti (rispetto all'ora finta dei test, 22:00 UTC dell'8): il giorno la dà ancora "da giocare",
    # il risultato arriva dal telefono (ESPN)
    fx[1] = dict(fx[1], date='2026-12-08T21:15Z')
    docs, boards, summ = {}, [], []
    for f in fx:
        b = {'goals': SB.goal_board(f, r), 'stats': SB.stats_board(f, sr), 'players': SB.players_board(f, rates, hist), 'modelScope': 'ita.1'}
        docs[f'sports/soccer/days/{date}/matches/{f["id"]}'] = {'fixture': f, 'leagueName': 'Serie A', **b}
        boards.append((f, b))
        g = b['goals']['ft']
        summ.append({'id': f['id'], 'league': 'ita.1', 'date': f['date'], 'state': f['state'], 'status': f['status'], 'detail': f['detail'],
                     'home': f['home'], 'away': f['away'], 'src': b['goals']['src'], 'p': {k: g[k] for k in ('1', 'X', '2', 'o2_5', 'gg')}})
    picks = SB.day_picks(boards)
    # dettagli della scheda con le stesse funzioni del server: medie, formazioni, volti, 3 giocate, arbitro
    import run_soccer as RS
    by_team = {}
    for m in hist:
        for s in ('home', 'away'):
            by_team.setdefault(m[s]['id'], []).append(m)
    photos = {'205653': PHOTO, '275444': PHOTO}
    fd = {'ita.1': [{'utcDate': fx[0]['date'].replace('Z', ':00Z'), 'status': 'TIMED', 'homeTeam': {'name': 'Genoa CFC', 'shortName': 'Genoa', 'tla': 'GEN'},
                     'awayTeam': {'name': 'Torino FC', 'shortName': 'Torino', 'tla': 'TOR'}, 'referees': [{'id': 77, 'name': 'Daniele Chiffi', 'type': 'REFEREE', 'nationality': 'Italy'}]}]}
    by_id = {f['id']: docs[f'sports/soccer/days/{date}/matches/{f["id"]}'] for f in fx}
    # un titolare dell'ultima partita fuori dai probabili (come chi rientra da un infortunio): finisce tra gli "altri titolari"
    b0 = by_id[fx[0]['id']]
    OTHER['id'] = next(x for x in reversed(b0['players']['home']) if x['role'] != 'POR')['id']
    b0['players']['home'] = [x for x in b0['players']['home'] if x['id'] != OTHER['id']]
    RS.enrich_boards([(fx, by_id)], hist, {'ita.1': hist}, by_team, {}, '2026-12-08T12:00Z', lambda pids, league_of: photos, fd,
                     {'77': {'name': 'Daniele Chiffi', 'n': 14, 'fo': 26.4, 'yc': 4.9, 'rc': 0.21, 'lg': {'ita.1': 14}},
                      '78': {'name': 'Marco Guida', 'n': 11, 'fo': 22.8, 'yc': 3.6, 'rc': 0.09, 'lg': {'ita.1': 11}}}, rates)
    # formazione ufficiale (come la scrive il giro live): un probabile titolare finisce in panchina
    import live_soccer as LSO
    off = LSO.official_lineups(load('summary_ita1_401875017.json'))
    BENCH['id'] = [x['id'] for x in b0['players']['home'] if x['role'] != 'POR'][1]
    off['home']['xi'] = [x if x['id'] != BENCH['id'] else {'id': '999001', 'n': 'Giovane Esordiente', 'pos': x['pos'], 'no': '44', 'fp': x['fp']} for x in off['home']['xi']]
    b0['official'] = off
    # selezioni per le schedine: orari spostati a domani pomeriggio (dentro la finestra dei test)
    pool = []
    for i, (f, b) in enumerate(boards):
        if f['state'] == 'pre' and f['id'] != fx[1]['id']:
            for x in SB.slip_pool(f, b, 'Serie A'):
                pool.append({**x, 'start': f'2026-12-09T{13 + i:02d}:00Z'})
    docs[f'sports/soccer/days/{date}'] = {'date': date, 'picks': picks, 'pool': pool, 'leagues': [{'slug': 'ita.1', 'name': 'Serie A', 'area': 'Italia', 'matches': summ}],
                                          'withdrawn': [{'label': 'Panchinaro almeno 1 tiro', 'home': 'Genoa', 'away': 'Torino', 'withdrawn': 'non titolare'}]}
    docs['sports/soccer/meta/verification'] = {'30': {'total': {'n': 10, 'won': 7, 'rate': 0.7, 'expected': 0.71},
                                                      'byKind': {'player': {'n': 6, 'won': 4, 'rate': 0.6667}, 'stat_sot': {'n': 4, 'won': 3, 'rate': 0.75}}},
                                               'days': [{'date': '2026-12-07', 'picks': [{'label': 'Rossi almeno 1 tiro in porta', 'home': 'Genoa', 'away': 'Torino', 'result': 'won', 'actual': 2},
                                                                                         {'label': 'Bianchi almeno 1 tiro', 'home': 'Genoa', 'away': 'Torino', 'result': 'withdrawn', 'actual': None}]}]}
    live = copy.deepcopy(load('scoreboard_ita1_20261213.json'))
    ev = [e for e in live['events'] if e['id'] == fx[1]['id']][0]
    c = ev['competitions'][0]
    c['status']['type'] = {'name': 'STATUS_SECOND_HALF', 'state': 'in', 'completed': False, 'shortDetail': "63'"}
    for t in c['competitors']:
        t['score'] = '2' if t['homeAway'] == 'home' else '1'
    live['events'] = [ev]
    return docs, fx, picks, live
