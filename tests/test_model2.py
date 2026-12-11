"""Modello NBA v2: proiezione, probabilità, Under ★, contesto partita; casi di parità con JavaScript."""
import json, os, random, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from sportplus import model as M, model2 as M2

FIX = os.path.join(os.path.dirname(__file__), 'fixtures', 'v2_cases.json')


def make_cases():
    rnd = random.Random(7)
    out = []
    for i in range(300):
        proj = round(rnd.uniform(0.3, 40), 2); sd = round(rnd.uniform(0.5, 25), 2)
        line = round(rnd.uniform(0, 45) * 2) / 2 + 0.5
        dk = None if i % 3 == 0 else {'line': line + rnd.choice((-1, 0, 0, 1)), 'pOverMarket': round(rnd.uniform(0.3, 0.7), 4)}
        v2 = {'projection': proj, 'sd': sd, 'wm': 0.5, 'prior': round(rnd.uniform(0.44, 0.5), 3)}
        out.append({'line': line, 'v2': v2, 'dk': dk, 'p': M2.p_over(line, v2, dk)})
    return out


def rows(vals, mins=30.0):
    return [{'min': mins, 'pts': v, 'reb': 5.0, 'ast': 3.0, 'stl': 1.0, 'blk': 0.0, 'tpm': 1.0, 'fga': 10.0, 'fgm': 5.0, 'tpa': 3.0} for v in vals]


class TestModel2(unittest.TestCase):
    def test_parity_fixture(self):
        """I casi salvati (che usa anche il test JavaScript) coincidono con Python."""
        if os.environ.get('WRITE_V2'):
            json.dump(make_cases(), open(FIX, 'w'))
        saved = json.load(open(FIX))
        for a, b in zip(saved, make_cases()):
            self.assertAlmostEqual(a['p'], b['p'], places=12)
        self.assertEqual(len(saved), 300)

    def test_projection(self):
        r = rows([20.0] * 15)
        self.assertAlmostEqual(M2.project(r, 'pts')['projection'], 20.0 * 0.97 ** 0 if False else 20.0, places=6)
        self.assertIsNone(M2.project(rows([20.0] * 5), 'pts'))                      # troppo poche partite
        # punti attesi della squadra sopra la sua media → proiezione più alta (+1,5 × 10% = +15%)
        self.assertAlmostEqual(M2.project(r, 'pts', implied=121, team_avg_pts=110)['projection'], 23.0, places=6)
        # partita a senso unico (spread 16): titolari un po' meno (−10% × (16 − 6)/10 = −10%)
        self.assertAlmostEqual(M2.project(r, 'pts', spread=-16)['projection'], 18.0, places=6)
        self.assertAlmostEqual(M2.project(r, 'pts', b2b=True)['projection'], 19.4, places=6)
        self.assertGreater(M2.project(r, 'pts', freed={'pts': 25.0, 'min': 34.0})['projection'], 20.0)   # titolare fuori
        # rendimento al minuto × minuti recenti: se gli ultimi minuti calano, cala la proiezione
        r2 = rows([10.0] * 5, mins=15.0) + rows([20.0] * 10)
        self.assertLess(M2.project(r2, 'pts')['projection'], 16.0)

    def test_probability(self):
        v2 = {'projection': 20.0, 'sd': 10.0, 'wm': 0.5, 'prior': 0.48}
        self.assertAlmostEqual(M2.p_over(20.0, v2, None), 0.5 * 0.5 + 0.5 * 0.48, places=9)
        dk = {'line': 20.0, 'pOverMarket': 0.55}
        self.assertAlmostEqual(M2.p_over(20.0, v2, dk), 0.5 * 0.5 + 0.5 * 0.55, places=9)
        self.assertGreater(M2.p_over(18.0, v2, dk), M2.p_over(22.0, v2, dk))        # linea più bassa → Over più probabile
        self.assertLessEqual(M2.p_over(0.5, {'projection': 50, 'sd': 1, 'wm': 1, 'prior': 0.5}, None), 0.97)

    def test_freed(self):
        g = lambda i, mins: {'id': str(i), 'date': f'2026-11-{10 + i:02d}', 'teams': {'A': {}, 'B': {}},
                             'players': [{'id': 'star', 'team': 'A', 'min': mins, 'pts': 28.0, 'reb': 7.0, 'ast': 6.0, 'tpm': 3.0, 'stl': 1.0, 'blk': 0.0}]}
        arch = [g(i, 35.0) for i in range(10)]
        fr = M2.freed_by_absent(arch, 'A', {'star'})
        self.assertAlmostEqual(fr['pts'], 28.0); self.assertAlmostEqual(fr['min'], 35.0)
        self.assertEqual(M2.freed_by_absent([g(i, 10.0) for i in range(10)], 'A', {'star'}), {})    # non titolare abituale
        self.assertEqual(M2.freed_by_absent(arch, 'A', set()), {})

    def test_under_star(self):
        c = {'pUnder': 0.6, 'hasDK': True, 'odds': 1.95, 'projection': 18.0, 'line': 21.5, 'l10': 0.7, 'season': 0.6, 'dvpRank': 5, 'status': 'Active', 'games': 20}
        self.assertEqual(M.under_star_fails(c), [])
        self.assertIn('proiezione non sotto la linea', M.under_star_fails(dict(c, projection=22.0)))
        self.assertIn('valore atteso sotto +4%', M.under_star_fails(dict(c, odds=1.70)))
        self.assertIn('la difesa avversaria concede molto al ruolo', M.under_star_fails(dict(c, dvpRank=25)))
        self.assertIn('giocatore in dubbio o fuori', M.under_star_fails(dict(c, status='Questionable')))
        self.assertEqual(M.under_star_fails(dict(c, hasDK=False, odds=None, pUnder=0.61)), [])
        self.assertIn('probabilità sotto 60% (senza linea DraftKings)', M.under_star_fails(dict(c, hasDK=False, odds=None, pUnder=0.58)))


if __name__ == '__main__':
    unittest.main()
