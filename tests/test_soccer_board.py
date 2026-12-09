"""Calcio: tabellone di una partita e consigliati (dati e modelli veri, partite simulate dove serve)."""
import json, math, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from soccer import parse as SP, model as SM, stats_model as ST, players_model as PM, board as SB, settle as SS

F = os.path.join(os.path.dirname(__file__), 'fixtures', 'soccer')
load = lambda n: json.load(open(os.path.join(F, n)))
M1 = SP.compact_match(load('summary_ita1_401875017.json'), 'ita.1')
M2 = SP.compact_match(load('summary_ita1_401875029.json'), 'ita.1')
FIX = SP.parse_scoreboard(load('scoreboard_ita1_20261213.json'), 'ita.1')


class TestBoard(unittest.TestCase):
    def setUp(self):
        self.r = SM.GoalRatings().fit([M1, M2], '2026-12-10T00:00Z')
        self.sr = ST.StatRatings({'prior_games': 1}).fit([M1, M2] * 20, '2026-12-10T00:00Z')

    def test_goals_from_market_when_odds(self):
        f = next(x for x in FIX if (x['odds'] or {}).get('home'))
        g = SB.goal_board(f, self.r)
        self.assertEqual(g['src'], 'mercato')
        nv = SM.no_vig3(f['odds']['home'], f['odds']['draw'], f['odds']['away'])
        self.assertAlmostEqual(g['ft']['1'], round(nv[0], 4)); self.assertAlmostEqual(g['ft']['X2'], round(nv[1] + nv[2], 4))
        self.assertAlmostEqual(g['ft']['1'] + g['ft']['X'] + g['ft']['2'], 1, places=3)
        self.assertTrue(all('.' not in k for k in g['ft']))            # nomi dei campi validi per il database
        if f['odds'].get('totalLine') == 2.5:
            self.assertAlmostEqual(g['ft']['o2_5'], round(SM.no_vig2(f['odds']['over'], f['odds']['under']), 4))
        self.assertTrue(g['ft']['o0_5'] > g['ft']['o1_5'] > g['ft']['o2_5'] > g['ft']['o3_5'])

    def test_goals_from_model_without_odds(self):
        f = dict(FIX[0], odds=None)
        g = SB.goal_board(f, self.r)
        self.assertEqual(g['src'], 'modello')
        lh, la = self.r.expected(f['home']['id'], f['away']['id'])
        self.assertAlmostEqual(g['lh'], round(lh, 4))
        self.assertAlmostEqual(g['ft']['1X'], round(g['ft']['1'] + g['ft']['X'], 4), places=3)

    def test_stats_board(self):
        b = SB.stats_board(FIX[0], self.sr)
        self.assertEqual(set(b), {'cor', 'yc', 'sh', 'sot', 'fo'})
        self.assertTrue(all(v['home'] > 0 and v['away'] > 0 for v in b.values()))

    def test_lineup_and_players(self):
        team = M1['home']['id']
        lu = SB.probable_lineup(team, [M1])
        self.assertEqual(len(lu), 11)                              # gli 11 titolari dell'unica partita
        rates = PM.PlayerRates(); rates.add(M1); rates.add(M2); rates.at('2026-12-10T00:00Z')
        f = {'home': M1['home'], 'away': M1['away']}
        pb = SB.players_board(f, rates, [M1])
        self.assertEqual(len(pb['home']), 11)
        p0 = pb['home'][0]
        self.assertEqual(set(p0['exp']), set(PM.PSTATS)); self.assertTrue(p0['mins'] > 0)

    def test_picks_rules(self):
        boards = []
        for i in range(6):
            f = dict(FIX[i % len(FIX)], id=f'm{i}', odds=None)
            b = {'goals': SB.goal_board(f, self.r), 'stats': SB.stats_board(f, self.sr),
                 'players': {'home': [{'id': 'p1', 'name': 'Uno', 'exp': {'sot': 1.4, 'sh': 3.0, 'fo': 1.5, 'g': .3, 'a': .2, 'yc': .2}}], 'away': []}}
            boards.append((f, b))
        picks = SB.day_picks(boards)
        self.assertTrue(picks)
        self.assertTrue(all(SB.PICK_BAND[0] <= p['p'] <= SB.PICK_BAND[1] for p in picks))
        per = {}
        for p in picks:
            per[p['matchId']] = per.get(p['matchId'], 0) + 1
            self.assertEqual(p['minOdds'], math.floor(100 / p['p'] + 0.5) / 100)
        self.assertTrue(max(per.values()) <= 2)
        self.assertLessEqual(sum(1 for p in picks if p['playerId'] == 'p1'), 1)   # un giocatore una volta sola
        self.assertFalse(any(p['kind'] == 'stat' and p['key'] == 'cor' for p in picks))   # angoli esclusi
        # i consigliati si chiudono con le stesse regole delle giocate (giocatore: "almeno n")
        pp = next(p for p in picks if p['kind'] == 'player')
        self.assertEqual(pp['side'], 'over')
        tra = {'sport': 'soccer', 'gameId': 'x', 'kind': 'player', 'key': 'sot', 'side': pp['side'], 'line': 1, 'playerId': '257058'}
        self.assertEqual(SS.settle(tra, M1)[0], 'won')     # Traoré: 1 tiro in porta
        p = picks[0]
        leg = {'sport': 'soccer', 'gameId': 'x', 'kind': p['kind'], 'key': p['key'], 'side': p['side'], 'line': p['line'], 'playerId': p['playerId']}
        self.assertIn(SS.settle(leg, M1)[0], ('won', 'lost', 'void'))

    def test_no_goal_picks_when_market_prices(self):
        f = next(x for x in FIX if (x['odds'] or {}).get('home'))
        b = {'goals': SB.goal_board(f, self.r), 'stats': {}, 'players': {}}
        self.assertFalse([c for c in SB.candidate_picks(f, b) if c[1] == 'goals'])


if __name__ == '__main__':
    unittest.main()
