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


class TestTeamBets(unittest.TestCase):
    G = {'id': 'g', 'home': 'H', 'teams': {'H': {'pts': 110, 'opp': 'A'}, 'A': {'pts': 104, 'opp': 'H'}}, 'players': []}

    def leg(self, market, side, line=None):
        return {'gameId': 'g', 'team': True, 'market': market, 'side': side, 'line': line, 'odds': 1.9}

    def test_moneyline(self):
        self.assertEqual(B.settle_leg(self.leg('ml', 'home'), self.G), 'won')
        self.assertEqual(B.settle_leg(self.leg('ml', 'away'), self.G), 'lost')

    def test_spread(self):   # casa vince di 6
        self.assertEqual(B.settle_leg(self.leg('spread', 'home', -5.5), self.G), 'won')
        self.assertEqual(B.settle_leg(self.leg('spread', 'home', -6.5), self.G), 'lost')
        self.assertEqual(B.settle_leg(self.leg('spread', 'home', -6), self.G), 'void')
        self.assertEqual(B.settle_leg(self.leg('spread', 'away', 6.5), self.G), 'won')
        self.assertEqual(B.settle_leg(self.leg('spread', 'away', 5.5), self.G), 'lost')
        self.assertEqual(B.settle_leg(self.leg('spread', 'away', 6), self.G), 'void')

    def test_total(self):    # 214
        self.assertEqual(B.settle_leg(self.leg('total', 'over', 213.5), self.G), 'won')
        self.assertEqual(B.settle_leg(self.leg('total', 'under', 213.5), self.G), 'lost')
        self.assertEqual(B.settle_leg(self.leg('total', 'under', 214.5), self.G), 'won')
        self.assertEqual(B.settle_leg(self.leg('total', 'over', 214), self.G), 'void')

    def test_player_leg_with_team_abbr_is_not_team_market(self):
        g = {'id': 'g', 'home': 'H', 'teams': self.G['teams'], 'players': [{'id': 'p1', 'pts': 20, 'reb': 5, 'ast': 3}]}
        leg = {'gameId': 'g', 'playerId': 'p1', 'team': 'SA', 'market': 'pts', 'side': 'over', 'line': 19.5}
        self.assertEqual(B.settle_leg(leg, g), 'won')

    def test_missing_home_waits(self):
        g = dict(self.G); g.pop('home')
        self.assertIsNone(B.settle_leg(self.leg('ml', 'home'), g))

    def test_bet_with_team_and_player_legs(self):
        bet = {'kind': 'multi', 'status': 'open', 'stake': 10, 'odds': 3.61, 'legs': [self.leg('spread', 'home', -5.5), self.leg('total', 'over', 213.5)]}
        upd = B.settle_bet(bet, {'g': self.G})
        self.assertEqual(upd['status'], 'won'); self.assertEqual(upd['payout'], 36.1)
        self.assertEqual([l['actual'] for l in upd['legs']], [6, 214])
