"""Giro NBA pre-partita: i consigli delle partite già iniziate non cambiano; segno delle partite aggiornate."""
import datetime as dt, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
import run_nba as R

NOW = dt.datetime(2026, 12, 9, 1, 30, tzinfo=dt.timezone.utc)


def pick(gid, pid, ev=0.05, p=0.6, **k):
    return {'gameId': gid, 'playerId': pid, 'name': pid, 'market': 'pts', 'line': 10.5, 'p': p, 'ev': ev, **k}


class TestPrePartita(unittest.TestCase):
    def setUp(self):
        self.store = R.Store(tempfile.mkdtemp())
        self.games = [{'id': 'early', 'date': '2026-12-09T00:00Z', 'state': 'pre'},     # già iniziata (orario passato)
                      {'id': 'live', 'date': '2026-12-09T03:00Z', 'state': 'in'},       # in corso per ESPN
                      {'id': 'late', 'date': '2026-12-09T02:00Z', 'state': 'pre'}]
        self.store.write({'date': '2026-12-08', 'picks': [pick('early', 'a', 0.09, result='vinto'), pick('late', 'b', 0.02), pick('live', 'c', 0.01)],
                          'safe': [pick('early', 's1', p=0.91), pick('late', 's2', p=0.90)]}, 'nba', 'suggestions', '2026-12-08.json')

    def test_partite_iniziate_restano_come_registrate(self):
        doc = {'date': '2026-12-08', 'games': self.games,
               'picks': [pick('late', 'x', 0.08), pick('early', 'nuovo', 0.2)],
               'safe': [pick('late', 's3', p=0.93), pick('early', 's4', p=0.92), pick('late', 's1', p=0.95)]}
        R.freeze_started(self.store, doc, NOW)
        self.assertEqual([(p['gameId'], p['playerId']) for p in doc['picks']], [('early', 'a'), ('late', 'x'), ('live', 'c')])
        self.assertEqual(doc['picks'][0]['result'], 'vinto')                   # l'esito già scritto non si perde
        self.assertEqual([p['playerId'] for p in doc['safe']], ['s1', 's3'])    # s1 resta quella registrata, niente doppioni

    def test_nessun_cambio_prima_delle_partite(self):
        doc = {'date': '2026-12-08', 'games': [dict(g, state='pre', date='2026-12-09T05:00Z') for g in self.games],
               'picks': [pick('late', 'x')], 'safe': []}
        R.freeze_started(self.store, doc, NOW)
        self.assertEqual([p['playerId'] for p in doc['picks']], ['x'])

    def test_senza_registro_precedente(self):
        doc = {'date': '2026-12-01', 'games': self.games, 'picks': [pick('late', 'x')], 'safe': []}
        self.assertEqual(R.freeze_started(self.store, doc, NOW)['picks'], [pick('late', 'x')])

    def test_massimo_10_sicure(self):
        self.store.write({'date': '2026-12-08', 'picks': [], 'safe': [pick('early', f'o{i}', p=0.9) for i in range(8)]}, 'nba', 'suggestions', '2026-12-08.json')
        doc = {'date': '2026-12-08', 'games': self.games, 'picks': [], 'safe': [pick('late', f'n{i}', p=0.91) for i in range(5)]}
        R.freeze_started(self.store, doc, NOW)
        self.assertEqual(len(doc['safe']), 10)
        self.assertEqual(sum(p['gameId'] == 'early' for p in doc['safe']), 8)

    def test_segno_pre_partita(self):
        doc = {'games': [{'id': 'a', 'date': '2026-12-09T02:00Z', 'state': 'pre'}, {'id': 'b', 'date': '2026-12-09T03:30Z', 'state': 'pre'},
                         {'id': 'c', 'date': '2026-12-09T01:00Z', 'state': 'in'}, {'id': 'd', 'date': '2026-12-09T01:00Z', 'state': 'pre'},
                         {'id': 'e', 'date': '2026-12-09T02:25Z', 'state': 'pre'}]}
        self.assertEqual(set(R.mark_pre(doc, NOW)), {'a'})          # entro 50 minuti (e a 55: troppo presto) e non ancora iniziata


if __name__ == '__main__':
    unittest.main()


class TestPagella(unittest.TestCase):
    def day(self, market, side, n, won, p, kind='picks'):
        return {'date': '2026-12-01', kind: [{'market': market, 'side': side, 'p': p, 'result': 'vinto' if i < won else 'perso'} for i in range(n)]}

    def test_sospeso_solo_con_30_giocate_e_scarto_vero(self):
        r = R.report_card([self.day('pts', 'over', 40, 18, 0.62), self.day('reb', 'under', 29, 5, 0.6), self.day('ast', 'over', 40, 23, 0.6),
                           self.day('pra', 'over', 35, 33, 0.9, 'safe'), self.day('tpm', 'over', 40, 30, 0.9, 'safe')])
        self.assertEqual(r['star|pts|over']['status'], 'sospeso')       # 45% contro 62% su 40
        self.assertEqual(r['star|reb|under']['status'], 'in prova')     # meno di 30, anche se va male
        self.assertEqual(r['star|ast|over']['status'], 'attivo')        # 57,5% contro 60%: nella norma
        self.assertEqual(r['safe|pra|over']['status'], 'attivo')
        self.assertEqual(r['safe|tpm|over']['status'], 'sospeso')       # 75% contro 90%
        self.assertEqual((r['star|pts|over']['n'], r['star|pts|over']['won']), (40, 18))

    def test_non_giocati_non_contano(self):
        d = {'date': 'x', 'picks': [{'market': 'pts', 'p': 0.6, 'result': 'non giocato'}, {'market': 'pts', 'p': 0.6}]}
        self.assertEqual(R.report_card([d]), {})

    def test_sospeso_blocca_stelle_e_sicure(self):
        import json
        from sportplus import board as B
        rep = R.report_card([self.day('pts', 'over', 40, 18, 0.62)])
        sus = R.suspended_from(rep)
        self.assertIn('vinte 18 su 40 (45%) contro il 62% promesso', sus['star|pts|over'])
        F = os.path.join(os.path.dirname(__file__), 'fixtures', 'nba')
        games = [json.load(open(os.path.join(F, f))) for f in ('board_game.json', 'board_game2.json')]
        before = R.safe_picks(games)
        mk = before[0]['market']
        try:
            B.SUSPENDED.clear(); B.SUSPENDED[f'safe|{mk}|over'] = 'sospeso'
            self.assertFalse(any(x['market'] == mk for x in R.safe_picks(games)))
        finally:
            B.SUSPENDED.clear()
