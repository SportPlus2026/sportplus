"""Test della chiusura automatica delle giocate."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from sportplus import bets as B, season as S

def game(gid, **players):
    return {'id': gid, 'players': [{'id': pid, 'min': 30, **{k: 0.0 for k in S.STATS}, **st} for pid, st in players.items()]}

G = {'g1': game('g1', a={'pts': 25, 'reb': 5, 'ast': 4}, b={'pts': 10, 'reb': 10}), 'g2': game('g2', c={'pts': 24})}
leg = lambda pid, mk, line, side='over', gid='g1', odds=1.9: {'gameId': gid, 'playerId': pid, 'market': mk, 'line': line, 'side': side, 'odds': odds}

class TestSelezione(unittest.TestCase):
    def test_esiti(self):
        self.assertEqual(B.settle_leg(leg('a', 'pts', 24.5), G['g1']), 'won')
        self.assertEqual(B.settle_leg(leg('a', 'pts', 25.5), G['g1']), 'lost')
        self.assertEqual(B.settle_leg(leg('a', 'pts', 25.5, 'under'), G['g1']), 'won')
        self.assertEqual(B.settle_leg(leg('a', 'pts', 25), G['g1']), 'void')          # linea pareggiata
        self.assertEqual(B.settle_leg(leg('a', 'pra', 33.5), G['g1']), 'won')         # 25+5+4 = 34
        self.assertEqual(B.settle_leg(leg('z', 'pts', 10.5), G['g1']), 'void')        # non sceso in campo
        self.assertIsNone(B.settle_leg(leg('a', 'pts', 10.5), None))                  # partita non finita

class TestGiocata(unittest.TestCase):
    def bet(self, legs, odds=1.9, stake=10, **kw):
        return {'status': 'open', 'kind': 'single' if len(legs) == 1 else 'multi', 'stake': stake, 'odds': odds, 'legs': legs, **kw}

    def test_singola(self):
        self.assertEqual(B.settle_bet(self.bet([leg('a', 'pts', 24.5)]), G)['payout'], 19.0)
        self.assertEqual(B.settle_bet(self.bet([leg('a', 'pts', 30.5)]), G)['status'], 'lost')
        u = B.settle_bet(self.bet([leg('z', 'pts', 10.5)]), G)
        self.assertEqual((u['status'], u['payout']), ('void', 10))

    def test_multipla(self):
        # vinta + vinta: 10 × 3,61
        u = B.settle_bet(self.bet([leg('a', 'pts', 24.5), leg('c', 'pts', 20.5, gid='g2')], odds=3.61), G)
        self.assertEqual((u['status'], u['payout']), ('won', 36.1))
        # una persa: persa subito anche se l'altra partita non è finita
        u = B.settle_bet(self.bet([leg('a', 'pts', 30.5), leg('x', 'pts', 1.5, gid='g9')], odds=3.61), G)
        self.assertEqual(u['status'], 'lost')
        # una vinta e l'altra non finita: resta aperta, ma salva l'esito parziale
        u = B.settle_bet(self.bet([leg('a', 'pts', 24.5), leg('x', 'pts', 1.5, gid='g9')], odds=3.61), G)
        self.assertNotIn('status', u)
        self.assertEqual(u['legs'][0]['result'], 'won')
        # una rimborsata: esce dal conto, quota 3,61 / 1,9 = 1,9
        u = B.settle_bet(self.bet([leg('a', 'pts', 24.5), leg('z', 'pts', 1.5)], odds=3.61), G)
        self.assertEqual((u['status'], u['oddsSettled'], u['payout']), ('won', 1.9, 19.0))

    def test_non_tocca_riaperte_e_chiuse(self):
        self.assertIsNone(B.settle_bet(self.bet([leg('a', 'pts', 24.5)], manual=True), G))
        self.assertIsNone(B.settle_bet({**self.bet([leg('a', 'pts', 24.5)]), 'status': 'won'}, G))
        self.assertIsNone(B.settle_bet(self.bet([leg('a', 'pts', 24.5)], kind='fantasy'), G))
        self.assertIsNone(B.settle_bet(self.bet([leg('x', 'pts', 1.5, gid='g9')]), G))  # niente da fare

if __name__ == '__main__':
    unittest.main()
