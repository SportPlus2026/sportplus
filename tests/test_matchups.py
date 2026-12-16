"""Ritmo (possessi), cosa concede ogni squadra ai ruoli, matchup migliori, stesso ruolo per tutta la stagione."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from sportplus import board as B, season as S


def game(gid, date, a, b, home, players, poss=(100.0, 100.0)):
    t = {a: {'pts': 100, 'fga': 80, 'oreb': 10, 'tov': 12, 'fta': 20, 'poss': poss[0], 'opp': b},
         b: {'pts': 100, 'fga': 80, 'oreb': 10, 'tov': 12, 'fta': 20, 'poss': poss[1], 'opp': a}}
    return {'id': gid, 'date': date, 'teams': t, 'home': home, 'players': players}


def pl(pid, team, role, **k):
    base = {k2: 0.0 for k2 in S.STATS}
    base.update(k)
    return {'id': pid, 'name': f'P{pid}', 'team': team, 'role': role, 'min': k.get('min', 30), **base}


class TestRitmo(unittest.TestCase):
    def setUp(self):
        self.games = [game('g1', '2026-11-01', '1', '2', '1', [pl('a', '1', 'C', pts=30, reb=10, ast=3, tpm=2), pl('b', '2', 'C', pts=10, reb=5)], (110, 110)),
                      game('g2', '2026-11-02', '1', '3', '3', [pl('a', '1', 'C', pts=20, reb=8), pl('c', '3', 'G', pts=25)], (104, 104)),
                      game('g3', '2026-11-03', '2', '3', '2', [pl('b', '2', 'C', pts=12, reb=6), pl('c', '3', 'G', pts=15)], (94, 94))]
        self.tables = S.team_tables(self.games)
        self.dvp = S.dvp_table(self.games)

    def test_possessi_e_posizione(self):
        pi = B.pace_info(self.tables, '1', '2')
        self.assertEqual(pi['home'], {'pace': 107.0, 'rank': 1})      # (110+104)/2: la più veloce
        self.assertEqual(pi['away']['pace'], 102.0)
        self.assertEqual(pi['expected'], 104.5)
        self.assertEqual(pi['away']['rank'], 16)                        # su 3 squadre: in mezzo, riportata su scala 1–30
        self.assertIsNone(B.pace_info(self.tables, '1', '99'))

    def test_concede_ai_ruoli(self):
        d = B.role_defense(self.dvp, self.tables, '2')
        self.assertEqual(set(d), {'G', 'F', 'C'})
        self.assertEqual(set(d['C']), {'pts', 'reb', 'ast', 'tpm'})
        self.assertGreater(d['C']['pts']['v'], 0)
        # per 100 possessi: 3 concede ai centri 32 su 198 (il più alto), 2 30 su 204, 1 10 su 110 (il più basso)
        self.assertEqual(B.role_defense(self.dvp, self.tables, '3')['C']['pts']['rank'], 30)
        self.assertEqual(B.role_defense(self.dvp, self.tables, '1')['C']['pts']['rank'], 1)
        self.assertEqual(d['C']['pts']['rank'], 16)
        self.assertIsNone(B.role_defense(self.dvp, self.tables, '99'))

    def test_matchup_migliori(self):
        def p(pid, mins, mk, rank, diff, avg, status='Active'):
            return {'id': pid, 'name': pid, 'team': 'DEN', 'teamId': '7', 'opp': 'POR', 'role': 'C', 'min': mins, 'status': status,
                    'markets': {mk: {'seasonAvg': avg, 'line': 10.5, 'dvp': {'rank': rank, 'diffPct': diff, 'perGame': 12.0, 'leaguePerGame': 10.0}}}}
        ps = [p('ok', 34, 'pts', 25, 15, 25), p('bassa', 34, 'pts', 25, 30, 6), p('panchina', 12, 'reb', 30, 40, 8),
              p('fuori', 34, 'pts', 30, 40, 25, 'Out'), p('media', 34, 'reb', 15, 3, 9), p('meglio', 30, 'reb', 29, 22, 9)]
        m = B.matchups(ps)
        self.assertEqual([x['playerId'] for x in m], ['meglio', 'ok'])  # ordinati per vantaggio, filtri rispettati
        self.assertEqual(m[0]['market'], 'reb')

    def test_stesso_ruolo_tutta_la_stagione(self):
        gs = [game(f'g{i}', f'2026-11-{i + 1:02d}', '2', str(10 + i), '2', [pl(f'x{i}', str(10 + i), 'C', pts=i)]) for i in range(20)]
        r = B.role_vs_opp(gs, {}, '2', {})
        self.assertEqual(len(r['C']), 20)                               # prima erano solo le ultime 15
        self.assertEqual(r['C'][0]['r'][0], '2026-11-20')               # dalla più recente


if __name__ == '__main__':
    unittest.main()
