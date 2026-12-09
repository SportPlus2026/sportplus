"""Calcio: lettura delle partite ESPN su dati reali (Serie A, 6 dicembre 2026)."""
import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from soccer import parse as SP

F = os.path.join(os.path.dirname(__file__), 'fixtures', 'soccer')
load = lambda n: json.load(open(os.path.join(F, n)))
C = SP.PCOLS


class TestSoccerParse(unittest.TestCase):
    def setUp(self):
        self.gt = SP.compact_match(load('summary_ita1_401875017.json'), 'ita.1')   # Genoa-Torino 2-2
        self.la = SP.compact_match(load('summary_ita1_401875029.json'), 'ita.1')   # Lazio-Atalanta 2-2

    def test_result_and_halftime(self):
        self.assertEqual((self.gt['home']['abbr'], self.gt['away']['abbr'], self.gt['score'], self.gt['ht']), ('GEN', 'TOR', [2, 2], [1, 1]))
        self.assertEqual((self.la['score'], self.la['ht']), ([2, 2], [1, 2]))

    def test_player_totals_match_team_totals(self):
        for m in (self.gt, self.la):
            for side in ('home', 'away'):
                ps = [dict(zip(C, p)) for p in m['players'] if p[2] == side]
                tot = lambda k: sum(p[k] or 0 for p in ps)
                st = m['stats'][side]
                self.assertEqual(tot('g') + sum((p['og'] or 0) for p in (dict(zip(C, x)) for x in m['players'] if x[2] != side)), m['score'][0 if side == 'home' else 1])
                for k in ('sh', 'sot', 'yc', 'rc', 'fo'):
                    self.assertEqual(tot(k), st[k], (m['id'], side, k))
                self.assertEqual(sum(1 for p in ps if p['start']), 11)

    def test_minutes(self):
        p = {x[1]: dict(zip(C, x)) for x in self.gt['players']}
        self.assertEqual((p['Djibril Sow']['min_in'], p['Djibril Sow']['min_out']), (0, 72))      # titolare sostituito
        self.assertEqual((p['Samuel Wiafe']['min_in'], p['Samuel Wiafe']['min_out']), (72, 90))   # entrato
        self.assertEqual((p['Rafik Belghali']['min_in'], p['Rafik Belghali']['min_out']), (45, 77))  # entrato e uscito
        q = {x[1]: dict(zip(C, x)) for x in self.la['players']}
        self.assertEqual((q['Fisayo Dele-Bashiru']['min_out'], q['Fisayo Dele-Bashiru']['rc']), (74, 1))  # espulso
        self.assertTrue(all(0 <= x[5] < x[6] <= 90 for x in self.gt['players']))

    def test_goals_timeline(self):
        self.assertEqual([g[:3] for g in self.gt['goals']], [[13, 1, 'away'], [35, 1, 'home'], [61, 2, 'home'], [89, 2, 'away']])
        self.assertEqual(self.la['goals'][0][5], 'pen')
        # i gol del primo tempo coincidono con il parziale
        for m in (self.gt, self.la):
            h1 = [g for g in m['goals'] if g[1] == 1]
            self.assertEqual([sum(1 for g in h1 if g[2] == 'home'), sum(1 for g in h1 if g[2] == 'away')], m['ht'])

    def test_odds(self):
        o = self.gt['odds']
        self.assertEqual((o['home'], o['draw'], o['away']), (2.25, 2.95, 3.4))
        self.assertEqual((o['totalLine'], o['over'], o['under']), (2.5, 2.35, 1.5882))
        self.assertLess(abs(1 / o['home'] + 1 / o['draw'] + 1 / o['away'] - 1.07), 0.03)   # margine del bookmaker plausibile

    def test_scoreboard_upcoming_with_odds(self):
        gs = SP.parse_scoreboard(load('scoreboard_ita1_20261213.json'), 'ita.1')
        self.assertTrue(gs and all(g['state'] == 'pre' for g in gs))
        self.assertTrue(any((g['odds'] or {}).get('home') for g in gs))
        ucl = SP.parse_scoreboard(load('scoreboard_ucl_20261209.json'), 'uefa.champions')
        self.assertEqual(len(ucl), 9)

    def test_incomplete_match_is_skipped(self):
        sm = load('summary_ita1_401875017.json')
        sm['header']['competitions'][0]['status']['type']['completed'] = False
        self.assertIsNone(SP.compact_match(sm, 'ita.1'))
        sm = load('summary_ita1_401875017.json')
        sm['boxscore']['teams'][0]['statistics'] = []
        m = SP.compact_match(sm, 'ita.1')
        self.assertIsNone(m['stats']); self.assertEqual(m['score'], [2, 2])   # resta per i mercati dei gol

    def test_odds_list_with_empty_entries(self):
        sb = load('scoreboard_ita1_20261213.json')
        sb['events'][0]['competitions'][0]['odds'] = [None] + (sb['events'][0]['competitions'][0].get('odds') or [])
        self.assertTrue(SP.parse_scoreboard(sb, 'ita.1')[0]['odds']['home'])
        sm = load('summary_ita1_401875017.json'); sm['pickcenter'] = [None] + sm['pickcenter']
        self.assertEqual(SP.compact_match(sm, 'ita.1')['odds']['home'], 2.25)

    def test_minute(self):
        self.assertEqual([SP.minute(x) for x in ("72'", "90'+3'", "45'+1'", '', None)], [72, 90, 45, None, None])


if __name__ == '__main__':
    unittest.main()


class TestClean(unittest.TestCase):
    def test_zero_team_stats_rebuilt_from_players(self):
        m = SP.compact_match(load('summary_ita1_401875017.json'), 'ita.1')
        good = {s: dict(v) for s, v in m['stats'].items()}
        broken = dict(m, stats={s: {k: 0.0 for k in v} for s, v in m['stats'].items()})
        c = SP.clean(broken)
        self.assertEqual(c['statsFrom'], 'giocatori')
        for side in ('home', 'away'):
            for k in ('sh', 'sot', 'fo', 'yc', 'rc'):
                self.assertEqual(c['stats'][side][k], good[side][k], (side, k))
            self.assertIsNone(c['stats'][side]['cor'])       # gli angoli non si possono ricostruire
        no_players = dict(broken, players=[])
        self.assertIsNone(SP.clean(no_players)['stats'])
        self.assertIs(SP.clean(m), m)                           # dati buoni: invariati
