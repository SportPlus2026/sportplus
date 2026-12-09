"""Aggiornamento live: giro completo con ESPN (campioni reali) e database simulati."""
import copy, datetime as dt, json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
import live_nba as L
from sportplus import parse as P, season as S

F = os.path.join(os.path.dirname(__file__), 'fixtures', 'live')
load = lambda n: json.load(open(os.path.join(F, n)))
SB_Y, SB_T, SUMMARY = load('scoreboard_yesterday.json'), load('scoreboard_today.json'), load('summary_final.json')
INJ, PROPS = load('injuries.json'), P.parse_propbets(load('propbets.json')['items'])
GID = SUMMARY['header']['id']
UTC = dt.timezone.utc


class FakeStore:
    def __init__(self):
        self.docs, self.ver, self.n = {}, {}, 0
    def _bump(self, p):
        self.n += 1; self.ver[p] = self.n
    def get(self, p):
        return copy.deepcopy(self.docs.get(p)), self.ver.get(p)
    def set_merge(self, p, data):
        def merge(a, b):
            for k, v in b.items():
                a[k] = merge(a.get(k, {}), v) if isinstance(v, dict) and isinstance(a.get(k), dict) else copy.deepcopy(v)
            return a
        self.docs[p] = merge(self.docs.get(p, {}), data); self._bump(p)
    def update_if(self, p, data, ver):
        if self.ver.get(p) != ver:
            return False
        self.docs[p].update(copy.deepcopy(data)); self._bump(p); return True
    def open_bets(self):
        return [{'path': p, 'uid': p.split('/')[1], 'id': p.split('/')[3], 'data': copy.deepcopy(d), 'updateTime': self.ver[p]}
                for p, d in self.docs.items() if p.startswith('users/') and '/bets/' in p and d.get('status') == 'open']
    def put(self, p, d):
        self.docs[p] = copy.deepcopy(d); self._bump(p)


def fake_get(url):
    if '/scoreboard' in url:
        return SB_Y if 'dates=20261207' in url else SB_T if 'dates=20261208' in url else {'events': []}
    if url.endswith('/injuries'):
        return INJ
    if '/summary' in url:
        return SUMMARY if url.endswith(GID) else None
    raise AssertionError('richiesta inattesa ' + url)


class TestLive(unittest.TestCase):
    def setUp(self):
        self.st = FakeStore(); self.sent = []
        game = S.compact_game(SUMMARY, GID, '2026-12-07')
        self.p0 = game['players'][0]
        leg = {'gameId': GID, 'playerId': self.p0['id'], 'market': 'pts', 'line': self.p0['pts'] - 0.5, 'side': 'over', 'odds': 1.9}
        self.st.put('users/u1/bets/a', {'kind': 'single', 'status': 'open', 'stake': 10, 'odds': 1.9, 'desc': 'Prova', 'legs': [leg]})
        self.st.put('users/u1/bets/b', {'kind': 'multi', 'status': 'open', 'stake': 10, 'odds': 3.61, 'desc': 'Doppia', 'legs': [leg, {**leg, 'gameId': '401937079'}]})
        self.st.put('users/u2/bets/c', {'kind': 'single', 'status': 'open', 'stake': 5, 'odds': 2, 'desc': 'Under', 'legs': [{**leg, 'side': 'under'}]})
        self.st.put('users/u1/bets/d', {'kind': 'single', 'status': 'open', 'manual': True, 'stake': 5, 'odds': 2, 'desc': 'A mano', 'legs': [leg]})

    def go(self, when, props=lambda gid: PROPS if gid == '401937079' else {}):
        return L.run(when, self.st, fake_get, props, lambda uid, bet, upd: self.sent.append((uid, bet['_id'], upd['status'])))

    def test_dates(self):
        self.assertEqual(L.game_dates(dt.datetime(2026, 12, 8, 8, tzinfo=UTC)), ['2026-12-07', '2026-12-08'])   # 03:00 NY
        self.assertEqual(L.game_dates(dt.datetime(2026, 12, 8, 12, tzinfo=UTC)), ['2026-12-08'])

    def test_closing_after_games(self):
        out = self.go(dt.datetime(2026, 12, 8, 8, tzinfo=UTC))   # 03:00 New York: partite del 7 finite
        f = next(x for x in out['finals'] if x['game'] == GID)
        self.assertEqual((f['bets'], f['closed'], f['partial'], f['conflicts']), (4, 2, 1, 0))
        a = self.st.docs['users/u1/bets/a']
        self.assertEqual((a['status'], a['payout'], a['settledBy']), ('won', 19.0, 'auto'))
        self.assertEqual(a['legs'][0]['actual'], self.p0['pts'])
        self.assertEqual(self.st.docs['users/u1/bets/b']['status'], 'open')
        self.assertEqual(self.st.docs['users/u1/bets/b']['legs'][0]['result'], 'won')
        self.assertEqual(self.st.docs['users/u2/bets/c']['status'], 'lost')
        self.assertEqual(self.st.docs['users/u1/bets/d']['status'], 'open')    # riaperta a mano: non si tocca
        self.assertEqual(sorted(self.sent), [('u1', 'a', 'won'), ('u2', 'c', 'lost')])
        sc = self.st.docs['sports/nba/days/2026-12-07/live/scores']
        self.assertEqual(sc['settled'][GID], 'done')
        self.assertTrue(all(g['completed'] for g in sc['games'].values()))
        # le altre partite finite (box score non disponibile nel campione): un tentativo in più a giro
        self.assertEqual({k: v for k, v in sc['settled'].items() if k != GID}, {'401937104': 1, '401937105': 1, '401937106': 1})
        # giro successivo: la partita chiusa non si rifà, nessuna notifica doppia
        out2 = self.go(dt.datetime(2026, 12, 8, 8, 15, tzinfo=UTC))
        self.assertNotIn(GID, [f['game'] for f in out2['finals']]); self.assertEqual(out2['scores'], 0)
        self.assertEqual(len(self.sent), 2)
        self.go(dt.datetime(2026, 12, 8, 8, 30, tzinfo=UTC))
        out4 = self.go(dt.datetime(2026, 12, 8, 8, 45, tzinfo=UTC))
        self.assertEqual(out4['finals'], [])   # dopo 3 tentativi si lascia al lavoro giornaliero

    def test_conflict_is_retried(self):
        st = self.st
        real = st.open_bets
        def stale():  # l'utente modifica la giocata mentre il giro sta lavorando
            rows = real(); st.put('users/u2/bets/c', {**st.docs['users/u2/bets/c'], 'note': 'x'}); return rows
        st.open_bets = stale
        out = self.go(dt.datetime(2026, 12, 8, 8, tzinfo=UTC))
        f = next(x for x in out['finals'] if x['game'] == GID)
        self.assertEqual(f['conflicts'], 1)
        self.assertEqual(st.docs['users/u2/bets/c']['status'], 'open')
        self.assertNotEqual(st.docs['sports/nba/days/2026-12-07/live/scores']['settled'].get(GID), 'done')
        st.open_bets = real
        self.go(dt.datetime(2026, 12, 8, 8, 15, tzinfo=UTC))
        self.assertEqual(st.docs['users/u2/bets/c']['status'], 'lost')
        self.assertEqual(st.docs['sports/nba/days/2026-12-07/live/scores']['settled'][GID], 'done')

    def test_broken_boxscore_gives_up_after_3(self):
        global SUMMARY
        good = SUMMARY
        try:
            SUMMARY = copy.deepcopy(good); SUMMARY['boxscore']['players'][0]['statistics'][0]['athletes'][0]['stats'][1] = '--'
            for i in range(4):
                self.go(dt.datetime(2026, 12, 8, 8, 15 * i, tzinfo=UTC))
            self.assertEqual(self.st.docs['sports/nba/days/2026-12-07/live/scores']['settled'][GID], 3)
            self.assertEqual(self.st.docs['users/u1/bets/a']['status'], 'open')  # la chiude il lavoro giornaliero
        finally:
            SUMMARY = good

    def test_evening_lines_and_injuries(self):
        out = self.go(dt.datetime(2026, 12, 8, 20, tzinfo=UTC))   # 21:00 Roma, partite delle 01:00 e 03:30
        self.assertEqual(out['lines'], 1)
        self.assertEqual(self.st.docs['sports/nba/days/2026-12-08/live/401937079']['lines'], PROPS)
        # partita senza linee dei giocatori: solo i prezzi di squadra (handicap, totale, vincente)
        d80 = self.st.docs['sports/nba/days/2026-12-08/live/401937080']
        self.assertNotIn('lines', d80); self.assertIsNotNone(d80['gameOdds']['spreadLine'])
        self.assertIsNotNone(self.st.docs['sports/nba/days/2026-12-08/live/401937079']['gameOdds']['mlHome'])
        inj = self.st.docs['sports/nba/days/2026-12-08/live/injuries']['status']
        self.assertTrue(inj and all(s != 'Active' for s in inj.values()))
        # stesse linee al giro dopo: nessuna scrittura
        n = self.st.n
        out2 = self.go(dt.datetime(2026, 12, 8, 20, 15, tzinfo=UTC))
        self.assertEqual((out2['lines'], out2['scores'], out2['injuries'], out2.get('gameOdds')), (0, 0, None, None)); self.assertEqual(self.st.n, n)
        # linee vuote più tardi: quelle salvate restano
        self.go(dt.datetime(2026, 12, 8, 20, 30, tzinfo=UTC), props=lambda gid: {})
        self.assertEqual(self.st.docs['sports/nba/days/2026-12-08/live/401937079']['lines'], PROPS)

    def test_scores_written(self):
        self.go(dt.datetime(2026, 12, 8, 20, tzinfo=UTC))
        sc = self.st.docs['sports/nba/days/2026-12-08/live/scores']['games']
        self.assertEqual(set(sc), {'401937079', '401937080'})
        self.assertEqual(sc['401937079']['state'], 'pre')

if __name__ == '__main__':
    unittest.main()
