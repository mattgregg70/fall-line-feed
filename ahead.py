"""The days ahead in the finder: joins the two forecasts and turns their hours into ski days.

The National Weather Service gives snow amounts for about a week at most western offices and three and a half days at
most eastern ones, and no amount at all after that. Reading that gap as no snow would be wrong, so MET Norway's forecast carries on from there."""
import datetime as dt
DAYS = 8      # ski days with a temperature and wind figure, today first
MORNINGS = 7  # mornings with a snow forecast, tomorrow first

frac = lambda t: max(0, min(1, (2.5 - t) / 2.5)); ratio = lambda t: max(8, min(16, 10 - .6 * t))   # snow share of precipitation, and inches of snow per inch of water

def met(rows, t0, n):
    """MET Norway's hours as inches of snow, temperature and gust. An hour it does not reach stays None."""
    S, T, G = ([None] * n for _ in range(3))
    for x in rows:
        k = round((dt.datetime.fromisoformat(x['time'].replace('Z', '+00:00')).timestamp() - t0) / 3600); d = x['data']; h = 1 if 'next_1_hours' in d else 6; q = d.get('next_%d_hours' % h)
        if not q: continue
        i = d['instant']['details']; t = i['air_temperature']
        for j in range(max(k, 0), min(k + h, n)):
            S[j] = q['details'].get('precipitation_amount', 0) / h / 25.4 * frac(t) * ratio(t); T[j] = t
            G[j] = i['wind_speed_of_gust'] * 2.237 if 'wind_speed_of_gust' in i else None   # valley-scale wind says little about a ridge, so no gust means no wind figure
    return S, T, G

def reach(v): return max((i + 1 for i, x in enumerate(v) if x is not None), default=0)

def join(first, then):
    """The first forecast as far as it goes, then the second. A blank inside the first one's reach means none falls."""
    n = reach(first); return [x or 0 for x in first[:n]] + list(then[n:])

def snow(S, d, least=18):
    """Inches in one 24-hour day, or None when the forecast covers too little of it to say."""
    v = [x for x in S[d * 24:d * 24 + 24] if x is not None]; return sum(v) if len(v) >= least else None

def skiing(v, d, least=1):
    """The highest figure during lift hours, which start about two hours into a day."""
    v = [x for x in v[d * 24 + 2:d * 24 + 10] if x is not None]; return max(v) if len(v) >= least else None

def keep(now, before, shift):
    """Seven past mornings, with blanks filled from an earlier run that ended `shift` days before."""
    return [x if x is not None or shift < 0 or i + shift > 6 or i + shift >= len(before) else before[i + shift] for i, x in enumerate(now)]
