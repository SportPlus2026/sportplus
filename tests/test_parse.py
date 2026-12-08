"""Test dei lettori di dati ESPN su un campione reale (dicembre 2026)."""
import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from sportplus.parse import (parse_scoreboard, parse_boxscore, first_quarter_stats, parse_gamelog,
                             parse_injuries, parse_propbets, american_to_decimal, no_vig)
F = os.path.join(os.path.dirname(__file__), 'fixtures', 'nba')
L = lambda n: json.load(open(os.path.join(F, n + '.json')))

class TestParse(unittest.TestCase):
    def test_quote(self):
        self.assertAlmostEqual(american_to_decimal('-118'), 1.8475, places=3)
        self.assertEqual(american_to_decimal('+150'), 2.5)
        self.assertIsNone(american_to_decimal('--'))
        self.assertAlmostEqual(no_vig(1.91, 1.91), 0.5)

    def test_scoreboard(self):
        g = parse_scoreboard(L('scoreboard'))[0]
        self.assertEqual((g['home']['abbr'], g['away']['abbr'], g['state']), ('ATL', 'BOS', 'pre'))
        self.assertEqual(g['odds']['total'], 217.5)
        self.assertEqual(g['odds']['spreadHome'], 5.5)  # BOS favorita di 5,5 → casa +5,5

    def test_boxscore(self):
        rows = parse_boxscore(L('summary_final'))
        r = next(x for x in rows if x['name'] == 'Bobby Portis')
        self.assertEqual((r['min'], r['pts'], r['reb'], r['fgm'], r['fga'], r['tpm']), (17, 11, 6, 4, 8, 1))

    def test_primo_quarto_coincide_con_il_parziale(self):
        s = L('summary_final'); q1 = first_quarter_stats(s)
        team_of = {r['athleteId']: r['teamId'] for r in parse_boxscore(s)}
        for c in s['header']['competitions'][0]['competitors']:
            tot = sum(v['pts'] for pid, v in q1.items() if team_of.get(pid) == c['id'])
            self.assertEqual(tot, float(c['linescores'][0]['displayValue']))

    def test_conteggio_azioni_coincide_con_box_score(self):
        s = L('summary_final')
        full = first_quarter_stats({'plays': [dict(p, period={'number': 1}) for p in s['plays']]})
        for r in parse_boxscore(s):
            if r['didNotPlay']:
                continue
            f = full.get(r['athleteId'], {'pts': 0, 'reb': 0, 'ast': 0})
            for k in ('pts', 'reb', 'ast'):
                self.assertEqual(f[k], r[k], (r['name'], k))

    def test_gamelog(self):
        gl = parse_gamelog(L('gamelog'))
        self.assertGreater(len(gl), 10)
        self.assertEqual(gl[0]['date'], '2026-12-05')
        self.assertTrue(all(a['date'] >= b['date'] for a, b in zip(gl, gl[1:])))
        self.assertEqual(len({r['eventId'] for r in gl}), len(gl))
        self.assertEqual((gl[0]['pts'], gl[0]['oppAbbr'], gl[0]['home']), (21, 'PHI', True))

    def test_infortuni(self):
        inj = parse_injuries(L('injuries'))
        self.assertEqual(inj['4397020']['status'], 'Out')
        self.assertEqual(inj['4397020']['it'], 'spalla (distorsione)')

    def test_infortuni_stato_affidabile_e_italiano(self):
        it = {'status': 'Out', 'athlete': {'links': [{'href': '/id/7/x'}]},
              'details': {'fantasyStatus': {'abbreviation': 'GTD'}, 'type': 'Calf', 'detail': 'Strain', 'returnDate': '2026-12-08'}}
        r = parse_injuries({'injuries': [{'displayName': 'X', 'injuries': [it]}]})['7']
        self.assertEqual(r['status'], 'Questionable')   # ESPN dice Out, ma è una decisione dell'ultimo momento
        self.assertEqual(r['it'], 'polpaccio (stiramento)')
        it['details'] = {'fantasyStatus': {'abbreviation': 'OUT'}, 'type': 'Inventato'}
        r = parse_injuries({'injuries': [{'displayName': 'X', 'injuries': [it]}]})['7']
        self.assertEqual((r['status'], r['it']), ('Out', None))  # tipo sconosciuto: niente testo inventato

    def test_linee_draftkings(self):
        p = parse_propbets(L('propbets')['items'])['4251']['pts']
        self.assertEqual(p['line'], 18.5)
        self.assertAlmostEqual(p['over'], 1.9524, places=3)
        self.assertTrue(0.3 < p['pOverMarket'] < 0.7)

    def test_coppie_sporche_scartate(self):
        it = lambda line, am: {'type': {'name': 'Total Points'}, 'athlete': {'$ref': '/athletes/9?x'},
                               'odds': {'total': {'value': line}, 'american': {'value': am}}}
        self.assertEqual(parse_propbets([it('10.5', '-110'), it('11.5', '-110')]), {})
        self.assertEqual(parse_propbets([it('10.5', '-110')]), {})

if __name__ == '__main__':
    unittest.main()
