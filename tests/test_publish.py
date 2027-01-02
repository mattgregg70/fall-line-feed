import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import publish

def raw(d, areas=1):
    f = {f'a{i}': dict(i=[1, 2, 3, 4, 5, 6, 9, 1, 0, 0, 0, 0], raw=[1, 2, 3, 4, 5, 6, 7], t=[20] * 6, w=[9] * 6, r=dict(n24=9), sd=40) for i in range(areas)}
    wx = {k: dict(id=k, at='x', tz='America/Denver', day='2027-01-01', t0=1, wx=dict(top=dict(temp=[1]), base={}), report=dict(n24=9, sd=40), status=dict(src='Resort', lifts={'0': ['open', '']}, groups={}, note='')) for k in f}
    json.dump(dict(id='finder', at='x', day='2027-01-01', areas=f), open(f'{d}/finder.json', 'w')); json.dump(dict(id='wx0', areas=wx), open(f'{d}/wx0.json', 'w'))

class Publish(unittest.TestCase):
    def test_weather_holds_nothing_a_resort_said(self):
        with tempfile.TemporaryDirectory() as d:
            raw(d); w, s = publish.split(d)
            self.assertNotIn('status', w['areas']['a0']); self.assertEqual(w['areas']['a0']['report'], dict(est=1, n24=7, n48=13, n72=18, n7=28, sd=40)); self.assertEqual(w['finder']['areas']['a0']['i'][6], 7); self.assertNotIn('r', w['finder']['areas']['a0'])
            self.assertEqual(s['areas']['a0']['status']['src'], 'Resort'); self.assertEqual(s['finder']['a0']['i'][6], 9); self.assertEqual((w['v'], s['v']), (1, 1))
    def test_a_mostly_failed_gathering_is_not_published(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as o:
            raw(d, 5)
            with self.assertRaises(SystemExit): publish.main(d, o)
            self.assertEqual(os.listdir(o), [])
    def test_recent_days_carry_on_from_run_to_run(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as o, tempfile.TemporaryDirectory() as o2:
            raw(d, 100); F = json.load(open(f'{d}/finder.json')); F['at'] = '2027-01-01T20:47:00+00:00'; json.dump(F, open(f'{d}/finder.json', 'w'))
            json.dump(dict(seen=dict(a0=[dict(d='2026-12-31', l='c')], gone=[dict(d='2026-12-31', l='o')])), open(f'{o}/status.json', 'w')); publish.main(d, o2, o); s = json.load(open(f'{o2}/status.json'))['seen']
            self.assertEqual([x['l'] for x in s['a0']], ['c', 'o']); self.assertEqual(s['gone'], [dict(d='2026-12-31', l='o')]); self.assertEqual(len(s['a5']), 1)
            publish.main(d, o, 'nowhere'); self.assertEqual(len(json.load(open(f'{o}/status.json'))['seen']['a0']), 1)

if __name__ == '__main__': unittest.main()
