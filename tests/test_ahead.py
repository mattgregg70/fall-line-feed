import datetime as dt, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import ahead, publish
from quiet import Quiet
T0 = dt.datetime(2027, 1, 4, 12, tzinfo=dt.timezone.utc).timestamp()

def row(h, step, mm, t=-5, gust=None):
    d = dict(instant=dict(details=dict(air_temperature=t, **({} if gust is None else dict(wind_speed_of_gust=gust)))))
    if step: d[f'next_{step}_hours'] = dict(details=dict(precipitation_amount=mm))
    return dict(time=dt.datetime.fromtimestamp(T0 + h * 3600, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), data=d)

class Ahead(unittest.TestCase):
    def test_an_hour_past_the_forecast_is_unknown_not_dry(self):
        S, T, G = ahead.met([row(0, 1, 2.54), row(1, 6, 15.24), row(7, None, 0)], T0, 24)
        self.assertAlmostEqual(S[0], 1.3); self.assertAlmostEqual(sum(S[1:7]), 7.8); self.assertIsNone(S[7]); self.assertEqual(T[6], -5); self.assertIsNone(G[0])
    def test_rows_before_the_start_and_past_the_end(self):
        S, T, G = ahead.met([row(-3, 6, 6), row(22, 6, 6)], T0, 24); self.assertEqual([x is not None for x in S], [True] * 3 + [False] * 19 + [True] * 2)
    def test_the_second_forecast_takes_over_where_the_first_stops(self):
        self.assertEqual(ahead.join([None, 1, None, 2, None, None], [9] * 5 + [None]), [0, 1, 0, 2, 9, None])
        self.assertEqual(ahead.join([None] * 3, [1, 2, 3]), [1, 2, 3])
    def test_a_day_needs_most_of_its_hours(self):
        self.assertEqual(ahead.snow([.5] * 24 + [1] * 18 + [None] * 6, 1), 18); self.assertIsNone(ahead.snow([1] * 17 + [None] * 7, 0)); self.assertEqual(ahead.snow([0] * 24, 0), 0); self.assertIsNone(ahead.snow([1] * 24, 3))
    def test_ski_hours(self):
        v = [99] * 2 + list(range(8)) + [99] * 14; self.assertEqual(ahead.skiing(v, 0), 7); self.assertIsNone(ahead.skiing(v, 1)); self.assertEqual(ahead.skiing([-9] * 24, 0), -9)
    def test_blank_mornings_come_from_the_last_run_on_their_own_day(self):
        was = [1, 2, 3, 4, 5, 6, 7, 99]
        self.assertEqual(ahead.keep([None, 9, None, None, None, None, None], was, 1), [2, 9, 4, 5, 6, 7, None])
        self.assertEqual(ahead.keep([None] * 7, was, 0), was[:7]); self.assertEqual(ahead.keep([None] * 7, [], 0), [None] * 7); self.assertEqual(ahead.keep([None] * 7, was, 9), [None] * 7); self.assertEqual(ahead.keep([0] * 7, was, 0), [0] * 7)
    def test_a_silent_site_is_dropped_and_one_answer_clears_it(self):
        q = Quiet(); [q.missed('a') for _ in range(3)]; self.assertFalse(q.gave_up('a', 4)); self.assertTrue(q.gave_up('a', 2)); q.answered('a'); self.assertFalse(q.gave_up('a', 2)); self.assertFalse(q.gave_up('b', 1))
    def test_monday_reaches_sunday(self):
        self.assertGreaterEqual(ahead.DAYS, 7); self.assertGreaterEqual(ahead.MORNINGS, 7)
    def test_the_published_week_does_not_repeat_the_forecast(self):
        i = list(range(7 + ahead.MORNINGS))
        with tempfile.TemporaryDirectory() as d:
            json.dump(dict(id='finder', at='x', day='2027-01-04', areas=dict(a=dict(i=i, raw=i, t=[1] * 8, w=[1] * 8))), open(f'{d}/finder.json', 'w'))
            self.assertEqual(publish.split(d)[0]['finder']['areas']['a']['i'], i)

if __name__ == '__main__': unittest.main()
