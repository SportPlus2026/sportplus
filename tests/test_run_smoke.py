"""Prova completa del lavoro giornaliero senza rete: le richieste a ESPN
ricevono i file del campione reale. Controlla che tutto il percorso funzioni
e che i risultati siano coerenti."""
import json, os, sys, tempfile, unittest, datetime as dt
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
import run_nba as R

F = os.path.join(os.path.dirname(__file__), 'fixtures', 'nba')
L = lambda n: json.load(open(os.path.join(F, n + '.json')))

def fake_get(url, tries=1):
    if '/scoreboard' in url:
        return L('scoreboard') if '20261208' in url else {'events': []}
    if '/injuries' in url:
        return L('injuries')
    if 'propBets' in url:
        return {'items': L('propbets')['items'], 'pageCount': 1}
    if '/roster' in url:
        g = L('gamelog')
        return {'athletes': [{'id': '4251', 'fullName': 'Giocatore A', 'position': {'abbreviation': 'G'}},
                             {'id': '3078576', 'fullName': 'Giocatore B', 'position': {'abbreviation': 'F'}}]}
    if '/gamelog' in url:
        g = L('gamelog')
        g['filters'] = [{'name': 'season', 'options': [{'value': '2027'}, {'value': '2026'}]}]
        return g
    if '/summary' in url:
        return L('summary_final')
    return None

class TestGiro(unittest.TestCase):
    def test_giro_completo(self):
        R.get = fake_get
        with tempfile.TemporaryDirectory() as d:
            store = R.Store(d)
            arch = [R.S.compact_game(L('summary_final'), '1', '2026-12-07')]
            games, inj = R.build_day(store, dt.date(2026, 12, 8), arch)
            self.assertEqual(len(games), 2)  # due partite nel campione del 8 dicembre
            players = games[0]['players']
            self.assertEqual(len(players), 4)  # 2 per squadra (roster finto)
            for p in players:
                self.assertTrue(p['markets'])
                for mk, m in p['markets'].items():
                    self.assertTrue(0.01 <= m['p'] <= 0.99, (mk, m['p']))
                    self.assertEqual(m['minOdds'], R.B.M.min_odds(m['p']))
                    self.assertGreater(m['sd'], 0)
                    for k, v in m['rates'].items():
                        self.assertTrue(v is None or 0 <= v <= 1)
                    if m['lineSource'] == 'dk':
                        self.assertIsNotNone(m['ev'])
                self.assertLessEqual(sum(1 for m in p['markets'].values() if m['star']), 1)
                self.assertTrue(all(len(r) == 19 for r in p['log']))
            # le linee DraftKings del campione arrivano al giocatore giusto
            a = next(p for p in players if p['id'] == '4251')
            self.assertEqual(a['markets']['pts']['lineSource'], 'dk')
            self.assertEqual(a['markets']['pts']['line'], 18.5)
            # mercati di squadra: prezzi DraftKings del tabellone, probabilità senza margine
            tm = games[0]['game']['team']
            self.assertIn('home', tm['proj'])
            for k in ('ml', 'spread', 'total'):
                self.assertAlmostEqual(sum(tm[k]['p']), 1, places=3)
            self.assertEqual(tm['spread']['line'], games[0]['game']['odds']['spreadLine'])
            day = R.summarize(dt.date(2026, 12, 8), games, inj)
            self.assertEqual(day['date'], '2026-12-08')
            json.dumps(day); json.dumps(games)  # tutto serializzabile
            # dimensione documento partita sotto il limite di Firestore (1 MB)
            self.assertLess(len(json.dumps(games[0]).encode()), 900_000)

if __name__ == '__main__':
    unittest.main()
