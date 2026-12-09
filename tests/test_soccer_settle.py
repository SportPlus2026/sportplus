"""Calcio: chiusura delle selezioni su una partita vera (Genoa-Torino 2-2, primo tempo 1-1)."""
import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from soccer import parse as SP, settle as SS
from sportplus import bets as B

F = os.path.join(os.path.dirname(__file__), 'fixtures', 'soccer')
M = SP.compact_match(json.load(open(os.path.join(F, 'summary_ita1_401875017.json'))), 'ita.1')
leg = lambda **k: dict({'sport': 'soccer', 'gameId': M['id']}, **k)


class TestSettle(unittest.TestCase):
    def test_goals(self):
        cases = [(('1', 'yes'), 'lost'), (('X', 'yes'), 'won'), (('1X', 'yes'), 'won'), (('12', 'yes'), 'lost'),
                 (('gg', 'yes'), 'won'), (('gg', 'no'), 'lost'), (('o3.5', 'yes'), 'won'), (('o3.5', 'no'), 'lost'),
                 (('o4.5', 'yes'), 'lost'), (('h_o1.5', 'yes'), 'won'), (('a_o2.5', 'yes'), 'lost')]
        for (k, sd), exp in cases:
            self.assertEqual(SS.settle(leg(kind='goals', key=k, side=sd), M)[0], exp, (k, sd))
        self.assertEqual(SS.settle(leg(kind='goals', key='o4', side='yes', line=4), M)[0], 'void')     # linea intera = 4 gol
        self.assertEqual(SS.settle(leg(kind='goals_ht', key='X', side='yes'), M)[0], 'won')
        self.assertEqual(SS.settle(leg(kind='goals_ht', key='o1.5', side='yes'), M)[0], 'won')

    def test_stats(self):     # angoli 5+2, gialli 1+3, tiri in porta 3+4
        self.assertEqual(SS.settle(leg(kind='stat', key='cor', side='over', line=6.5), M), ('won', 7.0))
        self.assertEqual(SS.settle(leg(kind='stat', key='cor', side='under', line=6.5), M)[0], 'lost')
        self.assertEqual(SS.settle(leg(kind='stat', key='yc', side='over', line=3.5, scope='away'), M)[0], 'lost')
        self.assertEqual(SS.settle(leg(kind='stat', key='sot', side='over', line=7, scope='total'), M)[0], 'void')
        no = dict(M, stats=None)
        self.assertEqual(SS.settle(leg(kind='stat', key='cor', side='over', line=6.5), no)[0], 'void')

    def test_players(self):
        tra = '257058'   # Hamed Traoré: 1 gol, 2 tiri, 1 in porta
        self.assertEqual(SS.settle(leg(kind='player', key='g', side='over', line=1, playerId=tra), M), ('won', 1.0))
        self.assertEqual(SS.settle(leg(kind='player', key='sh', side='over', line=3, playerId=tra), M)[0], 'lost')
        self.assertEqual(SS.settle(leg(kind='player', key='sot', side='over', line=1, playerId=tra), M)[0], 'won')
        self.assertEqual(SS.settle(leg(kind='player', key='g', side='over', line=1, playerId='999'), M)[0], 'void')   # non ha giocato

    def test_not_in_archive_yet(self):
        self.assertEqual(SS.settle(leg(kind='goals', key='1', side='yes'), None), (None, None))

    def test_through_bet_settlement(self):
        bet = {'kind': 'multi', 'status': 'open', 'stake': 10, 'odds': 4.0,
               'legs': [leg(kind='goals', key='gg', side='yes', odds=2.0), leg(kind='player', key='g', side='over', line=1, playerId='999', odds=2.0)]}
        upd = B.settle_bet(bet, {M['id']: M})
        self.assertEqual((upd['status'], upd['payout'], upd['oddsSettled']), ('won', 20.0, 2.0))   # giocatore assente: selezione annullata
        self.assertEqual([l['result'] for l in upd['legs']], ['won', 'void'])
        self.assertEqual(upd['legs'][0]['actual'], 1)


if __name__ == '__main__':
    unittest.main()
