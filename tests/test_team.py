import json, math, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from sportplus import team as T

class TestTeam(unittest.TestCase):
    def test_cover_and_total_probabilities(self):
        # scarto atteso 0, linea 0: metà e metà con rimborso sullo 0
        w, push = T.p_cover(0, 0, 13)
        self.assertAlmostEqual(w, (1 - push) / 2, places=9); self.assertGreater(push, 0.02)
        # simmetria: casa -3.5 con scarto atteso +3.5 → 50%
        w, push = T.p_cover(3.5, -3.5, 13); self.assertAlmostEqual(w, 0.5, places=9); self.assertEqual(push, 0)
        # più punti di scarto attesi → più probabile coprire
        self.assertGreater(T.p_cover(6, -3.5, 13)[0], T.p_cover(3, -3.5, 13)[0])
        o, push = T.p_over_total(220, 220.5, 18); self.assertLess(o, 0.5)
        o, push = T.p_over_total(220, 220, 18); self.assertAlmostEqual(o, (1 - push) / 2, places=9)
        self.assertAlmostEqual(T.p_home_win(0, 13), 0.5)

    def test_no_vig_blend_min_odds(self):
        self.assertAlmostEqual(T.no_vig(1.9091, 1.9091), 0.5)
        self.assertAlmostEqual(T.blend(0.6, 0.5, 0.3), 0.53)
        self.assertEqual(T.blend(0.6, None, 0.3), 0.6)
        self.assertEqual(T.min_odds(0.5), 2.0); self.assertEqual(T.min_odds(0.6), 1.67)

    def test_ratings_learn_from_games(self):
        r = T.Ratings({'k': 0.001, 'decay': 1.0, 'hca': 0, 'b2b': 0})
        for i in range(10):   # A segna 120 e subisce 100 in 100 possessi; B il contrario
            r.add({'teams': {'A': {'pts': 120, 'poss': 100, 'opp': 'B'}, 'B': {'pts': 100, 'poss': 100, 'opp': 'A'}}})
        oa, da, pa = r.team('A'); self.assertAlmostEqual(oa, 120, places=1); self.assertAlmostEqual(da, 100, places=1); self.assertAlmostEqual(pa, 100, places=1)
        h, a = r.predict('A', 'B')
        self.assertAlmostEqual(h, 120 * 120 / 110, places=0); self.assertGreater(h, a)
        r.P['hca'] = 3; h2, a2 = r.predict('A', 'B'); self.assertAlmostEqual((h2 - a2) - (h - a), 3, places=6)
        r.P['b2b'] = 2; h3, a3 = r.predict('A', 'B', b2b_home=True); self.assertAlmostEqual(h3, h2 - 2, places=6)

    def test_team_markets_consistent(self):
        r = T.Ratings()
        for i in range(5):
            r.add({'teams': {'1': {'pts': 115, 'poss': 99, 'opp': '2'}, '2': {'pts': 108, 'poss': 98, 'opp': '1'}}})
        odds = {'spreadLine': -3.5, 'spreadHomeOdds': 1.87, 'spreadAwayOdds': 1.95, 'totalLine': 221.5, 'overOdds': 1.90, 'underOdds': 1.92,
                'mlHome': 1.62, 'mlAway': 2.36}
        m = T.team_markets(r, '1', '2', odds)
        for k in ('ml', 'spread', 'total'):
            self.assertAlmostEqual(sum(m[k]['p']), 1, places=3)
            self.assertTrue(all(0 < p < 1 for p in m[k]['p']))
            self.assertEqual(m[k]['minOdds'][0], math.floor(100 / m[k]['p'][0] + 0.5) / 100)
        self.assertEqual(m['spread']['line'], -3.5); self.assertEqual(m['total']['line'], 221.5)
        # senza prezzi: solo vincente dal modello, niente handicap e totale
        m2 = T.team_markets(r, '1', '2', None)
        self.assertNotIn('spread', m2); self.assertEqual(m2['ml']['p'][0], m2['ml']['pModel'])

class TestMarketBoard(unittest.TestCase):
    def test_market_mean_reproduces_price(self):
        for line, p, kind, sd in [(-3.5, 0.52, 'spread', 14.56), (5.5, 0.47, 'spread', 14.56), (221.5, 0.505, 'total', 18.91)]:
            mu = T.market_mean(line, p, sd, kind)
            back = T.p_cover(mu, line, sd)[0] if kind == 'spread' else T.p_over_total(mu, line, sd)[0]
            self.assertAlmostEqual(back, p, places=8)
        self.assertAlmostEqual(T.ninv(0.975), 1.959964, places=5)

    def test_board_uses_market_fair_prices(self):
        r = T.Ratings()
        odds = {'spreadLine': -3.5, 'spreadHomeOdds': 1.8696, 'spreadAwayOdds': 1.9524, 'totalLine': 232.5, 'overOdds': 1.9009,
                'underOdds': 1.9174, 'mlHome': 1.6211, 'mlAway': 2.36}
        b = T.team_board(r, '11', '14', odds)
        self.assertAlmostEqual(b['ml']['p'][0], round(T.no_vig(1.6211, 2.36), 4))
        self.assertAlmostEqual(sum(b['spread']['p']), 1, places=3)
        self.assertEqual(b['spread']['line'], -3.5); self.assertEqual(b['total']['line'], 232.5)
        self.assertIn('home', b['proj'])
        self.assertNotIn('spread', T.team_board(r, '11', '14', {'mlHome': 1.6, 'mlAway': 2.4}))

if __name__ == '__main__':
    unittest.main()
