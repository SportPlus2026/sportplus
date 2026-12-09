"""Tennis a fine partita: giro live con tabellone vero (Stoccolma) e database simulato."""
import copy, datetime as dt, json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
sys.path.insert(0, os.path.dirname(__file__))
import live_tennis as LT
from tennis import parse as TP
from test_live_soccer import Store

F = os.path.join(os.path.dirname(__file__), 'fixtures', 'tennis')
with open(os.path.join(F, 'scoreboard_atp_stockholm.json')) as f:
    STO = json.load(f)
MS, _ = TP.parse_scoreboard(STO)
M = [m for m in MS if m['a']['n'] == 'Mika Brunold'][0]          # 5-7 6-4 6-7(7): vince Gojo (b)
WO = [m for m in MS if m['st'] == 'STATUS_WALKOVER'][0]
UTC = dt.timezone.utc


def sb_with(state_for=None):
    sb = copy.deepcopy(STO)
    if state_for:
        for g in sb['events'][0]['groupings']:
            for c in g['competitions']:
                if c['id'] == state_for:
                    c['status']['type'] = {'name': 'STATUS_IN_PROGRESS', 'state': 'in', 'completed': False, 'shortDetail': '3rd set'}
    return sb


def setup():
    st = Store()
    t = M['d']
    st.put(LT.LIVE_DOC, {'fixtures': {M['id']: {'t': t, 'tour': 'atp'}, WO['id']: {'t': t, 'tour': 'atp'}}})
    leg = lambda **k: {'sport': 'tennis', 'gameId': M['id'], **k}
    st.put('users/u1/bets/b1', {'status': 'open', 'kind': 'single', 'stake': 10, 'odds': 2.5, 'legs': [leg(kind='win', side='b', odds=2.5)], 'desc': 'Gojo vince'})
    st.put('users/u1/bets/b2', {'status': 'open', 'kind': 'single', 'stake': 10, 'odds': 1.8, 'legs': [leg(kind='total', side='under', line=22.5, odds=1.8)], 'desc': 'Under'})
    st.put('users/u2/bets/b3', {'status': 'open', 'kind': 'single', 'stake': 5, 'odds': 1.5, 'desc': 'walkover',
                                'legs': [{'sport': 'tennis', 'gameId': WO['id'], 'kind': 'win', 'side': 'a', 'odds': 1.5}]})
    return st


class LiveTennis(unittest.TestCase):
    def at(self, minutes):
        return dt.datetime.fromisoformat(M['d'].replace('Z', '+00:00')) + dt.timedelta(minutes=minutes)

    def test_settles_after_match(self):
        st, sent, calls = setup(), [], []
        get = lambda u: (calls.append(u), sb_with())[1]
        out = LT.run(self.at(120), st, get, lambda *a: sent.append(a))
        self.assertEqual(out['due'], 2)
        self.assertEqual(st.docs['users/u1/bets/b1']['status'], 'won'); self.assertEqual(st.docs['users/u1/bets/b1']['payout'], 25.0)
        self.assertEqual(st.docs['users/u1/bets/b2']['status'], 'lost'); self.assertEqual(st.docs['users/u1/bets/b2']['legs'][0]['actual'], 35)
        self.assertEqual(st.docs['users/u2/bets/b3']['status'], 'void'); self.assertEqual(st.docs['users/u2/bets/b3']['payout'], 5.0)
        self.assertEqual(len(sent), 3)
        self.assertEqual(st.docs[LT.STATE_DOC]['settled'], {M['id']: 'done', WO['id']: 'done'})
        self.assertTrue(all('/tennis/atp/scoreboard?dates=' in c for c in calls))

    def test_waits_while_playing_and_before_due(self):
        st = setup()
        self.assertEqual(LT.run(self.at(60), st, lambda u: self.fail('nessuna richiesta'), lambda *a: None)['due'], 0)
        LT.run(self.at(120), st, lambda u: sb_with(M['id']), lambda *a: None)
        self.assertEqual(st.docs['users/u1/bets/b1']['status'], 'open')
        self.assertNotIn(M['id'], st.docs[LT.STATE_DOC]['settled'])
        self.assertEqual(st.docs[LT.STATE_DOC]['scores'][M['id']]['state'], 'in')

    def test_not_found_counts_tries(self):
        st = setup()
        for i in range(LT.MAX_TRIES):
            LT.run(self.at(120 + i), st, lambda u: {'events': []}, lambda *a: None)
        self.assertEqual(st.docs[LT.STATE_DOC]['settled'][M['id']], LT.MAX_TRIES)
        self.assertEqual(LT.run(self.at(200), st, lambda u: sb_with(), lambda *a: None)['due'], 0)


if __name__ == '__main__':
    unittest.main()
