"""Tennis: lettura ESPN (campioni veri), modello punto per punto, mercati, esiti, consigliati, lavoro giornaliero."""
import copy, datetime as dt, json, os, random, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from tennis import parse as TP, model as TM, board as TB, settle as TS
from tennis.surfaces import surface

F = os.path.join(os.path.dirname(__file__), 'fixtures', 'tennis')
def load(n, base=F):
    with open(os.path.join(base, n)) as f:
        return json.load(f)
STO, ADE, NG = load('scoreboard_atp_stockholm.json'), load('scoreboard_wta_adelaide.json'), load('scoreboard_atp_nextgen.json')


class Parse(unittest.TestCase):
    def test_stockholm(self):
        ms, tours = TP.parse_scoreboard(STO)
        self.assertEqual(len(ms), 39)                       # solo singolari (il doppio si scarta)
        self.assertEqual(tours['148']['name'], 'Bybit Stockholm Open')
        m = [x for x in ms if x['a']['n'] == 'Mika Brunold'][0]
        self.assertEqual(m['s'], [[5, 7, None, None], [6, 4, None, None], [6, 7, 7, 9]])
        self.assertEqual(m['w'], 2); self.assertEqual(TP.sets_won(m), [1, 2]); self.assertEqual(TP.best_of(m), 3)
        self.assertTrue(TP.is_valid_result(m)); self.assertTrue(TP.is_standard(m))
        self.assertEqual(m['g'], 'M'); self.assertEqual(m['bo'], 5)   # il formato ESPN dice 5: per questo si ricava dal punteggio
        wo = [x for x in ms if x['st'] == 'STATUS_WALKOVER']
        self.assertEqual(len(wo), 2); self.assertFalse(any(TP.is_valid_result(x) for x in wo))

    def test_retired_and_mixed_event(self):
        ms, _ = TP.parse_scoreboard(ADE)
        self.assertEqual({m['g'] for m in ms}, {'M', 'W'})
        r = [m for m in ms if m['a']['n'] == 'Ajla Tomljanovic'][0]
        self.assertEqual(r['st'], 'STATUS_RETIRED'); self.assertEqual(r['s'], [[7, 6, 7, 5]]); self.assertFalse(TP.is_valid_result(r))

    def test_scheduled(self):
        ms, t = TP.parse_scoreboard(NG)
        self.assertEqual(len(ms), 12); self.assertTrue(all(m['state'] == 'pre' and m['w'] is None and m['s'] == [] for m in ms))
        self.assertEqual(ms[0]['a']['seed'] in (None, 1, 2, 3, 4, 5, 6, 7, 8), True)

    def test_set_rules(self):
        for ok in ((6, 0), (6, 4), (7, 5), (7, 6), (4, 6), (10, 8)):
            self.assertTrue(TP.set_ok(*ok), ok)
        for bad in ((6, 5), (1, 0), (4, 2), (5, 3), (0, 0)):
            self.assertFalse(TP.set_ok(*bad), bad)

    def test_surfaces(self):
        self.assertEqual(surface('Wimbledon', 'London'), 'grass'); self.assertEqual(surface('French Open', 'Paris'), 'clay')
        self.assertEqual(surface('Australian Open', 'Melbourne'), 'hard'); self.assertEqual(surface('Mercedes Cup', 'Stuttgart'), 'grass')
        self.assertEqual(surface('Porsche Tennis Grand Prix', 'Stuttgart'), 'clay')
        self.assertEqual(surface('Open 6eme Sens Metropole de Lyon', 'Lyon'), 'hard')
        self.assertEqual(surface('Open Parc Auvergne-Rhone-Alpes Lyon', 'Lyon'), 'clay')


class Model(unittest.TestCase):
    def test_hold_and_tiebreak(self):
        self.assertAlmostEqual(TM.hold(0.5), 0.5, 9)
        self.assertAlmostEqual(TM.hold(0.64), 0.8126, 3)
        self.assertAlmostEqual(TM.tiebreak(0.64, 0.64), 0.5, 9)
        self.assertGreater(TM.tiebreak(0.7, 0.6), 0.6)

    def test_set_distribution(self):
        d = TM.set_dist(0.8, 0.75, TM.tiebreak(0.65, 0.63))
        self.assertAlmostEqual(sum(d.values()), 1.0, 9)
        self.assertEqual(set(d), {(6, j) for j in range(5)} | {(j, 6) for j in range(5)} | {(7, 5), (5, 7), (7, 6), (6, 7)})

    def test_against_simulation(self):
        """La distribuzione esatta coincide con una simulazione punto per punto (60 000 partite)."""
        random.seed(7)
        def sim(sa, sb):
            a = b = ga = gb = 0; server = random.choice('AB')
            while a < 2 and b < 2:
                i = j = 0
                while True:
                    if i == 6 and j == 6:
                        pi = pj = k = 0; first = server
                        while not ((pi >= 7 or pj >= 7) and abs(pi - pj) >= 2):
                            srv = first if k % 4 in (0, 3) else ('B' if first == 'A' else 'A')
                            if random.random() < (sa if srv == 'A' else 1 - sb): pi += 1
                            else: pj += 1
                            k += 1
                        i, j = (i + 1, j) if pi > pj else (i, j + 1)
                        server = 'B' if server == 'A' else 'A'; break
                    pw = sa if server == 'A' else 1 - sb
                    pi = pj = 0
                    while not ((pi >= 4 or pj >= 4) and abs(pi - pj) >= 2):
                        if random.random() < pw: pi += 1
                        else: pj += 1
                    i, j = (i + 1, j) if pi > pj else (i, j + 1)
                    server = 'B' if server == 'A' else 'A'
                    if (i >= 6 and i - j >= 2) or (j >= 6 and j - i >= 2): break
                a, b = (a + 1, b) if i > j else (a, b + 1); ga += i; gb += j
            return a, ga + gb, ga - gb
        N = 60000; r = [sim(0.66, 0.62) for _ in range(N)]
        mk = TM.markets(TM.Match(0.66, 0.62, 3))
        self.assertAlmostEqual(mk['win'], sum(x[0] == 2 for x in r) / N, delta=0.006)
        self.assertAlmostEqual(mk['total']['21_5'], sum(x[1] > 21.5 for x in r) / N, delta=0.006)
        self.assertAlmostEqual(mk['hcp']['m3_5'], sum(x[2] > 3.5 for x in r) / N, delta=0.006)
        self.assertAlmostEqual(mk['expGames'], sum(x[1] for x in r) / N, delta=0.08)

    def test_table_matches_direct_and_symmetry(self):
        T = TM.table('M', 'hard')
        for p in (0.2, 0.5, 0.73):
            self.assertAlmostEqual(T.markets(p)['win'], p, 3)    # al meglio dei 3 la vittoria è esattamente quella dell'Elo
        a, b = T.markets(0.7), T.markets(0.3)
        self.assertAlmostEqual(a['total']['21_5'], b['total']['21_5'], 3)      # stessa partita vista dall'altro lato
        self.assertAlmostEqual(a['hcp']['m3_5'], 1 - b['hcp']['p3_5'], 3)
        self.assertAlmostEqual(a['set1'], 1 - b['set1'], 3)
        self.assertAlmostEqual(sum(a['sets'].values()), 1.0, 6)
        T5 = TM.table('M', 'hard', 5)
        self.assertGreater(T5.markets(0.7)['win'], 0.7)                         # al meglio dei 5 il più forte è favorito di più
        self.assertEqual(set(T5.markets(0.7)['sets']), {'3-0', '3-1', '3-2', '0-3', '1-3', '2-3'})

    def test_elo(self):
        e = TM.Elo()
        for _ in range(20):
            e.update('Ma', 'Mb', 'clay', True, 0.6)
        self.assertGreater(e.prob('Ma', 'Mb', 'clay'), e.prob('Ma', 'Mb', 'grass'))   # più forte dove ha vinto
        self.assertGreater(e.prob('Ma', 'Mb', 'grass'), 0.5)
        self.assertAlmostEqual(e.prob('Ma', 'Mb', 'hard') + e.prob('Mb', 'Ma', 'hard'), 1.0, 9)
        self.assertEqual(e.played('Ma'), 20)


def finished(sets, w=None, st='STATUS_FINAL'):
    sa = sum(x[0] > x[1] for x in sets); sb = len(sets) - sa
    return {'id': '1', 'state': 'post', 'st': st, 'w': w or (1 if sa > sb else 2), 'g': 'M', 'r': 'Round 1', 'bo': 3,
            's': [list(x) + [None, None] if len(x) == 2 else list(x) for x in sets]}


class Settle(unittest.TestCase):
    def test_all_kinds(self):
        m = finished([(6, 4), (6, 7, 5, 7), (6, 3)])        # A vince 2-1, 32 giochi
        L = lambda **k: {'sport': 'tennis', 'gameId': '1', **k}
        self.assertEqual(TS.settle(L(kind='win', side='a'), m), ('won', 2))
        self.assertEqual(TS.settle(L(kind='win', side='b'), m), ('lost', 1))
        self.assertEqual(TS.settle(L(kind='set1', side='a'), m), ('won', 6))
        self.assertEqual(TS.settle(L(kind='sets', key='2-1'), m), ('won', '2-1'))
        self.assertEqual(TS.settle(L(kind='sets', key='2-0'), m), ('lost', '2-1'))
        self.assertEqual(TS.settle(L(kind='total', side='over', line=31.5), m), ('won', 32))
        self.assertEqual(TS.settle(L(kind='total', side='under', line=31.5), m), ('lost', 32))
        # giochi A 18, B 14: differenza +4
        self.assertEqual(TS.settle(L(kind='hcp', side='a', line=-3.5), m), ('won', 4))
        self.assertEqual(TS.settle(L(kind='hcp', side='a', line=-4.5), m), ('lost', 4))
        self.assertEqual(TS.settle(L(kind='hcp', side='b', line=4.5), m), ('won', -4))
        self.assertEqual(TS.settle(L(kind='hcp', side='b', line=3.5), m), ('lost', -4))
        self.assertEqual(TS.settle(L(kind='sets_over', side='yes'), m), ('won', 3))
        self.assertEqual(TS.settle(L(kind='tb', side='yes'), m), ('won', 1))
        self.assertEqual(TS.settle(L(kind='tb', side='no'), m), ('lost', 1))

    def test_void_and_pending(self):
        L = {'sport': 'tennis', 'gameId': '1', 'kind': 'win', 'side': 'a'}
        self.assertEqual(TS.settle(L, finished([(7, 6, 7, 5)], w=1, st='STATUS_RETIRED'))[0], 'void')
        self.assertEqual(TS.settle(L, {**finished([(6, 1), (6, 1)]), 'st': 'STATUS_WALKOVER', 's': []})[0], 'void')
        self.assertEqual(TS.settle(L, None), (None, None))
        self.assertEqual(TS.settle(L, {**finished([(6, 1)]), 'state': 'in'}), (None, None))

    def test_real_match_through_bets(self):
        from sportplus import bets as BT
        ms, _ = TP.parse_scoreboard(STO)
        m = [x for x in ms if x['a']['n'] == 'Mika Brunold'][0]      # 5-7 6-4 6-7(7): vince Gojo, 35 giochi
        bet = {'status': 'open', 'kind': 'multi', 'stake': 10, 'odds': 3.0, 'legs': [
            {'sport': 'tennis', 'gameId': m['id'], 'kind': 'win', 'side': 'b', 'odds': 1.5},
            {'sport': 'tennis', 'gameId': m['id'], 'kind': 'total', 'side': 'over', 'line': 22.5, 'odds': 2.0}]}
        u = BT.settle_bet(bet, {m['id']: m})
        self.assertEqual(u['status'], 'won'); self.assertEqual(u['payout'], 30.0)
        self.assertEqual([l['actual'] for l in u['legs']], [2, 35])


class Board(unittest.TestCase):
    def fx(self, i):
        return {'id': str(i), 'd': '2026-12-10T10:00Z', 'a': {'sn': f'A{i}'}, 'b': {'sn': f'B{i}'}}

    def test_candidates_are_complementary(self):
        b = TB.match_board(0.7, 'M', 'hard', 3)
        cs = TB.candidates(self.fx(1), b)
        by = lambda **k: [c for c in cs if all(c.get(x) == v for x, v in k.items())][0]['p']
        self.assertAlmostEqual(by(kind='win', side='a') + by(kind='win', side='b'), 1, 9)
        self.assertAlmostEqual(by(kind='hcp', side='a', line=-3.5) + by(kind='hcp', side='b', line=3.5), 1, 9)
        self.assertAlmostEqual(by(kind='total', side='over', line=21.5) + by(kind='total', side='under', line=21.5), 1, 9)
        self.assertEqual(by(kind='win', side='a'), b['win'])

    def test_day_picks_rules(self):
        items = [(self.fx(i), TB.match_board(0.55 + i * 0.012, 'W', 'clay', 3), 50, 50) for i in range(30)]
        items.append((self.fx(99), TB.match_board(0.8, 'W', 'clay', 3), 5, 50))   # poche partite: escluso
        picks = TB.day_picks(items)
        self.assertLessEqual(len(picks), TB.MAX_PER_DAY)
        self.assertEqual(len({p['matchId'] for p in picks}), len(picks))
        self.assertNotIn('99', [p['matchId'] for p in picks])
        from collections import Counter
        self.assertLessEqual(max(Counter(p['kind'] for p in picks).values()), TB.MAX_PER_KIND)
        self.assertTrue(all(TB.PICK_BAND[0] <= p['p'] <= TB.PICK_BAND[1] for p in picks))
        self.assertTrue(all(p['kind'] not in ('tb', 'sets_over') for p in picks))
        self.assertTrue(all(abs(p['minOdds'] - round(1 / p['p'] + 0.005, 2)) < 1e-9 for p in picks))


class Daily(unittest.TestCase):
    def test_dry_run(self):
        import run_tennis as RT, run_nba as R
        tmp = tempfile.mkdtemp()
        try:
            sto = copy.deepcopy(STO)
            # tre partite del torneo spostate a domani e rimesse "da giocare"
            now = dt.datetime.now(dt.timezone.utc)
            tom = (now + dt.timedelta(days=1)).replace(hour=12, minute=0).strftime('%Y-%m-%dT%H:%MZ')
            comps = sto['events'][0]['groupings'][0]['competitions']
            for c in comps[-3:]:
                c['date'] = c['startDate'] = tom
                c['status']['type'] = {'name': 'STATUS_SCHEDULED', 'state': 'pre', 'completed': False, 'shortDetail': 'Scheduled'}
                for p in c['competitors']:
                    p.pop('winner', None); p.pop('linescores', None)
            calls = []
            def get(url):
                calls.append(url)
                return sto if '/atp/' in url else ADE
            R.get, old = get, R.get
            sys.argv = ['run_tennis.py', '--data', tmp, '--dry-run']
            try:
                RT.main()
            finally:
                R.get = old
            # giorno (italiano) delle partite spostate: non 'domani' rispetto a ora, che vicino a mezzanotte è un altro giorno
            day = dt.datetime.fromisoformat(tom.replace('Z', '+00:00')).astimezone(RT.ROME).date().isoformat()
            idx = load(f'tennis_{day}.json', os.path.join(tmp, 'out'))
            t = idx['tournaments'][0]
            self.assertEqual((t['name'], t['surface'], t['tour']), ('Bybit Stockholm Open', 'hard', 'ATP'))
            self.assertEqual(len(t['matches']), 3)
            self.assertAlmostEqual(t['matches'][0]['p'], load(f'tennis_{day}_matches.json', os.path.join(tmp, 'out'))[t['matches'][0]['id']]['board']['win'], 6)
            docs = load(f'tennis_{day}_matches.json', os.path.join(tmp, 'out'))
            d0 = list(docs.values())[0]
            self.assertEqual(d0['board']['bo'], 3); self.assertIn('last', d0['form']['a']); self.assertIn('a', d0['h2h'])
            self.assertEqual(idx['picks'], [])          # pochissime partite in archivio: nessun consigliato
            arch = load('2026.json', os.path.join(tmp, 'tennis', 'matches'))
            self.assertEqual(len(arch), 36 + 16)        # finite di Stoccolma e Adelaide
            self.assertTrue(any('scoreboard?dates=' in c for c in calls))
        finally:
            shutil.rmtree(tmp)


if __name__ == '__main__':
    unittest.main()
