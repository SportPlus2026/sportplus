import datetime as dt, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from sportplus import photos as PH

row = lambda e, n: {'espn': {'value': e}, 'nba': {'value': n}}

class TestPhotos(unittest.TestCase):
    def test_parse(self):
        m = PH.parse_wikidata({'results': {'bindings': [row('1966', '2544'), row('5104157', '1641705'), row('x', '1'), row('7', ''),
                                                         row('99', '1'), row('99', '2'), row('1966', '2544')]}})
        self.assertEqual(m, {'1966': '2544', '5104157': '1641705'})   # in conflitto (99) e non validi esclusi
        self.assertEqual(PH.parse_wikidata(None), {})

    def test_refresh(self):
        t = dt.date(2026, 12, 9)
        self.assertTrue(PH.needs_refresh(None, t))
        self.assertTrue(PH.needs_refresh({'fetched': '2026-12-01', 'map': {'1': '2'}}, t))
        self.assertFalse(PH.needs_refresh({'fetched': '2026-12-05', 'map': {'1': '2'}}, t))
        self.assertTrue(PH.needs_refresh({'fetched': '2026-12-08', 'map': {}}, t))

if __name__ == '__main__':
    unittest.main()


class TestWithPhotos(unittest.TestCase):
    def test_only_nbaId_changes(self):
        import run_nba as R
        pl = [{'id': '1', 'name': 'a', 'markets': {'pts': {'line': 10.5}}}, {'id': '2', 'nbaId': '9'}, {'playerId': '3'}, {'id': '4'}]
        before = [dict(x) for x in pl]
        self.assertEqual(R.with_photos(pl, {'1': '11', '2': '9', '3': '33'}), 2)
        self.assertEqual([x.get('nbaId') for x in pl], ['11', '9', '33', None])
        for a, b in zip(before, pl):
            self.assertEqual({k: v for k, v in a.items() if k != 'nbaId'}, {k: v for k, v in b.items() if k != 'nbaId'})
