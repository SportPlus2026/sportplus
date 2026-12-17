"""Linee senza DraftKings (probabilità calibrata) e giocate NBA sicure."""
import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from sportplus import model2 as M2
import run_nba as R

FX = os.path.join(os.path.dirname(__file__), 'fixtures', 'nba')


class TestCalibrata(unittest.TestCase):
    def test_tutti_i_mercati_dell_app(self):
        from sportplus.board import APP_MARKETS
        self.assertEqual(set(M2.CAL), set(APP_MARKETS))

    def test_scende_quando_la_linea_sale(self):
        ps = [M2.p_cal('pts', 20.0, 6.0, l, 0.5) for l in (10.5, 15.5, 19.5, 20.5, 25.5)]
        self.assertEqual(ps, sorted(ps, reverse=True))
        self.assertTrue(all(0.01 <= p <= 0.99 for p in ps))

    def test_quota_recente_conta(self):
        self.assertGreater(M2.p_cal('reb', 8.0, 4.0, 7.5, 0.8), M2.p_cal('reb', 8.0, 4.0, 7.5, 0.3))

    def test_mercato_sconosciuto(self):
        self.assertIsNone(M2.p_cal('xyz', 5, 2, 4.5, 0.5))


class TestSicure(unittest.TestCase):
    def test_linea_piu_alta_tra_90_e_95(self):
        vals = [22, 18, 25, 30, 19, 21, 24, 27, 20, 23] * 2
        s = M2.safe_line('pts', 23.0, 7.0, 22.5, vals)
        self.assertIsNotNone(s)
        self.assertTrue(M2.SAFE_P <= s['p'] <= M2.SAFE_MAX)
        h = lambda l: sum(v > l for v in vals[:20]) / 20
        self.assertLess(M2.p_cal('pts', 23.0, 7.0, s['line'] + 1, h(s['line'] + 1)), M2.SAFE_P)   # un punto sopra non basta

    def test_linea_minima(self):
        # tanti punti di fila: la linea al 90% sarebbe bassissima, ma sotto metà proiezione (o sotto 4,5) non si va
        vals = [20] * 20
        s = M2.safe_line('pts', 20.0, 9.0, 19.5, vals)
        self.assertTrue(s is None or s['line'] >= 10.0)
        self.assertIsNone(M2.safe_line('ast', 1.2, 1.0, 0.5, [2] * 20))       # stimata 0,5: sotto il minimo di 1,5, niente sicura
        self.assertEqual(M2.SAFE_MIN_LINE['pra'], 7.5)

    def test_solo_mercati_offerti(self):
        self.assertIsNone(M2.safe_line('fga', 15.0, 4.0, 14.5, [15] * 20))

    def test_scelta_del_giorno(self):
        games = [json.load(open(os.path.join(FX, f))) for f in ('board_game.json', 'board_game2.json')]
        safe = R.safe_picks(games)
        self.assertTrue(0 < len(safe) <= 10)
        self.assertEqual(len({x['playerId'] for x in safe}), len(safe))           # una per giocatore
        self.assertEqual([x['p'] for x in safe], sorted(x['p'] for x in safe))    # prima le quote più alte
        for x in safe:
            self.assertTrue(M2.SAFE_P <= x['p'] <= M2.SAFE_MAX)
            self.assertEqual(x['side'], 'over')
            self.assertIn(x['market'], M2.SAFE_MARKETS)
        mins = {p['id']: p['min'] for g in games for p in g['players']}
        self.assertTrue(all(mins[x['playerId']] >= R.SAFE_MIN for x in safe))            # solo chi gioca 24+ minuti
        # un giocatore in dubbio non entra mai
        g = json.loads(json.dumps(games[0]))
        for p in g['players']:
            p['status'] = 'Questionable'
        self.assertFalse(any(x['gameId'] == g['game']['id'] for x in R.safe_picks([g, games[1]], n=100)))

    def test_verifica_conta_le_sicure_a_parte(self):
        days = [{'date': '2026-12-14', 'picks': [{'market': 'pts', 'result': 'perso', 'p': 0.6}],
                 'safe': [{'market': 'reb', 'result': 'vinto', 'p': 0.9}, {'market': 'pts', 'result': 'vinto', 'p': 0.9}]}]
        v = R.summarize_verification(days)
        self.assertEqual(v['tutto']['total']['n'], 1)
        self.assertEqual(v['tutto']['safe'], {'n': 2, 'won': 2, 'rate': 1.0})
        self.assertEqual(len(v['days'][0]['safe']), 2)


if __name__ == '__main__':
    unittest.main()
