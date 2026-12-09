"""Dati di calcio per i test nel browser: tabelloni veri calcolati con i moduli del server
sulle partite di Serie A del campione (quote reali del 13 dicembre)."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'pipeline'))
from soccer import parse as SP, model as SM, stats_model as ST, players_model as PM, board as SB
from soccer.leagues import LEAGUES, AREA

F = os.path.join(os.path.dirname(__file__), '..', 'fixtures', 'soccer')
load = lambda n: json.load(open(os.path.join(F, n)))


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
    docs, boards, summ = {}, [], []
    for f in fx:
        b = {'goals': SB.goal_board(f, r), 'stats': SB.stats_board(f, sr), 'players': SB.players_board(f, rates, hist), 'modelScope': 'ita.1'}
        docs[f'sports/soccer/days/{date}/matches/{f["id"]}'] = {'fixture': f, 'leagueName': 'Serie A', **b}
        boards.append((f, b))
        g = b['goals']['ft']
        summ.append({'id': f['id'], 'league': 'ita.1', 'date': f['date'], 'state': f['state'], 'status': f['status'], 'detail': f['detail'],
                     'home': f['home'], 'away': f['away'], 'src': b['goals']['src'], 'p': {k: g[k] for k in ('1', 'X', '2', 'o2_5', 'gg')}})
    picks = SB.day_picks(boards)
    docs[f'sports/soccer/days/{date}'] = {'date': date, 'picks': picks, 'leagues': [{'slug': 'ita.1', 'name': 'Serie A', 'area': 'Italia', 'matches': summ}]}
    docs['sports/soccer/meta/verification'] = {'30': {'total': {'n': 10, 'won': 7, 'rate': 0.7, 'expected': 0.71},
                                                      'byKind': {'player': {'n': 6, 'won': 4, 'rate': 0.6667}, 'stat_sot': {'n': 4, 'won': 3, 'rate': 0.75}}},
                                               'days': [{'date': '2026-12-07', 'picks': [{'label': 'Rossi almeno 1 tiro in porta', 'home': 'Genoa', 'away': 'Torino', 'result': 'won', 'actual': 2}]}]}
    return docs, fx, picks
