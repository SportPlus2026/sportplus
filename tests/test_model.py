"""Test del modello di calcolo: valori noti, proprietà matematiche, casi limite,
e generazione dei casi per il confronto con la versione JavaScript."""
import json, math, os, random, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from sportplus import model as M
from sportplus.parse import parse_gamelog

F = os.path.join(os.path.dirname(__file__), 'fixtures', 'nba')

def g(pts, reb=5, ast=3, home=True, mins=30, **kw):
    return dict(pts=pts, reb=reb, ast=ast, home=home, min=mins, stl=1, blk=1,
                fga=15, fgm=7, tpa=5, tpm=2, fta=4, ftm=3, **kw)

class TestNormale(unittest.TestCase):
    def test_valori_noti(self):
        for x, exp in [(0, 0.5), (1, 0.841344746), (-1, 0.158655254), (1.959964, 0.975), (-2.5, 0.006209665), (3, 0.998650102)]:
            self.assertAlmostEqual(M.norm_cdf(x), exp, places=6)

    def test_monotona_e_simmetrica(self):
        xs = [i / 10 for i in range(-50, 51)]
        vals = [M.norm_cdf(x) for x in xs]
        self.assertTrue(all(a <= b for a, b in zip(vals, vals[1:])))
        for x in xs:
            self.assertAlmostEqual(M.norm_cdf(x) + M.norm_cdf(-x), 1, places=7)  # errore della formula < 1,5e-7

class TestMercati(unittest.TestCase):
    def test_combo_e_tiri_da_due(self):
        row = M.add_derived(g(20, 8, 6))
        self.assertEqual(M.market_value(row, 'pra'), 34)
        self.assertEqual(M.market_value(row, 'sb'), 2)
        self.assertEqual((row['fg2a'], row['fg2m']), (10, 5))

    def test_dato_mancante_non_inventato(self):
        row = g(20); row['reb'] = None
        self.assertIsNone(M.market_value(row, 'pr'))
        self.assertEqual(M.series([row], 'pr'), [])

    def test_partite_senza_minuti_escluse(self):
        self.assertEqual(M.series([g(0, mins=0), g(10)], 'pts'), [10])

class TestProiezione(unittest.TestCase):
    def test_giocatore_costante(self):
        games = [g(20) for _ in range(20)]
        p = M.project(games, 'pts', home=True)
        self.assertAlmostEqual(p['projection'], 20)
        self.assertAlmostEqual(p['sd'], math.sqrt(20), places=3)  # minimo √proiezione

    def test_forma_pesata(self):
        vals = [30] * 5 + [20] * 5 + [10] * 10  # dalla più recente
        exp = 0.35 * 30 + 0.35 * 25 + 0.30 * mean(vals)
        self.assertAlmostEqual(M.weighted_form(vals), exp)

    def test_casa_trasferta(self):
        games = [g(30, home=True) if i % 2 == 0 else g(10, home=False) for i in range(20)]
        casa = M.project(games, 'pts', home=True)['projection']
        fuori = M.project(games, 'pts', home=False)['projection']
        self.assertGreater(casa, fuori)
        form = M.weighted_form(M.series(games, 'pts'))
        self.assertAlmostEqual(casa, 0.6 * form + 0.4 * 30, places=3)

    def test_fattori(self):
        games = [g(20) for _ in range(20)]
        base = M.project(games, 'pts')['projection']
        self.assertAlmostEqual(M.project(games, 'pts', pace_factor=1.05)['projection'], base * 1.05, places=3)
        # difesa: media squadra/DvP 1.10 → effetto dimezzato +5%
        self.assertAlmostEqual(M.project(games, 'pts', team_def_factor=1.10, dvp_factor=1.10)['projection'], base * 1.05, places=3)
        self.assertAlmostEqual(M.project(games, 'pts', back_to_back=True)['projection'], base * 0.97, places=3)
        self.assertAlmostEqual(M.project(games, 'pts', absence_effect=0.9)['projection'], base * 1.25, places=3)  # tetto +25%
        self.assertAlmostEqual(M.project(games, 'pts', absence_effect=-0.3)['projection'], base, places=3)    # mai negativo

    def test_pochi_dati(self):
        self.assertIsNone(M.project([], 'pts'))
        p = M.project([g(12)], 'pts')
        self.assertEqual(p['games'], 1)
        self.assertGreater(p['sd'], 0)

    def test_effetto_assenze(self):
        self.assertAlmostEqual(M.absence_effect(20, 100, 'pts'), 0.2)
        self.assertAlmostEqual(M.absence_effect(20, 100, 'ast'), 0.12)
        self.assertEqual(M.absence_effect(0, 100, 'pts'), 0)

    def test_su_dati_reali(self):
        gl = parse_gamelog(json.load(open(os.path.join(F, 'gamelog.json'))))
        for mk in ('pts', 'reb', 'ast', 'pra', 'tpm', 'fg2a', 'sb'):
            p = M.project(gl, mk, home=True)
            vals = M.series(gl, mk)
            self.assertIsNotNone(p, mk)
            self.assertTrue(min(vals) <= p['projection'] <= max(vals), mk)
            self.assertGreater(p['sd'], 0)

class TestProbabilita(unittest.TestCase):
    def test_simmetria_giocatore_costante(self):
        recent = [20.0] * 20
        raw = (20 + 6 * (1 - M.norm_cdf(-0.5 / 4.47))) / 26
        self.assertAlmostEqual(M.p_over_model(recent, 19.5, 20, 20, 4.47), 0.5 + 0.8 * (raw - 0.5) - 0.01)
        self.assertLess(M.p_over_model(recent, 20.5, 20, 20, 4.47), 0.5)

    def test_monotona_rispetto_alla_linea(self):
        rnd = random.Random(1)
        recent = [rnd.gauss(22, 6) for _ in range(25)]
        ps = [M.p_over_model(recent, l / 2, 22, 21, 6) for l in range(0, 101)]
        self.assertTrue(all(a >= b for a, b in zip(ps, ps[1:])))
        self.assertTrue(all(0 <= p <= 1 for p in ps))

    def test_conteggi_veri(self):
        vals = [30, 10, 30, 10, 30]
        self.assertEqual(M.hit_rate(vals, 24.5), 0.6)
        self.assertEqual(M.hit_rate(vals, 24.5, 2), 0.5)
        self.assertIsNone(M.hit_rate([], 10))

    def test_mercato(self):
        mk = {'line': 24.5, 'pOverMarket': 0.50}
        r = M.p_over_final(0.60, mk, 24.5)
        self.assertAlmostEqual(r['p'], 0.35 * 0.60 + 0.65 * 0.50)
        # linea spostata: il mercato si muove quanto il modello
        r2 = M.p_over_final(0.45, mk, 26.5, p_model_at_market_line=0.60)
        self.assertAlmostEqual(r2['pMarket'], 0.35)
        self.assertAlmostEqual(r2['p'], 0.35 * 0.45 + 0.65 * 0.35)
        self.assertEqual(M.p_over_final(0.7, None, 10)['source'], 'model')

    def test_quota_minima_ed_ev(self):
        self.assertEqual(M.min_odds(0.60), 1.67)   # esempio della specifica
        self.assertEqual(M.min_odds(0.58), 1.72)
        self.assertAlmostEqual(M.ev(0.58, 1.85), 0.073)
        self.assertAlmostEqual(M.ev(0.5, 2.0), 0.0)

class TestCalibrazione(unittest.TestCase):
    def test_valori(self):
        self.assertAlmostEqual(M.calibrate(0.5), 0.49)
        self.assertAlmostEqual(M.calibrate(0.75), 0.69)
        self.assertEqual(M.calibrate(2.0), 0.99)
        self.assertEqual(M.calibrate(-1.0), 0.01)

    def test_mantiene_l_ordine(self):
        ps = [i / 100 for i in range(101)]
        cs = [M.calibrate(p) for p in ps]
        self.assertTrue(all(a <= b for a, b in zip(cs, cs[1:])))

class TestStella(unittest.TestCase):
    OK = dict(p=0.60, hasDK=True, odds=1.85, projection=26.4, line=24.5, l10=0.7, season=0.62, dvpRank=27, status='Active', games=29)

    def test_caso_buono(self):
        self.assertEqual(M.star_fails(self.OK), [])

    def test_ogni_soglia(self):
        cases = {'p': 0.549, 'odds': 1.73, 'projection': 24.5, 'l10': 0.59, 'season': 0.549,
                 'dvpRank': 12, 'status': 'Questionable', 'games': 7}
        for k, v in cases.items():
            self.assertNotEqual(M.star_fails({**self.OK, k: v}), [], k)
        # ai limiti esatti passa
        for k, v in {'p': 0.55, 'l10': 0.6, 'season': 0.55, 'dvpRank': 13, 'games': 8}.items():
            c = {**self.OK, k: v}
            if k == 'p':
                c['odds'] = 1.90  # EV 4,5%
            self.assertEqual(M.star_fails(c), [], k)

    def test_senza_draftkings(self):
        # senza linea vera niente ★, anche con probabilità alta (mercato non ancora provato sul passato)
        c = {**self.OK, 'hasDK': False, 'odds': None, 'p': 0.9}
        self.assertEqual(M.star_fails(c), ['serve la linea DraftKings (mercato non ancora provato)'])

def mean(xs):
    return sum(xs) / len(xs)

def write_parity_cases(path):
    """Casi casuali (riproducibili) con i risultati Python, per il test JavaScript."""
    rnd = random.Random(2026)
    cases = []
    for _ in range(400):
        recent = [round(max(0, rnd.gauss(rnd.uniform(1, 30), rnd.uniform(1, 8))), 0) for _ in range(rnd.randint(0, 30))]
        proj = round(rnd.uniform(0.5, 35), 2); base = round(proj * rnd.uniform(0.85, 1.15), 2); sd = round(rnd.uniform(0.7, 9), 2)
        line = rnd.randint(0, 70) / 2
        mkt = {'line': rnd.randint(0, 70) / 2, 'pOverMarket': round(rnd.uniform(0.2, 0.8), 4)} if rnd.random() < 0.7 else None
        pm = M.p_over_model(recent, line, proj, base, sd)
        pml = M.p_over_model(recent, mkt['line'], proj, base, sd) if mkt else None
        fin = M.p_over_final(pm, mkt, line, pml)
        star_in = dict(p=fin['p'], hasDK=bool(mkt), odds=round(rnd.uniform(1.4, 2.6), 2), projection=proj, line=line,
                       l10=M.hit_rate(recent, line, 10), season=M.hit_rate(recent, line), dvpRank=rnd.randint(1, 30),
                       status=rnd.choice(['Active', 'Questionable', 'Out', '', 'Day-To-Day']), games=len(recent))
        cases.append({'recent': recent, 'line': line, 'proj': proj, 'base': base, 'sd': sd, 'mkt': mkt,
                      'pModel': pm, 'pModelAtMkt': pml, 'final': fin, 'minOdds': M.min_odds(fin['p']),
                      'starIn': star_in, 'starFails': M.star_fails(star_in), 'cdf': [M.norm_cdf(x / 7) for x in range(-30, 31)]})
    with open(path, 'w') as f:
        json.dump(cases, f)

class TestParita(unittest.TestCase):
    def test_scrive_casi(self):
        path = os.path.join(os.path.dirname(__file__), 'fixtures', 'parity_cases.json')
        write_parity_cases(path)
        self.assertTrue(os.path.getsize(path) > 1000)

if __name__ == '__main__':
    unittest.main()
