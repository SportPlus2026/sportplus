"""Schedine: l'algoritmo del server dà gli stessi risultati dell'app (dati condivisi con tests/slips.test.mjs)."""
import datetime as dt, json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
import slips as SL

F = os.path.join(os.path.dirname(__file__), 'fixtures', 'slips')
with open(os.path.join(F, 'input.json')) as f:
    INP = json.load(f)
with open(os.path.join(F, 'expected.json')) as f:
    EXP = json.load(f)
CASES = [dict(n=3, mode='safe'), dict(n=2, mode='safe'), dict(n=5, mode='safe'), dict(n=3, mode='target', lo=2, hi=3), dict(n=3, mode='target', lo=3, hi=5),
         dict(n=4, mode='target', lo=5, hi=10), dict(n=2, mode='target', lo=2, hi=3, sports={'tennis', 'nba'}), dict(n=3, mode='safe', groups={'ita.1'}),
         dict(n=3, mode='safe', window_h=12), dict(n=3, mode='safe', mix=True), dict(n=3, mode='target', lo=2, hi=3, mix=True),
         dict(n=2, mode='safe', mix=['calcio', 'tennis']), dict(n=3, mode='safe', mix=['calcio', 'nba']), dict(n=4, mode='target', lo=3, hi=5, mix=True)]


class Parity(unittest.TestCase):
    def test_nba_pool(self):
        self.assertEqual(json.loads(json.dumps(SL.nba_pool(INP['day'], INP['games']))), EXP['nbaPool'])

    def test_proposals(self):
        pool = INP['pool'] + SL.nba_pool(INP['day'], INP['games'])
        now = SL.when(INP['now'])
        for c, exp in zip(CASES, EXP['cases']):
            got = [{'legs': [SL.leg_id(x) for x in s['legs']], 'p': s['p'], 'minOdds': s['minOdds'], 'bookOdds': s['bookOdds']}
                   for s in SL.propose(pool, now, count=3, **c)]
            self.assertEqual(len(got), len(exp), c)
            for g, e in zip(got, exp):
                self.assertEqual(g['legs'], e['legs'], c)
                self.assertAlmostEqual(g['p'], e['p'], places=12)
                self.assertEqual(g['minOdds'], e['minOdds']); self.assertEqual(g['bookOdds'], e['bookOdds'])

    def test_slip_result(self):
        self.assertEqual(SL.slip_result(['won', 'won', 'won']), 'won')
        self.assertEqual(SL.slip_result(['won', None, 'lost']), 'lost')
        self.assertIsNone(SL.slip_result(['won', None]))
        self.assertEqual(SL.slip_result(['void', 'won']), 'won')
        self.assertEqual(SL.slip_result(['void', 'void']), 'void')


if __name__ == '__main__':
    unittest.main()
