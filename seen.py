"""Remember what each ski area had open on recent days, so the app can say what is likely open on a day to come.

A resort's page says what is open at the moment it is read. In the evening most lifts are shut, and at a mountain
with night skiing only part of it is running, so neither says much about tomorrow. This keeps one line a day:

  {"d": "2027-01-02", "l": "oohc-", "r": "Gocp-"}

l is the lifts and r the runs, one letter each in the map's order: o open, G open and groomed, p partly open,
h on hold or still expected, c closed, - not reported. What was open in any daytime reading counts as open that day.
nl and nr are the same for the evening, at the mountains that ski at night."""
import datetime as dt
from zoneinfo import ZoneInfo
KEEP = 14                         # days
DAY, EVENING = (9, 16), 17        # local hours
NIGHT = {'bogus'}                 # the app plans evenings here
LIFT = dict(open='o', hold='h', expected='h', closed='c', school='c')
RUN = dict(open='o', part='p', hold='h', expected='h', closed='c')
ORDER = '-chpoG'

def line(o, code):
    """One letter for each lift or run, by its place on the map."""
    if not o: return ''
    s = ['-'] * (max(map(int, o)) + 1)
    for i, v in o.items():
        c = code.get(v[0], '-'); s[int(i)] = 'G' if c == 'o' and code is RUN and len(v) > 1 and v[1] else c
    return ''.join(s) if set(s) != {'-'} else ''

def most(a, b):
    """The more open of two readings, letter by letter."""
    n = max(len(a), len(b)); return ''.join(max(x, y, key=ORDER.index) for x, y in zip(a.ljust(n, '-'), b.ljust(n, '-')))

def add(past, k, status, at, tz):
    """The days kept so far, with this reading in its place. A page that could not be read this time
    brings its last reading, with the time of that one, and adding it again changes nothing."""
    now = dt.datetime.fromisoformat(status.get('at') or at).astimezone(ZoneInfo(tz)); today = now.date().isoformat(); h = now.hour + now.minute / 60
    days = {x['d']: x for x in past or [] if (now.date() - dt.date.fromisoformat(x['d'])).days < KEEP}
    names = ('l', 'r') if DAY[0] <= h < DAY[1] else ('nl', 'nr') if h >= EVENING and k in NIGHT else None
    if names and status.get('src'):
        new = {n: v for n, v in zip(names, (line(status.get('lifts'), LIFT), line(status.get('groups'), RUN))) if v}
        if new: old = days.get(today, dict(d=today)); days[today] = {**old, **{n: most(old.get(n, ''), v) for n, v in new.items()}}
    return [days[d] for d in sorted(days)]
