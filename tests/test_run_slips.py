"""Schedine del giorno: si fissano una volta, poi si verificano con gli archivi veri (calcio 2-2, tennis Stoccolma, NBA)."""
import datetime as dt, json, os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
import run_slips as RS, run_nba as R, slips as SL
from soccer import parse as SP
from tennis import parse as TP

F = os.path.join(os.path.dirname(__file__), 'fixtures')
def load(*p):
    with open(os.path.join(F, *p)) as f:
        return json.load(f)


class DailySlips(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.store = R.Store(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_build_once_and_settle(self):
        sm = SP.compact_match(load('soccer', 'summary_ita1_401875017.json'), 'ita.1')            # 2-2, 4 gialli?
        tms = [m for m in TP.parse_scoreboard(load('tennis', 'scoreboard_atp_stockholm.json'))[0] if TP.is_valid_result(m)]
        tm = [m for m in tms if m['a']['n'] == 'Mika Brunold'][0]                                       # vince Gojo
        other = [m for m in tms if m['id'] != tm['id']][0]
        nba = {'id': 'n1', 'players': [{'id': 'p1', 'min': 30, **{k: 0.0 for k in R.S.STATS}, 'pts': 25.0}]}
        now = dt.datetime(2026, 12, 6, 10, 30, tzinfo=dt.timezone.utc)           # 11:30 italiane
        start = lambda h: (now + dt.timedelta(hours=h)).strftime('%Y-%m-%dT%H:%MZ')
        x = lambda sport, mid, label, p, leg: {'sport': sport, 'group': sport, 'groupName': sport, 'matchId': mid, 'start': start(3), 'match': 'M',
                                               'label': label, 'p': p, 'odds': None, 'book': None, 'leg': leg}
        pools = {
            'soccer': [x('calcio', sm['id'], 'Gol', 0.80, {'sport': 'soccer', 'gameId': sm['id'], 'kind': 'goals', 'key': 'gg', 'side': 'yes'})],
            'tennis': [x('tennis', tm['id'], 'Gojo vince', 0.75, {'sport': 'tennis', 'gameId': tm['id'], 'kind': 'win', 'side': 'b'}),
                       x('tennis', other['id'], 'Over 30,5 giochi', 0.62, {'sport': 'tennis', 'gameId': other['id'], 'kind': 'total', 'side': 'over', 'line': 30.5})],
            'nba': [x('nba', 'n1', 'Rossi Over 20,5 Punti', 0.70, {'gameId': 'n1', 'playerId': 'p1', 'market': 'pts', 'line': 20.5, 'side': 'over'})]}
        for sport, pl in pools.items():
            self.store.write(pl, 'slips', f'pool_{sport}_2026-12-06.json')
        pool = RS.load_pools(self.store, dt.date(2026, 12, 6))
        self.assertEqual(len(pool), 4)
        daily = {'2026-12-06': {'slips': RS.build_daily(pool, now)}}
        s = daily['2026-12-06']['slips']
        self.assertEqual([x['style'] for x in s], ['safe', 't23'])                    # nessuna selezione con quota: niente "Con quote reali"
        self.assertEqual({l['label'] for l in s[0]['legs']}, {'Gol', 'Gojo vince', 'Rossi Over 20,5 Punti'})   # le tre più probabili
        self.assertAlmostEqual(s[0]['p'], 0.8 * 0.75 * 0.7, places=6)
        # con le quote: la schedina "Con quote reali" usa solo quelle
        withodds = [dict(p_, odds=1.5, book='Pinnacle') if p_['label'] in ('Gojo vince', 'Rossi Over 20,5 Punti', 'Over 30,5 giochi') else p_ for p_ in pool]
        r = RS.build_daily(withodds, now)
        self.assertEqual([x['style'] for x in r], ['real', 'safe', 't23'])
        self.assertEqual({l['label'] for l in r[0]['legs']}, {'Gojo vince', 'Rossi Over 20,5 Punti', 'Over 30,5 giochi'})
        self.assertEqual(r[0]['bookOdds'], 3.38)
        self.assertEqual([x['style'] for x in RS.build_daily(withodds, now, {'real'})], ['real'])
        # archivi: calcio e tennis veri, NBA finta
        self.store.write({sm['id']: sm}, 'soccer', 'matches', 'ita.1', '2026.json')
        self.store.write({m['id']: m for m in tms}, 'tennis', 'matches', '2026.json')
        res = RS.Results(self.store)
        daily = RS.settle(daily, res)
        self.assertIsNone(daily['2026-12-06']['slips'][0]['result'])          # NBA non ancora in archivio
        self.store.write(nba, 'nba', 'games', str(R.SEASON), 'n1.json')
        daily = RS.settle(daily, RS.Results(self.store))
        safe = daily['2026-12-06']['slips'][0]
        self.assertEqual([l['result'] for l in safe['legs']], ['won', 'won', 'won']); self.assertEqual(safe['result'], 'won')
        v = RS.verification(daily, dt.date(2026, 12, 7))
        self.assertEqual(v['30']['total']['n'], sum(1 for x in daily['2026-12-06']['slips'] if x['result'] in ('won', 'lost')))
        self.assertEqual(v['30']['byStyle']['safe'], {'n': 1, 'won': 1, 'name': 'Più sicura', 'rate': 1.0})


    def test_mixed_soccer_nba(self):
        """Schedina mista: almeno una giocata NBA e una di calcio, nient'altro; se l'NBA manca non si fa (si aggiunge dopo)."""
        now = dt.datetime(2026, 12, 6, 16, 10, tzinfo=dt.timezone.utc)           # 17:10 italiane, lavoro NBA
        start = lambda h: (now + dt.timedelta(hours=h)).strftime('%Y-%m-%dT%H:%MZ')
        x = lambda sport, mid, label, p, h: {'sport': sport, 'group': 'ita.1' if sport == 'calcio' else sport, 'groupName': sport, 'matchId': mid,
                                             'start': start(h), 'match': 'M', 'label': label, 'p': p, 'odds': None, 'book': None, 'leg': {}}
        soccer = [x('calcio', 's1', 'Inter vince', 0.86, 3), x('calcio', 's2', 'Over 1,5', 0.84, 4), x('calcio', 's3', 'Milan o pareggio', 0.83, 3)]
        tennis = [x('tennis', 't1', 'Sinner vince', 0.95, 2)]
        nba = [x('nba', 'n1', 'Rossi Over 20,5 Punti', 0.68, 9)]
        self.assertNotIn('mix', [s['style'] for s in RS.build_daily(soccer + tennis, now)])      # niente NBA: niente mista
        r = {s['style']: s for s in RS.build_daily(soccer + tennis + nba, now)}
        self.assertEqual({l['sport'] for l in r['safe']['legs']}, {'calcio', 'tennis'})        # la più sicura resta la più probabile
        self.assertEqual(r['mix']['name'], 'Mista calcio + NBA')
        self.assertEqual(sorted(l['label'] for l in r['mix']['legs']), ['Inter vince', 'Over 1,5', 'Rossi Over 20,5 Punti'])
        self.assertAlmostEqual(r['mix']['p'], 0.86 * 0.84 * 0.68, places=6)


if __name__ == '__main__':
    unittest.main()


class Playable(unittest.TestCase):
    def test_minor_league_player_markets_excluded(self):
        x = lambda g, kind: {'sport': 'calcio', 'group': g, 'leg': {'kind': kind}}
        self.assertTrue(RS.playable(x('ita.1', 'player'))); self.assertFalse(RS.playable(x('afc.champions', 'player')))
        self.assertFalse(RS.playable(x('eng.3', 'stat'))); self.assertTrue(RS.playable(x('afc.champions', 'goals')))
        self.assertTrue(RS.playable({'sport': 'tennis', 'group': 'ATP-1', 'leg': {'kind': 'win'}}))
