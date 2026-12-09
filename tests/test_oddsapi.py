"""Quote gratuite (The Odds API): budget del mese, una richiesta al giorno per torneo, abbinamento delle partite,
probabilità senza margine, uso nel calcio e nel tennis. Risposte nel formato della documentazione ufficiale."""
import datetime as dt, io, json, os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
import oddsapi as OA, run_nba as R
from tennis import model as TM


class FakeResp:
    def __init__(self, body, remaining, last, used=0):
        self.body = json.dumps(body).encode()
        self.headers = {'x-requests-remaining': str(remaining), 'x-requests-last': str(last), 'x-requests-used': str(used)}
    def read(self):
        return self.body


def ev(home, away, t, books):
    return {'id': home + away, 'sport_key': 'k', 'commence_time': t, 'home_team': home, 'away_team': away,
            'bookmakers': [{'key': k, 'title': k.title(), 'markets': ms} for k, ms in books.items()]}

H2H = lambda a, pa, b, pb, draw=None: {'key': 'h2h', 'outcomes': [{'name': a, 'price': pa}, {'name': b, 'price': pb}] + ([{'name': 'Draw', 'price': draw}] if draw else [])}
TOT = lambda line, po, pu: {'key': 'totals', 'outcomes': [{'name': 'Over', 'price': po, 'point': line}, {'name': 'Under', 'price': pu, 'point': line}]}


class Budget(unittest.TestCase):
    def test_allowance(self):
        d = dt.date(2026, 12, 9)                         # 23 giorni a fine mese
        self.assertEqual(OA.allowance({}, d), 21)        # 500 / 23
        self.assertEqual(OA.allowance({'month': '2026-12', 'remaining': 230, 'spent': {'2026-12-09': 4}}, d), 6)   # (230+4)/23 = 10, meno 4
        self.assertEqual(OA.allowance({'month': '2026-12', 'remaining': 0}, d), 0)
        self.assertEqual(OA.allowance({'month': '2026-11', 'remaining': 3}, dt.date(2026, 12, 1)), 16)          # mese nuovo: 500 / 31

    def test_client_caches_and_counts(self):
        tmp = tempfile.mkdtemp()
        try:
            store, calls = R.Store(tmp), []
            def opener(url):
                calls.append(url)
                if '/sports?' in url:
                    return FakeResp([{'key': 'tennis_atp_x', 'active': True}, {'key': 'soccer_italy_serie_a', 'active': True}], 300, 0)
                return FakeResp([], 300 - len(calls), 1)
            c = OA.Client('KEY', store, dt.date(2026, 12, 9), opener)
            c.sports(); c.sports()
            c.odds('tennis_atp_x', 'h2h'); c.odds('tennis_atp_x', 'h2h')
            self.assertEqual(len(calls), 2)                                      # una volta al giorno ciascuna
            self.assertIn('regions=eu', calls[1]); self.assertIn('oddsFormat=decimal', calls[1]); self.assertIn('apiKey=KEY', calls[1])
            st = store.read('odds', 'state.json')
            self.assertEqual((st['month'], st['remaining'], st['spent']), ('2026-12', 298, {'2026-12-09': 1}))
            c.state['remaining'] = 0
            self.assertIsNone(c.odds('soccer_italy_serie_a', 'h2h,totals'))      # budget finito: nessuna richiesta
            self.assertEqual(len(calls), 2)
        finally:
            shutil.rmtree(tmp)


class Matching(unittest.TestCase):
    def test_names(self):
        self.assertGreaterEqual(OA.name_score('Internazionale', 'Inter Milan'), 1)
        self.assertGreaterEqual(OA.name_score('AC Milan', 'AC Milan'), 1)
        self.assertGreaterEqual(OA.name_score('Atlético Madrid', 'Atletico Madrid'), 1)
        self.assertEqual(OA.name_score('Napoli', 'AC Milan'), 0)

    def test_tennis(self):
        fx = {'d': '2026-12-10T10:00Z', 'a': {'n': 'Jannik Sinner'}, 'b': {'n': 'Carlos Alcaraz'}}
        e = ev('Carlos Alcaraz', 'Jannik Sinner', '2026-12-10T12:30:00Z',
               {'pinnacle': [H2H('Carlos Alcaraz', 2.10, 'Jannik Sinner', 1.80)], 'unibet': [H2H('Carlos Alcaraz', 2.20, 'Jannik Sinner', 1.70)]})
        o = OA.tennis_odds(fx, [e])
        self.assertEqual(o['src'], 'Pinnacle')
        self.assertAlmostEqual(o['pA'], round((1 / 1.8) / (1 / 1.8 + 1 / 2.1), 4))   # Sinner è il giocatore a anche se nelle quote è il secondo
        self.assertEqual(o['a'], (1.8, 'Pinnacle')); self.assertEqual(o['b'], (2.2, 'Unibet'))   # miglior prezzo per ognuno
        self.assertIsNone(OA.tennis_odds({**fx, 'd': '2026-12-13T10:00Z'}, [e]))     # troppo lontana nel tempo
        self.assertIsNone(OA.tennis_odds({**fx, 'b': {'n': 'Daniil Medvedev'}}, [e]))
        # senza Pinnacle: media dei bookmaker
        e2 = ev('Jannik Sinner', 'Carlos Alcaraz', '2026-12-10T10:00:00Z', {'unibet': [H2H('Jannik Sinner', 1.7, 'Carlos Alcaraz', 2.2)]})
        self.assertEqual(OA.tennis_odds(fx, [e2])['src'], 'media dei bookmaker')

    def test_soccer_fill_and_board(self):
        from soccer import board as SB, model as SM
        fx = {'id': '1', 'league': 'ita.1', 'state': 'pre', 'date': '2026-12-12T19:45Z', 'odds': None,
              'home': {'id': 'h', 'name': 'Internazionale', 'short': 'Inter'}, 'away': {'id': 'a', 'name': 'Torino', 'short': 'Torino'}}
        e = ev('Inter Milan', 'Torino', '2026-12-12T19:45:00Z', {'pinnacle': [H2H('Inter Milan', 1.45, 'Torino', 7.5, 4.6), TOT(2.5, 1.85, 2.0)]})
        class C:
            today = dt.date(2026, 12, 12)
            class store:
                @staticmethod
                def read(*a, **k): return None
            def sports(self): return [{'key': 'soccer_italy_serie_a', 'active': True}]
            def left_today(self): return 10
            def odds(self, key, markets): return [e]
        self.assertEqual(OA.fill_soccer(C(), [fx], {'2026-12-12'}), 1)
        self.assertEqual(fx['odds'], {'home': 1.45, 'draw': 4.6, 'away': 7.5, 'book': 'Pinnacle', 'totalLine': 2.5, 'over': 1.85, 'under': 2.0})
        g = SB.goal_board(fx, SM.GoalRatings())
        self.assertEqual(g['src'], 'mercato'); self.assertEqual(g['odds']['book'], 'Pinnacle')
        nv = SM.no_vig3(1.45, 4.6, 7.5)
        self.assertAlmostEqual(g['ft']['1'], round(nv[0], 4))


class TennisFormat(unittest.TestCase):
    def test_bo5_conversion(self):
        p3 = TM.p3_for(0.75, 'M', 'hard', 5)
        self.assertLess(p3, 0.75)                                            # al meglio dei 5 la stessa forza vale di più
        self.assertAlmostEqual(TM.table('M', 'hard', 5).markets(p3)['win'], 0.75, 3)
        self.assertEqual(TM.p3_for(0.6, 'W', 'clay', 3), 0.6)


if __name__ == '__main__':
    unittest.main()
