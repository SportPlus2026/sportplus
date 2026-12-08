"""Test del registro e della verifica dei suggerimenti, e delle assenze per la Home."""
import os, sys, tempfile, unittest, datetime as dt
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
import run_nba as R
from sportplus import season as S

def row(pid, **st):
    return {'id': pid, 'team': 'A', 'min': 30, **{k: 0.0 for k in S.STATS}, 'oreb': 0, 'tov': 0, **st}

class TestVerifica(unittest.TestCase):
    def test_esiti(self):
        with tempfile.TemporaryDirectory() as d:
            st = R.Store(d)
            today = dt.date.today().isoformat()
            picks = [{'gameId': 'g1', 'playerId': 'p1', 'market': 'pts', 'line': 24.5},
                     {'gameId': 'g1', 'playerId': 'p2', 'market': 'pra', 'line': 30.5},
                     {'gameId': 'g1', 'playerId': 'p3', 'market': 'pts', 'line': 10.5},   # non ha giocato
                     {'gameId': 'g2', 'playerId': 'p4', 'market': 'pts', 'line': 10.5}]   # partita non finita
            st.write({'date': today, 'picks': picks}, 'nba', 'suggestions', today + '.json')
            arch = [{'id': 'g1', 'date': today, 'teams': {}, 'players': [row('p1', pts=25), row('p2', pts=20, reb=6, ast=4)]}]
            v = R.verify_suggestions(st, arch)
            res = {p['playerId']: p.get('result') for p in st.read('nba', 'suggestions', today + '.json')['picks']}
            self.assertEqual(res, {'p1': 'vinto', 'p2': 'perso', 'p3': 'non giocato', 'p4': None})
            self.assertEqual(v['7']['total'], {'n': 2, 'won': 1, 'rate': 0.5})  # i non giocati non contano
            self.assertEqual(v['7']['byMarket']['pts']['n'], 1)
            # la linea esatta non è un Over vinto (es. 25 su 25,0 non capita con le mezze linee, ma 24,5 sì)
            v2 = R.verify_suggestions(st, arch)  # già verificati: non cambia nulla
            self.assertEqual(v2['7']['total'], v['7']['total'])

class TestAssenzeHome(unittest.TestCase):
    def test_solo_squadre_di_oggi_e_ruoli_veri(self):
        games = [{'game': {'home': {'name': 'Atlanta Hawks', 'abbr': 'ATL'}, 'away': {'name': 'Boston Celtics', 'abbr': 'BOS'}}}]
        inj = {'1': {'team': 'Atlanta Hawks', 'status': 'Out', 'name': 'Titolare', 'short': 'caviglia'},
               '2': {'team': 'Atlanta Hawks', 'status': 'Questionable', 'name': 'Riserva'},
               '3': {'team': 'Miami Heat', 'status': 'Out', 'name': 'Altra squadra'}}
        arch = [{'players': [row('1', pts=20, min=34), row('2', pts=3, min=8), row('3', pts=25, min=35)]}]
        out = R.key_absences(games, inj, arch)
        self.assertEqual([x['name'] for x in out], ['Titolare'])
        self.assertEqual((out[0]['ppg'], out[0]['mpg'], out[0]['team']), (20.0, 34.0, 'ATL'))

if __name__ == '__main__':
    unittest.main()
