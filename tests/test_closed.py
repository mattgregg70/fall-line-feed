import json, os, sys, tempfile, unittest, datetime as dt
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')

def load():
    g = {'__name__': 'refresh', '__file__': os.path.join(ROOT, 'refresh.py')}
    s = open(g['__file__']).read(); end = '\nmain(*sys.argv[1:])'; assert s.rstrip().endswith(end.strip())
    exec(compile(s[:s.rindex(end)], 'refresh.py', 'exec'), g); return g

class Closed(unittest.TestCase):
    def setUp(self):
        self.g = load(); self.seen = []
        def get(u, raw=False): self.seen.append(u); raise OSError('offline')
        self.g['get'] = get; self.g['time'] = type('T', (), dict(time=staticmethod(lambda: 0), sleep=staticmethod(lambda s: None)))

    def test_every_listed_area_exists_once(self):
        d = json.load(open(os.path.join(ROOT, 'closed_sites.json'))); ids = [k for g, L in d.items() if g != 'about' for x in L for k in x['areas']]
        known = {x[0] for x in json.loads(self.g['AR'])}
        self.assertEqual(len(ids), len(set(ids))); self.assertEqual(set(ids) - known, set())

    def test_no_address_of_a_closed_site_is_asked_for(self):
        with tempfile.TemporaryDirectory() as o, tempfile.TemporaryDirectory() as p:
            A = [x[0] for x in json.loads(self.g['AR'])]
            json.dump(dict(day='2027-01-01', areas={k: dict(h={'2027-01-01': [9, 99]}, r=dict(n24=9)) for k in A}), open(f'{p}/finder.json', 'w'))
            self.g['main'](os.path.join(ROOT, 'names'), o, p); f = json.load(open(f'{o}/finder.json'))['areas']
            for k in self.g['CLOSED']: self.assertNotIn('h', f[k]); self.assertNotIn('r', f[k])
            b = json.load(open(f'{o}/bigsky.json'))['status']; self.assertIsNone(b['src']); self.assertIn('terms', b['note'])
        resort = {u.split('/')[2] for u in self.seen if not any(x in u for x in ('.gov', 'gc.ca', 'met.no'))}
        self.assertTrue(resort)   # the others are still asked
        for bad in ('mtnpowder', 'bigsky', 'reportpal', 'brighton', 'vail', 'alta.com', 'bridgerbowl', 'norquay', 'skitaos', 'sierra', 'lemassif', 'calipass', 'dodgeridge', 'bearvalley', 'killington', 'purgatory', 'snowbowl.ski', 'brianhead', 'nordicvalley', 'willamette', 'eldora', 'copper', 'snowbird', 'bachelor', 'skifernie', 'kimberley', 'kickinghorse', 'nakiska', 'zaneray', 'redlodge', 'sugarbowl', 'powdermountain', 'whistler', 'stowe'):
            self.assertFalse([h for h in resort if bad in h], bad)

if __name__ == '__main__': unittest.main()
