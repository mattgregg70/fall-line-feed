import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import seen
TZ = 'America/Boise'
def st(at, lifts='', runs='', src='Resort'):
    L = dict(o='open', h='hold', c='closed', e='expected'); return dict(src=src, at=at, lifts={str(i): [L[x], ''] for i, x in enumerate(lifts) if x in L}, groups={str(i): ['open', 1] if x == 'G' else [L[x], 0] for i, x in enumerate(runs) if x in L or x == 'G'})
MORNING, NOON, NIGHT = '2027-01-01T16:47:00+00:00', '2027-01-01T20:47:00+00:00', '2027-01-02T02:00:00+00:00'

class Seen(unittest.TestCase):
    def test_a_daytime_reading_is_kept_by_its_place_on_the_map(self):
        self.assertEqual(seen.add(None, 'x', st(MORNING, 'o-ch', 'Goc'), MORNING, TZ), [dict(d='2027-01-01', l='o-ch', r='Goc')])
    def test_open_at_any_time_of_the_day_counts(self):
        d = seen.add(None, 'x', st(MORNING, 'eoo', 'cG'), MORNING, TZ); d = seen.add(d, 'x', st(NOON, 'ooc', 'ooc'), NOON, TZ)
        self.assertEqual(d, [dict(d='2027-01-01', l='ooo', r='oGc')])
    def test_the_evening_never_changes_the_day(self):
        d = seen.add(None, 'bogus', st(NOON, 'ooo', 'GGG'), NOON, TZ); e = seen.add(d, 'bogus', st(NIGHT, 'occ', 'Gcc'), NIGHT, TZ)
        self.assertEqual(e, [dict(d='2027-01-01', l='ooo', r='GGG', nl='occ', nr='Gcc')]); self.assertEqual(seen.add(d, 'other', st(NIGHT, 'ccc', 'ccc'), NIGHT, TZ), d)
    def test_before_opening_nothing_is_kept(self):
        self.assertEqual(seen.add(None, 'x', st('2027-01-01T12:47:00+00:00', 'ccc'), '', TZ), [])
    def test_an_older_reading_carried_over_changes_nothing(self):
        d = seen.add(None, 'x', st(NOON, 'oc'), NOON, TZ); self.assertEqual(seen.add(d, 'x', st(NOON, 'oc'), '2027-01-02T20:47:00+00:00', TZ), d)
    def test_no_report_keeps_the_days_there_were(self):
        d = [dict(d='2026-12-31', l='o')]; self.assertEqual(seen.add(d, 'x', dict(src=None, lifts={}, groups={}), NOON, TZ), d); self.assertEqual(seen.add(d, 'x', st(NOON, '', ''), NOON, TZ), d)
    def test_two_weeks_are_kept(self):
        d = [dict(d=f'2026-12-{i}', l='o') for i in range(10, 32)]; d = seen.add(d, 'x', st(NOON, 'c'), NOON, TZ); self.assertEqual((len(d), d[0]['d'], d[-1]['l']), (14, '2026-12-19', 'c'))

if __name__ == '__main__': unittest.main()
