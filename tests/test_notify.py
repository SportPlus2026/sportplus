import datetime as dt, json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from sportplus import notify as NT

UTC = dt.timezone.utc
def rome_midnight(y, m, d):
    return dt.datetime(y, m, d, tzinfo=NT.ROME).astimezone(UTC)

class TestNotify(unittest.TestCase):
    def test_wants_default_yes(self):
        self.assertTrue(NT.wants({}, 'picks'))
        self.assertTrue(NT.wants({'notify': {'bets': False}}, 'picks'))
        self.assertFalse(NT.wants({'notify': {'bets': False}}, 'bets'))

    def test_can_receive(self):
        now = dt.datetime(2026, 12, 9, 12, tzinfo=UTC)
        subs = {'a@x.it': {'status': 'active', 'expiresAt': now + dt.timedelta(days=2)},
                'b@x.it': {'status': 'active', 'expiresAt': now - dt.timedelta(seconds=1)},
                'c@x.it': {'status': 'suspended', 'expiresAt': now + dt.timedelta(days=9)}}
        self.assertTrue(NT.can_receive('A@x.it ', set(), subs, now))
        self.assertFalse(NT.can_receive('b@x.it', set(), subs, now))
        self.assertFalse(NT.can_receive('c@x.it', set(), subs, now))
        self.assertFalse(NT.can_receive('z@x.it', set(), subs, now))
        self.assertTrue(NT.can_receive('z@x.it', {'z@x.it'}, subs, now))
        self.assertFalse(NT.can_receive('', {''}, subs, now))

    def test_picks_message_real_day(self):
        day = json.load(open(os.path.join(os.path.dirname(__file__), 'fixtures', 'nba', 'board_day.json')))
        m = NT.picks_message(day)
        self.assertEqual(m['title'], f"★ {len(day['picks'])} Over consigliati per stasera")
        self.assertIn('Julian Champagnie Over 13,5 PRA', m['body'])   # valore più alto per primo
        self.assertIn(f"e altri {len(day['picks']) - 2}", m['body'])
        self.assertEqual(m['tag'], 'picks-2026-12-08')
        self.assertIsNone(NT.picks_message({'date': 'x', 'picks': []}))
        one = NT.picks_message({'date': 'x', 'picks': [day['picks'][0]]})
        self.assertTrue(one['title'].startswith('★ 1 Over consigliato '))
        self.assertNotIn('altri', one['body'])

    def test_bet_message(self):
        b = {'stake': 10, 'desc': 'Castle Over 16,5 Punti', '_id': 'abc'}
        self.assertEqual(NT.bet_message(b, {'status': 'won', 'payout': 19.2})['title'], '✅ Vinta: +9,20 €')
        self.assertEqual(NT.bet_message(b, {'status': 'lost', 'payout': 0})['title'], '❌ Persa: -10,00 €')
        self.assertEqual(NT.bet_message(b, {'status': 'void', 'payout': 10})['title'], '↩️ Rimborsata: 10,00 €')
        self.assertIsNone(NT.bet_message(b, {'legs': []}))
        self.assertEqual(NT.eur(1234.5), '1.234,50 €')

    def test_days_left_and_expiry(self):
        # ultimo giorno 12/12 → expiresAt = mezzanotte Roma del 13/12
        exp = rome_midnight(2026, 12, 13)
        self.assertEqual(NT.days_left(exp, dt.datetime(2026, 12, 9, 16, 7, tzinfo=UTC))[0], 3)
        self.assertEqual(NT.days_left(exp, dt.datetime(2026, 12, 11, 22, 30, tzinfo=UTC))[0], 1)   # 23:30 a Roma, 11/12
        self.assertEqual(NT.days_left(exp, dt.datetime(2026, 12, 11, 23, 30, tzinfo=UTC))[0], 0)   # 00:30 a Roma, 12/12
        self.assertEqual(NT.days_left(exp, dt.datetime(2026, 12, 9, 16, 7, tzinfo=UTC))[1], dt.date(2026, 12, 12))
        # cambio d'ora (marzo): ultimo giorno 29/3/2027
        exp2 = rome_midnight(2027, 3, 30)
        self.assertEqual(NT.days_left(exp2, dt.datetime(2027, 3, 28, 16, tzinfo=UTC)), (1, dt.date(2027, 3, 29)))
        m = NT.expiry_message(1, dt.date(2026, 12, 12))
        self.assertEqual(m['title'], 'Il tuo abbonamento scade domani')
        self.assertIn('12/12/2026', m['body'])
        self.assertIsNone(NT.expiry_message(2, dt.date(2026, 12, 12)))
        self.assertEqual(NT.expiry_message(0, dt.date(2026, 12, 12))['title'], 'Il tuo abbonamento scade oggi')

    def test_expiry_targets(self):
        now = dt.datetime(2026, 12, 9, 16, 7, tzinfo=UTC)
        subs = {'a@x.it': {'status': 'active', 'expiresAt': rome_midnight(2026, 12, 13)},   # 3 giorni
                'b@x.it': {'status': 'active', 'expiresAt': rome_midnight(2026, 12, 12)},   # 2 giorni: niente
                'c@x.it': {'status': 'active', 'expiresAt': rome_midnight(2026, 12, 10)},   # oggi
                'd@x.it': {'status': 'suspended', 'expiresAt': rome_midnight(2026, 12, 10)},
                'e@x.it': {'status': 'active', 'expiresAt': rome_midnight(2026, 12, 9)}}    # già scaduto
        got = {e: m['title'] for e, m in NT.expiry_targets(subs, now)}
        self.assertEqual(got, {'a@x.it': 'Il tuo abbonamento scade tra 3 giorni', 'c@x.it': 'Il tuo abbonamento scade oggi'})

if __name__ == '__main__':
    unittest.main()
