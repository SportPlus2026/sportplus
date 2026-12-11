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
        # i mercati principali usano il modello v2 (tarato sulle linee vere): la difesa avversaria entra già
        # nella linea e nei punti attesi dal mercato, non si conta due volte → 25 punti al minuto × minuti = 25
        self.assertAlmostEqual(b['markets']['pts']['projection'], 25.0, places=2)
        self.assertIn('v2', b['markets']['pts'])
        self.assertEqual(b['markets']['pts']['dvp']['rank'], 29)  # 28 è il 2° valore più alto su 30


class TestPresence(unittest.TestCase):
    def test_teammates_presence(self):
        mk = lambda gid, date, rows: {'id': gid, 'date': date, 'teams': {'T': {}, 'O': {}},
                                      'players': [{'id': i, 'name': i.upper(), 'team': 'T', 'min': m} for i, m in rows]}
        arch = [mk('g1', '2026-11-01', [('a', 34), ('b', 20), ('c', 5)]), mk('g2', '2026-11-03', [('a', 36), ('b', 22), ('c', 6)]),
                mk('g3', '2026-11-05', [('b', 25), ('c', 8)]), mk('g4', '2026-11-07', [('a', 30), ('b', 18)])]
        p = B.teammates_presence(arch, 'T', {'a': {'status': 'Out'}})
        self.assertEqual(p['games'], ['g1', 'g2', 'g3', 'g4'])
        self.assertEqual([m['id'] for m in p['mates']], ['a', 'b'])        # c: pochi minuti
        a = p['mates'][0]
        self.assertEqual((a['ev'], a['games'], a['status'], a['min']), (['g1', 'g2', 'g4'], 3, 'Out', 33.3))
        self.assertEqual(B.teammates_presence(arch, 'X'), {'games': [], 'mates': []})


class TestLeagueIndex(unittest.TestCase):
    def test_index(self):
        g = lambda gid, date, rows: {'id': gid, 'date': date, 'teams': {'T': {'opp': 'O'}, 'O': {'opp': 'T'}},
                                     'players': [{'id': i, 'name': n, 'team': t, 'min': m, 'pts': pts, 'reb': 4, 'ast': 2, 'tpm': 1} for i, n, t, m, pts in rows]}
        arch = [g('g2', '2026-11-03', [('a', 'Al', 'T', 30, 20), ('b', 'Bo', 'O', 20, 8)]),
                g('g1', '2026-11-01', [('a', 'Al', 'T', 34, 30)])]
        idx = B.league_index(arch, {'T': 'TTT', 'O': 'OOO'}, {'a': '99'}, [{'date': '2026-12-08', 'gameId': 'x', 'players': ['a'], 'opp': {'a': 'OOO'}}])
        a = idx[0]
        self.assertEqual((a['id'], a['team'], a['gp'], a['min'], a['pts'], a['nbaId']), ('a', 'TTT', 2, 32.0, 25.0, '99'))
        self.assertEqual(a['last'], [['2026-11-03', 'OOO', 20, 4, 2, 1], ['2026-11-01', 'OOO', 30, 4, 2, 1]])   # più recente prima
        self.assertEqual(a['next'], {'date': '2026-12-08', 'gameId': 'x', 'opp': 'OOO'})
        self.assertIsNone(idx[1]['next']); self.assertEqual(idx[1]['team'], 'OOO')


class TestRoleVsOpp(unittest.TestCase):
    """Stesso ruolo contro l'avversario: chi ha giocato contro la squadra, con le linee di quella partita."""
    def test_rows(self):
        P_ = lambda pid, name, team, role, mins, pts: {'id': pid, 'name': name, 'team': team, 'role': role, 'min': mins, 'pts': pts, 'reb': 5.0,
                                                       'ast': 2.0, 'stl': 1.0, 'blk': 0.0, 'fga': 10.0, 'fgm': 5.0, 'tpa': 3.0, 'tpm': 1.0,
                                                       'fta': 2.0, 'ftm': 2.0, 'q1pts': 4.0, 'q1reb': 1.0, 'q1ast': 0.0}
        arch = [
            {'id': 'g1', 'date': '2026-11-01', 'home': 'TOR', 'teams': {'TOR': {}, 'MIL': {}},
             'players': [P_('1', 'Giannis', 'MIL', 'F', 34, 35.0), P_('2', 'Barnes', 'TOR', 'F', 36, 20.0), P_('3', 'Lillard', 'MIL', 'G', 35, 25.0),
                         P_('4', 'Panchina', 'MIL', 'F', 6, 2.0)]},
            {'id': 'g2', 'date': '2026-11-05', 'home': 'NYK', 'teams': {'TOR': {}, 'NYK': {}},
             'players': [P_('5', 'Randle', 'NYK', 'F', 30, 23.0)]},
            {'id': 'g3', 'date': '2026-11-07', 'home': 'BOS', 'teams': {'BOS': {}, 'MIA': {}}, 'players': [P_('6', 'Tatum', 'BOS', 'F', 36, 30.0)]}]
        lines = {'g1': {'1': {'pts': 27.5, 'reb': 11.5}}, 'g2': {'5': {'pts': 15.5}}}
        r = B.role_vs_opp(arch, lines, 'TOR', {'TOR': 'TOR', 'MIL': 'MIL', 'NYK': 'NYK'})
        self.assertEqual([x['n'] for x in r['F']], ['Randle', 'Giannis'])        # più recente prima; niente Barnes (è di Toronto) né chi ha giocato 6 minuti
        self.assertEqual(r['F'][1]['l'], {'pts': 27.5, 'reb': 11.5}); self.assertEqual(r['F'][1]['t'], 'MIL')
        row = r['F'][1]['r']
        self.assertEqual(row[:5], ['2026-11-01', 'TOR', 0, 34, 35.0]); self.assertEqual(len(row), 19)
        self.assertEqual([x['n'] for x in r['G']], ['Lillard']); self.assertEqual(r['G'][0]['l'], {})
        self.assertEqual(r['C'], [])
        self.assertEqual(B.role_vs_opp(arch, lines, 'TOR', {}, max_games=1)['F'][0]['n'], 'Randle')


class TestProbableFive(unittest.TestCase):
    def test_five(self):
        P_ = lambda pid, team, starter, mins: {'id': pid, 'name': 'N' + pid, 'team': team, 'starter': starter, 'min': mins}
        g = lambda gid, d, ps: {'id': gid, 'date': d, 'teams': {'T': {}, 'X': {}}, 'players': ps}
        core = lambda: [P_('1', 'T', True, 34), P_('2', 'T', True, 33), P_('3', 'T', True, 30), P_('4', 'T', True, 28), P_('9', 'X', True, 40)]
        arch = [g('a', '2026-12-01', core() + [P_('5', 'T', True, 27), P_('6', 'T', False, 25)]),
                g('b', '2026-12-03', core() + [P_('6', 'T', True, 29), P_('5', 'T', False, 20)]),
                g('c', '2026-12-05', core() + [P_('6', 'T', True, 31), P_('7', 'T', False, 22)]),
                g('old', '2026-11-01', [P_('8', 'T', True, 36)])]
        roster = [{'id': i, 'name': 'N' + i, 'pos': pos, 'jersey': str(int(i) + 10)} for i, pos in
                  (('1', 'PG'), ('2', 'SG'), ('3', 'SF'), ('4', 'PF'), ('5', 'C'), ('6', 'C'), ('7', 'G'))]
        r = B.probable_five(arch, 'T', roster, {}, {'1': '201939'}, last_n=3)
        self.assertEqual(r['n'], 3)
        self.assertEqual([p['id'] for p in r['five']], ['1', '2', '3', '4', '6'])         # 6 titolare 2 volte su 3, 5 una
        self.assertEqual(r['five'][0]['nbaId'], '201939'); self.assertEqual(r['five'][0]['no'], '11'); self.assertEqual(r['five'][4]['starts'], 2)
        out = B.probable_five(arch, 'T', roster, {'6': {'status': 'Out'}, '2': {'status': 'Questionable'}}, last_n=3)
        self.assertEqual([p['id'] for p in out['five']], ['1', '2', '3', '4', '5'])        # 6 fuori stasera: entra 5
        self.assertEqual(out['five'][1]['status'], 'Questionable')
        self.assertNotIn('8', [p['id'] for p in B.probable_five(arch, 'T', roster, {})['five']])   # non più a roster
