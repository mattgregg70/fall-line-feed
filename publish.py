#!/usr/bin/env python3
"""Turn what refresh.py gathered into the two files the app reads.

usage: publish.py RAW_DIR OUT_DIR [PREVIOUS_OUT_DIR]
  OUT_DIR/weather.json   weather-service figures only: hourly forecast, snow estimates, snow gauges
  OUT_DIR/status.json    what resorts report: lifts, trails, grooming and their own snow figures,
                         and what was open on recent days
The two stand alone, so the app can work without the resort file. Bump V only with an app that reads the new shape."""
import datetime as dt, glob, json, os, sys
import seen
V = 1

def load(p):
    with open(p) as f: return json.load(f)

def estimate(f):
    """The snow report the weather service alone would give."""
    v = f.get('raw') or []; r = {}
    if len(v) > 6 and v[6] is not None:
        r = dict(est=1, n24=v[6], n48=round(v[6] + (v[5] or 0), 1), n72=round(v[6] + (v[5] or 0) + (v[4] or 0), 1), n7=round(sum(x or 0 for x in v[:7]), 1))
    if f.get('sd') is not None: r['sd'] = f['sd']
    return r

def split(raw):
    F = load(f'{raw}/finder.json'); docs = {}
    for p in glob.glob(f'{raw}/wx*.json'): docs.update(load(p)['areas'])
    for p in glob.glob(f'{raw}/*.json'):
        d = load(p)
        if 'wx' in d and 'areas' not in d: docs[d['id']] = d
    W, S = {}, {}
    for k, d in sorted(docs.items()):
        if not (d.get('wx') or {}).get('top'): continue
        f = F['areas'].get(k, {}); W[k] = {x: d[x] for x in ('id', 'at', 'tz', 'day', 't0', 'wx', 'hist', 'past') if d.get(x)}; W[k]['report'] = estimate(f)
        S[k] = dict(report=d.get('report') or {}, status=d.get('status') or dict(src=None, lifts={}, groups={}, note=''))
    fw, fs = {}, {}
    for k, f in F['areas'].items():
        if 'raw' not in f: f = {**f, 'raw': [x if i in f.get('g', []) else None for i, x in enumerate(f['i'][:7])]}
        fw[k] = {x: f[x] for x in ('t', 'w', 'sd') if f.get(x) is not None}; fw[k]['i'] = f['raw'][:7] + f['i'][7:]
        o = dict(i=f['i'], g=f.get('g', []));
        if f.get('r'): o['r'] = f['r']
        fs[k] = o
    head = dict(v=V, at=F['at'])
    return dict(**head, finder=dict(at=F['at'], day=F['day'], areas=fw), areas=W), dict(**head, finder=fs, areas=S)

def check(w, s, least=100):
    """Refuse to publish a gathering that mostly failed; the app then keeps the last good one."""
    n = len(w['areas']); m = sum(any(x is not None for x in f['i'][7:]) for f in w['finder']['areas'].values())
    if n < least or m < least: raise SystemExit(f'Not published: weather for {n} areas and a snow forecast for {m}')
    return n, m

def remember(s, w, prev):
    """What was open on recent days, carried on from the last files. An area missing from this run keeps its days."""
    try: old = load(f'{prev}/status.json').get('seen') or {}
    except (OSError, ValueError, AttributeError) as e: old = {}; print('No earlier days to carry on:', e)
    for k, a in s['areas'].items():
        try: d = seen.add(old.get(k), k, a['status'], s['at'], w['areas'][k]['tz'])
        except Exception as e: print('recent days', k, repr(e)); continue
        if d: old[k] = d
    return old

def main(raw, out, prev=None):
    w, s = split(raw); n, m = check(w, s); s['seen'] = remember(s, w, prev); os.makedirs(out, exist_ok=True)
    for name, d in (('weather', w), ('status', s)):
        with open(f'{out}/{name}.tmp', 'w') as f: json.dump(d, f, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
        os.replace(f'{out}/{name}.tmp', f'{out}/{name}.json')
    print(f'{n} areas with weather, {m} with a snow forecast, {sum(bool(x["status"].get("src")) for x in s["areas"].values())} with a resort report')

if __name__ == '__main__': main(*sys.argv[1:])
