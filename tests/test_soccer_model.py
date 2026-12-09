"""Calcio: il modello dei gol ritrova forze note su un campionato simulato, e i mercati sono coerenti."""
import math, os, random, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from soccer import model as SM


def poisson(rng, lam):
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= L:
            return k
        k += 1


def season(rng, att, dfn, base=1.3, home=1.15, rounds=2, start=0):
    teams = list(att)
    ms, day = [], start
    for r in range(rounds):
        for i, h in enumerate(teams):
            for a in teams:
                if h == a:
                    continue
                lh = base * home * att[h] * dfn[a]; la = base / home * att[a] * dfn[h]
                gh, ga = poisson(rng, lh), poisson(rng, la)
                hh, ha = poisson(rng, lh * 0.45) if gh else 0, 0
                hh = min(hh, gh); ha = min(poisson(rng, la * 0.45), ga)
                day += 1
                ms.append({'id': str(len(ms)), 'date': f'2025-{1 + (day // 28) % 12:02d}-{1 + day % 28:02d}T15:00Z' if False else f'D{day:06d}',
                           'home': {'id': h}, 'away': {'id': a}, 'score': [gh, ga], 'ht': [hh, ha]})
    return ms


class TestModel(unittest.TestCase):
    def test_markets_consistent(self):
        p = SM.markets(SM.score_matrix(1.6, 1.1))
        self.assertAlmostEqual(p['1'] + p['X'] + p['2'], 1, places=9)
        self.assertAlmostEqual(p['1X'], p['1'] + p['X'], places=12)
        self.assertGreater(p['1'], p['2'])
        self.assertTrue(p['o0.5'] > p['o1.5'] > p['o2.5'] > p['o3.5'])
        self.assertAlmostEqual(p['exp']['home'], 1.6, delta=0.05)    # media della tabella ≈ gol attesi (piccola correzione DC)
        # senza correzione: Over 2.5 = 1 - P(totale <= 2) di una Poisson(2.7)
        q = SM.markets(SM.score_matrix(1.6, 1.1, rho=0.0))
        self.assertAlmostEqual(q['o2.5'], 1 - sum(SM.pois(k, 2.7) for k in range(3)), places=5)   # tabella fino a 10 gol
        self.assertAlmostEqual(q['gg'], (1 - math.exp(-1.6)) * (1 - math.exp(-1.1)), places=6)

    def test_recovers_known_strengths(self):
        rng = random.Random(4)
        att = {f'T{i}': math.exp(rng.gauss(0, 0.3)) for i in range(16)}
        dfn = {f'T{i}': math.exp(rng.gauss(0, 0.25)) for i in range(16)}
        ms = season(rng, att, dfn, rounds=4)
        r = SM.GoalRatings({'half_life_days': 1e9}).fit([dict(m, date='2025-01-01T00:00Z') for m in ms], '2025-06-01T00:00Z')
        # correlazione tra forze stimate e vere
        def corr(a, b):
            ks = list(a); xa = [math.log(a[k]) for k in ks]; xb = [math.log(b[k]) for k in ks]
            ma, mb = sum(xa) / len(xa), sum(xb) / len(xb)
            num = sum((x - ma) * (y - mb) for x, y in zip(xa, xb))
            return num / math.sqrt(sum((x - ma) ** 2 for x in xa) * sum((y - mb) ** 2 for y in xb))
        self.assertGreater(corr(r.att, att), 0.85)
        self.assertGreater(corr(r.dfn, dfn), 0.75)
        self.assertAlmostEqual(r.home_adv, 1.15, delta=0.08)
        self.assertAlmostEqual(r.base, 1.3, delta=0.1)

    def test_only_past_matches_and_unknown_teams(self):
        ms = [{'id': '1', 'date': '2025-01-01T00:00Z', 'home': {'id': 'A'}, 'away': {'id': 'B'}, 'score': [5, 0]},
              {'id': '2', 'date': '2025-02-01T00:00Z', 'home': {'id': 'B'}, 'away': {'id': 'A'}, 'score': [0, 5]}]
        r = SM.GoalRatings().fit(ms, '2025-01-15T00:00Z')
        self.assertEqual(r.n, {'A': 1, 'B': 1})          # la partita di febbraio non si vede
        lh, la = r.expected('X', 'Y')                       # squadre mai viste: media di lega
        self.assertGreater(lh, 0); self.assertGreater(la, 0)

    def test_no_vig(self):
        a, b, c = SM.no_vig3(2.25, 2.95, 3.4)
        self.assertAlmostEqual(a + b + c, 1); self.assertGreater(a, c)
        self.assertAlmostEqual(SM.no_vig2(1.9, 1.9), 0.5)


if __name__ == '__main__':
    unittest.main()
