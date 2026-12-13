"""Calcio: medie di squadre e giocatori, formazioni, le 3 giocate, foto libere, arbitri."""
import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from soccer import parse as SP, insights as IN, photos as PH, referees as RF, board as SB, players_model as PM

F = os.path.join(os.path.dirname(__file__), 'fixtures', 'soccer')
load = lambda n: json.load(open(os.path.join(F, n)))
M1 = SP.compact_match(load('summary_ita1_401875017.json'), 'ita.1')
M2 = SP.compact_match(load('summary_ita1_401875029.json'), 'ita.1')
NOW = '2026-12-20T12:00Z'


def fake(mid, date, h, a, sh, sa, stats_h, stats_a, neutral=False):
    return {'id': mid, 'date': date, 'neutral': neutral, 'home': {'id': h, 'name': h, 'abbr': h[:3].upper()}, 'away': {'id': a, 'name': a, 'abbr': a[:3].upper()},
            'score': [sh, sa], 'stats': {'home': stats_h, 'away': stats_a}, 'players': []}


S = lambda sh, sot, cor, fo, yc: {'sh': sh, 'sot': sot, 'cor': cor, 'fo': fo, 'yc': yc, 'rc': 0}


class TestLineups(unittest.TestCase):
    def test_parse(self):
        lu = M1['lu']
        self.assertEqual(lu['home']['f'], '3-4-2-1'); self.assertEqual(lu['away']['f'], '3-5-2')
        self.assertEqual(len(lu['home']['xi']), 11)
        self.assertEqual(lu['home']['xi'][0], ['205653', 'G', '1', '1'])     # portiere, maglia 1
        self.assertIsNone(SP.lineups({'rosters': [{'homeAway': 'home', 'roster': [{'starter': True}] * 5}]}))

    def test_view_and_last(self):
        tid = M1['home']['id']
        m, side = IN.last_lineup(tid, [M2, M1])
        self.assertIs(m, M1); self.assertEqual(side, 'home')
        v = IN.lineup_view(m, side, {'205653': {'u': 'https://upload.wikimedia.org/x.jpg', 'a': 'A', 'l': 'CC BY-SA 4.0'}})
        self.assertEqual(v['f'], '3-4-2-1'); self.assertEqual(v['opp'], M1['away']['name']); self.assertTrue(v['home'])
        self.assertEqual(v['xi'][0]['n'], 'Justin Bijlow'); self.assertEqual(v['xi'][0]['no'], '1'); self.assertIn('ph', v['xi'][0])
        self.assertNotIn('ph', v['xi'][1])
        self.assertIsNone(IN.lineup_view(dict(M1, lu={}), 'home'))

    def test_scoreboard_second_color(self):
        fx = SP.parse_scoreboard(load('scoreboard_ita1_20261213.json'), 'ita.1')
        self.assertTrue(all(f['home'].get('alt', '').startswith('#') for f in fx if f['home']))


class TestTeamProfile(unittest.TestCase):
    def setUp(self):
        self.ms = [fake('1', '2026-12-01T19:00Z', 'aaa', 'bbb', 2, 1, S(15, 6, 7, 10, 2), S(9, 3, 4, 14, 3)),
                   fake('2', '2026-12-08T19:00Z', 'ccc', 'aaa', 0, 0, S(11, 2, 5, 12, 1), S(7, 1, 3, 16, 4)),
                   fake('3', '2026-12-15T19:00Z', 'aaa', 'ddd', 3, 0, S(21, 9, 9, 8, 0), S(5, 1, 2, 11, 2)),
                   fake('4', '2026-12-25T19:00Z', 'aaa', 'eee', 1, 1, S(1, 1, 1, 1, 1), S(1, 1, 1, 1, 1))]   # nel futuro: esclusa

    def test_for_against_home_away(self):
        p = IN.team_profile('aaa', self.ms, NOW)
        self.assertEqual(p['all']['n'], 3)
        self.assertEqual(p['all']['for']['sh'], round((15 + 7 + 21) / 3, 2))       # tiri fatti
        self.assertEqual(p['all']['against']['sh'], round((9 + 11 + 5) / 3, 2))   # tiri concessi
        self.assertEqual(p['all']['against']['fo'], round((14 + 12 + 11) / 3, 2)) # falli subiti = falli degli avversari
        self.assertEqual(p['all']['for']['g'], round(5 / 3, 2)); self.assertEqual(p['all']['against']['g'], round(1 / 3, 2))
        self.assertEqual(p['home']['n'], 2); self.assertEqual(p['away']['n'], 1)
        self.assertEqual(p['away']['for']['cor'], 3); self.assertEqual(p['away']['against']['cor'], 5)
        self.assertEqual(p['last'][0][:5], ['2026-12-15', 'DDD', 1, 3, 0]); self.assertEqual(p['last'][0][11], 'ddd')

    def test_neutral_and_missing_stats(self):
        ms = self.ms[:3] + [dict(fake('5', '2026-12-18T19:00Z', 'aaa', 'fff', 1, 0, S(10, 5, 5, 10, 1), S(10, 5, 5, 10, 1)), neutral=True),
                            dict(fake('6', '2026-12-19T19:00Z', 'ggg', 'aaa', 1, 0, {}, {}), stats=None)]
        p = IN.team_profile('aaa', ms, NOW)
        self.assertEqual(p['all']['n'], 4); self.assertEqual(p['home']['n'], 2)  # campo neutro: solo nel totale; senza statistiche: esclusa

    def test_league_average(self):
        a = IN.league_average(self.ms, NOW)
        self.assertEqual(a['n'], 3); self.assertEqual(a['sh'], round((15 + 9 + 11 + 7 + 21 + 5) / 6, 2))


class TestPlayerForm(unittest.TestCase):
    def test_form(self):
        tid = M1['home']['id']
        idx = IN.player_index([M1, M2], ['205653', '275444'])
        f = IN.player_form(idx['275444'], NOW)
        row = next(p for p in M1['players'] if p[0] == '275444')
        I = IN.I
        self.assertEqual(f['all']['n'], 1); self.assertEqual(f['all']['sh'], row[I['sh']] or 0); self.assertEqual(f['all']['fs'], row[I['fs']] or 0)
        self.assertEqual(f['home']['n'], 1); self.assertEqual(f['away']['n'], 0)
        self.assertEqual(f['last'][0][:3], [M1['date'][:10], M1['away']['abbr'], 1]); self.assertEqual(f['last'][0][9], M1['away']['name'])   # nome intero dell'avversario
        self.assertEqual(IN.player_form([], NOW)['all'], {'n': 0})
        # testa a testa contro l'avversaria di stasera (tutte le stagioni)
        h = IN.player_form(idx['275444'], NOW, opp_id=M1['away']['id'])['h2h']
        self.assertEqual(h['n'], 1); self.assertEqual(h['sh'], row[I['sh']] or 0); self.assertEqual(h['last'][0][9], M1['away']['name'])
        self.assertEqual(IN.player_form(idx['275444'], NOW, opp_id='nessuna')['h2h'], {'n': 0, 'last': []})
        self.assertNotIn('h2h', IN.player_form(idx['275444'], NOW))

    def test_per90(self):
        mk = lambda d, mins, sh: ({'date': d, 'home': {'id': 'x', 'abbr': 'X'}, 'away': {'id': 'y', 'abbr': 'Y'}},
                                  ['p', 'P', 'home', 'F', 1, 0, mins, 0, 0, sh, 0, 1, 2, 0, 0, 0, 0, 0])
        f = IN.player_form([mk('2026-12-01T00:00Z', 45, 2), mk('2026-12-05T00:00Z', 45, 1)], NOW)
        self.assertEqual(f['all']['sh'], 1.5); self.assertEqual(f['all']['sh90'], 3.0); self.assertEqual(f['all']['fs'], 2.0)


class TestTopPicks(unittest.TestCase):
    def test_three_distinct(self):
        c = [(0.80, 'player', 'fo', 'over', 1, 'A almeno 1 fallo', 'a'), (0.79, 'player', 'sh', 'over', 1, 'A almeno 1 tiro', 'a'),
             (0.75, 'stat', 'sh', 'over', 20.5, 'Tiri partita Over 20,5'), (0.74, 'stat', 'sh', 'under', 26.5, 'Tiri partita Under 26,5'),
             (0.95, 'stat', 'fo', 'over', 15.5, 'troppo sicura'), (0.70, 'player', 'fo', 'over', 1, 'B almeno 1 fallo', 'b'),
             (0.66, 'stat', 'yc', 'over', 2.5, 'Cartellini Over 2,5'), (0.50, 'stat', 'sot', 'over', 7.5, 'poco probabile')]
        t = IN.top_picks(c)
        self.assertEqual([x['label'] for x in t], ['A almeno 1 fallo', 'Tiri partita Over 20,5', 'Cartellini Over 2,5'])
        self.assertEqual(t[0]['minOdds'], 1.25); self.assertEqual(t[0]['playerId'], 'a'); self.assertIsNone(t[1]['playerId'])

    def test_from_real_board(self):
        """Le 3 giocate di una partita vera: stesse candidate dei consigliati."""
        from soccer import model as SM, stats_model as ST
        fx = SP.parse_scoreboard(load('scoreboard_ita1_20261213.json'), 'ita.1')[0]
        ms = [M1, M2]
        rates = PM.PlayerRates()
        for m in ms:
            rates.add(m)
        rates.at(NOW)
        b = {'goals': SB.goal_board(fx, SM.GoalRatings().fit(ms, NOW)), 'stats': SB.stats_board(fx, ST.StatRatings().fit(ms, NOW)),
             'players': SB.players_board(fx, rates, ms)}
        t = IN.top_picks(SB.candidate_picks(fx, b))
        self.assertLessEqual(len(t), 3)
        self.assertTrue(all(IN.TOP_BAND[0] <= x['p'] <= IN.TOP_BAND[1] for x in t))


class TestPhotos(unittest.TestCase):
    def test_wikidata(self):
        d = {'results': {'bindings': [{'e': {'value': '123'}, 'img': {'value': 'http://commons.wikimedia.org/wiki/Special:FilePath/Lautaro%20Mart%C3%ADnez%202023.jpg'}},
                                      {'e': {'value': '123'}, 'img': {'value': 'http://commons.wikimedia.org/wiki/Special:FilePath/A%20prima.jpg'}},
                                      {'e': {'value': 'abc'}, 'img': {'value': 'http://commons.wikimedia.org/wiki/Special:FilePath/X.jpg'}}]}}
        self.assertEqual(PH.parse_wikidata(d), {'123': 'A prima.jpg'})

    def test_commons(self):
        d = {'query': {'normalized': [{'from': 'File:A_b.jpg', 'to': 'File:A b.jpg'}], 'pages': {
            '1': {'title': 'File:A b.jpg', 'imageinfo': [{'thumburl': 'https://upload.wikimedia.org/t/A_b.jpg', 'descriptionurl': 'https://commons.wikimedia.org/wiki/File:A_b.jpg',
                                                         'extmetadata': {'Artist': {'value': '<a href="x">Mario &amp; Co</a>'}, 'LicenseShortName': {'value': 'CC BY-SA 4.0'}}}]},
            '2': {'title': 'File:Senza.jpg', 'imageinfo': [{'thumburl': 'https://upload.wikimedia.org/t/S.jpg', 'extmetadata': {}}]},
            '4': {'title': 'File:Nuovo.jpg', 'imageinfo': [{'thumburl': 'https://thumb.wikimedia.org/w/120px-N.jpg?utm_source=x', 'extmetadata': {'LicenseShortName': {'value': 'CC BY 2.0'}}}]},
            '3': {'title': 'File:Altro.jpg', 'imageinfo': [{'thumburl': 'https://altrove.com/x.jpg', 'extmetadata': {'LicenseShortName': {'value': 'CC0'}}}]}}}}
        got = PH.parse_imageinfo(d)
        self.assertEqual(got['A b.jpg']['a'], 'Mario & Co'); self.assertEqual(got['A b.jpg']['l'], 'CC BY-SA 4.0')
        self.assertIn('A_b.jpg', got)                 # anche con il nome come era stato chiesto
        self.assertEqual(got['Nuovo.jpg']['u'], 'https://thumb.wikimedia.org/w/120px-N.jpg')   # nuovo indirizzo delle miniature, senza tracciamento
        self.assertNotIn('Senza.jpg', got)            # senza licenza: non si usa
        self.assertNotIn('Altro.jpg', got)            # miniatura fuori da Commons: non si usa


FD = [{'utcDate': '2026-12-13T19:45:00Z', 'status': 'TIMED', 'homeTeam': {'name': 'FC Internazionale Milano', 'shortName': 'Inter', 'tla': 'INT'},
       'awayTeam': {'name': 'AC Milan', 'shortName': 'Milan', 'tla': 'MIL'}, 'referees': [{'id': 7, 'name': 'Daniele Chiffi', 'type': 'REFEREE', 'nationality': 'Italy'}]},
      {'utcDate': '2026-12-06T11:30:00Z', 'status': 'FINISHED', 'homeTeam': {'name': 'Genoa CFC', 'shortName': 'Genoa', 'tla': 'GEN'},
       'awayTeam': {'name': 'Torino FC', 'shortName': 'Torino', 'tla': 'TOR'},
       'referees': [{'id': 9, 'name': 'Assistente', 'type': 'ASSISTANT_REFEREE_N1'}, {'id': 7, 'name': 'Daniele Chiffi', 'type': 'REFEREE'}]},
      {'utcDate': '2026-12-07T17:00:00Z', 'status': 'FINISHED', 'homeTeam': {'name': 'Juventus FC', 'shortName': 'Juventus', 'tla': 'JUV'},
       'awayTeam': {'name': 'SSC Napoli', 'shortName': 'Napoli', 'tla': 'NAP'}, 'referees': []}]


class TestOtherStarters(unittest.TestCase):
    def test_others(self):
        """Titolari del campetto fuori dai probabili: con statistiche, mai i portieri, mai chi è già tra i probabili."""
        rates = PM.PlayerRates()
        for m in (M1, M2):
            rates.add(m)
        rates.at(NOW)
        tid = M1['home']['id']
        xi = [x[0] for x in M1['lu']['home']['xi']]
        have = {xi[1], xi[2]}
        rows = SB.other_starters(tid, [M2, M1], xi, have, rates)
        ids = [r['id'] for r in rows]
        self.assertNotIn(xi[0], ids)                       # portiere
        self.assertFalse(have & set(ids))                  # già tra i probabili
        self.assertTrue(rows and all(r['other'] and r['role'] != 'POR' and r['exp'] and r['starts'].endswith('/1') for r in rows))
        self.assertEqual(SB.other_starters(tid, [M1], [], set(), rates), [])


class TestPhotosByBirth(unittest.TestCase):
    def test_match(self):
        row = lambda q, f, d, l: {'p': {'value': q}, 'img': {'value': 'http://commons.wikimedia.org/wiki/Special:FilePath/' + f}, 'dob': {'value': d + 'T00:00:00Z'}, 'l': {'value': l}}
        idx = PH.parse_year({'results': {'bindings': [
            row('Q1', 'Lautaro.jpg', '1997-08-22', 'Lautaro Martínez'), row('Q1', 'Lautaro.jpg', '1997-08-22', 'Lautaro Javier Martínez'),
            row('Q2', 'Rossi.jpg', '1997-08-22', 'Mario Rossi'), row('Q3', 'Bianchi1.jpg', '2000-01-01', 'Luca Bianchi'),
            row('Q4', 'Bianchi2.jpg', '2000-01-01', 'Luca Bianchi')]}})
        self.assertEqual(len(idx['1997-08-22']), 2)
        self.assertEqual(PH.match_by_dob('Lautaro Martínez', '1997-08-22', idx), 'Lautaro.jpg')
        self.assertEqual(PH.match_by_dob('L. Martinez', '1997-08-22', idx), 'Lautaro.jpg')      # cognome uguale, stessa data
        self.assertIsNone(PH.match_by_dob('Lautaro Martínez', '1997-08-23', idx))                # data diversa: no
        self.assertIsNone(PH.match_by_dob('Giorgio Verdi', '1997-08-22', idx))                   # nome diverso: no
        self.assertIsNone(PH.match_by_dob('Luca Bianchi', '2000-01-01', idx))                    # due omonimi nati lo stesso giorno: meglio nessuna foto
        self.assertIsNone(PH.match_by_dob('', '1997-08-22', idx))


class TestPhotosContinue(unittest.TestCase):
    def test_follows_continue(self):
        page = lambda t: {'title': 'File:' + t, 'imageinfo': [{'thumburl': f'https://upload.wikimedia.org/{t}', 'extmetadata': {'LicenseShortName': {'value': 'CC0'}}}]}
        replies = [{'continue': {'iistart': 'x', 'continue': '||'}, 'query': {'pages': {'1': page('A.jpg'), '2': {'title': 'File:B.jpg'}}}},
                   {'query': {'pages': {'2': page('B.jpg')}}}]
        asked = []
        got = PH.imageinfo_all(lambda extra: (asked.append(extra), replies[len(asked) - 1])[1])
        self.assertEqual(sorted(got), ['A.jpg', 'B.jpg']); self.assertEqual(asked, [{}, {'iistart': 'x', 'continue': '||'}])


class TestReferees(unittest.TestCase):
    def test_names(self):
        self.assertEqual(RF.norm('FC Bayern München'), 'bayern munchen')
        self.assertGreaterEqual(RF.sim({'name': 'Internazionale', 'abbr': 'INT'}, {'name': 'FC Internazionale Milano', 'tla': 'INT'}), 0.9)
        self.assertGreaterEqual(RF.sim({'name': 'Bayern Munich', 'abbr': 'MUN'}, {'name': 'FC Bayern München', 'shortName': 'Bayern', 'tla': 'FCB'}), 0.6)
        self.assertLess(RF.sim({'name': 'Real Madrid', 'abbr': 'RMA'}, {'name': 'Club Atlético de Madrid', 'shortName': 'Atleti', 'tla': 'ATL'}), 0.75)
        self.assertLess(RF.sim({'name': 'AC Milan', 'abbr': 'ACM'}, {'name': 'FC Internazionale Milano', 'shortName': 'Inter', 'tla': 'INT'}), 0.75)
        for a, b in ((('Sporting CP', 'SCP'), ('Sporting Clube de Portugal', 'Sporting CP', 'SPO')), (('Celta Vigo', 'CEL'), ('RC Celta de Vigo', 'Celta', 'CEL')),
                     (('PSV Eindhoven', 'PSV'), ('PSV', 'PSV', 'PSV')), (('Atletico Madrid', 'ATM'), ('Club Atlético de Madrid', 'Atleti', 'ATL'))):
            self.assertGreaterEqual(RF.sim({'name': a[0], 'abbr': a[1]}, {'name': b[0], 'shortName': b[1], 'tla': b[2]}), 0.75, a)

    def test_match_and_view(self):
        fx = {'date': '2026-12-13T19:45Z', 'home': {'name': 'Internazionale', 'short': 'Inter', 'abbr': 'INT'}, 'away': {'name': 'AC Milan', 'short': 'Milan', 'abbr': 'MIL'}}
        self.assertIs(RF.match_fd(fx, FD), FD[0])
        self.assertIsNone(RF.match_fd(dict(fx, date='2026-12-20T19:45Z'), FD))           # altro giorno
        self.assertIsNone(RF.match_fd(dict(fx, away={'name': 'Juventus', 'abbr': 'JUV'}), FD))
        stats = RF.referee_stats({'ita.1': [M1, M2]}, {'ita.1': FD})
        g = M1
        self.assertEqual(stats['7']['n'], 1); self.assertEqual(stats['7']['name'], 'Daniele Chiffi')
        self.assertEqual(stats['7']['fo'], g['stats']['home']['fo'] + g['stats']['away']['fo'])
        v = RF.referee_view(fx, FD, stats, {'n': 1, 'fo': 20.0, 'yc': 3.0, 'rc': 0.1})
        self.assertEqual(v['name'], 'Daniele Chiffi'); self.assertEqual(v['n'], 1); self.assertEqual(v['lgAvg']['fo'], 20.0)
        self.assertIsNone(RF.referee_view(dict(fx, home={'name': 'Juventus', 'abbr': 'JUV'}, away={'name': 'Napoli', 'abbr': 'NAP'}, date='2026-12-07T17:00Z'), FD, stats, None))

    def test_league_referees(self):
        st = {'1': {'name': 'Zeta', 'n': 5, 'fo': 20, 'yc': 3, 'rc': 0, 'lg': {'ita.1': 5}}, '2': {'name': 'Alfa', 'n': 9, 'fo': 25, 'yc': 4, 'rc': 0.1, 'lg': {'ita.1': 2, 'uefa.champions': 7}},
              '3': {'name': 'Poche', 'n': 2, 'fo': 1, 'yc': 1, 'rc': 0, 'lg': {'ita.1': 2}}, '4': {'name': 'Inglese', 'n': 30, 'fo': 1, 'yc': 1, 'rc': 0, 'lg': {'eng.1': 30}}}
        self.assertEqual([x['name'] for x in RF.league_referees(st, 'ita.1')], ['Alfa', 'Zeta'])
        self.assertNotIn('lg', RF.league_referees(st, 'ita.1')[0])

    def test_league_average(self):
        a = RF.league_ref_average([M1, M2], NOW)
        self.assertEqual(a['n'], 2)
        self.assertEqual(a['yc'], round(sum(m['stats']['home']['yc'] + m['stats']['away']['yc'] for m in (M1, M2)) / 2, 2))


if __name__ == '__main__':
    unittest.main()


class TestRefereeFactor(unittest.TestCase):
    def test_factor(self):
        lg = {'fo': 24.0, 'yc': 4.0}
        self.assertEqual(RF.referee_factor(None, lg, 'yc'), 1.0)
        f = RF.referee_factor({'n': 30, 'yc': 5.0, 'fo': 24.0}, lg, 'yc')
        self.assertAlmostEqual(f, ((5 * 30 + 10 * 4) / (40 * 4)) ** 0.5)        # arbitro severo: più gialli attesi
        self.assertGreater(f, 1.0); self.assertLess(f, 5 / 4)                     # ma meno della sua media grezza
        self.assertAlmostEqual(RF.referee_factor({'n': 30, 'yc': 5.0, 'fo': 24.0}, lg, 'fo'), 1.0)
        few = RF.referee_factor({'n': 2, 'yc': 8.0, 'fo': 24.0}, lg, 'yc')        # 2 partite: pesano poco
        self.assertLess(few, RF.referee_factor({'n': 40, 'yc': 8.0, 'fo': 24.0}, lg, 'yc'))
        st = {'yc': {'home': 2.0, 'away': 2.5}, 'fo': {'home': 12.0, 'away': 12.0}, 'sh': {'home': 13.0, 'away': 10.0}}
        RF.adjust_stats(st, {'n': 30, 'yc': 5.0, 'fo': 24.0, 'lgAvg': lg})
        self.assertAlmostEqual(st['yc']['home'], round(2.0 * f, 4)); self.assertEqual(st['yc']['ref'], round(f, 4))
        self.assertEqual(st['sh'], {'home': 13.0, 'away': 10.0}); self.assertNotIn('ref', st['fo'])
        RF.adjust_stats(st, None)
