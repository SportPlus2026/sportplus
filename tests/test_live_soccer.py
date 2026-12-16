"""Calcio a fine partita: giro live con riepilogo vero (Genoa-Torino 2-2) e database simulato."""
import copy, datetime as dt, json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
sys.path.insert(0, os.path.dirname(__file__))
import live_soccer as LS
import run_soccer as RS
from soccer import parse as SP
from test_live import FakeStore

F = os.path.join(os.path.dirname(__file__), 'fixtures', 'soccer')
load = lambda n: json.load(open(os.path.join(F, n)))
SUM = load('summary_ita1_401875017.json')
MID = '401875017'
KICK = '2026-12-06T14:00Z'
UTC = dt.timezone.utc


def scoreboard(status='STATUS_FULL_TIME', state='post', completed=True, mid=MID):
    sb = copy.deepcopy(load('scoreboard_ita1_20261213.json'))
    ev = sb['events'][0]
    ev['id'] = mid; ev['date'] = KICK
    c = ev['competitions'][0]; c['id'] = mid
    c['status']['type'].update(name=status, state=state, completed=completed, shortDetail='FT' if completed else "88'")
    for t in c['competitors']:
        t['score'] = '2'
    sb['events'] = [ev]
    return sb


class Store(FakeStore):
    def set(self, p, data):
        self.docs[p] = copy.deepcopy(data); self._bump(p)


def setup(settled=None):
    st = Store()
    st.put(LS.LIVE_DOC, {'fixtures': {MID: {'t': KICK, 'lg': 'ita.1'}, '999': {'t': '2026-12-06T19:45Z', 'lg': 'ita.1'}}})
    if settled:
        st.put(LS.STATE_DOC, {'settled': settled})
    leg = lambda key, side, odds, **kw: {'sport': 'soccer', 'gameId': MID, 'kind': 'goals', 'key': key, 'side': side, 'odds': odds, 'label': key, **kw}
    st.put('users/u1/bets/b1', {'status': 'open', 'kind': 'single', 'stake': 10, 'odds': 3.4, 'legs': [leg('X', 'yes', 3.4)], 'desc': 'Pareggio'})
    st.put('users/u1/bets/b2', {'status': 'open', 'kind': 'single', 'stake': 10, 'odds': 1.9, 'legs': [leg('o2_5', 'no', 1.9)], 'desc': 'Under 2,5'})
    st.put('users/u2/bets/b3', {'status': 'open', 'kind': 'multi', 'stake': 5, 'odds': 4.0, 'desc': 'Multipla',
                                'legs': [leg('gg', 'yes', 2.0), {'sport': 'soccer', 'gameId': '999', 'kind': 'goals', 'key': '1', 'side': 'yes', 'odds': 2.0}]})
    st.put('users/u2/bets/b4', {'status': 'open', 'kind': 'single', 'stake': 10, 'odds': 1.8, 'legs': [{'gameId': '401', 'playerId': '1', 'market': 'PTS', 'side': 'over', 'line': 20.5}]})
    return st


def getter(sb, calls):
    def get(url):
        calls.append(url)
        if '/scoreboard' in url:
            return sb
        if '/summary' in url and MID in url:
            return SUM
        return None
    return get


class LiveSoccer(unittest.TestCase):
    def test_not_due_does_nothing(self):
        st, calls, sent = setup(), [], []
        out = LS.run(dt.datetime(2026, 12, 6, 15, 30, tzinfo=UTC), st, getter(scoreboard(), calls), lambda *a: sent.append(a))
        self.assertEqual(out['due'], 0); self.assertEqual(calls, []); self.assertNotIn(LS.STATE_DOC, st.docs)

    def test_final_settles_bets_and_notifies(self):
        st, calls, sent = setup(), [], []
        out = LS.run(dt.datetime(2026, 12, 6, 16, 0, tzinfo=UTC), st, getter(scoreboard(), calls), lambda *a: sent.append(a))
        self.assertEqual(out['due'], 1)
        self.assertEqual([c for c in calls if '/scoreboard' in c], [LS.SP.SITE + '/ita.1/scoreboard?dates=20261206'])
        self.assertEqual(st.docs['users/u1/bets/b1']['status'], 'won'); self.assertEqual(st.docs['users/u1/bets/b1']['payout'], 34.0)
        self.assertEqual(st.docs['users/u1/bets/b2']['status'], 'lost')
        b3 = st.docs['users/u2/bets/b3']   # multipla: una selezione vinta, l'altra partita non ancora giocata
        self.assertEqual(b3['status'], 'open'); self.assertEqual(b3['legs'][0]['result'], 'won'); self.assertNotIn('result', b3['legs'][1])
        self.assertEqual(st.docs['users/u2/bets/b4']['status'], 'open')   # NBA: non toccata
        self.assertEqual(sorted(a[0] for a in sent), ['u1', 'u1'])
        s = st.docs[LS.STATE_DOC]
        self.assertEqual(s['settled'], {MID: 'done'}); self.assertEqual(s['scores'][MID]['completed'], True)
        # giro successivo: niente da fare
        calls.clear()
        out = LS.run(dt.datetime(2026, 12, 6, 16, 15, tzinfo=UTC), st, getter(scoreboard(), calls), lambda *a: sent.append(a))
        self.assertEqual(out['due'], 0); self.assertEqual(calls, [])

    def test_still_playing_waits(self):
        st, calls, sent = setup(), [], []
        LS.run(dt.datetime(2026, 12, 6, 15, 50, tzinfo=UTC), st, getter(scoreboard('STATUS_SECOND_HALF', 'in', False), calls), lambda *a: sent.append(a))
        self.assertEqual(st.docs['users/u1/bets/b1']['status'], 'open')
        self.assertEqual(st.docs[LS.STATE_DOC]['settled'], {})
        self.assertEqual(st.docs[LS.STATE_DOC]['scores'][MID]['state'], 'in')
        self.assertFalse(any('/summary' in c for c in calls))

    def test_postponed_closed_without_settling(self):
        st, calls, sent = setup(), [], []
        LS.run(dt.datetime(2026, 12, 6, 16, 0, tzinfo=UTC), st, getter(scoreboard('STATUS_POSTPONED', 'post', False), calls), lambda *a: None)
        self.assertEqual(st.docs[LS.STATE_DOC]['settled'][MID], 'done')
        self.assertEqual(st.docs['users/u1/bets/b1']['status'], 'open')

    def test_missing_match_counts_tries_then_gives_up(self):
        st, calls = setup(), []
        for i in range(LS.MAX_TRIES):
            LS.run(dt.datetime(2026, 12, 6, 16, 0 + i, tzinfo=UTC), st, getter(scoreboard(mid='1'), calls), lambda *a: None)
        self.assertEqual(st.docs[LS.STATE_DOC]['settled'][MID], LS.MAX_TRIES)
        self.assertEqual(LS.run(dt.datetime(2026, 12, 6, 16, 30, tzinfo=UTC), st, getter(scoreboard(), []), lambda *a: None)['due'], 0)

    def test_conflict_retries(self):
        st, calls = setup(), []
        real = st.update_if
        st.update_if = lambda p, d, v: False if p.endswith('b1') else real(p, d, v)
        LS.run(dt.datetime(2026, 12, 6, 16, 0, tzinfo=UTC), st, getter(scoreboard(), calls), lambda *a: None)
        self.assertNotIn(MID, st.docs[LS.STATE_DOC]['settled'])
        st.update_if = real
        LS.run(dt.datetime(2026, 12, 6, 16, 15, tzinfo=UTC), st, getter(scoreboard(), calls), lambda *a: None)
        self.assertEqual(st.docs['users/u1/bets/b1']['status'], 'won'); self.assertEqual(st.docs[LS.STATE_DOC]['settled'][MID], 'done')

    def test_espn_dates(self):
        self.assertEqual(LS.espn_dates('2026-12-06T14:00Z'), ['20261206'])
        self.assertEqual(LS.espn_dates('2026-12-07T00:30Z'), ['20261206', '20261207'])   # sera in Sudamerica

    def test_give_up_after_hours(self):
        self.assertEqual(LS.due({MID: {'t': KICK, 'lg': 'ita.1'}}, {}, dt.datetime(2026, 12, 7, 1, 0, tzinfo=UTC)), {})

    def test_state_pruned_to_fixture_list(self):
        st, calls = setup(settled={'old1': 'done', 'old2': 2}), []
        LS.run(dt.datetime(2026, 12, 6, 16, 0, tzinfo=UTC), st, getter(scoreboard(), calls), lambda *a: None)
        self.assertEqual(set(st.docs[LS.STATE_DOC]['settled']), {MID})

    def test_daily_live_fixtures(self):
        now = dt.datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
        fx = SP.parse_scoreboard(load('scoreboard_ita1_20261213.json'), 'ita.1')
        lv = RS.live_fixtures(fx, now)
        self.assertEqual(set(lv), {f['id'] for f in fx})
        self.assertEqual(lv['401875007'], {'t': '2026-12-13T11:30Z', 'lg': 'ita.1'})
        self.assertEqual(RS.live_fixtures(fx, now + dt.timedelta(days=3)), {})
        done = [dict(fx[0], state='post')]
        self.assertEqual(RS.live_fixtures(done, now), {})


if __name__ == '__main__':
    unittest.main()


class OfficialLineups(unittest.TestCase):
    """Formazione ufficiale tra 55 e 25 minuti prima del calcio d'inizio, scritta nella scheda della partita."""
    def test_read_once(self):
        st = setup()
        calls = []
        now = dt.datetime(2026, 12, 6, 13, 20, tzinfo=UTC)          # 40 minuti prima
        out = LS.run(now, st, getter(scoreboard(), calls), lambda *a: None)
        self.assertEqual(out['lineups'], [MID])
        doc = st.docs[f'sports/soccer/days/2026-12-06/matches/{MID}']
        self.assertEqual(doc['official']['home']['f'], '3-4-2-1'); self.assertEqual(len(doc['official']['away']['xi']), 11)
        self.assertEqual(doc['official']['home']['xi'][0], {'id': '205653', 'n': 'Justin Bijlow', 'pos': 'G', 'no': '1', 'fp': '1'})
        self.assertTrue(st.docs[LS.STATE_DOC]['lineups'][MID])
        calls.clear()
        self.assertEqual(LS.run(now + dt.timedelta(minutes=10), st, getter(scoreboard(), calls), lambda *a: None)['lineups'], [])
        self.assertFalse(any('summary' in u for u in calls))           # già letta: non si richiede

    def test_window(self):
        f = {MID: {'t': KICK, 'lg': 'ita.1'}}
        at = lambda m: dt.datetime(2026, 12, 6, 14, 0, tzinfo=UTC) - dt.timedelta(minutes=m)
        self.assertEqual(list(LS.lineups_due(f, {}, at(40))), [MID])
        self.assertEqual(LS.lineups_due(f, {}, at(70)), {}); self.assertEqual(LS.lineups_due(f, {}, at(10)), {})
        self.assertEqual(LS.lineups_due(f, {MID: True}, at(40)), {})
        self.assertIsNone(LS.official_lineups({'rosters': []}))


class Withdrawn(unittest.TestCase):
    """Formazione ufficiale: i consigliati su giocatori non titolari si ritirano (e non tornano al giro del giorno)."""
    def picks(self):
        pk = lambda pid, label, **k: {'matchId': MID, 'kind': 'player', 'key': 'sh', 'side': 'over', 'line': 1, 'playerId': pid, 'label': label,
                                      'home': 'Genoa', 'away': 'Torino', 'p': 0.86, **k}
        return [pk('205653', 'Bijlow almeno 1 tiro'), pk('999999', 'Panchinaro almeno 1 tiro'),
                {'matchId': MID, 'kind': 'goals', 'key': '1X', 'side': 'yes', 'label': '1X', 'p': 0.8},
                {**pk('999999', 'Altra partita'), 'matchId': '555'}]

    def test_live_ritira_i_non_titolari(self):
        st = setup()
        st.put('sports/soccer/days/2026-12-06', {'date': '2026-12-06', 'picks': self.picks()})
        LS.run(dt.datetime(2026, 12, 6, 13, 20, tzinfo=UTC), st, getter(scoreboard(), []), lambda *a: None)
        d = st.docs['sports/soccer/days/2026-12-06']
        self.assertEqual([p['label'] for p in d['picks']], ['Bijlow almeno 1 tiro', '1X', 'Altra partita'])
        self.assertEqual([(p['label'], p['withdrawn']) for p in d['withdrawn']], [('Panchinaro almeno 1 tiro', 'non titolare')])

    def test_nessun_ritiro_se_tutti_titolari(self):
        off = {'home': {'xi': [{'id': '1'}]}, 'away': {'xi': [{'id': '2'}]}}
        keep, out = LS.withdraw_nonstarters([{'matchId': MID, 'kind': 'player', 'playerId': '1'}], MID, off)
        self.assertEqual((len(keep), out), (1, []))
        self.assertEqual(LS.withdraw_nonstarters(None, MID, off), ([], []))

    def test_giro_del_giorno_li_rispetta(self):
        store = {'2026-12-06': [dict(p) for p in self.picks()[:3]]}
        store['2026-12-06'][1]['result'] = 'void'                       # già chiuso come rimborso dalla verifica immediata
        w = [{**self.picks()[1], 'withdrawn': 'non titolare'}]
        fresh = RS.apply_withdrawn('2026-12-06', self.picks(), store, w)
        self.assertEqual([p['label'] for p in fresh], ['Bijlow almeno 1 tiro', '1X', 'Altra partita'])
        self.assertEqual(store['2026-12-06'][1]['result'], 'withdrawn')  # nel registro: ritirato, fuori dai conti
        self.assertNotIn('result', store['2026-12-06'][0])
        v = RS.verification(store)
        self.assertEqual(v['tutto']['total']['n'], 0)                    # nessun vinto/perso: il ritirato non conta
        self.assertEqual(RS.apply_withdrawn('2026-12-06', self.picks(), store, []), self.picks())
