"""Eurolega: lettura delle fonti ufficiali (risposte vere salvate) e tabellone come l'NBA."""
import datetime as dt, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from euroleague import source as E, calib as C
import euroleague_board as EB
import run_euroleague as RE
from sportplus import bets as BT, model2 as M2

F = os.path.join(os.path.dirname(__file__), 'fixtures', 'euroleague')
def load(n):
    with open(os.path.join(F, n)) as f:
        return json.load(f)


class Fonti(unittest.TestCase):
    def setUp(self):
        self._get = E.get

    def tearDown(self):
        E.get = self._get

    def test_calendario(self):
        E.get = lambda url: load('games.json')
        s = E.schedule('E2026')
        g = next(x for x in s if x['code'] == 1)
        self.assertEqual((g['id'], g['home']['id'], g['away']['id'], g['played']), ('E2026_1', 'RED', 'ZAL', True))
        self.assertEqual(g['date'], '2026-09-24')                       # giorno a Roma
        b = next(x for x in s if x['code'] == 379)
        self.assertEqual((b['home']['abbr'], b['away']['short'], b['played']), ('BAR', 'Partizan', False))
        self.assertTrue(b['home']['crest'].startswith('https://media-cdn.incrowdsports.com/'))

    def test_giocatori(self):
        E.get = lambda url: load('people.json')
        p = E.people('E2026')
        x = p['P015573']
        self.assertEqual((x['name'], x['pos'], x['team']), ('Dain Dainja', 'C', 'BAR'))
        self.assertTrue(all(v['pos'] in ('G', 'F', 'C', None) for v in p.values()))

    def test_nomi(self):
        self.assertEqual(E._name('MOTLEY, JOHNATHAN'), 'Johnathan Motley')
        self.assertEqual(E._name('CLARK III, JIMMY'), 'Jimmy Clark III')
        self.assertEqual(E._name('WRIGHT IV, MCKINLEY'), 'McKinley Wright IV')
        self.assertEqual(E.fix_name('Mckinley Wright Iv'), 'McKinley Wright IV')
        self.assertEqual(E.fix_name('Jean-Baptiste Doe'), 'Jean-Baptiste Doe')

    def test_tabellino(self):
        game = {'id': 'E2026_1', 'season': 'E2026', 'code': 1, 'utc': '2026-09-24T18:00:00Z', 'date': '2026-09-24',
                'home': {'id': 'RED'}, 'away': {'id': 'ZAL'}, 'phase': 'RS', 'round': 1}
        g = E.parse_boxscore(load('boxscore_1.json'), game, {'P011157': {'pos': 'C'}})
        self.assertEqual((g['teams']['RED']['pts'], g['teams']['ZAL']['pts']), (77.0, 83.0))     # come il punteggio finale
        self.assertEqual(g['teams']['RED']['opp'], 'ZAL')
        m = next(p for p in g['players'] if p['id'] == 'P011157')
        self.assertEqual((m['name'], m['role'], m['min'], m['pts'], m['fga'], m['tpa'], m['ast']), ('Johnathan Motley', 'C', 14.13, 2.0, 7.0, 2.0, 2.0))
        self.assertTrue(m['starter'])
        self.assertGreater(g['teams']['RED']['poss'], 60)
        self.assertNotIn('tov', m)
        self.assertIsNone(E.parse_boxscore({'Stats': []}, game, {}))
        self.assertIsNone(E.parse_boxscore(load('boxscore_1.json'), dict(game, home={'id': 'XXX'}), {}))

    def test_stagione(self):
        self.assertEqual(E.season_code(dt.date(2026, 12, 17)), 'E2026')
        self.assertEqual(E.season_code(dt.date(2027, 3, 1)), 'E2026')
        self.assertEqual(E.season_code(dt.date(2027, 7, 1)), 'E2027')
        self.assertEqual(RE.seasons_for(dt.date(2026, 12, 17)), ['E2024', 'E2025', 'E2026'])


class Tabellone(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = load('sample.json')
        cls.arch, cls.people = s['archive'], s['people']
        t = lambda x: {'id': x, 'name': x, 'short': x, 'abbr': x, 'crest': 'https://media-cdn.incrowdsports.com/a.png', 'score': None}
        cls.sched = [{'id': 'E2026_999', 'season': 'E2026', 'code': 999, 'utc': '2026-12-11T19:30:00Z', 'date': '2026-12-11', 'round': 15,
                      'phase': 'RS', 'played': False, 'home': t('PAR'), 'away': t('BAR')}]
        cls.store = RE.Store(tempfile.mkdtemp())
        EB.publish(cls.store, dt.date(2026, 12, 11), cls.arch, cls.sched, cls.people, dry=True, days_ahead=0)
        cls.day = cls.store.read('out', 'el_day_2026-12-11.json')
        cls.game = cls.store.read('out', 'el_game_E2026_999.json')

    def test_giornata(self):
        self.assertEqual(self.day['league'], 'euroleague')
        self.assertEqual(self.day['picks'], [])                          # niente ★: nessuna linea di riferimento
        self.assertEqual(self.day['safe'], [])                           # sicure spente: non hanno passato il test
        g = self.day['games'][0]
        self.assertEqual((g['league'], g['state'], g['home']['abbr'], g['away']['abbr']), ('euroleague', 'pre', 'PAR', 'BAR'))
        self.assertTrue(g['home']['logo'].startswith('https://'))
        self.assertIsNotNone(g['paceInfo']); self.assertEqual(set(g['roleD']), {'PAR', 'BAR'})

    def test_giocatori_come_nba(self):
        ps = self.game['players']
        self.assertGreater(len(ps), 12)
        p = ps[0]
        self.assertIn(p['role'], ('G', 'F', 'C'))
        self.assertEqual(len(p['log'][0]), 19)                          # stesse colonne del registro NBA
        self.assertTrue(all(r[15] is None for r in p['log']))           # niente 1° quarto
        m = p['markets']['pts']
        self.assertEqual(m['cal'], C.CAL['pts'])                         # il telefono ricalcola con la taratura dell'Eurolega
        self.assertEqual(m['lineSource'], 'stima'); self.assertNotIn('v2', m)
        self.assertEqual(m['p'], round(M2.p_cal('pts', m['projection'], m['sd'], m['line'], m['rates']['L20'], C.CAL), 4))
        self.assertFalse(any(k.startswith('q1') for k in p['markets']))
        self.assertTrue(p['nbaId'] is None or p['nbaId'].startswith('https://'))
        self.assertTrue(all(x['five'] for x in (self.game['game']['home'], self.game['game']['away'])))
        self.assertEqual(set(self.game['vsRole']), {'PAR', 'BAR'})

    def test_giocate_si_chiudono(self):
        g = self.arch[-1]
        p = g['players'][0]
        self.assertEqual(BT.game_sport(g), 'euroleague')
        leg = {'sport': 'euroleague', 'gameId': g['id'], 'playerId': p['id'], 'market': 'pts', 'side': 'over', 'line': p['pts'] - 0.5}
        upd = BT.settle_bet({'status': 'open', 'kind': 'single', 'stake': 10, 'odds': 2.0, 'legs': [leg]}, {g['id']: g})
        self.assertEqual(upd['status'], 'won')
        self.assertIsNone(BT.game_for({**leg, 'sport': None}, {g['id']: g}))     # una selezione NBA non si chiude con l'Eurolega

    def test_assente_ultima_partita(self):
        cur = [g for g in self.arch if 'BAR' in g['teams']]
        last = max(cur, key=lambda g: g['utc'])
        played = {p['id'] for p in last['players'] if p['team'] == 'BAR'}
        rows = [{'min': 25.0}] * 5
        self.assertFalse(EB.missing_last(self.arch, 'BAR', next(iter(played)), rows))
        self.assertTrue(EB.missing_last(self.arch, 'BAR', 'Pnessuno', rows))
        self.assertFalse(EB.missing_last(self.arch, 'BAR', 'Pnessuno', [{'min': 5.0}] * 5))     # senza un ruolo vero non conta


if __name__ == '__main__':
    unittest.main()
