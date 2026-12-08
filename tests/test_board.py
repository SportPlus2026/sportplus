"""Test della costruzione del tabellone."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from sportplus import board as B, model as M, season as S

def gl(pts, n=30, opp='X', home=True, mins=32, **kw):
    rows = []
    for i in range(n):
        v = pts[i % len(pts)] if isinstance(pts, list) else pts
        rows.append({'eventId': str(i), 'date': f'2026-12-{30 - i % 28:02d}', 'oppId': opp, 'home': home if i % 2 == 0 else not home,
                     'min': mins, 'pts': v, 'reb': 6, 'ast': 4, 'stl': 1, 'blk': 1, 'fga': 16, 'fgm': 8, 'tpa': 6, 'tpm': 2,
                     'fta': 5, 'ftm': 4, 'q1pts': 6, 'q1reb': 2, 'q1ast': 1, **kw})
    return rows

def neutral_tables():
    teams = {t: {'games': 10, 'pace': 100.0, 'allowed100': {k: 10.0 for k in S.STATS}} for t in ('A', 'X')}
    return {'teams': teams, 'league': {'pace': 100.0, 'allowed100': {k: 10.0 for k in S.STATS}}}

def dvp_tab(rank_value=10.0):
    teams = {f'T{i}': {r: {k: float(i) for k in S.STATS} for r in S.ROLES} for i in range(1, 30)}
    teams['X'] = {r: {k: rank_value for k in S.STATS} for r in S.ROLES}
    league = {r: {k: sum(teams[t][r][k] for t in teams) / 30 for k in S.STATS} for r in S.ROLES}
    return {'teams': teams, 'league': league}

PLAYER = {'id': '1', 'name': 'Prova', 'pos': 'PG'}

def build(games, props=None, status='Active', dvp=None, **kw):
    return B.build_player(PLAYER, games, season_games=games, q1_games=games, opp_id='X', home=True,
                          props=props, status=status, pace=1.0, tables=neutral_tables(), dvp_tab=dvp or dvp_tab(28.0),
                          absence={}, b2b=False, **kw)

class TestTabellone(unittest.TestCase):
    def test_linea_stimata(self):
        self.assertEqual(B.estimate_line(6.2), 6.5)
        self.assertEqual(B.estimate_line(6.8), 6.5)
        self.assertEqual(B.estimate_line(0.1), 0.5)
        self.assertEqual(B.estimate_line(24.0), 24.5)

    def test_tutti_i_21_mercati(self):
        b = build(gl(25), dvp=dvp_tab(15.0))  # difesa nella media esatta: nessun effetto
        self.assertEqual(len(B.APP_MARKETS), 21)
        self.assertEqual(set(b['markets']), set(B.APP_MARKETS))
        m = b['markets']['pts']
        self.assertEqual(m['lineSource'], 'stima')
        self.assertAlmostEqual(m['projection'], 25.0)
        self.assertEqual(m['line'], 25.5)
        self.assertIsNone(m['ev'])
        self.assertEqual(b['markets']['fg2a']['seasonAvg'], 10)  # 16 − 6
        self.assertEqual(b['markets']['pra']['seasonAvg'], 35)

    def test_percentuali_vere(self):
        b = build(gl([30, 20]), props={'pts': {'line': 24.5, 'over': 1.9, 'under': 1.9, 'pOverMarket': 0.5}})
        r = b['markets']['pts']['rates']
        self.assertEqual((r['L5'], r['L10'], r['season']), (0.6, 0.5, 0.5))  # 30,20,30,20,30
        self.assertEqual(b['markets']['pts']['lineSource'], 'dk')

    def test_stella_e_un_solo_mercato(self):
        props = {k: {'line': 20.5, 'over': 2.0, 'under': 1.8, 'pOverMarket': 0.6} for k in ('pts', 'pra')}
        props['pra']['line'] = 30.5
        b = build(gl(28), props=props)
        stars = [k for k, m in b['markets'].items() if m['star']]
        self.assertEqual(len(stars), 1)
        self.assertEqual(b['bestStar'], stars[0])
        m = b['markets'][stars[0]]
        self.assertTrue(m['p'] >= 0.55 and m['ev'] >= 0.04 and m['projection'] > m['line'])

    def test_niente_stella_se_in_dubbio_o_difesa_forte(self):
        props = {'pts': {'line': 20.5, 'over': 2.0, 'under': 1.8, 'pOverMarket': 0.6}}
        self.assertIsNone(build(gl(28), props=props, status='Questionable')['bestStar'])
        self.assertIsNone(build(gl(28), props=props, dvp=dvp_tab(0.5))['bestStar'])  # difesa che limita il ruolo

    def test_pochi_dati_niente_numeri(self):
        b = build(gl(25, n=2))
        self.assertEqual(b['markets'], {})

    def test_h2h(self):
        games = gl(30, n=10, opp='X') + gl(10, n=10, opp='Y')
        b = build(games)
        m = b['markets']['pts']
        self.assertEqual(m['h2hGames'], 10)
        self.assertEqual(m['rates']['h2h'], 1.0 if m['line'] < 30 else 0.0)

    def test_rotazione(self):
        self.assertTrue(B.rotation(gl(10, mins=20)))
        self.assertFalse(B.rotation(gl(10, mins=6)))
        self.assertFalse(B.rotation([]))

class TestAssenze(unittest.TestCase):
    @staticmethod
    def arch(n, roster):
        """n partite (la più recente per prima) con roster = {id: (punti, minuti, giocate)}"""
        games = []
        for i in range(n):
            players = []
            for pid, (pts, mins, played) in roster.items():
                if i < played:  # ha giocato le ultime `played` partite
                    players.append({'id': pid, 'team': 'A', 'min': mins, **{k: 0.0 for k in S.STATS}, 'pts': pts})
            games.append({'id': str(i), 'date': f'2026-12-{28 - i:02d}', 'teams': {'A': {}, 'Z': {}}, 'players': players})
        return games

    def test_assenza_nuova_conta(self):
        g = self.arch(10, {'star': (30, 34, 10), 'b': (20, 30, 10), 'c': (50, 30, 10)})
        eff = B.team_absence(g, 'A', {'star'})
        self.assertAlmostEqual(eff['pts'], 30 / 70)  # 30 liberati, il resto ne fa 70

    def test_assenza_vecchia_non_conta(self):
        # fuori da 8 partite: le ultime 10 dei compagni già lo "contengono"
        g = self.arch(10, {'star': (30, 34, 2), 'b': (20, 30, 10), 'c': (50, 30, 10)})
        self.assertEqual(B.team_absence(g, 'A', {'star'}), {})

    def test_riserva_non_conta(self):
        g = self.arch(10, {'pan': (4, 9, 10), 'b': (20, 30, 10)})
        self.assertEqual(B.team_absence(g, 'A', {'pan'}), {})
        self.assertEqual(B.team_absence(g, 'A', set()), {})

    def test_back_to_back(self):
        arch = [{'date': '2026-12-07', 'teams': {'A': {}, 'B': {}}}]
        self.assertTrue(B.played_yesterday(arch, 'A', '2026-12-07'))
        self.assertFalse(B.played_yesterday(arch, 'C', '2026-12-07'))

if __name__ == '__main__':
    unittest.main()

class TestDifesaNellaProiezione(unittest.TestCase):
    def test_effetto_dimezzato(self):
        # DvP 28 su una lega di media 15,43: fattore 1,81; squadra neutra 1,0
        # → difesa = 1 + ((0,5 + 0,905) − 1)/2 = 1,2026 → 25 × 1,2026
        b = build(gl(25), dvp=dvp_tab(28.0))
        f = 28.0 / ((435 + 28) / 30)
        self.assertAlmostEqual(b['markets']['pts']['projection'], 25 * (1 + ((0.5 + 0.5 * f) - 1) / 2), places=2)
        self.assertEqual(b['markets']['pts']['dvp']['rank'], 29)  # 28 è il 2° valore più alto su 30
