"""Test di archivio partite, ritmo, difesa di squadra e DvP."""
import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from sportplus import season as S

F = os.path.join(os.path.dirname(__file__), 'fixtures', 'nba')

def player(pid, team, pos, **st):
    base = {k: 0.0 for k in ('pts', 'reb', 'ast', 'stl', 'blk', 'fga', 'fgm', 'tpa', 'tpm', 'fta', 'ftm', 'oreb', 'tov',
                              'q1pts', 'q1reb', 'q1ast')}
    base.update(st)
    return {'id': pid, 'team': team, 'pos': pos, 'role': S.role(pos), 'min': 30, **base}

def game(gid, a, b, poss_a=100, poss_b=100, pa=None, pb=None):
    """Partita sintetica: a e b squadre; pa/pb giocatori."""
    return {'id': gid, 'date': '2026-11-01', 'teams': {a: {'poss': poss_a, 'opp': b}, b: {'poss': poss_b, 'opp': a}},
            'players': (pa or []) + (pb or [])}

class TestArchivio(unittest.TestCase):
    def setUp(self):
        self.s = json.load(open(os.path.join(F, 'summary_final.json')))

    def test_partita_reale(self):
        g = S.compact_game(self.s, '401', '2026-12-07')
        self.assertEqual(len(g['teams']), 2)
        # punti di squadra = somma dei giocatori = punteggio ufficiale
        for tid, t in g['teams'].items():
            tot = sum(p['pts'] for p in g['players'] if p['team'] == tid)
            self.assertEqual(tot, t['pts'])
        self.assertEqual(g['teams']['14']['pts'], 110)  # punteggio ufficiale (totali del box score)
        a, b = g['teams']
        self.assertEqual(g['teams'][a]['opp'], b)
        # possessi con i totali ufficiali: tiri − rimb. off. + perse + 0,44 × liberi
        self.assertTrue(85 < g['teams'][a]['poss'] < 115)
        for p in g['players']:
            self.assertIn(p['role'], ('G', 'F', 'C'))
            self.assertLessEqual(p['q1pts'], p['pts'])

    def test_possessi_con_totali_ufficiali(self):
        g = S.compact_game(self.s, '401', '2026-12-07')
        t = g['teams']['14']  # 39-89 tiri, 15 rimb. off., 16 perse totali, 21-24 liberi
        self.assertAlmostEqual(t['poss'], 89 - 15 + 16 + 0.44 * 24, places=2)

    def test_box_incompleto_scartato(self):
        bad = json.loads(json.dumps(self.s))
        bad['boxscore']['players'] = bad['boxscore']['players'][:1]
        self.assertIsNone(S.compact_game(bad, '1', 'x'))
        self.assertIsNone(S.compact_game({'boxscore': {'players': []}}, '1', 'x'))

    def test_ruoli(self):
        self.assertEqual([S.role(x) for x in ('PG', 'SF', 'C', 'G', 'F-C', None, '?')], ['G', 'F', 'C', 'G', 'F', None, None])

class TestSquadre(unittest.TestCase):
    def test_ritmo_e_concessi_per_100(self):
        games = [
            game('1', 'A', 'B', 110, 110, [player('a1', 'A', 'G', pts=30)], [player('b1', 'B', 'G', pts=22)]),
            game('2', 'A', 'C', 90, 90, [player('a1', 'A', 'G', pts=20)], [player('c1', 'C', 'G', pts=18)]),
        ]
        t = S.team_tables(games)
        self.assertAlmostEqual(t['teams']['A']['pace'], 100)
        # A concede 22 + 18 = 40 punti su 110 + 90 = 200 possessi avversari → 20 per 100
        self.assertAlmostEqual(t['teams']['A']['allowed100']['pts'], 20)
        self.assertAlmostEqual(S.pace_factor(t, 'A', 'B'), ((100 + 110) / 2) / t['league']['pace'])
        self.assertEqual(S.pace_factor(t, 'A', 'ZZZ'), 1.0)  # squadra sconosciuta: neutro

    def test_fattore_difesa(self):
        games = [game('1', 'A', 'B', 100, 100, [player('a', 'A', 'G', pts=30)], [player('b', 'B', 'G', pts=10)])]
        t = S.team_tables(games)
        self.assertAlmostEqual(S.team_def_factor(t, 'B', ['pts']), 30 / 20)  # B concede 30, lega 20
        self.assertAlmostEqual(S.team_def_factor(t, 'A', ['pts']), 10 / 20)

class TestDvP(unittest.TestCase):
    def setUp(self):
        # 30 squadre: la squadra Tk concede k punti alle guardie (per 100 possessi)
        games = []
        for k in range(1, 31):
            games.append(game(str(k), f'T{k}', f'X{k}', 100, 100,
                              [player(f'd{k}', f'T{k}', 'C', pts=5)],
                              [player(f'g{k}', f'X{k}', 'PG', pts=k), player(f'c{k}', f'X{k}', 'C', pts=10)]))
        self.games = games
        self.tab = S.dvp_table(games)
        self.tables = S.team_tables(games)

    def test_classifica(self):
        teams = [f'T{k}' for k in range(1, 31)]
        sub = {'teams': {t: self.tab['teams'][t] for t in teams},
               'league': {r: {k: sum(self.tab['teams'][t][r][k] for t in teams) / 30 for k in S.STATS} for r in S.ROLES}}
        d30 = S.dvp(sub, 'T30', 'G', ['pts'])
        d1 = S.dvp(sub, 'T1', 'G', ['pts'])
        self.assertEqual((d30['rank'], d1['rank']), (30, 1))
        self.assertEqual(d30['label'], 'La soffre molto')
        self.assertEqual(d1['label'], 'La limita molto')
        self.assertAlmostEqual(d30['diffPct'], round((30 / 15.5 - 1) * 100, 1))
        self.assertEqual(S.dvp(sub, 'T12', 'G', ['pts'])['label'], 'La limita')
        self.assertEqual(S.dvp(sub, 'T15', 'G', ['pts'])['label'], 'Nella media')
        self.assertEqual(S.dvp(sub, 'T20', 'G', ['pts'])['label'], 'La soffre')

    def test_ruolo_separato(self):
        sub = {'teams': {t: self.tab['teams'][t] for t in [f'T{k}' for k in range(1, 31)]}}
        sub['league'] = {r: {k: 1 for k in S.STATS} for r in S.ROLES}
        # ai centri tutti concedono 10: nessuna differenza tra squadre
        vals = {S.dvp(sub, f'T{k}', 'C', ['pts'])['per100'] for k in range(1, 31)}
        self.assertEqual(vals, {10.0})

    def test_combo_e_dati_mancanti(self):
        self.assertIsNone(S.dvp(self.tab, 'NESSUNA', 'G', ['pts']))
        self.assertIsNone(S.dvp(self.tab, 'T1', 'Z', ['pts']))
        d = S.dvp(self.tab, 'T5', 'G', ['pts', 'reb', 'ast'])
        self.assertIsNotNone(d)

    def test_etichette_limiti(self):
        for r, lab in [(30, 'La soffre molto'), (24, 'La soffre molto'), (23, 'La soffre'), (18, 'La soffre'),
                       (17, 'Nella media'), (13, 'Nella media'), (12, 'La limita'), (7, 'La limita'), (6, 'La limita molto'), (1, 'La limita molto')]:
            self.assertEqual(S.dvp_label(r), lab)

if __name__ == '__main__':
    unittest.main()
