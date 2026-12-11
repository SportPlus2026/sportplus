"""Verifica subito a fine partita: suggerimenti NBA, consigliati del calcio, schedine del giorno (ESPN simulato)."""
import datetime as dt, json, os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
import run_nba as R
import verify_now as V
from sportplus import season as S
from soccer import parse as SP

FL = os.path.join(os.path.dirname(__file__), 'fixtures', 'live')
FS = os.path.join(os.path.dirname(__file__), 'fixtures', 'soccer')
load = lambda d, n: json.load(open(os.path.join(d, n)))
SB_Y, SB_T, SUMMARY = load(FL, 'scoreboard_yesterday.json'), load(FL, 'scoreboard_today.json'), load(FL, 'summary_final.json')
GID = SUMMARY['header']['id']
SOC = load(FS, 'summary_ita1_401875017.json')
MID = '401875017'
NOW = dt.datetime(2026, 12, 8, 12, 0, tzinfo=dt.timezone.utc)


class TestVerifyNow(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.st = R.Store(self.dir)
        self.asked = []
        game = S.compact_game(SUMMARY, GID, '2026-12-07')
        self.p0 = game['players'][0]
        self.st.write({'date': '2026-12-07', 'picks': [
            {'gameId': GID, 'playerId': self.p0['id'], 'name': self.p0['name'], 'market': 'pts', 'line': self.p0['pts'] - 0.5, 'p': 0.6},
            {'gameId': GID, 'playerId': 'nessuno', 'name': 'Fuori', 'market': 'pts', 'line': 10.5, 'p': 0.6},
            {'gameId': '401937079', 'playerId': self.p0['id'], 'name': self.p0['name'], 'market': 'pts', 'line': 10.5, 'p': 0.6},
            {'gameId': GID, 'playerId': self.p0['id'], 'name': self.p0['name'], 'market': 'pts', 'line': self.p0['pts'] + 0.5, 'side': 'under', 'p': 0.6},
            {'gameId': GID, 'playerId': self.p0['id'], 'name': self.p0['name'], 'market': 'pts', 'line': self.p0['pts'] - 0.5, 'side': 'under', 'p': 0.6}]},
            'nba', 'suggestions', '2026-12-07.json')
        m = SP.compact_match(SOC, 'ita.1')
        self.st.write({'2026-12-06': [
            {'matchId': MID, 'league': 'ita.1', 'date': m['date'], 'kind': 'stat', 'key': 'sh', 'side': 'over', 'line': 1.5, 'label': 'Tiri Over 1,5', 'p': 0.9},
            {'matchId': '999', 'league': 'ita.1', 'date': '2026-12-08T11:30Z', 'kind': 'stat', 'key': 'sh', 'side': 'over', 'line': 1.5, 'label': 'appena iniziata', 'p': 0.9}]},
            'soccer', 'picks.json')
        nleg = {'sport': 'nba', 'group': 'nba', 'matchId': GID, 'start': '2026-12-08T00:00Z', 'label': 'nba',
                'leg': {'gameId': GID, 'playerId': self.p0['id'], 'market': 'pts', 'line': self.p0['pts'] - 0.5, 'side': 'over'}}
        sleg = {'sport': 'calcio', 'group': 'ita.1', 'matchId': MID, 'start': m['date'], 'label': 'calcio',
                'leg': {'sport': 'soccer', 'gameId': MID, 'kind': 'stat', 'key': 'sh', 'side': 'over', 'line': 1.5, 'scope': 'total'}}
        self.st.write({'2026-12-07': {'slips': [{'style': 'safe', 'name': 'Più sicura', 'p': 0.5, 'legs': [nleg, sleg]}]}}, 'slips', 'daily.json')

    def tearDown(self):
        shutil.rmtree(self.dir)

    def get(self, url):
        self.asked.append(url)
        if '/basketball/nba/scoreboard' in url:
            return SB_Y if 'dates=20261207' in url else SB_T if 'dates=20261208' in url else {'events': []}
        if '/basketball/nba/summary' in url:
            return SUMMARY if url.endswith(GID) else None
        if '/soccer/ita.1/summary' in url:
            return SOC if url.endswith(MID) else None
        raise AssertionError('richiesta inattesa ' + url)

    def test_all(self):
        pub = {}
        out = V.run(self.st, self.get, NOW, publish={'nba': lambda v: pub.update(nba=v), 'soccer': lambda v: pub.update(soccer=v),
                                                      'slips': lambda d, v: pub.update(slips=v)})
        self.assertEqual(set(out), {'nba', 'soccer', 'slips'})
        nba = self.st.read('nba', 'suggestions', '2026-12-07.json')['picks']
        self.assertEqual([p.get('result') for p in nba], ['vinto', 'non giocato', None, 'vinto', 'perso'])   # Under: vinto sotto la linea
        self.assertEqual(pub['nba']['tutto']['total'], {'n': 3, 'won': 2, 'rate': round(2 / 3, 4)})
        soc = self.st.read('soccer', 'picks.json')['2026-12-06']
        self.assertEqual(soc[0]['result'], 'won'); self.assertNotIn('result', soc[1])
        self.assertFalse(any('event=999' in u for u in self.asked))                         # iniziata da poco: nemmeno chiesta
        self.assertEqual(pub['soccer']['tutto']['total']['n'], 1)
        sl = self.st.read('slips', 'daily.json')['2026-12-07']['slips'][0]
        self.assertEqual([x['result'] for x in sl['legs']], ['won', 'won']); self.assertEqual(sl['result'], 'won')
        self.assertEqual(pub['slips']['tutto']['total']['won'], 1)
        # secondo giro: niente di nuovo da scrivere
        pub.clear()
        self.assertEqual(V.run(self.st, self.get, NOW, publish={'nba': lambda v: pub.update(nba=v), 'soccer': lambda v: pub.update(soccer=v),
                                                                'slips': lambda d, v: pub.update(slips=v)}), {})
        self.assertEqual(pub, {})

    def test_unfinished_not_verified(self):
        """Partita NBA non finita sul tabellone: il riepilogo non si legge nemmeno (niente esiti a metà partita)."""
        self.st.write({'date': '2026-12-08', 'picks': [{'gameId': '401937079', 'playerId': 'x', 'name': 'X', 'market': 'pts', 'line': 1.5, 'p': 0.6}]},
                      'nba', 'suggestions', '2026-12-08.json')
        V.run(self.st, self.get, NOW, publish={})
        self.assertFalse(any('summary?event=401937079' in u for u in self.asked))
        self.assertNotIn('result', self.st.read('nba', 'suggestions', '2026-12-08.json')['picks'][0])


if __name__ == '__main__':
    unittest.main()


class TestReportClosed(unittest.TestCase):
    def test_marker(self):
        import live_nba as L
        with tempfile.NamedTemporaryFile('r+', delete=False) as fh:
            os.environ['GITHUB_OUTPUT'] = fh.name
        try:
            self.assertFalse(L.report_closed({'finals': [{'game': '1', 'error': 'box score incompleto'}]}))
            self.assertEqual(open(fh.name).read(), '')
            self.assertTrue(L.report_closed({'finals': [{'game': '1', 'bets': 0}]}))
            self.assertEqual(open(fh.name).read(), 'closed=1\n')
        finally:
            del os.environ['GITHUB_OUTPUT']; os.remove(fh.name)
