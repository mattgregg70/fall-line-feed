#!/usr/bin/env python3
"""Refresh live conditions for the ski planner. Standard library only (pypdf or pdftotext for Bogus Basin).

usage: refresh.py TRAILS_DIR OUT_DIR [PREV_DIR]
  TRAILS_DIR/<id>/trails.json   run, lift and group names (published with the page)
  OUT_DIR/<id>.json             one document per resort, ready for the page database (live/<id>)
  PREV_DIR/<id>.json            earlier documents; their past forecast hours are kept as history
  OUT_DIR/finder.json           one document for every ski area in the finder (live/finder)
Reads only pages and feeds the resorts publish openly. A source that refuses is reported, never worked around."""
import threading
import sys,os,re,unicodedata,json,html,time,subprocess,difflib,datetime as dt,urllib.request,urllib.parse
from zoneinfo import ZoneInfo
UA='ski-planner/1.0 (personal, non-commercial)'
RS={
'targhee':dict(tz='America/Denver',top=(43.7690,-110.9320),base=(43.7885,-110.9585),sn='1082:WY:SNTL'),
'jackson':dict(tz='America/Denver',top=(43.5968,-110.8704),base=(43.5875,-110.8279),sn='689:WY:SNTL'),
'sunvalley':dict(tz='America/Boise',top=(43.6550,-114.4090),base=(43.6830,-114.3650),sn='601:ID:SNTL'),
'bogus':dict(tz='America/Boise',top=(43.7705,-116.0870),base=(43.7640,-116.1030),sn='978:ID:SNTL'),
'tamarack':dict(tz='America/Boise',top=(44.6800,-116.1620),base=(44.6715,-116.1230),sn='782:ID:SNTL'),
'brundage':dict(tz='America/Boise',top=(44.9995,-116.1310),base=(45.0050,-116.1555),sn='370:ID:SNTL'),
'winterpark':dict(tz='America/Denver',top=(39.8480,-105.7800),base=(39.8850,-105.7630),sn='335:CO:SNTL'),
'bigsky':dict(tz='America/Denver',top=(45.2785,-111.4500),base=(45.2850,-111.4020),sn='590:MT:SNTL'),
}
_TL=threading.local()
# areas whose resort's terms rule out reading or republishing its site: {id: note for the reader}. They keep their weather-service figures.
CLOSED={k:'This resort’s terms do not allow its report to be read here. Check its own page.' for g,L in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'closed_sites.json'))).items() if g!='about' for x in L for k in x['areas']}
DEAD={}   # resort sites that did not answer in time; asked no more in this run, so a few silent ones cannot hold up the rest
def get(u,raw=False):
    host=urllib.parse.urlsplit(u).hostname or '';wx=host.endswith(('.gov','.gc.ca','met.no'))
    for i in range(3):
        if DEAD.get(host,0)>1: raise TimeoutError('no answer from '+host)
        t=time.time()
        try:
            d=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':UA,'Accept':'*/*'}),timeout=60 if wx else 20).read()
            if raw: return d
            d=d.decode('utf8','ignore')
            if getattr(_TL,'p',None) is not None: _TL.p.append(d)
            return d
        except Exception as e:
            if not wx and time.time()-t>18: DEAD[host]=DEAD.get(host,0)+1
            if getattr(e,'code',0) in(401,403,404) or i==2: raise
            time.sleep(3*(i+1))
def J(u): return json.loads(get(u))
cl=lambda s:re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',s))).strip()
def st(s):
    s=s.lower()
    if 'hold' in s or 'delay' in s: return 'hold'
    if 'closed' in s: return 'closed'
    if 'expected' in s: return 'expected'
    return 'open' if 'open' in s else 'unknown'
num=lambda s:(lambda m:float(m[0]) if m else None)(re.search(r'-?\d+(\.\d+)?',str(s).replace(',','')))

# ---- each returns dict(lifts=[(name,status,hours)], trails=[(name,status,groomed,area)], rep={}, src, url)
MO_=lambda s:['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'].index(s[:3].lower())+1
def Y_(mon):   # the year of a month printed without one
    n=dt.datetime.now(dt.timezone.utc);return n.year-1 if MO_(mon)>n.month+6 else n.year
def targhee():
    u='https://www.grandtarghee.com/mountain/reports-hours/lifts-trails-report';s=get(u);L=[];T=[];lift=None
    for a in re.findall(r'(?s)<article(.*?)</article>',s):
        ti=re.search(r'(?s)class="cell title">(.*?)<div class="cell',a);se=re.search(r'class="cell f-icon status (\w+)" title="([^"]*)"',a)
        if not ti or not se: continue
        n=cl(re.sub(r'(?s)<div class="f-icon.*?</div>','',ti[1]));de=re.search(r'(?s)class="cell t-micetype detail">(.*?)<div class="cell f-icon',a);de=cl(de[1]) if de else ''
        if 'node--type-lift' in a or re.search(r'\d+:\d+',de): lift=n;L.append((n,st(se[2]),de))
        else: T.append((n,st(se[2]),'groom' in de.lower(),lift))
    t=cl(get('https://www.grandtarghee.com/mountain/reports-hours/mountain-report'));g=lambda k:(lambda m:num(m[1]) if m else None)(re.search(k+r'\s*(\d+)"',t))
    return dict(lifts=L,trails=T,src='Grand Targhee lifts and trails report',url=u,rep=dict(n24=g('24 HR'),n48=g('48 HR'),mid=g('Base Depth'),top=g('Base Depth'),season=g('Season')))
def jackson():
    d=J('https://jacksonhole-prod.zaneray.com/api/all.json');s=d['snow'];rep={}
    L=[(v['name'],st(v.get('openingStatus') or 'unknown'),v.get('message') or '') for v in d['lifts'].values()]
    T=[(v['name'],st(v['openingStatus']),'groomed' in (v.get('groomingStatus') or '').lower(),None) for v in d['trails'].values() if v.get('openingStatus')]
    f=lambda a,b:num((s.get(a,{}).get(b) or {}).get('value',''))
    rep.update(n24=f('tramSummit','newSnowLast24H'),n48=f('tramSummit','newSnowLast48H'),n7=f('tramSummit','newSnowLast7D'),top=f('tramSummit','totalSnowDepth'),mid=f('midMountain','totalSnowDepth'),season=f('tramSummit','seasonTotalSnow'))
    return dict(lifts=L,trails=T,on=(lambda m:'20%02d-%02d-%02d'%(int(m[3]),int(m[1]),int(m[2])) if m else None)(re.match(r'(\d+)/(\d+)/(\d+)',s.get('lastModified') or '')),src='Jackson Hole trail map feed',url='https://www.jacksonhole.com/maps/mountain-winter',rep=rep)
def sunvalley():
    u='https://www.sunvalley.com/the-mountain/mountain-report';s=get(u);T=[];L=[]
    for r in re.findall(r'(?s)<tr[^>]*>(.*?)</tr>',s):
        c=re.findall(r'(?s)<td[^>]*>(.*?)</td>',r)
        if len(c)<2: continue
        n=cl(c[0]);n=re.sub(r'(MANDATORY|NOTE):.*','',n).strip();rest=cl(' '.join(c[1:]))
        if re.search(r'Lift (Open|Closed|On Hold|Delayed|Expected)',rest): L.append((n,st(re.search(r'Lift [A-Z ]+',rest,re.I)[0]),(re.search(r'\d+:\d+ [AP]M.*',rest) or [''])[0]))
        elif re.search(r'Trail (Open|Closed|Expected|Delayed)',rest): T.append((n,st(rest),'Groomed' in rest,None))
    t=cl(re.sub(r'(?s)<(script|style).*?</\1>',' ',s));g=lambda k:(lambda m:num(m[1]) if m else None)(re.search(r'(\d+)[”"]\s*'+k,t))
    try:
        for r in re.findall(r'(?s)<tr[^>]*>(.*?)</tr>',get('https://www.sunvalley.com/the-mountain/nordic-report/')):
            c=[cl(x) for x in re.findall(r'(?s)<td[^>]*>(.*?)</td>',r)]
            if len(c)>1 and re.match(r'Trail (Open|Closed)',c[1]): T.append((re.sub(r'\s*(\(Snowshoe\))?\s*[\d.]+ km.*','',c[0]),st(c[1]),'Groomed' in ' '.join(c[1:]),'Nordic'))
    except Exception: pass
    return dict(lifts=L,trails=T,on=(lambda m:'%d-%02d-%02d'%(Y_(m[1]),MO_(m[1]),int(m[2])) if m else None)(re.search(r'Season Last Updated: (\w{3}) (\d+)',t)),src='Sun Valley mountain report',url=u,rep=dict(n24=g('24 hours'),n7=g('7 days'),mid=g('Base'),top=g('Base'),season=g('Season')))
def bogus():
    u='https://bogusbasin.org/your-mountain/trails-grooming/';b=get('https://bogusbasin.org/wp/wp-admin/admin-ajax.php?action=get_grooming_report',True)
    open('/tmp/bogus.pdf','wb').write(b)
    try: t=subprocess.run(['pdftotext','-layout','/tmp/bogus.pdf','-'],capture_output=True,text=True,check=True).stdout
    except Exception:
        import pypdf;t='\n'.join(p.extract_text(extraction_mode='layout') for p in pypdf.PdfReader('/tmp/bogus.pdf').pages)
    T=[];area=[];pend=None;last=False
    for l in t.splitlines():
        x=l.strip()
        if not x: continue
        m=re.match(r'(.*?)\s*Status:\s*(\w+)\s+Groomed:\s*(.*)$',x)
        if m:
            T.append([m[1].strip(),st(m[2]),bool(re.match(r'(?!Not|N/A)\w',m[3])),' '.join(area)]);last=False
        elif 'GROOMING REPORT' in x or x.startswith('Updated'): area=[];last=False
        elif x.isupper() and len(x)>2:
            area=(area+[x]) if last else [x];last=True
        elif T and x[0].isalpha() and 'Updated' not in x: T[-1][0]=(T[-1][0]+' '+x).strip()
    L=[];s=get('https://bogusbasin.org/your-mountain/conditions-webcams/');c=cl(re.sub(r'(?s)<(script|style).*?</\1>',' ',s))
    ar={}
    for n,a,g,z in T: ar.setdefault(z.title(),[]).append(a=='open')
    up=re.search(r'Updated: (.*)',t);m=re.search(r'(\d+)/(\d+) Open\W+Today.s Grooming',c) or re.search(r'Lifts\W+(\d+)/(\d+) Open',c)
    g=lambda k:(lambda m:num(m[1]) if m else None)(re.search(k+r'\W+(\d+)\s*[″"]',c))
    return dict(lifts=[],areas={k:any(v) for k,v in ar.items()},trails=[tuple(x) for x in T],on=(lambda m:'%d-%02d-%02d'%(Y_(m[1]),MO_(m[1]),int(m[2])) if m else None)(re.search(r'Last update: (\w{3})\w* (\d+)',c)),src='Bogus Basin trail and grooming report',url=u,note='The report lists trails, not lifts. %s'%(('%s of %s lifts reported open.'%(m[1],m[2])) if m else ''),
       rep=(lambda f:dict(n24=f('24H'),n48=f('48H'),n7=f('Last 7 Days'),mid=f('Total Depth'),top=f('Total Depth'),season=f('Season Total')))(lambda k:(lambda m:float(m[1]) if m else None)(re.search(k+r' (\d+)',c[c.find('Snow Totals'):]))))
def tamarack():
    u='https://tamarackidaho.com/the-mountain/snow-report';s=get(u);L=[];T=[];nordic=False
    for tb in re.findall(r'(?s)<table.*?</table>',s):
        rows=[cl(x) for x in re.findall(r'(?s)<tr[^>]*>(.*?)</tr>',tb)];nordic=any(re.match(r'(Bluebird|Chickadee|Osprey|Woodpecker)\b',x) for x in rows)
        for r in re.findall(r'(?s)<tr[^>]*>(.*?)</tr>',tb):
            c=[cl(x) or ' '.join(re.findall(r'(?:alt|title)="([^"]*)"',x)) for x in re.findall(r'(?s)<t[dh][^>]*>(.*?)</t[dh]>',r)]
            if len(c)<3 or not re.fullmatch(r'(?i)open|closed|on hold|hold',c[-1].strip()): continue
            if re.search(r'\d+:\d+',c[1]): L.append((c[0],st(c[-1]),c[1]))
            else: T.append((c[0],st(c[-1]),'groomed' in ' '.join(c[2:-1]).lower(),'Nordic' if nordic else None))
    t=cl(re.sub(r'(?s)<(script|style).*?</\1>',' ',s));g=lambda k:(lambda m:num(m[1]) if m else None)(re.search(r'(\d+)"\s*'+k,t));f=lambda k:g(k+' Summit') if g(k+' Summit') is not None else g(k+' Mid')
    return dict(lifts=L,trails=T,on=(lambda m:'%s-%02d-%02d'%(m[3],MO_(m[2]),int(m[1])) if m else None)(re.search(r'Last update: (\d+) (\w{3})\w* (\d{4})',t)),src='Tamarack snow report',url=u,rep=dict(n24=f('24 HRS'),n48=f('48 HRS'),season=(lambda m:float(m[1]) if m else None)(re.search(r'(\d+)" Total Season Snowfall',t)),top=g('Summit Base Depth'),mid=g('Mid Base Depth')))
def brundage():
    u='https://brundage.com/grooming-report/';s=re.sub(r'(?s)<(script|style|svg|noscript).*?</\1>',' ',get(u))
    k=[x for x in (re.sub(r'\s+',' ',html.unescape(x)).strip() for x in re.sub(r'<[^>]+>','|',s).split('|')) if x and x!='+'];t='|'.join(k);L=[];T=[]
    i=k.index('Lift & Zone Status') if 'Lift & Zone Status' in k else 0;j=k.index('Trail Status',i)
    for a in range(i,j-1):
        if re.fullmatch(r'Open|Closed|On Hold|Delayed',k[a]): L.append((k[a-1],st(k[a]),k[a+1] if ':' in k[a+1] else ''))
    zone=None
    for a in range(j,len(k)-2):
        if k[a].endswith(' Zone'): zone=k[a][:-5]
        if k[a+1] in('Green','Blue','Black','Double Black','Double Black Diamond','Black Diamond'):
            v=k[a+2];T.append((k[a],'open' if re.search('Open|Groomed',v) else 'closed' if re.search('Closed|Race',v) else st(v),'Groomed' in v,zone))
    g=lambda r:(lambda m:float(m[1]) if m else None)(re.search(r,t));Q='[″"]'
    m=t.find("(7,400')");q=t[m:m+200];h=lambda r:(lambda m:float(m[1]) if m else None)(re.search(r,q))
    return dict(lifts=L,trails=T,src='Brundage grooming report',url=u,rep=dict(n24=h(r'24 Hours: (\d+)'),n48=h(r'48 Hours: (\d+)'),n72=h(r'72 Hours: (\d+)'),n7=h(r'1 Week: (\d+)'),mid=g(r'Snow Depths\|Base: (\d+)'),top=g(r'Summit: (\d+)'+Q)))
def winterpark():
    d=J('https://www.mtnpowder.com/feed?resortId=5');L=[];T=[]
    for a in d['MountainAreas']:
        for l in a['Lifts']: L.append((l['Name'],'school' if 'School' in l['Status'] else st(l['Status']),''))
        for t in a['Trails']: T.append((t['Name'],st(t['Status']),t['Grooming']=='Yes',a['Name']))
    s=d['SnowReport'];a=s['MidMountainArea'];b=s['SummitArea']
    return dict(lifts=L,trails=T,on=d['SnowReport']['LastUpdate'][:10],src='Winter Park snow report feed',url='https://www.winterparkresort.com/the-mountain/mountain-report',rep=dict(n24=num(b['Last24HoursIn']),n48=num(b['Last48HoursIn']),n72=num(b['Last72HoursIn']),n7=num(b['Last7DaysIn']),mid=num(a['BaseIn']),top=num(b['BaseIn'])))

def bigsky():
    d=J('https://www.bigskyresort.com/api/reportpal?resortName=bs&useReportPal=true');L=[];T=[];h12=lambda t:'%d:%s %s'%((int(t[:2])%12 or 12),t[3:5],'am' if int(t[:2])<12 else 'pm') if t else ''
    for a in d['facilities']['areas']['area']:
        n=a['name']
        for l in ((a.get('lifts') or {}).get('lift') or []): L.append((l['name'],st(l['status']),(h12(l.get('openTime'))+' - '+h12(l.get('closeTime'))) if l.get('openTime') and l.get('closeTime') else ''))
        for t in ((a.get('trails') or {}).get('trail') or []): T.append((t['name'],st(t['status']),bool(t.get('groomed')),n))
        for k in('parks','pipes'):
            v=(a.get('freestyleTerrain') or {}).get(k) or {}
            for q in (next((x for x in v.values() if isinstance(x,list)),[]) if isinstance(v,dict) else v): T.append((q['name'],st(q['status']),False,'Parks'))
    r=d['currentConditions']['resortLocations']['location'][0];q=lambda k:num((r.get(k) or {}).get('inches',''))
    return dict(lifts=L,trails=T,src='Big Sky trail and lift status',url='https://www.bigskyresort.com/current-conditions',rep={a:b for a,b in dict(n24=q('snow24Hours'),n48=q('snow48Hours'),n72=q('snow72Hours'),n7=q('snow7Days'),top=q('baseUpper') or q('base') or q('snowBase'),season=q('seasonTotal') or q('snowSeasonTotal')).items()})

AL={'hi':'high','baldys':'baldy','mt':'mount','st':'saint','&':'and'}
_ua=lambda s:''.join(c for c in unicodedata.normalize('NFKD',str(s)) if not unicodedata.combining(c))
def norm(s):
    s=_ua(s)
    s=s.lower().replace('’',"'").replace("'",'').replace('&',' and ');s=re.sub(r'\(.*?\)',' ',s);s=re.sub(r'[^a-z0-9 ]',' ',s)
    return ' '.join(AL.get(w,w) for w in s.split() if w not in('the','trail','run'))
LW={'express','lift','chair','quad','high','speed','double','triple','chairlift','detachable','gondola','conveyor','carpet','magic','hs','surface','chairs'}
lnorm=lambda s:' '.join(w for w in re.sub(r'\d','',norm(s)).split() if w not in LW) or norm(s)
POS={'upper','lower','middle','mid','trees','glade','glades','bowl','bowls','face','way','chute'}
ALIAS={ # report name -> map name, checked by hand
'targhee':{'Hamster Loop':'Hamster','Snowdrift Loop':'Snowdrift',"Rick's Basin Loop":"Rick's Basin",'Sitting Bull Ridge':'Sitting Bull'},
'jackson':{'U.P. Connection':'Union Pass Connection'},
'sunvalley':{"Sepp's Bowl":'Sepp'},
'bogus':{'Nugget Bowls':"Nugget Bowls / Emory's Bowls",'Uphill Skin Track':'Up Hill Skin Track'},
'tamarack':{'Wildwood Way Blue':'Wildwood Way','Wildwood Way Green':'Wildwood Way'},
'brundage':{'NW Passage':'Northwest Passage'},
'winterpark':{'Corridor Mary Jane to Winter Park':'Corridor','Baldys Chute':"Baldy's",'Jeffs Chute':"Jeff's"},'bigsky':{"Don't Tell Mama":'DTM','Elk Park Meadows Area':'Elk Park Meadows','Marlboro Country Area':'Marlboro Country','Rock Pocket Area':'Rock Pocket'}}
PARK={ # terrain park -> the mapped line it sits on; shown on that line, never mixed into its open or closed state
'targhee':{'North Pole Terrain Park':'North Pole','Sweetwater Terrain Park':'Sweetwater'},
'jackson':{'Bronco Terrain Park':'Bronco','Stash Park - Ashley Ridge':'The Stash','Stash Park - Campground':'The Stash','Stash Park - Antelope Flats':'The Stash'},
'sunvalley':{'Mineshaft Hike to park':'Mineshaft'},
'bogus':{'Explorer Terrain Park':'Explorer Park','Lower Shaker Terrain Park':'Shaker Ridge','Middle Shaker Ridge Terrain Park':'Shaker Ridge','Upper Shaker Ridge Terrain Park':'Shaker Ridge','Playground Terrain Park':'Playground'},
'tamarack':{'Discovery Terrain Park':'Disco Park','Homestead Terrain Park':'Homestead'},
'winterpark':{'Rail Yard®, including Halfpipe':'Halfpipe'}}
P3={'upper','lower','middle','mid'}
core=lambda a:' '.join(w for w in a.split() if w not in P3)
def mtrails(groups,items,k):
    """our trail groups -> rows of the report. A row split into parts (Upper, Lower, "A to B") counts toward the whole trail."""
    al=ALIAS.get(k,{});pk=PARK.get(k,{});R=[]
    for i,x in enumerate(items):
        n=x[0].replace('’',"'")
        if n in pk: continue
        m=re.match(r"(Maiden Lane|Village Way) (?:-|Open)",n);n=al.get(n) or (m[1] if m else n);par=re.search(r'\((Upper|Lower|Mid|Middle)\)',n);R.append((i,norm(n)+(' '+par[1].lower() if par else ''),x[3]=='Nordic'))
    out=[];used=set()
    G=[(norm(g['n'])+(' '+re.search(r'\((Upper|Lower)\)',g['n'])[1].lower() if re.search(r'\((Upper|Lower)\)',g['n']) else '') if g['n'] else '') for g in groups]
    for g,a in zip(groups,G):
        j=[]
        if a:
            C=[r for r in R if r[2]==(g['k']=='nordic') or (g['k']=='nordic' and not any(h==r[1] and q['k']!='nordic' for q,h in zip(groups,G)))]
            W=sorted(a.split());j=[r[0] for r in C if sorted(r[1].split())==W or r[1].replace(' ','')==a.replace(' ','')]
            if not j:
                m=[c for c in difflib.get_close_matches(a,[r[1] for r in C],1,.88) if set(c.split())&P3==set(a.split())&P3];j=[r[0] for r in C if m and r[1]==m[0]]
            others={h for h in G if h and h!=a}
            if not set(a.split())&P3: j+=[r[0] for r in C if r[0] not in j and core(r[1])==a and r[1]!=a and r[1] not in others]   # parts of this trail that have no line of their own
            elif not j: j=[r[0] for r in C if r[1]==core(a)]   # the report lists only the whole trail
        out.append(j);used.update(j)
    parks={}
    for i,x in enumerate(items):
        t=pk.get(x[0].replace('’',"'"))
        if t:
            for q,g in enumerate(groups):
                if g['n'] and norm(g['n'])==norm(t): parks.setdefault(q,{})[x[0]]=x[1];used.add(i);break
    for q in range(len(out)):   # a park line takes its own park's state
        if not out[q] and q in parks and len(groups[q]['runs'])and re.search('park|stash|bronco|pipe|north pole|mineshaft',groups[q]['n'],re.I): out[q]=[i for i,x in enumerate(items) if x[0] in parks[q]]
    return out,parks,[items[i][0] for i in range(len(items)) if i not in used]
def match(names,items,f,lift=True):
    N=[f(x[0]) for x in items];F=[norm(x[0]) for x in items];out=[];used=set()
    for n in names:
        a=f(n);j=[i for i,x in enumerate(F) if x==norm(n)][:1] or [i for i,x in enumerate(N) if x==a and i not in used][:1] or [i for i,x in enumerate(N) if x.replace(' ','')==a.replace(' ','')][:1]
        if not j: m=difflib.get_close_matches(a,N,1,.88);j=[N.index(m[0])] if m else []
        if not j: j=[i for i,x in enumerate(N) if x and (set(x.split())<=set(a.split()) or set(a.split())<=set(x.split()))][:1]
        out.append(j);used.update(j)
    return out,[items[i][0] for i in range(len(items)) if i not in used]
def roll(rows):
    S=[r[1] for r in rows];return 'open' if all(x=='open' for x in S) else 'part' if 'open' in S else S[0]
def series(p,t0,n,f=lambda v:v,spread=False):
    out=[None]*n
    for v in (p or {}).get('values',[]):
        a,b=v['validTime'].split('/');t=dt.datetime.fromisoformat(a).timestamp();m=re.match(r'P(?:(\d+)D)?T?(?:(\d+)H)?',b);h=int(m[1] or 0)*24+int(m[2] or 0) or 1
        for i in range(h):
            k=round((t-t0)/3600)+i
            if 0<=k<n and v['value'] is not None: out[k]=round(f(v['value'])/(h if spread else 1),2)
    return out
def fill(a):
    k=next((v for v in a if v is not None),None);o=[]
    for v in a:
        k=v if v is not None else k;o.append(k)
    return o
def weather(ll,t0,n):
    p=J('https://api.weather.gov/points/%.4f,%.4f'%ll)['properties'];g=J(p['forecastGridData'])['properties'];ms=lambda v:v/3.6
    w=dict(elev=round(g['elevation']['value']),updated=g['updateTime'],temp=fill(series(g['temperature'],t0,n)),cloud=fill(series(g['skyCover'],t0,n)),wind=fill(series(g['windSpeed'],t0,n,ms)),
      gust=fill(series(g['windGust'],t0,n,ms)),dir=fill(series(g['windDirection'],t0,n)),rh=fill(series(g['relativeHumidity'],t0,n)),snow=series(g['snowfallAmount'],t0,n,lambda v:v/25.4,True))
    w['known']=next((i for i,v in enumerate(series(g['temperature'],t0,n)) if v is not None),0);w['snow']=[v or 0 for v in w['snow']];return w
def snotel(tr,d0,d1):
    u='https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/';s=J(u+'stations?stationTriplets='+tr)[0]
    d=J(u+'data?'+urllib.parse.urlencode(dict(stationTriplets=tr,elements='SNWD,TOBS,WTEQ',duration='HOURLY',beginDate=d0,endDate=d1)))
    o=dict(name=s['name'],elev=round(s['elevation']*.3048),url='https://wcc.sc.egov.usda.gov/nwcc/site?sitenum='+tr.split(':')[0]);T=[]
    for e in d[0]['data']:
        c=e['stationElement']['elementCode'];v={x['date']:x.get('value') for x in e['values']}
        if not T: T=sorted(v)
        o[{'SNWD':'depth','TOBS':'temp','WTEQ':'swe'}[c]]=[v.get(t) if c!='TOBS' or v.get(t) is None else round((v[t]-32)/1.8,1) for t in T]
    o['from']=T[0];o['tzNote']='station standard time';return o
# every ski area in the finder: id, country, lat, lon, base m, top m, NWS grid, SNOTEL station, mtnpowder feed, time zone, weather pack
AR='''[["bigsky","US",45.2841,-111.4099,2077,3402,"TFX/82,41","590:MT:SNTL",null,"America/Denver",null],
["targhee","US",43.7858,-110.9456,2318,2999,"RIW/37,154","1082:WY:SNTL",null,"America/Denver",null],
["jackson","US",43.5949,-110.8495,1926,3169,"RIW/39,144","689:WY:SNTL",null,"America/Denver",null],
["sunvalley","US",43.6618,-114.3895,1756,2780,"PIH/47,93","895:ID:SNTL",null,"America/Boise",null],
["bogus","US",43.7784,-116.0924,1758,2304,"BOI/138,93","978:ID:SNTL",null,"America/Boise",null],
["tamarack","US",44.6851,-116.1428,1488,2328,"BOI/143,135","1016:ID:SNTL",null,"America/Boise",null],
["brundage","US",45.0014,-116.1432,1792,2318,"BOI/145,149","370:ID:SNTL",null,"America/Boise",null],
["winterpark","US",39.8639,-105.778,2771,3654,"BOU/36,69","335:CO:SNTL",null,"America/Denver",null],
["soldier","US",43.4893,-114.8411,1763,2188,"BOI/178,73","769:ID:SNTL",null,"America/Boise",7],
["pomerelle","US",42.3138,-113.6137,2352,2640,"PIH/64,28","534:ID:SNTL",null,"America/Boise",12],
["magicid","US",42.1865,-114.285,2044,2244,"BOI/188,11","610:ID:SNTL",null,"America/Boise",3],
["anthony","US",44.9594,-118.2395,2174,2418,"BOI/77,159",null,null,"America/Los_Angeles",0],
["pebble","US",42.7738,-112.1517,1945,2594,"PIH/116,42","1299:ID:SNTL",null,"America/Boise",8],
["kelly","US",43.6406,-111.6129,1768,2037,"PIH/139,80",null,null,"America/Boise",8],
["snowking","US",43.4657,-110.7587,1902,2416,"RIW/42,138","689:WY:SNTL",null,"America/Denver",2],
["whitepine","US",42.973,-109.751,2571,2845,"RIW/73,112","468:WY:SNTL",null,"America/Denver",11],
["littleski","US",44.9283,-116.1611,1581,1702,"BOI/144,146","319:ID:SNTL",null,"America/Boise",2],
["losttrail","US",45.6964,-113.9575,1960,2497,"MSO/98,76","727:MT:SNTL",null,"America/Denver",5],
["snowhaven","US",45.8677,-116.0934,1609,1722,"MSO/30,94",null,null,"America/Boise",6],
["bluewood","US",46.0764,-117.8512,1386,1728,"PDT/165,113","824:WA:SNTL",null,"America/Los_Angeles",0],
["hoodoo","US",44.4042,-121.8806,1427,1728,"PQR/128,47","526:OR:SNTL",null,"America/Los_Angeles",10],
["bachelor","US",43.9915,-121.6852,1738,2726,"PDT/23,40","815:OR:SNTL",null,"America/Los_Angeles",3],
["willamette","US",43.6125,-122.0289,1560,2034,"PQR/116,12","388:OR:SNTL",null,"America/Los_Angeles",8],
["meadows","US",45.3398,-121.6594,1380,2227,"PQR/144,89","651:OR:SNTL",null,"America/Los_Angeles",7],
["timberline","US",45.331,-121.7241,1214,2589,"PQR/142,89","651:OR:SNTL",null,"America/Los_Angeles",13],
["skibowl","US",45.2944,-121.7728,1108,1528,"PQR/140,87","655:OR:SNTL",null,"America/Los_Angeles",2],
["ashland","US",42.0833,-122.712,1925,2279,"MFR/108,61","341:OR:SNTL",null,"America/Los_Angeles",4],
["beavermt","US",41.9731,-111.5524,2180,2670,"SLC/119,229","1115:UT:SNTL",null,"America/Denver",6],
["powdermt","US",41.3839,-111.7636,2018,2745,"SLC/108,203","1300:UT:SNTL",null,"America/Denver",7],
["snowbasin","US",41.2012,-111.8626,1939,2855,"SLC/104,195","332:UT:SNTL",null,"America/Denver",5],
["nordicvalley","US",41.3024,-111.8672,1631,2150,"SLC/104,200","333:UT:SNTL",null,"America/Denver",4],
["parkcity","US",40.6543,-111.5487,2050,3041,"SLC/112,169","814:UT:SNTL",null,"America/Denver",1],
["deervalley","US",40.615,-111.4832,1964,2912,"SLC/114,167","814:UT:SNTL",49,"America/Denver",7],
["alta","US",40.579,-111.6245,2602,3217,"SLC/108,166","1308:UT:SNTL",null,"America/Denver",13],
["snowbird","US",40.5672,-111.6523,2365,3340,"SLC/107,166","766:UT:SNTL",null,"America/Denver",8],
["brighton","US",40.592,-111.58,2666,3185,"SLC/110,166","366:UT:SNTL",null,"America/Denver",13],
["solitude","US",40.6123,-111.6038,2439,3051,"SLC/109,167","366:UT:SNTL",65,"America/Denver",9],
["sundance","US",40.3798,-111.5884,1858,2514,"SLC/109,157","820:UT:SNTL",null,"America/Denver",1],
["eaglepoint","US",38.3222,-112.378,2843,3222,"SLC/70,68","339:UT:SNTL",null,"America/Denver",13],
["brianhead","US",37.6911,-112.847,2928,3326,"SLC/49,42","1154:UT:SNTL",null,"America/Denver",11],
["discovery","US",46.2639,-113.2522,1742,2486,"MSO/125,99","850:MT:SNTL",null,"America/Denver",8],
["bridger","US",45.8225,-110.9092,1865,2646,"TFX/101,64","929:MT:SNTL",null,"America/Denver",13],
["snowbowlmt","US",47.0229,-114.0061,1519,2296,"MSO/106,138","901:MT:SNTL",null,"America/Denver",3],
["greatdivide","US",46.7512,-112.3261,1768,2194,"TFX/61,113","903:MT:SNTL",null,"America/Denver",2],
["redlodge","US",45.1897,-109.3565,2161,2858,"BYZ/72,67","407:MT:SNTL",null,"America/Denver",0],
["whitefish","US",48.4764,-114.3268,1364,2063,"MSO/105,208",null,null,"America/Denver",2],
["blacktail","US",48.0229,-114.3741,1597,2030,"MSO/101,187","1144:MT:SNTL",null,"America/Denver",3],
["showdown","US",46.8361,-110.7084,2095,2496,"TFX/114,111","437:MT:SNTL",null,"America/Denver",10],
["lookout","US",47.451,-115.7203,1374,1875,"MSO/54,166","594:ID:SNTL",null,"America/Denver",2],
["silver","US",47.5131,-116.1327,701,1904,"OTX/180,76","803:ID:SNTL",null,"America/Los_Angeles",7],
["schweitzer","US",48.3734,-116.6178,1221,1949,"OTX/171,119","738:ID:SNTL",null,"America/Los_Angeles",4],
["spokane","US",47.9279,-117.1125,1181,1786,"OTX/152,101","707:WA:SNTL",null,"America/Los_Angeles",7],
["fortynine","US",48.2923,-117.5616,1190,1756,"OTX/141,121",null,null,"America/Los_Angeles",6],
["missionridge","US",47.2834,-120.4097,1399,2064,"OTX/42,89","841:WA:SNTL",null,"America/Los_Angeles",13],
["stevens","US",47.7349,-121.0886,1166,1727,"SEW/165,66","791:WA:SNTL",null,"America/Los_Angeles",10],
["snoqualmie","US",47.3344,-121.3307,800,1660,"PDT/65,192","788:WA:SNTL",null,"America/Los_Angeles",13],
["crystalwa","US",46.933,-121.4874,1338,2125,"SEW/145,31","642:WA:SNTL",80,"America/Los_Angeles",4],
["whitepass","US",46.6215,-121.3978,1367,1988,"SEW/145,16","692:WA:SNTL",null,"America/Los_Angeles",8],
["baker","US",48.8548,-121.6665,1106,1556,"SEW/157,123","909:WA:SNTL",null,"America/Los_Angeles",10],
["heavenly","US",38.9397,-119.912,1915,3037,"REV/37,81","518:CA:SNTL",null,"America/Los_Angeles",10],
["northstar","US",39.2588,-120.1371,1921,2625,"REV/32,96","834:CA:SNTL",null,"America/Los_Angeles",1],
["palisades","US",39.1924,-120.251,1889,2665,"STO/89,87","784:CA:SNTL",61,"America/Los_Angeles",12],
["sugarbowl","US",39.3007,-120.3357,2095,2551,"STO/87,92","428:CA:SNTL",null,"America/Los_Angeles",3],
["mtrose","US",39.3194,-119.8838,2419,2916,"REV/41,97","652:NV:SNTL",null,"America/Los_Angeles",3],
["diamondpeak","US",39.2536,-119.9161,2052,2598,"REV/39,95","1242:NV:SNTL",null,"America/Los_Angeles",1],
["kirkwood","US",38.6738,-120.0647,2381,2886,"STO/91,63","1067:CA:SNTL",null,"America/Los_Angeles",6],
["sierra","US",38.7962,-120.079,2025,2699,"STO/92,68","463:CA:SNTL",null,"America/Los_Angeles",5],
["bearvalley","US",38.4837,-120.0528,2018,2586,"STO/90,54","356:CA:SNTL",null,"America/Los_Angeles",1],
["dodgeridge","US",38.1899,-119.9393,2000,2485,"STO/92,41",null,null,"America/Los_Angeles",1],
["shasta","US",41.3273,-122.2008,1666,2298,"MFR/118,23",null,null,"America/Los_Angeles",13],
["mammoth","US",37.6391,-119.0205,2456,3361,"REV/57,17",null,60,"America/Los_Angeles",5],
["june","US",37.7537,-119.0757,2309,3089,"REV/56,23",null,59,"America/Los_Angeles",1],
["chinapeak","US",37.2264,-119.1581,2142,2630,"HNX/78,117",null,null,"America/Los_Angeles",0],
["snowsummit","US",34.2276,-116.8905,2116,2494,"SGX/77,78",null,58,"America/Los_Angeles",8],
["vail","US",39.603,-106.3507,2449,3526,"GJT/174,119","842:CO:SNTL",null,"America/Denver",2],
["beavercreek","US",39.6045,-106.5296,2259,3484,"GJT/168,120","1040:CO:SNTL",null,"America/Denver",9],
["aspen","US",39.1864,-106.9502,2474,3819,"GJT/152,102","669:CO:SNTL",null,"America/Denver",10],
["keystone","US",39.5718,-105.9344,2829,3742,"BOU/30,56","505:CO:SNTL",null,"America/Denver",10],
["steamboat","US",40.4554,-106.7752,2076,3213,"GJT/163,159","457:CO:SNTL",6,"America/Denver",11],
["breckenridge","US",39.4723,-106.0657,2911,3914,"BOU/25,52","415:CO:SNTL",null,"America/Denver",11],
["telluride","US",37.9174,-107.8468,2662,3812,"GJT/115,48","1344:CO:SNTL",null,"America/Denver",8],
["copper","US",39.4777,-106.1612,2958,3756,"BOU/21,53","415:CO:SNTL",null,"America/Denver",6],
["purgatory","US",37.6233,-107.8361,2680,3291,"GJT/114,35","387:CO:SNTL",null,"America/Denver",9],
["crestedbutte","US",38.8967,-106.9436,2782,3621,"GJT/151,89","380:CO:SNTL",null,"America/Denver",3],
["abasin","US",39.6267,-105.8746,3289,3802,"BOU/32,59","505:CO:SNTL",93,"America/Denver",2],
["wolfcreek","US",37.4642,-106.7859,3127,3585,"PUB/16,35","874:CO:SNTL",null,"America/Denver",11],
["loveland","US",39.6789,-105.9107,3317,3866,"BOU/31,61","602:CO:SNTL",null,"America/Denver",11],
["monarch","US",38.514,-106.3427,3260,3598,"PUB/35,81","701:CO:SNTL",null,"America/Denver",2],
["eldora","US",39.9336,-105.5864,2821,3233,"BOU/43,72","564:CO:SNTL",null,"America/Denver",5],
["powderhorn","US",39.0606,-108.1522,2494,2997,"GJT/109,100","622:CO:SNTL",null,"America/Denver",5],
["sunlight","US",39.3916,-107.3394,2480,3011,"GJT/139,113",null,null,"America/Denver",9],
["cooper","US",39.3544,-106.2888,3226,3580,"GJT/175,108","485:CO:SNTL",null,"America/Denver",11],
["silverton","US",37.8743,-107.6579,3143,3680,"GJT/121,45","713:CO:SNTL",null,"America/Denver",6],
["taos","US",36.5789,-105.4509,2850,3794,"ABQ/147,184","1168:NM:SNTL",null,"America/Denver",4],
["angelfire","US",36.3794,-105.2488,2617,3256,"ABQ/154,174","1170:NM:SNTL",null,"America/Denver",6],
["santafe","US",35.7913,-105.7895,3150,3686,"ABQ/132,150","922:NM:SNTL",null,"America/Denver",4],
["snowbowlaz","US",35.3292,-111.698,2791,3510,"FGZ/73,95","927:AZ:SNTL",null,"America/Phoenix",1],
["sunrise","US",33.9555,-109.5669,2852,3321,"FGZ/143,25","310:AZ:SNTL",null,"America/Phoenix",7],
["alyeska","US",60.9623,-149.0862,76,838,"AER/157,227","1103:AK:SNTL",null,"America/Anchorage",13],
["whistler","CA",50.0807,-122.9283,653,2259,null,null,null,"America/Vancouver",0],
["sunpeaks","CA",50.8865,-119.885,1200,2087,null,null,null,"America/Vancouver",4],
["silverstar","CA",50.3689,-119.0452,1146,1886,null,null,null,"America/Vancouver",5],
["bigwhite","CA",49.7341,-118.9316,1512,2271,null,null,null,"America/Vancouver",5],
["revelstoke","CA",50.9687,-118.1264,513,2224,null,null,null,"America/Vancouver",9],
["panorama","CA",50.4428,-116.2132,1139,2368,null,null,null,"America/Edmonton",9],
["fernie","CA",49.457,-115.1062,1059,2098,null,null,null,"America/Edmonton",11],
["kimberley","CA",49.6882,-116.0293,1234,1904,null,null,null,"America/Edmonton",9],
["redmtn","CA",49.1054,-117.8419,1155,2037,null,null,null,"America/Vancouver",7],
["whitewater","CA",49.4421,-117.1551,1390,2060,null,null,null,"America/Vancouver",2],
["kickinghorse","CA",51.2849,-117.0716,1262,2424,null,null,null,"America/Edmonton",6],
["apex","CA",49.3835,-119.9142,1606,2173,null,null,null,"America/Vancouver",4],
["washington","CA",49.7508,-125.2982,1081,1569,null,null,null,"America/Vancouver",6],
["cypress","CA",49.392,-123.1917,824,1426,null,null,null,"America/Vancouver",0],
["hudsonbay","CA",54.7764,-127.2403,1143,1670,null,null,null,"America/Vancouver",11],
["lakelouise","CA",51.4555,-116.1325,1647,2642,null,null,null,"America/Edmonton",12],
["sunshine","CA",51.0917,-115.7691,1661,2686,null,null,null,"America/Edmonton",13],
["norquay","CA",51.2012,-115.6037,1632,2095,null,null,null,"America/Edmonton",4],
["nakiska","CA",50.9475,-115.1689,1500,2418,null,null,null,"America/Edmonton",4],
["marmot","CA",52.7951,-118.1047,1721,2504,null,null,null,"America/Edmonton",10],
["castle","CA",49.3089,-114.4289,1409,2259,null,null,null,"America/Edmonton",7],
["killington","US",43.6113,-72.7889,354,1262,"BTV/109,19",null,null,"America/New_York",12],
["stowe","US",44.5283,-72.7899,400,1116,"BTV/102,61",null,null,"America/New_York",1],
["sugarbush","US",44.1524,-72.9113,460,1240,"BTV/101,43",null,70,"America/New_York",9],
["stratton","US",43.1012,-72.9073,607,1183,"ALY/97,88",null,1,"America/New_York",10],
["okemo","US",43.4073,-72.7333,353,1013,"BTV/112,10",null,null,"America/New_York",9],
["mountsnow","US",42.9601,-72.9071,580,1093,"ALY/98,82",null,null,"America/New_York",8],
["jaypeak","US",44.9353,-72.5127,560,1166,"BTV/108,81",null,null,"America/New_York",12],
["smuggs","US",44.5733,-72.7701,339,1112,"BTV/102,63",null,null,"America/New_York",3],
["madriver","US",44.1975,-72.9245,502,1106,"BTV/100,45",null,null,"America/New_York",1],
["burke","US",44.5804,-71.9003,371,978,"BTV/131,68",null,null,"America/New_York",10],
["sundayriver","US",44.4669,-70.8744,248,955,"GYX/45,91",null,null,"America/New_York",8],
["sugarloaf","US",45.049,-70.3158,425,1269,"GYX/59,121",null,null,"America/New_York",6],
["saddleback","US",44.9423,-70.5216,653,1220,"GYX/53,115",null,null,"America/New_York",12],
["loon","US",44.0457,-71.6395,262,929,"GYX/24,67",null,null,"America/New_York",8],
["brettonwoods","US",44.2509,-71.4686,485,912,"GYX/28,78",null,null,"America/New_York",5],
["cannon","US",44.1685,-71.702,574,1230,"GYX/21,73",null,null,"America/New_York",0],
["wildcat","US",44.2573,-71.2322,588,1211,"GYX/35,79",null,null,"America/New_York",3],
["attitash","US",44.0738,-71.2355,190,695,"GYX/37,71",null,null,"America/New_York",0],
["waterville","US",43.9604,-71.5407,556,1164,"GYX/28,64",null,null,"America/New_York",10],
["gore","US",43.6821,-74.0192,321,1092,"ALY/56,109",null,null,"America/New_York",4],
["whiteface","US",44.3621,-73.8827,372,1333,"BTV/67,48",null,null,"America/New_York",12],
["hunter","US",42.2031,-74.225,502,969,"ALY/59,40",null,null,"America/New_York",5],
["windham","US",42.293,-74.2566,495,931,"ALY/58,44",null,null,"America/New_York",12],
["belleayre","US",42.1309,-74.5115,616,1045,"ALY/50,35",null,null,"America/New_York",13],
["holidayvalley","US",42.2576,-78.677,467,707,"BUF/46,19",null,null,"America/New_York",7],
["snowshoe","US",38.4222,-79.9933,994,1470,"RLX/120,76",null,2,"America/New_York",5],
["camelback","US",41.0483,-75.3527,351,624,"PHI/36,127",null,null,"America/New_York",9],
["tremblant","CA",46.2165,-74.5561,257,876,null,null,4,"America/Toronto",0],
["saintanne","CA",47.0867,-70.9245,178,804,null,null,null,"America/Toronto",3],
["massif","CA",47.2799,-70.5932,37,795,null,null,null,"America/Toronto",12],
["bromont","CA",45.2909,-72.637,183,547,null,null,null,"America/Toronto",11],
["stoneham","CA",47.0297,-71.3931,247,594,null,null,null,"America/Toronto",0],
["sutton","CA",45.1047,-72.5617,397,852,null,null,null,"America/Toronto",2],
["orford","CA",45.3152,-72.2267,316,837,null,null,null,"America/Toronto",9],
["bluemtn","CA",44.4996,-80.3178,230,451,null,null,3,"America/Toronto",3],
["marble","CA",48.9407,-57.8237,19,468,null,null,null,"America/St_Johns",6],
["boyne","US",45.1636,-84.9442,217,352,"APX/50,67",null,null,"America/Detroit",11],
["bohemia","US",47.3899,-88.0089,198,444,"MQT/131,109",null,null,"America/Detroit",12],
["lutsen","US",47.6574,-90.7207,276,512,"DLH/135,111",null,null,"America/Chicago",12],
["granitepeak","US",44.9251,-89.6856,371,574,"GRB/23,49",null,null,"America/Chicago",7]]'''
# trail groups [name, nordic] and lifts of the maps whose resort feed lists them, in map order
NAMES=r'''{"deervalley":[[["Bahrke's Bumpin' BLVD",0],["Lost Fawn",0],["Custer",0],["Age of Reason",0],["Sunset",0],[null,0],["Home Run",0],["Yaup",0],["Clipper",0],[null,0],["McHenry",0],["Dakota",0],["Seldom Seen",0],["Green Monster",0],[null,0],["Bonaza Flat Winter Access",1],["Sunset Glade",0],["Dew Drop",0],["Overlooked",0],[null,0],["Roaring Lion",0],["Torpedo",0],["Daly Chute 2",0],[null,0],["Miners Delight",0],["Solace",0],["Hidden Treasure",0],["Euclid",0],["Dream",0],["Little Reb",0],["Joker",0],["Kimberly",0],["Dart",0],["Ampheon",0],[null,0],["Finis",0],["Lucky Bill",0],[null,0],[null,0],["T&G",0],["Lady of the Lake",0],["Olympia",0],["U Bet",0],["Silver Dollar",0],["Mayflower Link",0],["June Bug",0],["Spitfire",0],[null,0],["Ridge Cross",0],[null,0],["Silver Hill",0],[null,0],["Pioche Access",0],[null,0],["Keetly",0],["Hillside",0],["Pioche",0],[null,0],[null,0],["Ontario Bowl",0],[null,0],["Summit",0],[null,0],[null,0],[null,0],["Thunderer",0],[null,0],["Nemesis",0],["Morning Star",0],["Town Hall Loop",0],["Lady Morgan Bowl",0],["Lake Shore",0],["Daylight",0],[null,0],["Little Stick",0],["North Star",0],[null,0],["Golden Age",0],["Niagara",0],["Gilt Edge",0],["Peeler",0],[null,0],["Wide West",0],["Yes You Do",0],["Little Bell",0],["Eclipse",0],["Daly Chute 8",0],["Lone Tree",0],["Trainer",0],["Good Luck",0],["Daly Chute 6",0],["Walker",0],["Crest Ridge",0],[null,0],["Primrose",0],["Ontario",0],["Persistance",0],["Matchless",0],["Fairview",0],["Bet Your Boots",0],["Anchor Trees",0],["Rosebud",0],["Narrow Gauge",0],["Uno",0],[null,0],["Kebob",0],["Daly Chute 5",0],["Ore Cart",0],["Silver Age",0],["Cataract",0],["Redemption",0],["Crown Prince",0],["Edgar's Alley",0],[null,0],["Minnow",0],["Lucky Star",0],["To the Max",0],["Bluebell",0],["Glencoe",0],[null,0],[null,0],["Magnolia",0],[null,0],["Grizzly",0],["Sultan Connection",0],[null,0],["Daly Chute 3",0],["Race Course",0],[null,0],["Gemini",0],[null,0],[null,0],["Daly Bowl",0],["Fortune Teller",0],["Mountaineer",0],["Boulder Bumps",0],["Road to Sultan",0],["Supreme",0],["Tug of War",0],["Lost Boulder",0],["Northern Light",0],["Deep Enuf",0],[null,0],["Buckeye",0],[null,0],["American Flag",0],["Legal Tender",0],["Silver Buck",0],["Nelles Loop",0],[null,0],[null,0],["Deer Hollow",0],["Nabob",0],["X-Files",0],["Mountain Monarch",0],[null,0],["Mountain Daisy",0],["Perseverance Bowl",0],["Reliance",0],[null,0],["Waterloo",0],["Black Forest",0],["Pioche Loop",0],["Conviction",0],[null,0],[null,0],["Welcome Stranger",0],["Solid Muldoon",0],["Divide",0],["Pinafore",0],["Trump",0],["Star Gazer",0],["Lucky Find",0],["Klondyke",0],[null,0],["Ophelia",0],[null,0],["Dynamic",0],[null,0],[null,0],["Peerless",0],[null,0],["Daly Chute 1",0],[null,0],["Margus",0],[null,0],["Rebellion",0],["Bandana",0],["Webster",0],["Know You Don't",0],["All Right",0],["Domingo",0],["Mayflower Bowl",0],["Sunrise",0],["Nettie",0],["Champion",0],[null,0],[null,0],["Little Kate",0],["Catch All",0],["Conflict",0],["Nondescript",0],["Green Monster, Age of Reason",0],["Prospect",0],[null,0],["Jordanelle",0],["Little Giant",0],["Daly Chute 4",0],["Humbug",0],["Rattler",0],["Perseverance",0],["Zebra Trees",0],["Daly Chute 7",0],["Argus",0],["Papa Joe",0],["Gnat's Eye",0],["Trilby",0],["Crescent",0],[null,0],["Guardsman Glade",0],["Stein's Way",0],[null,0],["Free Thinker",0],["Connector",0],[null,0],["Birdseye",0],["Last Chance",0],["Woodside",0],["Corner Stone",0],["Big Stick",0],["Lower Lily",0],[null,0],["Ruins Of Pompeii",0],["Banner",0],["Lily",0],["Magnet",0],["Sure Thing",0],["Navigator",0],[null,0],["Evergreen",0],[null,0],["Centennial",0],[null,0],["Nugget",0],[null,0],["Paradise",0],["Quincy Knoll",0],["Carbenite",0],["Dispute",0],["Green Monster, Carbenite",0],["Fallon",0],["Homeward Bound",0],["Success",0],[null,0],[null,0],[null,0],["Dream Meadow",0],["Sidewinder",0],["Evening Star",0],["Olive Branch",0],["Rising Star",0],["Triangle Trees",0],["Tycoon",0],["Free Will",0],["Pearl",0],["Daly Runout",0],["Viola",0],["Hill Yeah",0],["Lucky Bud",0],["Pay Rock",0],["Caledonia",0],["Reward",0],["Hellcat",0],["Mayflower Chutes",0],[null,0],[null,0],["Silver Link",0],["Blue Ledge",0],["Star",0],["Roamer",0],["Pinto",0],["Wizard",0],["White Owl",0],["Hawkeye",0],["Three Ply",0],["Lucky Jack",0],[null,0],[null,0],["Square Deal",0],["Orion",0],["Keno",0],["Straddle Bug",0],[null,0],["Empire Bowl",0],["Orient Express",0],[null,0],["Cascade",0],["Emerald",0],["Exchange",0]],["Carpenter Express","Jordanelle Express Gondola","Homestake Express","Burns Express","Empire Express","Hail Peak Express","Northside Express","Unnamed lift","Unnamed lift","Mayflower","Keetley Express","Sultan Express","Quincy Express","Aurora","Wasatch Express","Judge","Ruby Express","East Village Gondola II","Vulcan Express","Neptune Express","Crown Point","Lady Morgan Express","Pinyon Express","Revelator Express","Hoodoo Express","Unnamed lift","Unnamed lift","Viking","Pioche Express","Galena Express","Red Cloud","Silver Lake Express","Silver Strike Express","Snowflake","Mountaineer Express","Sterling Express","East Village Gondola I"]],"solitude":[[["Tude Dude's Terrain Park",0],["Boundry Chutes",0],["No Man's Land",0],["Crystal Point",0],["Back Door",0],["Tude-Dudes",0],["Wanderer",0],["Wall Street",0],["Postcard",0],["Black Bess",0],["Roller Coaster",0],["Scree slope",0],["Solbright",0],["Paradise",0],["Memorial chutes",0],["Liberty",0],["Mine",0],["Challanger",0],["Eagle Ridge",0],["Cathedral Cirque",0],["Inspiration",0],["Stumble",0],["Broadway",0],["Paradise Lost",0],["Altabird",0],["Honeycomb Chutes",0],["Grumble",0],["Dean's Dash",0],["Sunshine Bowl",0],["Zip-A-Dee",0],["Rhapsody",0],["Headwall Forrest",0],["Milk Run",0],["Timberline",0],["Blue Spruce",0],["Summit Access East",0],["Barrett's Glade",0],["Hal's Hollow",0],["Powderhorn Cirque",0],["North Star",0],["Rumble",0],["Diamond Lane",0],["Abba's Alley",0],["Prince Of Wales",0],["Vertigo",0],["Last Run",0],["Evening Star",0],["Gary's Glade",0],["Olympia",0],["Serenity/F.I.S.",0],["Black Bess Chutes",0],["Home Run",0],["Little Dollie",0],["Navarone",0],["Buckeye Junior",0],["Fluid Drive",0],["TBD",0],["Corner Chute",0],["Main Street",0],["Dead Tree",0],["Parachute",0],["Shaft",0],["South Star",0],["Sundancer",0],["Wood Lawn",0],["Same Street",0],["Sensation",0],["Dynamite",0],["Black Forest",0],["Concord",0],["Middle Slope",0],["Summit Access West",0],["Shady Lane",0],["Here Be Dragons",0],["Honeycomb Return",0],["Polaris",0],["Queen Bess",0],["Easy Street",0],["Voltaire",0],["Fleet Street",0],["Front Door",0]],["Moonbeam Express","Link","Unnamed lift","Sunrise","Apex Express","Honeycomb Return","Summit Express","Eagle Express","Powderhorn 2"]],"crystalwa":[[["Silver Basin",0],["Bear Pits",0],["Northway Bowl",0],["Lower Chance",0],["Snorting Elk Bowl",0],[null,0],["Snake Pit",0],["Discovery Meadow",0],["Chairline Right",0],["Niagaras",0],["Grubstake",0],["Lucky Shot",0],["Snorting Elk",0],["Neanderthal",0],["Rolling Knolls",0],["Sunnyside",0],["Last Scream",0],["Brand X",0],["Pucker's Gulch",0],["Otto Bahn",0],["13-F",0],["Back Traverse to Lucky Shot",0],["Watch Out for Livestock",0],["Mel's Right",0],["The Nose",0],["Upper Arwine's",0],["Kelley's Gap Road",0],["Stump Farm",0],["Lumpy Lane",0],["Damn Fine Forest",0],["Screaming Babies",0],["Powder 8s",0],["Boxcar",0],["Spook Hill",0],["Brain Damage",0],["Three Way Exit Chute",0],["Greg's Gulch",0],["The Doors",0],["Middle Sluiceway",0],["Rabbit Ears",0],["Upper Northway",0],["CMAC",0],["Berry Patch Right",0],["West Face",0],["Exterminator",0],["Quicksilver",0],["Upper Otto Bahn",0],["Upper Sluiceway",0],["The Plunge",0],["Deer Fly",0],["SE Right",0],["pickhandle ridge",0],["Narnia",0],["Summit Chute",0],["Northway Drainage",0],["Hourglass",0],["Sudden Drop",0],["Paradise Trees",0],["Melby's",0],["Bruce's Bowl",0],["Mel's Left",0],["Appliance Store",0],["Hamburger",0],["Frisco",0],[null,0],["I-5",0],["Little Portillo",0],["Middle Ferk's Run",0],["Jack's Cut",0],["Afterburn",0],["Right Angle",0],["Tinkerbell",0],["Lower Magoo",0],["Little Magoo",0],["Green Valley",0],["Little Shot",0],["Downhill",0],["Breakover",0],["Huckleberry",0],["Front Traverse",0],["Pro Course",0],["Mr Magoo",0],["Bull Run",0],["Berry Patch",0],["Whit's End",0],["Glory Days",0],["Blazing Elk",0],["Double Ought's Right",0],["Lower Brand X Cliffs",0],["O-Meadows",0],["Jeremy's Road",0],["Snow Garden",0],["Lower Ferk's Run",0],["Howeird's",0],["Chairline Left",0],["Sheooard",0],["Lower Grub",0],["Upper Field",0],["Morning Glory Bowl",0],["Middle Arwine's",0],["Stockholder's",0],["Big Shot",0],["Side Burn",0],["Easy Street",0],["Sled Face",0],["Broadway",0],["Paradise",0],["I-405",0],["Lower Field",0],[null,0],["Left Angle",0],["Chappelle's",0],["Employee Housing",0],["Paradise Bowl",0],["Ms. Magoo",0],["Penny Dawgs",0],["Queens",0],["Faith's Slide",0],["Lower Arwine's",0],["Left Angle Trees (Lower LA)",0],["Divider Chute",0],["Jump Hill",0],["Double Ought's Left",0],["Gold Hills",0],["Right Angle Trees (Lower RA)",0],["Memorial Forest",0],["K2",0],["Willie's Run",0],["Elevator Shaft",0],["Upper Ferk's Run",0],["Buck",0],["Wally's Way",0],["Gandy's Run",0],["Bill's face",0],["Lower Otto Bahn",0],["Lower Spook (To H Lot)",0],["Boondoggle",0]],["Northway","Rainier Express","Green Valley","Mt. Rainier Gondola","Quicksilver","Gold Hills","Chinook Express","Discovery","Forest Queen Express","Chair 6","Magic Carpet"]],"palisades":[[["Adam's Rib",0],["Rabbit Runs",0],["Hidden Bowl",0],["Geronimo",0],["Art's Knob",0],["High Yellow Face",0],["Olympic High",0],["East Creek",0],["Standard Run",0],["Leisure Lane",0],["Land Bridge",0],["Strainer",0],["Gold Coast Face",0],["To Solitude",0],["Burkharts",0],["Hourglass",0],["Further East",0],["Monkey Flower",0],["Lower 40 Gully South",0],["Upper Loop Road",0],["Home Run",0],["Bobby's Run",0],[null,0],[null,0],["Spring Bowl",0],[null,0],["Maid Marian",0],["Crystal Palace",0],["Fingers",0],["Riviera",0],["High Voltage",0],[null,0],[null,0],[null,0],["D5",0],["Gunner's Knob",0],["Alpine Bowl",0],["Red Dog Glades",0],["Estelle Bowl",0],["Standteiner's - 4th",0],[null,0],[null,0],["Reuter's 6th",0],["Scott Chute",0],["McConkey's",0],["Bernie's Bowl",0],["Pioneer",0],["Mixing Bowl",0],["Terry's Return",0],["Sherwood Run",0],["Cornice Bowl",0],[null,0],["East Gully",0],["Snow Flower",0],[null,0],["Mountain Run",0],["Subway",0],["Oregon Trail",0],["Start Me Up",0],["Paradise Alley",0],["Magoos",0],["Strawberry Fields",0],["Mountain View",0],["Kangaroo Main Run",0],["Dead Tree",0],["South Face",0],["Lake View",0],["Racers",0],["Main Backside",0],["Big Bend Bowl",0],[null,0],[null,0],["Winter Road",0],["South Beaver",0],["Keyhole",0],["Wolverine",0],[null,0],["High Yellow Gully",0],["Squaw Creek Traverse",0],["West Runout",0],["Beaver Bowl",0],["Three Sisters",0],[null,0],["Ultraviolet",0],["Mules Ear",0],["Summer Road",0],["Robin Hood",0],["Poulsen's Gully",0],[null,0],["Nick's Run",0],["Siberia Lift Line",0],["Sherwood Face",0],["Return Road",0],["Lower 40 Face",0],["Rainbow Bowl",0],["Emigrant Face",0],["Champs Elysees",0],["Funnel",0],["Extra Chute",0],["East Face Gully",0],["Howard's Hollow",0],["Poppy",0],["Montezuma's Revenge",0],["Tom's Tumble",0],[null,0],["Peril Ridge",0],["Easy Street",0],["Christmas Tree",0],["Corkscrew",0],["Lower Beaver Entrance",0],["Promised Land",0],["Newport",0],["Bill's Boardwalk",0],["Idiot's Delight",0],["Sympathy Face",0],[null,0],["Atkinson's - 3rd",0],["Loop Road",0],["Ridge Run",0],["Outer Limits",0],["Shooting Star",0],["Freeway",0],[null,0],["Weasel Run",0],["Werner's Schuss",0],["Emigrant Gully",0],["Charity",0],["Chute That Seldom Slides",0],["Banana Chute",0],["Hogsback",0],["D8",0],["Backside Exit",0],["Ego Alley",0],["Tomlinson's - 1st",0],["Twilight Zone",0],[null,0],["Break It Out",0],["Moseley's (aka West Face)",0],["Knob Hill",0],["Yellow Trail",0],["Tiegel Chutes",0],["Kangaroo Ridge",0],["West Gully",0],["Gentian Gully",0],["Palisades",0],["Eagle Pass",0],["Ramp Run",0],["Headwall Face",0],["Kitchen Wall",0],["Bullet",0],["Upper Dog Leg",0],["Horse Trails",0],["D6",0],["Light Tower",0],["Sunnyside",0],["Arete",0],["The Saddle",0],["American River Traverse",0],["Controversy",0],["Trail 90",0],["Scott Ridge",0],["National Chute",0],["Backside",0],[null,0],["Lone Pine",0],["Billabong",0],["Saddle Face",0],["Dance Floor",0],["Barn Road",0],["Lower Beaver",0],["Lower Dog Leg",0],["Bailey's",0],["Skateboard Alley",0],["Cut Off",0],["Marillac's - 5th",0],["Squealer",0],["D7",0],["The Face",0],["Tower 16",0],["Sherwood Cliffs",0],["The Attic",0],[null,0],["Scotty's Beam",0],["Killy's",0],["Strainer Alternate",0],[null,0],["SP Bowl",0],["75 Chute",0],["The Face Cliffs",0],["Lupine",0],["Pete's Peril",0],["Carnell's",0],["Lower Rock Garden",0],["Rock Garden",0],["North Bowl",0],["Bottleneck Gully",0],["Arnie's",0],["Valley View",0],["Subway Cirque",0],["Ladies' Slalom",0],["Tamara's",0],[null,0],["Nose",0],["Secret Garden",0],["Reilly's Run",0],["Larkspur",0],[null,0],["Main Chute",0],["Sun Bowl",0],["Aspen",0],["Our Father",0],["Pond Slope",0],["Water Fall Gully",0],["Classic",0],["Siberia Bowl",0],["Gold Coast",0],["West Face Alternates",0],["Hill's - 2nd",0],["East Runout",0],["Counterweight Gully",0],["Lower 40 Gully North",0],["Charity (Red-Green)",0],["North Slope",0],["Julia's Gold",0],["Ray's Rut",0],["Expert Shortcut",0],["Easy Slider",0],["Tiegel",0],["The Slot",0],[null,0],["Cushman's",0],["Chimney",0],["Red Dog Ridge",0],["2nd West Face",0],["Upper Weasel One",0],["Twin Pine",0],["Lower Champs Elysees",0],["Crooks' Gulch",0],["Meadow",0],["Monument Ridge",0],[null,0],[null,0],["Red Dog Face",0],["Red Ridge",0],["Shirley Bowl",0],["Waterfall",0],["Poma Rocks",0],["Heidi's",0],["Hidden Knolls",0],["Hot Wheels Gully",0],["Far East",0],["The Buttress",0],["Women's Downhill",0],[null,0],["GS Bowl",0],["Tiegel Terrain Park",0],["Sunspot",0],["CB Chute",0],["Lower Saddle",0],["Boomerang",0],["Packers",0],["Schimmelpfennig Bowl",0],["Mystery",0]],["Bailey's Beach","Alpine Bowl","High Camp Carpet","Olympic Lady","Gold Coast Express","First Venture","Sun Kid","Kangaroo","Summit Six","Belmont","Red Dog Express","Meadow","KT22 Express","Emigrant","Treeline Cirque","Scott","Wylee","Solitude","Resort Chair","Yellow","Gold Coast Funitel","Snow Venture Carpet","Roundhouse","Headwall Express","Wa She Shu","Lakeview","Subway","Exhibition","Big Blue Express","Broken Arrow","Murphy","Sun Daddy","Granite Chief","Base to Base Gondola","Shirley Lake Express","Tucker","Silverado","Far East Express","Mountain Meadow","Boone","Aerial Tram","Sherwood Express","Siberia Express"]],"mammoth":[[["World Cup",0],["Silver Tip",0],[null,0],["White Bark Ridge",0],["Downhill",0],["Gus Pasture",0],["Commin Through",0],["Philippes",0],[null,0],["Sunshine Glades",0],["The Wall",0],["Lower Dry Creek",0],["Lodgepole",0],[null,0],["Easy Over",0],["Glades",0],["Wazoo",0],["P4",0],["Lower Grizzly",0],["Blue Ox",0],["Ski Back Trail",0],["Follow Me",0],[null,0],["St. Anton",0],["Back For More",0],[null,0],["Jibs & More",0],["Old 10 Breakover",0],["Monument",0],[null,0],[null,0],["Pumpkin",0],["Upper Dry Creek",0],["Waterfall",0],["Face of Five",0],[null,0],[null,0],[null,0],["Dropout Chute 1",0],[null,0],["Easy Rider",0],["Havent The Foggiest",0],["Dropout Chute 2",0],["Critters",0],["Red Tail",0],[null,0],["Oops",0],["Climax",0],["Water Tank",0],["Paranoid Flats",0],["Side Show",0],["Forest Trail Park",0],["Training Wheels",0],[null,0],["Wipeout Chute 2",0],["The Hump",0],["Rooster Tail",0],["Ricochet",0],[null,0],["Upper Road Runner",0],["Fascination",0],[null,0],["Saint Moritz",0],["Shaft",0],["Quicksilver",0],["Dragons Back",0],["Sunset",0],["Top of the World",0],["Dave's Glade",0],["P3",0],["Roger's Ridge",0],["Crosswalk",0],["Comeback Trail",0],[null,0],["Juniper",0],["Avalanche",0],["Solitude",0],["Hully Gully",0],["Secret Spot",0],["Cornice Bowl",0],[null,0],[null,0],["Manzanita",0],["Phantoms Escape",0],["Ginger Bread",0],["Little Bird",0],["Encore",0],["Ralphie's",0],["New Critters",0],["Powder Bowl",0],["Drop Out Chute 3",0],["Christmas Tree",0],["X-Course",0],["Agee's Run",0],["Santiago",0],["Mambo",0],["Gretel",0],["Avalance Chute 2",0],["Avalanche Chute 1",0],["China Bowl",0],["Lupin",0],["Stump Alley",0],["Sleepy Hollow",0],["Lower Road Runner",0],["South Park",0],["Wall Street",0],[null,0],["MJB's",0],["Terry's Run",0],["Lower Shaft",0],["Clover Leaf",0],["Holiday",0],["East Bowl",0],["Dragons Tail",0],["Wipeout Chute 3",0],[null,0],["Hangman's Hollow",0],["Gravy Chute",0],["Spring Canyon",0],["The Acts",0],["Main Park Half Pipe",0],["Bristlecone",0],[null,0],["Ponderosa",0],[null,0],["P2",0],["Saddle Bowl",0],[null,0],[null,0],["Blue Jay",0],[null,0],["Main Park",0],[null,0],["Chickadee",0],["Roger's Right",0],["Hansel",0],["Knee Deep",0],["Coyote",0],["Lost In The Woods",0],["Lower Viva",0],["Skyline",0],["Saint Moritz, Mambo",0],["P1",0],["Roller Coaster",0],[null,0],["The Bear",0],["Santiago Bowl",0],["Goldhill",0],["Wipeout Chute 1",0],["Daves Run",0],["Sign Line",0],[null,0],["Arriba",0],["Head Chutes",0],["Scotty's",0],["Round Robin",0],["Patrolmens",0],["Repeat",0],["Hemlock Bowl",0],["Baby Gravy",0],["Center Bowl",0],["Andy's Double Gold",0],[null,0],["Apple Pie",0],["Huevos Grande",0],[null,0],["White Bark Bowl",0],["Kiwi Flat",0],["Sesame Street",0],[null,0],["Round About",0],["Dragon Alley",0],["Viva",0],["Old Comeback Trail",0],["Christmas Bowl",0],["Slot",0],["Jills Run",0],["Redwing",0],["Big Bird",0],["Dry Creek",0],["Drop 18",0],["Broadway",0],["West Bowl",0],["Grizzly",0],["Gremlin's Gulch",0],["Bridges",0],["Sanctuary",0],["Avalance Chute 3",0],[null,0],["Surprise",0],["Swell",0],["Starr Chute",0]],["Chair 20","Village Gondola","Chair 23","Schoolyard Express","Face Lift Express","Cloud Nine Express","Chair 21","Panorama Gondola Upper","Canyon Express","Discovery Express","Chair 13","Unnamed lift","Unnamed lift","Chair 12","Stump Alley Express","Gold Rush Express","Chair 8","Eagle Express","Roller Coaster Express","Chair 22","Unbound Express","Chair 25","Broadway Express","Festival Poma","Panorama Gondola Lower","High Five Express","Chair 14","Chair 7"]],"june":[[["Gunsmoke",0],["Rosa Mae",0],["Chairline",0],["Powder Chute",0],["Sunrise",0],["Surprise Fun Park",0],["Sunset",0],["Chaparral",0],[null,0],["Gull Canyon",0],["Lower Davos",0],["Lottie Johl",0],["Rainbow Ridge",0],["Lower Carson",0],["Deer Bowl",0],["The Face",0],["Carson",0],["Matternhorn Cutoff",0],["Cutback",0],["Desperado",0],["River Run",0],["Schatzi",0],["Silverado",0],["Carson Cutoff",0],["Canyon Trail",0],["Bodle",0],["Mambo Playground",0],["Davos Drop",0],["Matterhorn",0],["Chalet",0],["Pro Bowl",0],["Baby Face",0]],["J2","J3","J1","J6","J4","J7","Unnamed lift"]],"snowsummit":[[["Log Chute",0],[null,0],["Westridge",0],["Side Chute",0],["Begginner's Bottom",0],["Summit Run",0],["Tommi's",0],["ZZYZX Park",0],["Comeback Trail",0],["The Wall",0],["Hog Back",0],["Jo's",0],["Pipe Dream",0],["Timber Ridge",0],["Sundown",0],[null,0],["Off Chute",0],["Mainstream",0],["Dicky's",0],["East Why",0],["Log Road Trail",0],["Sugarpine",0],["Ego Trip",0],["Miracle Mile",0],["Perfect Pitches",0],["Cruiser",0],["7-Down",0],["Olympic",0],["6 Road Trail",0],["Skyline Creek",0],["Last Chance",0],["Side Show",0]],["Chair 5","MC4","Chair 9","Chair 7","Chair 1 East-Mountain Xpress","Chair 6","MC5","Chair 4","MC1","Chair 8","Chair 3","MC3","Chair 2 All-Mountain Xpress","MC2","Chair 10"]],"steamboat":[[["Granola Bowl",0],["Maverick's Terrain Park",0],["Ultimate Glades",0],["Closets",0],["Shadows",0],["Endless Gully",0],["Two Step",0],["Thick of It",0],["Boulder Field",0],["Bird's Beak",0],["Nostrils",0],["Legend's Trees",0],["Headwall",0],["Blizzard",0],["Last Chance",0],["Velvet",0],["See Me",0],["Lights Out",0],["Mother Nature",0],["Typhoon",0],["Vogue",0],["Twilight",0],["WJW",0],["Jess' Cut Off",0],["Morningside Liftline",0],["Longhorn",0],["Jump Start",0],["Christmas Tree Bowl",0],["Norther",0],["Wapiti",0],["Eagle's Nest",0],["Chuckwagon",0],["Huevos",0],["Spike",0],["BC Ski Way",0],["Twister",0],["Lower High Noon",0],["Snooze bar",0],["Giggle Gulch",0],["Sunnyside",0],["Lil' Rodeo Park",0],["All Out",0],["Park Lane",0],["Rainbow Lower",0],["Traverse",0],["Rough Rider",0],["Swinger",0],["Valley View",0],["Tomahawk Face",0],["Bear Claw",0],["Oops",0],["Voo Doo",0],["Sunshine Lift Line Upper",0],["Betwixt",0],["Pressure Drop",0],["Fawn",0],["High Line",0],["Broadway",0],["Heavenly Daze",0],["Trick Roper",0],["Edge of the World",0],["Stampede",0],["Rolex",0],["Four Points Lift Line",0],["Perry Park",0],["Rooster",0],["Royal Flush",0],["Nash Junction",0],["Buddy's Run Lower",0],["Eclipse",0],[null,0],["Vagabond Upper",0],["Ambush",0],["Maverick's Half Pipe",0],["Cowboy Coffee",0],["Rudi's Run",0],["North St Pats",0],["Outlaw",0],["Sundown Liftline",0],["Sideburn",0],["Short Cut, Giggle Gulch",0],["Black Powder",0],["Buddy's Run Upper",0],["Mahogany Ridge Lift Line",0],["Rabbit Ears Terrain Park",0],["Vagabond Lower",0],["Lower Concentration",0],["Vertigo",0],["Alarm Clock",0],["West Side",0],["Tomahawk",0],["Tornado",0],["Fools Gold",0],["Ego",0],["Big Foot",0],["Huffman's",0],["Ski-in/ski-out access trail",0],["Cub",0],["White Out",0],["BC Liftline",0],["Over Easy",0],["Sunset",0],["Why Not Upper",0],["Hike Out",0],["Ramrod",0],["Calf Roper",0],["Frying Pan",0],["Flying Z Gulch",0],["Vortex",0],["Spur Run",0],["Biscuits",0],["Hot Cakes",0],["Cyclone",0],["Fool's Gold",0],["Pony Express Liftline",0],["Rowel",0],["Storm Peak North",0],["Chute 1",0],["Chute 3",0],["Diamond Hitch",0],["Storm Peak South",0],[null,0],["Sundial",0],["Dusk",0],["To Pony",0],["Alarm CLock",0],["First Chance",0],["Half Hitch",0],["Corridor",0],["Daybreak",0],["Pony Express Lift Line",0],["Distraction",0],["Yoo Hoo",0],["Fairway",0],["Meadow Lane",0],["The Gully",0],["Boulevard",0],["Baby Powder",0],["Fetcher Glade",0],["Drop Out",0],["Arc",0],["Flatout",0],["Two O'Clock",0],["Elkhead Liftline",0],["Chute 2",0],["No Names",0],["Bail Out",0],["Middle Rib",0],["Wild Blue Way",0],["Big Meadow",0],["Cheesy Grits",0],["Sitzback",0],["Gravy",0],["East Face",0],["Chaps",0],["Flintlock",0],["Rendezvous Way",0],["Tower",0],["Concentration",0],["Quickdraw",0],["Three O'Clock",0],["Tornado Lane",0],["Lower Valley View",0],["Wake Up Call",0],["Buckshot",0],["Kuus' Cruise",0],["Storm Peak Catwalk",0],["One O'Clock",0],["Surprise",0],["Ski Daddle",0],["Rainbow Upper",0],["Pup",0],["Triangle 3",0],["Skeeter's Run",0],["So What",0],["Lariat",0],["Short Cut",0],[null,0],["Cabin Fever",0],["Right-o-Way",0],[null,0],["Sunshine Liftline Lower",0],["South Peak flats",0],["Lightning",0],["Why Not Lower",0],["Ted's Ridge",0],["Bug's Run",0],["The Ridge",0],["Dawn",0],["Skyline",0],["Sitz",0],["High Noon",0],["Hurricane",0],["Flying Z",0],["Moonlight",0],["Barrows' Bend",0],["Between",0],["Nelson's Run",0]],["South Peak","Wildhorse Gondola","Thunderhead Express","Wild Blue Gondola I","Sunshine Express","Burgess Creek","Two Whoops 2","Elkhead Express","Bashor","Sundown Express","Wrangler","Morningside Lift","Bar UE","Two Whoops 1","Greenhorn Ranch Express","Buckaroo","Unnamed lift","Wild Blue Gondola II","Four Points","Steamboat Gondola","Storm Peak Express","Christie Peak Express","Pony Express","Mahogany Ridge Express"]],"abasin":[[["Bald Spot",0],["Lower East Wall",0],["Crags",0],["Jamie's Face",0],["Lenawee Parks",0],["Powder Keg",0],["Gentry",0],["Cabin Glades",0],["Eureka",0],["Half Moon Glades",0],["Miner's Glade",0],["Land of the Giants",0],["Falcon",0],["Moose Hollow",0],["Chisolm Trail",0],["Gentling",0],["Jump",0],["Dreamcatcher",0],["Steep Gully 4",0],["Gauthier",0],["Knolls",0],["Challenger",0],["International",0],["Pali Main Street",0],["3rd Alley",0],["Loafer",0],["Bailey Brothers",0],["Winning Card",0],["East Vertical",0],["Booger Snot",0],["Wrangler",0],["Grays",0],["Mountain Goat Alley",0],["South Chute",0],["Norway Mountain Run",0],["East Gully",0],["Pali Cornice",0],["Janitors Only",0],["High Noon",0],["2nd Tree Chute",0],["The Gulch",0],["Middle Y Chute",0],["Jetta",0],["Steep Gully 5",0],["South Y Chute",0],["Sex Favors",0],["Groswold",0],["East Wall Traverse",0],["Noth Fork",0],["Ned's Cache",0],["Placer Junction",0],["Marmot",0],["Nose",0],["Christmas Trees",0],["Molly Hogan",0],["Powerline",0],["My Chute",0],["Cornice Run",0],["Drummond",0],["Steep Gully 2",0],["5th Tree Chute",0],["Davis",0],["Northern Spy",0],["Shining Light",0],["Hauk",0],["8th Tree Chute",0],["David's Run",0],["1st Notch",0],["Digger",0],["Zuma Cornice",0],["Corner Chute",0],["Montezuma's Revenge",0],["Ramrod",0],["Radical",0],["Independence",0],["West Vertical",0],["North Chute",0],["Last Waltz",0],["Slalom Slope",0],["The Humbugs",0],["Dragon",0],["Ptarmigan",0],["Wildcat",0],["Davos Glade",0],["TB Glade",0],["Alex",0],["Elephant's Trunk",0],["Pioneer Willy",0],["Steep Gully 3",0],["Roller Coaster",0],["Lynx Lane",0],["Log Roll",0],["Bear Trap",0],["Long Chute",0],["Torreys",0],["Face Shot Gully",0],["Bierstadt",0],["Grizzly Road",0],["Cooper",0],["The Landing Strip",0],["Narrow North Pole",0],["2nd Notch",0],["The Cellar",0],["Schauffler",0],["4th Tree Chute",0],["Humbug",0],["Lightning Traverse",0],["3rd Tree Chute",0],["Booger Ramp",0],["Tieze's Claim",0],["13 Cornices",0],["East Woods",0],["Skudder",0],["Peaceful Valley",0],["West Turbo",0],["TJ's Cornice",0],["North Glade",0],["7th Tree Chute",0],["Weasel Way",0],["King Cornice",0],["Bighorn",0],["Snorkel Nose",0],["Steep Gully 1",0],["6th Tree Chute",0],["Exhibition",0],["1st Tree Chute",0],["Thick & Thin",0],["2nd Alley",0],["Durrance",0],["Standard",0],["North Pole",0],["Lenawee Face",0],["Glockenspiel Glade",0],["No Name",0],["End Zone",0],["Jaeger",0],["Hershey Highway",0],["Birthday Chute",0],["West Wall",0],["Black Bear",0],["Hidden Chute",0],["Faculty Club",0],["North Falls",0],["Pali Face",0],["Todd's Ridge",0],["Lightning Trees",0],["Grand Portage",0],["Porcupine",0],["Mountain Goat Traverse",0],["North Pole Coulair",0],["Dercum's Gulch",0],["4th Alley",0],["Castor",0],["South Falls",0],["West Gullly",0],["Turbo",0],["Elk Meadows",0],["Rock Garden",0],["Norway Face",0],["Beaver Bowl",0],["Max",0],["Pali Wog",0],["Sundance",0],["The Spine",0],["Tinker Toy",0],["Timber Glades",0],["East Avenue",0],["Jet Chute",0],["North Y Chute",0]],["Molly's Magic Carpet","Lazy J Tow","Zuma Lift","Pallavicini Lift","Pika Place","Beavers","Black Mountain Express","Molly Hogan Lift","Lenawee Express"]],"sugarbush":[[["Lift Line",0],["Cotillion",0],["Lew's Line",0],["Mainstream",0],["Semi Tough Woods",0],["Moonshine",0],["Christmas Tree Woods",0],["Walt's Woods",0],["Race Course Woods",0],["Northridge Expressway",0],["Out to Lunch",0],["In Road",0],["Graduation Woods",0],["Egan's Woods",0],["Lower Hot Shot",0],["Downspout",0],["Bravinator Woods",0],["The Cliffs",0],["Lower Twist",0],["Sleeper Chutes",0],["Snowball",0],["Birch Run",0],["Sugarbear Road",0],["Reverse Traverse",0],["Hammerhead",0],["Lower Domino",0],["Stein's Woods",0],["Lower Rim Run",0],["Lower Northstar",0],["Spillsville",0],["Tumbler Woods",0],["Graduation",0],["Lower Moonshine",0],["Overshot",0],["Black Diamond",0],["Lower Castlerock Run",0],["Bravo",0],["First Time",0],["Paradise Extension",0],[null,0],["Castlerock Runout",0],["Lower Crackerjack",0],[null,0],["Snowflake",0],["Walt's Trail",0],["Racer's Edge",0],["Birdland",0],["Out Road",0],["Troll Road",0],["Way Back",0],["Murphy's Glade",0],["Cruiser",0],["Semi Tough",0],["Spring Road",0],["Village Run",0],["Sugar Run",0],["Domino Chute",0],["Brambles",0],["Lower Ripcord",0],["Hot Shot",0],["Easy Does It",0],["Second Thoughts",0],["Riemergasse",0],["Heaven's Gate Traverse",0],["Lower Birdland",0],["Paradise",0],["Pushover Chute",0],["Lower Snowball",0],["Waterfall",0],["Rumble",0],["Elbow",0],["Spin Out",0],["Allyn's Traverse",0],["Northway",0],["Ellen's Woods",0],["Moose Run Woods",0],["Coffee Run",0],["Lower Downspout",0],["Lower Organgrinder",0],["Spring Fling",0],[null,0],[null,0],["Deeper Sleeper",0],["Sap Line",0],["F.I.S.",0],["Encore",0],["Tumbler",0],["Middle Earth",0],["Crackerjack",0],["Lower F.I.S.",0],["Eden",0],["Bravo Woods",0],["Castlerock Connection",0],["Lower Lift Line",0],["Sigi's Ripcord",0],["Easy Rider",0],["Sugarbear Forest",0],["Straight Shot",0],["Inverness",0],["Lixi's Twist",0],[null,0],["Panorama",0],["Exterminator Woods",0],["Morning Star",0],["Way Back Woods",0],["Gondolier",0],["Lookin' Good",0],["Cat's Meow",0],["The Mall",0],["Header",0],["Sunrise",0],[null,0],["Bailout",0],["Exterminator",0],["Northstar",0],["Southbound",0],["Lower Exterminator",0],["Brambles Woods",0],["Valley House Traverse",0],["Upper Lookin' Good",0],["Sleeper",0],["Stein's Run",0],["Lower Pushover",0],[null,0],["Slowpoke",0],[null,0],[null,0],["Lower Jester",0],["Which Way",0],["Rim Run",0],["Hi & Lo Road",0],["Domino",0],["Lower Elbow",0],["Jester",0],["Sleeper Road",0],["Pushover",0],["Lower Paradise",0],["Castlerock Run",0],["Gangstas' Grotto",0],["Organgrinder",0]],["Welcome Mat","GMVS Poma","Slide Brook Express Quad","Sunshine Quad","North Ridge Express Quad","Valley House Quad","Super Bravo Express Quad","Heaven's Gate Quad","Green Mountain Express Quad","Village Quad","Sun Kid Teaching Lift","Inverness Quad","Castlerock Double","North Lynx Triple","GMVS T-Bar","Gate House Express Quad","Summit Quad","Tommy's Toy"]],"stratton":[[["Freefall Gully",0],["Moondance",0],["Diamond in the Rough",0],["Shred Wood Forest",0],["Why Now",0],["Sunriser Supertrail",0],["Flukey's Run",0],["91 Extension",0],["Upper West Meadow",0],["Lower Spruce",0],["Vertigo",0],["Black Bear",0],["Lower Drifter",0],["Big Ben",0],["Daniel Webster",0],["Lower Grizzly Bear",0],["Interstate",0],["Upper Kidderbrook",0],["Upper Spruce",0],["Work Road",0],["Bear Bottom",0],["Test Pilot",0],["Upper Standard",0],["Lower Wanderer",0],["Hemlock",0],["Mike's Way",0],["Old Smoothie",0],["Upper Wanderer",0],["Lower Kidderbrook",0],["Runaway",0],["Drifter Link",0],["Upper Middlebrook",0],["Upper Slalom Glade",0],["Upper Downeaster",0],["Underpass",0],["Lower West Meadow",0],["Alpine Loop",1],["Lower Switchback",0],["Lad's Legacy",0],["Shredwood Forest",0],["Lower Liftline",0],["Upper Tamarack",0],["Upper Switchback",0],["Tink's Link",0],["Ethan's Alley",0],["Dino's Drop",0],["Chute",0],["Way Home",0],["Big D",0],["Lower Tamarack",0],["91",0],["Village Walk",0],["Cabot's Run",0],["Upper East Meadow",0],["Old Number 8",0],["Shooter",0],["Frank's Fall Line",0],["Lower East Meadow",0],["Soltice Way, Solstice Way",0],["Grizzly Access",0],["Home Run",0],["Rimeline",0],["Polar Bear",0],["Yodeler Express",0],["Overpass",0],["Stage 1",0],["Buckshot",0],["Shortcut Big Ben",0],["Tree Top Way",0],["Moon Dance",0],["Lower Middlebrook",0],["Squirrel's Nest",0],["Janeway Jct.",0],["Suntanner",0],["Betwixt",0],["Lower Downeaster",0],["Sun Beam",0],["Beeline",0],["Yodeler",0],["Free Fall",0],["Daniel's Web",0],["Number 6",0],["World Cup",0],["Snow Bowl Alley",0],["Upper Drifter",0],["Rowley's Run",0],["Gentle Ben",0],["Upper Liftline",0],["Spillway",0],["Duck Soup",0],["Mark's Run",0],["Bear Down",0],["Rick's Catch 22",0],["Free Fall Gully",0],["Churchill Downs",0],["Eclipse",0],["Kidderbrook Ravine",0],["Dancing Bear",0],["Why Not",0],["Tyrolienne",0],["Lower Slalom Glade",0],["White Birch",0],["Downtowner",0],["Tyrolienne Park",0],["Craig's Run",0],["Old Log Road",0],["Buster's Trail",0],["Shortcut Gentle Ben",0],["Main Line",0],["Get My Drift",0],["Mike's Cut Through",0],["Liftline Cut-thru",0],["East Byrnes Side Park",0],["West Pilot",0],["Lower Standard",0],["Rising Star",0],["Upper Grizzly Bear",0],["Cabin Fever",0],["Moonbeam",0],["Sun Bowl Express",0],["Emerald Forest",0]],["Solstice","Cub Carpet","Ursa Express","Theodore Carpet","Tryo Tube","Villager","Slider (Tube Park Lift)","Summit Gondola","Catamount","American Express","Snow Bowl Express","Tamarack","Redlands","South American","Sunrise Express","Shooting Star","Oso Carpet"]],"snowshoe":[[["To Western Territory",0],[null,0],[null,0],["Moutainteer Terrain  Park",0],["Flying Eagle Glades",0],["Whiffletree",0],["Grabhammer",0],["Shay's Revenge",0],["Powder Monkey",0],["magic carpet slope",0],["Lower Whistlepunk",0],["Laurel Run",0],["Lower Flume",0],["Choker",0],["Moonshine",0],["Powderidge, Gangway Crossover",0],["Skidder",0],[null,0],["Camp 4",0],["Log Slide",0],["Crosscut",0],["Slaymaker",0],["Ballhooter",0],["Cupp Run",0],["Grab Hook",0],["Gangway",0],["Bluehorn",0],["Cascade",0],["Stemwinder",0],["Timberjack",0],["Knife Blade",0],["Gandy Dancer",0],["Flying Eagle",0],["Whistlepunk",0],["Skip Jack",0],["Lower Shay's Revenge",0],["J Hook",0],["Knot Bumper",0],["Fox Chase",0],["Lower Hootenanny",0],["Mountaineer Terrain Park",0],["Mid Flume",0],["Evolution Park",0],["Cubb run",0],["Camp 99",0],["Knot Bumper Glades",0],["Robertson's Run",0],["Sawmill",0],["Mid-Station",0],["Upper Hootenanny",0],["Powderidge",0],["Cut-off",0],["Bear Claw",0],["Heisler Way",0],["Upper Flume",0],["Tail Tree",0],["Singletree",0],["Widowmaker",0],["Greenhorn",0],["Little Spruce",0],["Cubb Run",0],["Buck Saw",0],["Progression Park",0],["Can't Hook",0],["Spruce",0],["Spur",0]],["Soaring Eagle Express","Unnamed lift","Mountaineer","Powder Monkey","Grabhammer","Ballhooter High Speed Quad","Village Access","Flying Eagle","Western Express","Cubb Run","Powderidge","Skidder","Cascade"]],"tremblant":[[["Adrénaline",0],["Mitik",0],["Le P'tit Parc",0],["Progression",0],["Gaetan Boucher",0],["Saute-Moutons",0],["Duncan Haut, Upper Duncan",0],[null,0],[null,0],["Rigodon",0],["Archipel Haut",0],["La Griffe",0],["Roy Scott",0],["Nansen Bas",0],["Dernier Cri Bas",0],["Sensation Haut",0],["Réaction",0],["Station Mont Tremblant - Versant Soleil, Franc Sud",0],["Station Mont Tremblant - Versant Soleil, Tapecul",0],["Tunnel",0],["Lowell Thomas",0],["La Traverse",0],["Rope Tow",0],["Station Mont Tremblant - Versant Soleil, Toboggan",0],["Équilibre",0],[null,0],["La Crête",0],["Station Mont Tremblant - Versant Soleil, Sentier du Refuge",0],["Les Vallons",0],["Charron",0],["Station Mont Tremblant - Versant Soleil, Cascades",0],["Station Mont Tremblant - Versant Soleil, Tiguidou",0],["Dynagriffe",0],["Station Mont Tremblant - Versant Soleil, Bon Vieux Temps",0],["Beauchemin Haut",0],["Les Rapides Bas",0],["Station Mont Tremblant - Versant Soleil, L'Algonquin",0],[null,0],["Boomerang",0],["Taiga",0],["Les Rapides",0],[null,0],["Mi-Chemin",0],["Station Mont Tremblant - Versant Soleil, Les Bouleaux",0],[null,0],["Toufou",0],["Panache",0],["Vanier",0],["Sensation Bas",0],[null,0],["Beauvallon Bas",0],["L.T.E.",0],["Flying Mile",0],[null,0],[null,0],[null,0],[null,0],[null,0],["Ligne de Pente",0],["P'tit Bonheur",0],["Desserres Haut, Upper Desserres",0],["Saint-Bernard",0],["Nansen",0],["Vertigo, Mi-Chemin",0],["Devils River",0],["Ryan Haut, Upper Ryan",0],[null,0],["Zig Zag",0],["Dynamite",0],["Émotion",0],["Extension",0],["Vertigo, Panache",0],[null,0],["Dernier Cri",0],["Station Mont Tremblant - Versant Soleil, Grand Brûlé, Bon Vieux Temps",0],[null,0],[null,0],["Letendre",0],["Station Mont Tremblant - Versant Soleil, La Jamme",0],[null,0],["La Passe",0],["Desserres Bas, Lower Desserres",0],["Beauchemin Bas",0],["Kandahar",0],[null,0],["Nansen \"Alpine\"",0],["Taschereau",0],["Détour",0],["Expo Bas, Lower Expo",0],["Station Mont Tremblant - Versant Soleil, Nord-Sud, L'Algonquin",0],["Erik Guay",0],["Andy Moe",0],["Archipel Bas",0],["Buzz",0],["Ryan Bas, Lower Ryan",0],["Standard",0],[null,0],["Banzai",0],["Gagnon",0],["Haute Tension",0],["Orée",0],["Fuddle Duddle Bas",0],[null,0],["Windigo",0],[null,0],["Alpine",0],[null,0],["Escapade",0],["Expo",0],["Sentier des Pruches",0],["Gagnon Bas",0],["Nansen Haut",0],["Action, Sommets",0],[null,0],["Jasey-Jay Anderson",0],["Bière-en-Bas",0],["Tam Tam",0],["Supérieur",0],["Station Mont Tremblant - Versant Soleil, Porc-à-Pic",0],["Dunzee",0],["Station Mont Tremblant - Versant Soleil, Brasse-Camarades",0],["Bon Vivant",0],["Fripp",0],["Station Mont Tremblant - Versant Soleil, Laurentienne",0],["Boiling Kettle",0],[null,0],["McCulloch",0],[null,0],[null,0],[null,0],[null,0],["Beauvallon Haut",0],["Shortcut",0],[null,0],[null,0],["Duncan Bas, Lower Duncan",0],["Belvédère",0],["Curé Deslauriers",0],["Sissy Schuss",0],["Station Mont Tremblant - Versant Soleil, Carriole",0],["Vertige",0],["Onésime",0],["Johannsen",0],["Expo Bas",0],["Sommets, Sensation Haut",0],["Axel",0],["C.B.C.",0],["Station Mont Tremblant - Versant Soleil, La Garette",0],["Fuddle Duddle",0],[null,0],["Promenade",0],["Marie-Claude Asselin",0],[null,0],["Chalumeau",0],["Station Mont Tremblant - Versant Soleil",0],[null,0],["Cossak",0],["Action",0],["Chalumeau, Grand Brûlé",0]],["Edge","Soleil Express","Équilibre II","Casino Express","Flying Mile Express","Télécabine Express","Rescue Practice Area, Centre d'évac","Expo Express","L'Hymne des Trembles","Orée","TGV","Équilibre I","Onésime","Duncan Express","Lowell Thomas Express"]],"bluemtn":[[["Mary Jane's Lane",0],[null,0],["Hell",0],["Going South",0],["Little Ripper",0],[null,0],["Road Runner",0],["Bear Trail Glades",0],["Yahoo Terrain Park",0],["Willy's",0],["Southern Cross",0],["Elevator Shaft",0],[null,0],[null,0],["Graduate",0],["Kandahar",0],["Little Devil",0],["Dog Sled",0],["Lone Rider",0],["Happy Valley",0],["Rinus Run",0],["Butternut",0],["Undergrad",0],["Due North",0],["Big Baby",0],["Rabbit's Run",0],["Legacy",0],["Senator/Laraway",0],["Finally",0],["Easy Rider",0],["Cruiser",0],["Starting Gate",0],["Badlands Terrain Park",0],["Waterfall",0],["Founder",0],[null,0],["Calamity Lane",0],["L-Hill",0],["Dr. Doug",0],["Gord's Groove",0],[null,0],["Susan's Hideaway",0],["Spectacular",0],["Schuss",0],["Crooked Oak",0],["Apple Bowl",0],["L-Park Terrain Park",0],[null,0],["Tranquility",0],["Enchanted Forest",0],["Village Way",0],["Dieppe",0],["Greatest Hits Freestyle Terrain",0],["Village Glades",0],[null,0],["Smart Alec",0],[null,0],["Hog's Back",0],["Sunrise",0],["Juicer",0],["Explorer",0],["Avalanche",0],["Memory Lane",0],[null,0]],["Little Ripper","North Rope","Voyageur Quad","Enchanted Forest","Explorer","Valley Express","Orchard Express","Easy Rider","Southern Comfort Express","Silver Bullet Express","Weider Express","Graduate Triple","Undergrad"]]}'''
# ---- the finder: one small document for every ski area (live/finder), all on the same 24-hour days that end at 12:00 UTC, about 5 AM in Boise
def tifrow(b,rows):
    """rows of a one-row-per-strip, LZW-packed float GeoTIFF"""
    import struct
    o=struct.unpack('<I',b[4:8])[0];T={}
    for i in range(struct.unpack('<H',b[o:o+2])[0]):
        t,f,n,v=struct.unpack('<HHII',b[o+2+i*12:o+14+i*12]);z={3:2,4:4}.get(f)
        if z: T[t]=[v&0xffff if z==2 else v] if n*z<=4 else list(struct.unpack('<%d%s'%(n,'HI'[z==4]),b[v:v+n*z]))
    assert T[259][0]==5 and T[278][0]==1 and T[256][0]==1500 and T.get(317,[1])[0]==1,'unexpected raster layout'
    out={}
    for r in rows:
        d=b[T[273][r]:T[273][r]+T[279][r]];tab=[];w=9;acc=n=0;prev=None;o=bytearray()
        for x in d:
            acc=(acc<<8)|x;n+=8
            if n<w: continue
            c=(acc>>(n-w))&((1<<w)-1);n-=w;acc&=(1<<n)-1
            if c==256: tab=[bytes([i]) for i in range(256)]+[b'',b''];w=9;prev=None;continue
            if c==257: break
            if prev is None: e=tab[c]
            else: e=tab[c] if c<len(tab) else prev+prev[:1];tab.append(prev+e[:1])
            o+=e;prev=e
            if len(tab)+1>=(1<<w) and w<12: w+=1
        out[r]=struct.unpack('<1500f',bytes(o[:6000]))
    return out
def pool(f,a,n=5):
    import concurrent.futures as c
    def g(x):
        try: return f(x)
        except Exception as e: return e
    with c.ThreadPoolExecutor(n) as p: return list(p.map(g,a))
frac=lambda t:max(0,min(1,(2.5-t)/2.5));ratio=lambda t:max(8,min(16,10-.6*t))   # snow share of precipitation, and inches of snow per inch of water
# ---- lift, trail and snow reports of the areas without a page of their own above.
# SRC: id -> (reader, address, ...). Only pages and feeds each resort publishes openly; one that refuses is left out, never worked around.
def _v(site,lt='lift-and-terrain-status',sn='snow-and-weather-report'): return ('vail','https://www.%s.com/the-mountain/mountain-conditions/%s.aspx'%(site,lt),'https://www.%s.com/the-mountain/mountain-conditions/%s.aspx'%(site,sn))
_T='terrain-and-lift-status'
def _p(h): return ('powdr','https://%s/api/v1/dor/agent-friendly/'%h)
def _b(h,c): return ('pal','https://www.%s.com/api/reportpal?resortName=%s&useReportPal=true'%(h,c))
SRC={
'vail':_v('vail',_T),'beavercreek':_v('beavercreek',_T),'breckenridge':_v('breckenridge',_T),'keystone':_v('keystoneresort',_T),'crestedbutte':_v('skicb',sn='weather-report'),'parkcity':_v('parkcitymountain',_T,'weather-report'),
'heavenly':_v('skiheavenly',_T),'northstar':_v('northstarcalifornia',_T),'kirkwood':_v('kirkwood',_T),'stevens':_v('stevenspass',sn='weather-report'),'whistler':_v('whistlerblackcomb',_T),'stowe':_v('stowe',_T),'okemo':_v('okemo'),'mountsnow':_v('mountsnow',sn='weather-report'),
'wildcat':_v('skiwildcat'),'attitash':_v('attitash'),'hunter':_v('huntermtn'),
'bachelor':_p('api.mtbachelor.com'),'snowbird':_p('api.snowbird.com'),'copper':_p('api.coppercolorado.com'),'eldora':_p('api.eldora.com'),
'brighton':_b('brightonresort','br'),'cypress':_b('cypressmountain','cy'),'snoqualmie':_b('summitatsnoqualmie','ss'),'loon':_b('loonmtn','lm'),'sundayriver':_b('sundayriver','sr'),'sugarloaf':_b('sugarloaf','sl'),'boyne':_b('boynemountain','bm'),
'schweitzer':('mtnpowder','https://www.mtnpowder.com/feed?resortId=168'),
'silverstar':('silverstar','https://api.skisilverstar.com/api/v1/dor/drupal/'),
'lakelouise':('louise','https://status.skilouise.com/api/ski-data'),'redmtn':('redmtn','https://www.redresort.com/snow-report/report-data'),
'saddleback':('poi','https://saddlebackapi.netlify.app/.netlify/functions/getAll'),'meadows':('poi','https://www.skihood.com/api/weather/poi?include=Nordic%20Center,Lifts,Parking%20Lots,Access%20Gates,TERRAIN_PARKS'),
'whitewater':('whitewater','https://whitewatermountainresort.com/lifts-json/'),'pebble':('pebble','https://pebblecreekskiarea.com/umbraco/Api/TrailConditionsApi/GetConditions?area='),
'alta':('jsn','https://www.alta.com/lift-terrain-status'),'blacktail':('jsn','https://adventure.blacktailmountain.com/wp-json/blacktail/v1/mountain-report'),
'missionridge':('mission','https://www.missionridge.com/mountain-report/'),'apex':('apex','https://apexresort.com/weather/'),'sunpeaks':('page','https://www.sunpeaksresort.com/ski-ride/weather-conditions-cams/lifts-trail-status'),
'nakiska':('rcr','https://skinakiska.com/conditions/'),'kimberley':('rcr','https://skikimberley.com/conditions/'),'kickinghorse':('rcr','https://kickinghorseresort.com/conditions/'),
}
for _l in '''angelfire https://www.angelfireresort.com/trail-and-lift-status/
ashland https://www.mtashland.com/mountain-report/
beavermt https://www.skithebeav.com/mountain/conditions/
bigwhite https://www.bigwhite.com/mountain-conditions/grooming-report https://www.bigwhite.com/mountain-conditions/lift-status-hours
bohemia https://www.mtbohemia.com/current-conditions/
brettonwoods https://www.brettonwoods.com/snow-trail-report/
brianhead https://www.brianhead.com/weather-conditions-webcams/
bridger https://bridgerbowl.com/weather
bromont https://www.bromontmontagne.com/conditions-detaillees/
burke https://www.skiburke.com/lift-trail-status
camelback https://conditions.camelbackresort.com/conditions/
cannon https://www.cannonmt.com/mountain-report https://www.cannonmt.com/trails-lifts
castle https://www.skicastle.ca/snowreport/
diamondpeak https://www.diamondpeak.com/the-mountain/mountain-report/
discovery https://www.skidiscovery.com/trail-report/
dodgeridge https://app.calipassresorts.com/embed/DR/status
eaglepoint https://www.eaglepointresort.com/mountain-conditions/
fernie https://skifernie.com/conditions/snow-report/
fortynine https://www.ski49n.com/mountain-info/trail-status
granitepeak https://www.skigranitepeak.com/mountain-info/mountain-report
holidayvalley https://www.holidayvalley.com/snow-report/
hoodoo https://hoodoo.com/the-mountain/mountain-lift-status/
hudsonbay https://www.hudsonbaymountain.com/snowreport
jaypeak https://digital.jaypeakresort.com/conditions/snow-report/snow-report/
killington https://killington.com/lifts-and-trails-status
lookout https://skilookout.com/snow-report/
loveland https://skiloveland.com/trail-lift-report/
lutsen https://www.lutsen.com/mountain-info/mountain-report
madriver https://www.madriverglen.com/conditions/
marble https://skimarble.com/terrain-status/
marmot https://www.skimarmot.com/mountain/trail-map-lift-status/
massif https://www.lemassif.com/en/the-mountain/winter/lifts-trails-grooming
monarch https://skimonarch.com/conditions/
mtrose https://skirose.com/snow-report/
nordicvalley https://www.nordicvalley.ski/nordic-valley-weather-conditions-webcams/
norquay https://banffnorquay.com/conditions/
orford https://montorford.com/fr-ca/hiver/condition-ski
panorama https://www.panoramaresort.com/panorama-today/daily-snow-report
powderhorn https://www.powderhorn.com/conditions/
powdermt https://powdermountain.com/conditions
purgatory https://www.purgatory.ski/mountain/weather-conditions-webcams/
redlodge https://www.redlodgemountain.com/mountain/snow-report/
revelstoke https://www.revelstokemountainresort.com/mountain/conditions/lifts-grooming/
saintanne https://mont-sainte-anne.com/refresh/refresh.php?lang=fr
sierra https://sierraattahoe.com/lifts-trails-grooming/
skibowl https://skibowl.com/winter-condition-and-lift-status/
smuggs https://www.smuggs.com/conditions/winter-report/
snowbasin https://www.snowbasin.com/the-mountain/mountain-report/
snowbowlaz https://www.snowbowl.ski/the-mountain/weather-conditions-webcams/
snowbowlmt https://www.montanasnowbowl.com/trails-report/index.php
snowking https://snowkingmountain.com/mountain/conditions/
spokane https://www.mtspokane.com/trail-maps
stoneham https://ski-stoneham.com/refresh/refresh.php?lang=fr
sugarbowl https://www.sugarbowl.com/conditions
sundance https://www.sundanceresort.com/mountain-report/
sunlight https://sunlightmtn.com/explore/mountain-status/
sunshine https://www.skibanff.com/the-mountain/mountain-report/lifts-trails-report
sutton https://montsutton.com/conditions/
taos https://www.skitaos.com/weather
telluride https://tellurideskiresort.com/snow-report/
timberline https://timberlinelodge.com/conditions/
washington https://www.mountwashington.ca/the-mountain/conditions-terrain/
waterville https://features.waterville.com/propsnow/
whitefish https://skiwhitefish.com/snowreport/
willamette https://www.willamettepass.ski/weather-conditions-webcams/lifts-trails/
windham https://www.windhammountainclub.com/mountain-report/'''.split('\n'):
    _l=_l.split(' ');SRC[_l[0]]=('page',*_l[1:])
SRC.update(orford=('page','https://montorford.com/fr-ca/hiver/conditions-ski/'),cannon=('cannon','https://www.cannonmt.com/trails-lifts'),taos=('taos','https://www.skitaos.com/weather'),burke=('burke','https://www.skiburke.com/lift-trail-status'))
G1=lambda r,t,f=re.I:(lambda m:num(m[1]) if m else None)(re.search(r,t,f))
def r_vail(u,sn):
    d=json.loads(re.search(r'FR\.TerrainStatusFeed\s*=\s*(\{.*?\});\s*\n',get(u),re.S)[1]);V=['closed','open','hold','expected']
    if not d.get('IsSuccessful',True): raise ValueError('feed error')
    T=[(t['Name'],'open' if t['IsOpen'] else 'closed',bool(t['IsGroomed']),a['Name']) for a in d['GroomingAreas'] for t in a['Trails']]
    L=[(l['Name'],V[l['Status']] if l['Status'] in(0,1,2,3) else 'unknown',(l['OpenTime']+' - '+l['CloseTime']) if l.get('OpenTime') and l.get('CloseTime') else '') for l in d['Lifts']];rep={}
    try:
        q=json.loads(re.search(r'FR\.snowReportData\s*=\s*(\{.*?\});',get(sn),re.S)[1]);i=lambda k:num((q.get(k) or {}).get('Inches',''))
        rep=dict(n24=i('TwentyFourHourSnowfall'),n48=i('FortyEightHourSnowfall'),n7=i('SevenDaySnowfall'),mid=i('BaseDepth') or None,season=i('CurrentSeason'));m=re.search(r'Updated (\w+ \d+, \d{4})',q.get('LastUpdatedText',''));rep['_d']=dt.datetime.strptime(m[1],'%B %d, %Y').date().isoformat() if m else None
    except Exception: pass
    return L,T,rep
def _md(s):
    R=[[c.strip() for c in l.strip().strip('|').split('|')] for l in s.splitlines() if l.strip().startswith('|')];H=[c.lower() for c in R[0]];return [dict(zip(H,r)) for r in R[2:] if len(r)==len(H)]
def r_powdr(u):
    L=[(r['name'],st(r['status']),r.get('hours','') if re.search(r'\d',r.get('hours','')) else '') for r in _md(get(u+'lifts'))];T=[]
    for r in _md(get(u+'trails')):
        g=next((v for v in r.values() if re.match(r'(not_)?groomed',v)),'');T.append((r['name'],st(r['status']),g.startswith('groomed'),r.get('sector') or None))
    s=get(u+'snow-reports');d=re.search(r'Published Date: (\S+)',s);g=lambda k:G1(k+r' Total: ([\d.]+)',s)
    return L,T,dict(n24=g('24 Hour'),n48=g('48 Hour'),n72=g('72 Hour'),n7=g('7 Day'),mid=G1(r'Base Depth: ([\d.]+)',s) or None,season=g('Season'),_d=d and d[1])
def r_pal(u):
    d=J(u);L=[];T=[]
    for a in d['facilities']['areas']['area']:
        n=a['name']
        for l in ((a.get('lifts') or {}).get('lift') or []): L.append((l['name'],st(l['status']),(l['openTime'][:5]+' - '+l['closeTime'][:5]) if l.get('openTime') and l.get('closeTime') else ''))
        for t in ((a.get('trails') or {}).get('trail') or []): T.append((t['name'],st(t['status']),bool(t.get('groomed')),n))
    r=d['currentConditions']['resortLocations']['location'][0];q=lambda k:num((r.get(k) or {}).get('inches','') if isinstance(r.get(k),dict) else '')
    return L,T,dict(n24=q('snow24Hours'),n48=q('snow48Hours'),n72=q('snow72Hours'),n7=q('snow7Days'),mid=q('base') or q('baseLower') or q('snowBase') or None,season=q('seasonTotal') or q('snowSeasonTotal'),_d=(d.get('updated') or '')[:10])
def r_mtnpowder(u):
    d=J(u);L=[(l['Name'],'school' if 'School' in l['Status'] else st(l['Status']),'') for m in d['MountainAreas'] for l in m['Lifts']];T=[(t['Name'],st(t['Status']),t['Grooming'] not in('No',''),m['Name']) for m in d['MountainAreas'] for t in m['Trails']]
    s=d['SnowReport'];b=next((s[k] for k in('SummitArea','MidMountainArea','BaseArea') if num((s.get(k) or {}).get('Last24HoursIn','')) is not None),{})
    return L,T,dict(n24=num(b.get('Last24HoursIn','')),n48=num(b.get('Last48HoursIn','')),n72=num(b.get('Last72HoursIn','')),n7=num(b.get('Last7DaysIn','')),top=num(b.get('BaseIn','')),_d=s['LastUpdate'][:10])
def r_silverstar(u):
    return [(l['name'],st(l['status']),l.get('hours') if len(l.get('hours') or '')<30 else '') for l in J(u+'lifts') if l.get('season')!='summer'],[(t['name'],st(t['status']),(t.get('groom_status') or '').startswith('groomed'),(t.get('sector') or {}).get('name')) for t in J(u+'trails') if t.get('season')!='summer'],{}
def r_louise(u):
    s=get(u);A=lambda x:dict(re.findall(r'([\w-]+)="([^"]*)"',html.unescape(x)));z=lambda a:st(a.get('status',''));T=[];L=[]
    for k,x in re.findall(r'<(trail|lift) ([^>]*)>',s):
        a=A(x)
        if k=='trail': T.append((a['name'],z(a),a.get('groomed')=='yes',None))
        else: L.append((a['name'],z(a),''))
    b=[A(x) for x in re.findall(r'<location ([^>]*)>',s)];b=b[-1] if b else {};c=lambda k:round(float(b[k])/2.54,1) if b.get(k) else None
    return L,T,dict(n24=c('snow24Hours'),n48=c('snow48Hours'),n7=c('snow7Days'),top=c('base'),season=c('snowYearToDate'),_d=(re.search(r'updated="(\S{10})',s) or [0,None])[1])
def r_redmtn(u):
    d=J(u);L=[];T={}
    for l in d['lifts']:
        L.append((l['name'],st(l['status']),'%s - %s'%(l['operatingHours']['open'],l['operatingHours']['close']) if l.get('operatingHours') else ''))
        for r in l.get('runs') or []: r=r['run'];T[r['id']]=(r['name'],st(r['status']),r.get('grooming')=='GROOMED',r.get('zone'))
    return L,list(T.values()),{}
def r_poi(u):
    L=[];T=[];V=dict(OPEN='open',CLOSED='closed',FORECAST='expected',DELAYED='hold',OUT_OF_PERIOD='closed')
    def go(x):
        if isinstance(x,dict):
            if x.get('type') in('TRAIL','SKI_LIFT') and x.get('name') and x.get('openingStatus') in V and (x['openingStatus']!='OUT_OF_PERIOD' or x.get('trailType')=='DOWNHILL_SKIING'):
                z=V[x['openingStatus']]
                if x['type']=='TRAIL': T.append((x['name'],z,'GROOMED' in (x.get('groomingStatus') or ''),None))
                else: h=(x.get('openingTimesReal') or [x.get('operatingHours') or {}])[0];L.append((x['name'],z,(h['beginTime']+' - '+h['endTime']) if h.get('beginTime') else ''))
            for v in x.values(): go(v)
        elif isinstance(x,list):
            for v in x: go(v)
    go(J(u));return list(dict.fromkeys(L)),list(dict.fromkeys(T)),{}
def r_whitewater(u):
    d=J(u);L=[];T=[];tt=lambda s:re.sub(r' (lift|chair)$','',s.replace('_',' '))
    for k,l in d['lifts'].items():
        L.append((tt(k),st(l.get('label') or l.get('key') or ''),''));T+=[(tt(n),'closed' if r.get('key')=='closed' else 'open' if l.get('key')=='open' and r.get('key') in('fresh','groomed','ungroomed','open') else 'unknown',r.get('key') in('fresh','groomed'),None) for n,r in (l.get('runs') or {}).items()]
    return L,T,dict(_d=(lambda m:m and dt.datetime.strptime(m[1],'%b %d, %Y').date().isoformat())(re.search(r'(\w{3} \d+, \d{4})',d.get('update_date',''))))
def r_pebble(u): return [],[(t['Name'],'open' if t['Status']=='Groomed' else st(t['Status']),t['Status']=='Groomed',a) for a in('Aspen Area','Mid Mountain Runs','Upper Mountain Runs') for t in J(u+urllib.parse.quote(a))],{}
def r_jsn(u):   # objects with a name and an open state, inside a page or a feed
    s=html.unescape(get(u));L=[];T=[]
    for x in re.findall(r'\{[^{}]*"name":[^{}]*\}',s):
        try: x=json.loads(x)
        except Exception: continue
        if 'groomed' in x: T.append((x['name'],'open' if x.get('open') is True else 'closed' if x.get('open') is False else st(x.get('status','')) if x.get('status') else 'unknown',bool(x['groomed']),x.get('area') if isinstance(x.get('area'),str) else None))
        elif 'status' in x or 'open' in x: L.append((x['name'],st(str(x.get('status') or '')) if x.get('status') else 'open' if x.get('open') else 'closed',''))
    m=re.search(r'"terrainOpen":"(\d+)"',s)
    if m and m[1]=='100': T=[(t[0],'open' if t[1]=='unknown' else t[1],*t[2:]) for t in T]
    return L,T,{}
def r_cannon(u):
    d=json.loads(re.search(r'__NEXT_DATA__"[^>]*>(.*?)</script>',get(u),re.S)[1]);L={};T={}
    def go(x):
        if isinstance(x,dict):
            if x.get('title') and 'trailStatus' in x: q=x['trailStatus'] or [];T[x['title']]=(x['title'],'open' if 'open' in q else 'closed','groomed' in q,None)
            if x.get('title') and 'liftStatus' in x: L[x['title']]=(x['title'],st(str(x['liftStatus'])),'')
            for v in x.values(): go(v)
        elif isinstance(x,list):
            for v in x: go(v)
    go(d);return list(L.values()),list(T.values()),{}
def r_taos(u):
    s=get(u).replace('\\"','"');T=[(json.loads('"%s"'%n),'open' if o=='true' else 'closed','groom' in c,None) for n,o,c in re.findall(r'\{"name":"([^"]+)","slug":"[^"]*","open":(true|false),"difficulty":"[^"]*","conditions":"([^"]*)"\}',s)]
    L=list(dict.fromkeys((n,st(o),'') for n,o in re.findall(r'\{"name":"([^"]+)","slug":"[^"]*","status":"(\w+)"\}',s)));g=lambda k:G1('"%s":([\\d.]+)'%k,s)
    return L,list(dict.fromkeys(T)),dict(n24=g('last24Hours'),n48=g('last48Hours'),n72=g('last72Hours'),n7=g('last7Days'),mid=g('base'),season=g('seasonTotal'))
def r_mission(u):
    s=get(u);L=[];T=[]
    for r in re.findall(r'(?s)<tr>(.*?)</tr>',s):
        m=re.search(r'(?s)class="trail">(.*?)</td>\s*<td class="status">\s*(O|AM|PM|X)\s*<',r);l=re.search(r'(?s)class="title">(.*?)</td>\s*<td class="summit">(.*?)</td>',r)
        if m: T.append((cl(m[1]),'closed' if m[2]=='X' else 'open',m[2] in('AM','PM'),None))
        elif l and st(cl(l[2]))!='unknown': L.append((cl(l[1]),st(cl(l[2])),''))
    return L,T,{}
def r_apex(u):
    s=get(u);T=[]
    for r in re.findall(r'(?s)<tr>(.*?)</tr>',s):
        c=re.findall(r'(?s)<td([^>]*)>(.*?)</td>',r)
        if len(c)==3 and all('text-green' in x[0] or 'text-red' in x[0] for x in c[1:]): T.append((cl(c[0][1]),'open' if 'text-green' in c[1][0] else 'closed','text-green' in c[2][0],None))
    return [],T,{}
def r_rcr(u):   # these list the open runs by name; a run that is not on the list is not open
    s=get(u+'open-runs-report/');N=[cl(x) for x in re.findall(r"class='run-name'>(.*?)</span>",s)];g={cl(x) for x in re.findall(r"class='run-name'>(.*?)</span>",get(u+'grooming-report/'))}
    if len(N)<8: raise ValueError('no open run list')
    return None,[(n,'open',n in g,None) for n in dict.fromkeys(N)],{}
def r_burke(u):
    s=get(u);L=[];T=[]
    for r in re.findall(r'(?s)<tr[^>]*>(.*?)</tr>',s):
        c=re.findall(r'(?s)<td[^>]*>(.*?)</td>',r);n=next((cl(x) for x in c if cl(x)),'')
        if not n or len(c)<2: continue
        z='closed' if 'text-danger' in r else 'open' if 'text-success' in r else None
        if z: (L.append((n,z,'')) if cl(c[0]) else T.append((n,z,False,None)))
    return L,T,{}
from html.parser import HTMLParser
VOID=set('area base br col embed hr img input link meta source track wbr use path circle rect line polygon polyline ellipse'.split())
OP=r'open|opened|running|operating|ouvert|ouverte|ouverts|ouvertes';CL=r'closed|ferm[ée]|ferm[ée]e|not open|unopened';HO=r'on hold|hold|delayed|wind hold|standby|en attente';EX=r'expected|scheduled|opening soon|pending'
def _sig(s,attr=False):
    s=s.strip().lower().replace('_','-')
    if attr: s=re.sub(r'([a-z])-?(open|closed|hold)\b',r'\1 \2',s)
    if not attr and (len(s)>60 or (re.search(r'\d',s) and not re.search(r'closed|hold',s))): return None
    e=(r'(?<![a-z])(?:%s)(?![a-z])')
    if re.search(e%(CL+('|close' if attr else '')),s): return 'closed'
    if re.search(e%HO,s): return 'hold'
    if re.search(e%EX,s): return 'expected'
    if re.search(e%OP,s): return 'open'
class N:
    __slots__=('t','a','p','c','x')
    def __init__(s,t,a,p): s.t=t;s.a=a;s.p=p;s.c=[];s.x=None
class P(HTMLParser):
    def __init__(s): super().__init__(convert_charrefs=True);s.r=s.k=N('root',{},None);s.skip=0
    def handle_starttag(s,t,a):
        if t in('script','style','noscript'): s.skip+=1;return
        if s.skip: return
        if t in('tr','li','td','th','option','p'):   # unclosed siblings
            q=s.k;stop={'tr':('table','tbody','thead'),'li':('ul','ol'),'td':('tr',),'th':('tr',),'option':('select',),'p':('div','td','li','section','article')}[t]
            while q and q.t!=t and q.t not in stop and q.t!='root' : q=q.p
            if q and q.t==t: s.k=q.p
        n=N(t,dict(a),s.k);s.k.c.append(n)
        if t not in VOID: s.k=n
    def handle_startendtag(s,t,a):
        if not s.skip and t not in('script','style'): s.k.c.append(N(t,dict(a),s.k))
    def handle_endtag(s,t):
        if t in('script','style','noscript'): s.skip=max(0,s.skip-1);return
        q=s.k
        while q and q.t!=t: q=q.p
        if q and q.p: s.k=q.p
    def handle_data(s,d):
        d=re.sub(r'\s+',' ',d).strip()
        if d and not s.skip: n=N('#',{},s.k);n.x=d;s.k.c.append(n)
def walk(n):
    st=[n]
    while st:
        q=st.pop();yield q;st.extend(reversed(q.c))
def texts(n): return [q.x for q in walk(n) if q.x]
def attrs(q): return [str(v) for k,v in q.a.items() if v and (k in('class','alt','title','aria-label','src','href','xlink:href','fill') or k.startswith('data-')) and len(str(v))<200 and not(k in('href','src') and q.t=='a')]
def status(n,own=True):
    S=[]
    for q in walk(n):
        if q.x and not (q.p.t in('h1','h2','h3','h4','th') and re.fullmatch(r'(?i)scheduled|status|open|chair status',q.x)): v=_sig(q.x);v and S.append(('t',v))
    if S: return S
    G=[1 for q in walk(n) if q.x and re.fullmatch(r'(?i)(freshly )?groomed( ?[ap]m)?|damée?',q.x)]
    for q in walk(n):
        for v in attrs(q):
            z=_sig(v.rsplit('/',1)[-1],True)
            if z: S.append(('a',z))
    return S or ([('g','open')] if G else S)
def rowsig(n): return (n.t,re.sub(r'(?i)[\w-]*(open|closed|hold|groom|green|blue|black|easy|difficult|expert|even|odd|first|last|\d+)[\w-]*','',n.a.get('class') or '').strip())
def rows(src,trails,lifts,norm,lnorm,gc=False):
    """rows of a report page: [(name,status,groomed,hours,isLift)]"""
    src=re.sub(r'(?i)>([^<>]{3,50}?)\s*(?:&#8211;|&ndash;|[–—])\s*(open|closed)\s*<',r'><b>\1</b><i>\2</i><',src);p=P();p.feed(src);tn={norm(x) for x in trails if x};ln={norm(x) for x in lifts if x}|{lnorm(x) for x in lifts if x}
    ok=lambda x:norm(x) in tn or norm(x) in ln or lnorm(x) in ln
    hit=[q for q in walk(p.r) if q.x and 2<len(q.x)<60 and norm(q.x) and ok(q.x)]
    cnt={}
    for h in hit:
        q=h.p;d=0
        while q and d<7:
            s=status(q)
            if s:
                other=[x for x in texts(q) if x!=h.x and 2<len(x)<60 and ok(x)]
                if len({norm(x) for x in other}-{norm(h.x)})<=0 or (len(other)==1 and norm(other[0])==norm(h.x)): cnt.setdefault((d,rowsig(q)),[]).append((h,q))
                break
            q=q.p;d+=1
    out=[];seen=set();info=[]
    ex={g:any(status(q) and status(q)[0][0]!='g' for h,q in v) for (d,g),v in cnt.items()}
    for (d,g),v in cnt.items():
        if len(v)<2: continue
        allr=[q for q in walk(p.r) if not q.x and rowsig(q)==g and status(q)]
        if len({norm(h.x) for h,q in v})<.12*len(allr) and len(allr)>8: continue
        info.append((g,len(v)))
        for q in walk(p.r):
            if q.x or id(q) in seen or rowsig(q)!=g: continue
            s=status(q)
            tx=[x for x in texts(q) if not re.fullmatch(r'[\W\d]+',x)]
            if not s or not tx or len(tx)>25: continue
            nm=next((x for x in tx if ok(x)),None) or next((x for x in tx if not _sig(x) and 2<len(x)<60 and not re.search(r'(?i)^(status|lift|trail|name|difficulty|groomed|hours|easiest|easier|more difficult|most difficult|advanced|expert|beginner|intermediate|yes|no|green|blue|black|double black)\b.{0,12}$',x)),None)
            if not nm or (not ok(nm) and re.search(r'(?i)condition|snowing|forecast|road|parking|highway|shuttle|\\bbus\\b|^lot |^sr-|snow stake|\bdec\b|\bjan\b|hours|lodge|rental|uphill|^trails?$|^lifts?$|status|:$',nm)): continue
            seen.add(id(q))
            if s[0][0]=='g' and not ex.get(g): continue
            full=' '.join(tx+[str(z.a[k]) for z in walk(q) for k in('alt','title','src','aria-label') if z.a.get(k)]).lower().replace('_','-')
            vals={x[1] for x in s};z='hold' if 'hold' in vals else s[0][1] if len(vals)==1 else next(x[1] for x in s)
            hr=re.search(r'\d{1,2}(?::\d\d)?\s*(?:[ap]\.?m\.?)?\s*[-–to]+\s*\d{1,2}(?::\d\d)?\s*(?:[ap]\.?m\.?)',' '.join(tx),re.I)
            if gc: full+=' '+' '.join(str(z.a.get('class') or '') for z in walk(q)).lower().replace('_','-')
            gr=bool(re.search(r'(?<!not )(?<!un)(?<!non-)groomed|corduroy',full)) and not re.search(r'groomed["\' :=-]*(no|false|0)\b|not[- ]groomed|un-?groomed|non[- ]groomed',full)
            out.append([nm,z,gr,hr[0] if hr else '',None,len(vals),id(q.p)])
    for r in out: a=norm(r[0]) in tn;b=norm(r[0]) in ln or lnorm(r[0]) in ln;r[4]=None if a==b else b
    par={}
    for r in out:
        if r[4] is not None: par.setdefault(r[6],[]).append(r[4])
    for r in out:
        if r[4] is None: v=par.get(r[6]) or [bool(r[3])];r[4]=sum(v)*2>len(v)
    return out,info
def snowrep(s):
    """new snow from the words of a report page; nothing unless the reading is unambiguous"""
    t=cl(re.sub(r'(?s)<(script|style|svg|noscript).*?</\1>',' ',s))[:400000];U=r'\s*(?:(")|(”)|(″)|(\'\')|(in(?:ches)?\b|po\b)|(cm)\b)';H=dict(n24=r'(?:24|twenty[- ]four)[ -]?(?:hrs?|hours?|h)\b',n48=r'48[ -]?(?:hrs?|hours?|h)\b',n72=r'72[ -]?(?:hrs?|hours?|h)\b',n7=r'(?:7|seven)[ -]?days?\b');C=[]
    v=lambda m:round(float(m[1])/(2.54 if m[7] else 1),1)
    for f in(lambda h:r'(\d+(?:\.\d+)?)'+U+r'[ :,/a-z()-]{0,22}?'+h,lambda h:h+r'[ :,a-z()-]{0,24}?(\d+(?:\.\d+)?)'+U):
        o={k:v(m) for k,h in H.items() for m in [re.search(f(h),t,re.I)] if m}
        q=[o[k] for k in('n24','n48','n72','n7') if k in o]
        if 'n24' in o and len(q)>1 and q==sorted(q) and 'orecast' not in t[max(0,re.search(f(H['n24']),t,re.I).start()-60):re.search(f(H['n24']),t,re.I).end()+40]: C.append(o)
    return C[0] if C and all(c==C[0] for c in C) else {}
def r_page(i,NM,*u):
    L={};T={};rep={}
    pages=[]
    for x in u:
        s=get(x);pages.append(s);o,_=rows(s,[g[0] for g in NM[i][0]],NM[i][1],norm,lnorm,i in GROOMCLASS)
        for n,z,g,h,lift,m,_ in o:
            if lift: L.setdefault(norm(n),(n,z,h))
            else: T.setdefault(norm(n),(n,z,g,None))
        rep=rep or (snowrep(s) if i in PAGE_SNOW else {})
    T=list(T.values());k=[v for v in(total_ok(s,sum(t[1]=='open' for t in T),len(T)) for s in pages) if v is not None]
    if T and k and not any(k) and i not in HAND: print('   ',i,'trails left out: the count does not agree with the page');T=[]
    if len(T)>15 and not k and all(t[1]=='open' for t in T): T=[]   # an icon read as a status
    return list(L.values()),T,rep
LIFTS={'bridger','fernie','skibowl','alyeska'}   # the page names lifts only
def r_sunpeaks(u):
    L=[];T=[]
    for x in re.findall(r'(?s)<article (.*?)</article>',get(u)):
        n=re.search(r'(?s)field--name-title[^>]*>(.*?)</span>',x);z=re.search(r'class="icon-(open|close)\b',x)
        z='open' if 'icon-tick' in x or (z and z[1]=='open') else 'closed' if z else None
        if n and z: n=cl(n[1]);L.append((n,z,'')) if 'node-type-lift' in x else T.append((n,z,'icon-tick' in x,None))
    return L,T,{}
def r_rcrqc(u):
    s=get(u);z=lambda x:'open' if re.search(r'title="OUVERT|icon-check|open\.(?:svg|png)',x) else 'closed';T=[];L=[]
    for x in re.split(r'<div class="trail-column-row ',s)[1:]:
        n=re.search(r'(?s)trail-name[\w-]*"[^>]*>(.*?)</div>',x);o=re.search(r'(?s)class="trail-open(?:-list)?"[^>]*>(.*?)</div>',x);g=re.search(r'(?s)class="trail-groom(?:-list)?"[^>]*>(.*?)</div>',x)
        if n and o and cl(n[1]): T.append((re.sub(r'^\d+[A-Z]?\s*-\s*','',cl(n[1]).replace("\\'","'")),z(o[1]),bool(g and 'groomer' in g[1]),None))
    for n,o in re.findall(r'(?s)class="lift-name(?:-element)?">(.*?)</div>\s*<div class="lift-open(?:-element)?">(.*?)</div>',s): L.append((re.sub(r'^[A-Z] - ','',cl(n).replace("\\'","'")),z(o),''))
    B={}
    for l in L: B[l[0]]=l if B.get(l[0],('','closed'))[1]!='open' else B[l[0]]
    g=lambda k:(lambda m:round(float(m[1])/2.54,1) if m else None)(re.search(k+r"'\)\.innerHTML=\s*'(\d+(?:\.\d+)?)",s))
    return list(B.values()),T,dict(n24=g('dropheaderlast24'),n48=g('dropheaderlast48'))
def r_gdivide(u):
    P=lambda k,r=None:(lambda q:q)([x for c in(0,100,200) for x in J(u+k+'?'+urllib.parse.urlencode({**(dict(constraints=json.dumps([dict(key='daily_report',constraint_type='equals',value=r)])) if r else {}),'limit':100,'cursor':c}))['response']['results']])
    d=J(u+'daily_conditions_report?sort_field=report_date&descending=true&limit=1')['response']['results'][0];n={x['_id']:x.get('trail_name') for x in P('trail_name')};m={x['_id']:x.get('lift_name') for x in P('lift')}
    if d['report_date'][:10]<(dt.date.today()-dt.timedelta(days=1)).isoformat(): raise ValueError('report is old')
    T=[(n[x['trail']],'open' if x.get('is_open') else 'closed',bool(x.get('is_groomed')),None) for x in P('dailytrailstatus',d['_id']) if n.get(x.get('trail'))];L=[(m[x['lift']],st(x.get('lift_status') or ''),x.get('hours') or '') for x in P('dailyliftstatus',d['_id']) if m.get(x.get('lift'))]
    return L,T,dict(n7=num(d.get('7day_snowfall','')),mid=num(d.get('base_depth','')),top=num(d.get('summit_depth','')),season=num(d.get('season_snowfall','')),_d=d['report_date'][:10])
def r_baker(u):
    t=cl(re.sub(r'(?s)<(script|style).*?</\1>',' ',get(u)));t=t[t.find('Mountain Operations'):];return [('Chair '+n,st(z),'') for n,z in re.findall(r'\b([1-8]) (open|closed|on hold|hold|delayed)\b',t[:900])],[],{}
SRC.update(sunpeaks=('sunpeaks',SRC['sunpeaks'][1]),saintanne=('rcrqc',SRC['saintanne'][1]),stoneham=('rcrqc',SRC['stoneham'][1]),greatdivide=('gdivide','https://snow-conditions.bubbleapps.io/api/1.1/obj/'),baker=('baker','https://www.mtbaker.us/snow-report/'),alyeska=('page','https://www.alyeskaresort.com/mountain-report-winter/'))
SRC.pop('hudsonbay')
# ---- snow totals from the resort pages already opened for lift status. Each rule was checked by hand against its page on 2027-01-01.
# id: (1 if the page gives cm, {field: pattern}). Upper mountain first; of a range the upper figure. 'd' is the date the resort posted it
_Q=r'\s*(?:"|”|″|\'\')';_N=r'(\d+(?:\.\d+)?)';_C=r'\s*cm';_RG=r'(?:\d+\s*(?:"|”|″)?\s*[-–]\s*)?'
_POW={'n24':_N+_Q+r' 24 Hr\b','n48':_N+_Q+r' 48 Hr\b','n72':_N+_Q+r' 72 Hr\b','n7':_N+_Q+r' 7 Day\b','mid':_N+_Q+r' Base Depth','season':_N+_Q+r' Season Total'}
_MD=r'((?:Jan|Feb|Mar|Apr|May|Nov|Dec)\w*\.? \d{1,2}(?:st|nd|rd|th)?,? \d{4})'
SNOW={
 'alyeska':(0,{'n24':r'Past 24 Hours Season Total '+_N+_Q,'season':r'Past 24 Hours Season Total \d+" Top of GBX '+_N+_Q,'top':r'\*Snow Depth \d+" \d+" '+_N+_Q,'mid':r'\*Snow Depth \d+" '+_N+_Q,'d':r'(?i)'+_MD+r' Mountain Report Snow Totals'}),
 'apex':(1,{'n24':r'\b'+_N+r' \d+ cm cm 24 Hours','n48':r'\b'+_N+r' \d+ cm cm 48 Hours','n7':r'\b'+_N+r' \d+ cm cm 7 Days','mid':r'\b'+_N+r' \d+ cm cm Base\b'}),
 'ashland':(0,{'n24':_N+_Q+r' 24-Hour Snowfall','n7':_N+_Q+r' 7-Day Snowfall','season':_N+_Q+r' Season Snowfall','mid':_N+_Q+r' Mid-Mountain'}),
 'baker':(0,{'n24':r'NEW SNOW '+_N+_Q+r' \d+ cm 24 HR','n48':r'24 HR '+_N+_Q+r' \d+ cm 48 HR','top':r'\b'+_N+_Q+r' \d+ cm PAN DOME','mid':r'HEATHER MEADOWS '+_N+_Q}),
 'bigwhite':(1,{'n24':r'(?i)\b'+_N+r'CM \d+CM 24hr Snowfall','mid':r'(?i)\b'+_N+r'CM \d+CM Snow Base'}),
 'brianhead':(0,_POW),'nordicvalley':(0,_POW),'purgatory':(0,_POW),'snowbowlaz':(0,_POW),'willamette':(0,_POW),
 'bridger':(0,{'n24':r'New Snow '+_N+_Q,'mid':r'Base Depth '+_N+_Q,'season':r'Seasonal Snowfall '+_N+_Q,'week':r'Weekly Snowfall (.*?) Lift Status','d':r'(?i)updated \w+, '+_MD}),
 'bromont':(1,{'n24':r'Accumulations '+_N+r' cm \d+ po Dernier 24 h','n48':r'Dernier 24 h '+_N+r' \d+ 48 h','n7':r'48 h '+_N+r' \d+ 7 jours'}),
 'burke':(0,{'n24':_N+_Q+r' 1 Day\b','n48':_N+_Q+r' 2 Days','n72':_N+_Q+r' 3 Days','n7':_N+_Q+r' 7 Days','season':_N+_Q+r' Season\b','mid':_RG+_N+_Q+r' Base Depth'}),
 'castle':(1,{'n24':r'Fresh Snow \(24 hrs\) '+_N+r' Fresh Snow \(48','n48':r'Fresh Snow \(48 hrs\) '+_N+r' Fresh','n72':r'Fresh Snow \(72 hrs\) '+_N+r' Last','n7':r'Last 7 days '+_N+r' Total','season':r'Total Snowfall this season '+_N+r' Snow Base','mid':r'Snow Base '+_N+r' Last updated','d':r'Last updated: (\d{4}-\d\d-\d\d)'}),
 'diamondpeak':(0,{'n24':r'Storm Total \d+" '+_N+_Q,'mid':r'Season Total Snowfall '+_N+_Q,'top':r'Season Total Snowfall \d+" '+_N+_Q,'season':r'Season Total Snowfall \d+" \d+" '+_N+_Q}),
 'discovery':(0,{'n24':_N+r' 24 HOURS','n48':_N+r' 48 HOURS','n72':_N+r' 72 HOURS','season':_N+r' SEASON\b','mid':_N+r' BASE DEPTH','top':_N+r' SUMMIT DEPTH'}),
 'holidayvalley':(0,{'n24':r'PAST 24HRS '+_N+_Q,'mid':r'BASE DEPTH \d+" - '+_N+_Q}),
 'jaypeak':(0,{'n24':r'Last 24 Hours '+_N+_Q,'n48':r'Last 48 Hours '+_N+_Q,'n7':r'Last 7 Days '+_N+_Q,'season':r'Season Total '+_N+_Q,'mid':r'Base Depth \d+ - '+_N+_Q}),
 'killington':(0,{'n24':r'24 Hour '+_N+_Q,'n48':r'48 Hour '+_N+_Q,'n7':r'7 Day '+_N+_Q,'season':r'7 Day \d+" Season '+_N+_Q,'d':r'Snow Report Updated '+_MD}),
 'lookout':(0,{'n24':r'Summit 24h Snow: '+_N+_Q,'n48':r'Summit 24h Snow: [\d.]+″ 48h Snow: '+_N+_Q,'n72':r'72h Snow: '+_N+_Q,'season':r'Season Total: '+_N+_Q,'top':r'Depth: '+_N+_Q,'d':r'Last updated: '+_MD}),
 'loveland':(0,{'n24':r'72hr Total \d+:\d+ '+_N+_Q,'n48':r'72hr Total \d+:\d+ [\d.]+" '+_N+_Q,'n72':r'72hr Total \d+:\d+ [\d.]+" [\d.]+" '+_N+_Q,'season':r'72hr Total \d+:\d+ [\d.]+" [\d.]+" [\d.]+" '+_N+_Q}),
 'massif':(0,{'n24':r'24 Hours \d+ cm '+_N+r' in\b'}),
 'missionridge':(0,{'n24':r'24 hr snow '+_N+_Q+r' \d','n48':r'48 hr snow '+_N+_Q,'top':r'Base Depth '+_N+_Q,'mid':r'Base Depth \d+" '+_N+_Q}),
 'monarch':(0,{'n24':r'Snow Report [\d.]+" '+_N+_Q,'n48':r'Snow Report [\d.]+" [\d.]+" '+_N+_Q,'n7':r'Snow Report [\d.]+" [\d.]+" [\d.]+" '+_N+_Q,'mid':_N+_Q+r' \d+" Overnight 24 hours 48 hours 7 days Base Season total','season':_N+_Q+r' Overnight 24 hours 48 hours 7 days Base Season total','d':r'Last Updated: '+_MD}),
 'mtrose':(0,{'mid':r'Storm Total '+_N+_Q+r'-\d+" Base Depth','top':r'Storm Total \d+"-'+_N+_Q+r' Base Depth','d':r'Season Total Updated: '+_MD}),
 'orford':(1,{'n24':_N+_C+r' \d+ pouces 24 heures','n48':_N+_C+r' \d+ pouces 48 heures','n7':_N+_C+r' \d+ pouces 7 jours','season':_N+_C+r' \d+ pouces Saison'}),
 'panorama':(1,{'n24':_N+_C+r' 24 Hours','n48':_N+_C+r' 48 Hours','n7':_N+_C+r' 7 Days','season':_N+_C+r' Season\b','mid':r'Snow Depth '+_N+_C,'top':_N+_C+r' Summit\b'}),
 'powderhorn':(0,{'n24':r'Snowfall '+_N+r' 24 Hours','n48':_N+r' 48 Hours','n7':_N+r' 7 Days'}),
 'powdermt':(0,{'n24':r'24h Snowfall '+_N+_Q,'n7':r'7d Snowfall '+_N+_Q,'mid':r'Base Depth '+_N+_Q,'season':r'Season Total '+_N+_Q}),
 'skibowl':(0,{'n24':r'New Snow \(Last 24 Hours\) '+_N+_Q,'n48':r'New Snow \(Last 48 Hours\) '+_N+_Q,'mid':r'Snow Depth '+_N+_Q}),
 'snowbasin':(0,{'n24':_N+_Q+r' 24 hours','n7':_N+_Q+r' 7 days','mid':_N+_Q+r' Base\b','season':_N+_Q+r' Season\b'}),
 'sugarbowl':(0,{'n24':_N+_Q+r' 24 Hour\b','n7':_N+_Q+r' 7-Day\b','mid':r"Base 6,887' "+_N+_Q,'top':r"Summit 8,383' "+_N+_Q}),
 'sundance':(0,{'n24':r'Snowfall '+_N+_Q+r' 24hr','n48':_N+_Q+r' 48hr','mid':_N+_Q+r' Base\b'}),
 'sunpeaks':(1,{'n24':r'24 Hr Snow '+_N+_C,'n7':r'7 Day Snow '+_N+_C}),
 'sunshine':(1,{'n7':r'Snowfall 7 Days '+_N+_C}),
 'sutton':(1,{'n24':r'24 H (?:\d+-)?'+_N+_C,'n48':r'48 H (?:\d+-)?'+_N+_C,'n7':r'7 Jours (?:\d+-)?'+_N+_C}),
 'telluride':(0,{'n24':r'Last 24 hours '+_N+_Q,'n48':r'Last 48 hours '+_N+_Q,'n7':r'Last 7 days '+_N+_Q,'mid':r'(?i)Snow depth '+_N+_Q,'season':r'Season total '+_N+_Q}),
 'timberline':(0,{'n24':_N+_Q+r' 24 Hours','n72':_N+_Q+r' 72 Hours','mid':_N+_Q+r' Base Depth','season':_N+_Q+r' Season Total'}),
 'washington':(1,{'n24':_N+r' 24 Hours','n48':_N+r' 48 Hours','mid':_N+r' Mid\b'}),
 'waterville':(0,{'n24':r'Past 24 Hours (?:\d+ - )?'+_N+r' in','n48':r'Past 48 Hours (?:\d+ - )?'+_N+r' in','mid':r'Base Depth \d+ - '+_N+r' in'}),
 'whitefish':(0,{'n24':r'Past 24 Hours '+_N+_Q,'n7':r'Past 7 Days '+_N+_Q,'top':r'Settled Base '+_N+_Q,'season':r'Season to Date '+_N+_Q}),
 'windham':(0,{'mid':r'Base Depth '+_N+_Q}),
}
# areas whose snow is on a page of its own: one more page each
SNOWPAGE={'sierra':'https://www.sierraattahoe.com/weather-snow-report/','spokane':'https://www.mtspokane.com/conditions','fortynine':'https://www.ski49n.com/mountain-info/expanded-conditions','whitewater':'https://www.skiwhitewater.com/snow-reports',
 'dodgeridge':'https://dodgeridge.com/snow-report/','silver':'https://www.silvermt.com/snow-report/','anthony':'https://anthonylakes.com/','bluewood':'https://www.bluewood.com/conditions','wolfcreek':'https://wolfcreekski.com/wcs-snow-report/','bearvalley':'https://www.bearvalley.com/'}
SNOW.update({
 'sierra':(0,{'n24':r'Base 12 Hour \S+ \S+ 24 Hour '+_N+_Q,'n48':r'48 Hour '+_N+_Q,'n7':r'7-Day '+_N+_Q,'top':r'7-Day \S+ \S+ Depth '+_N+_Q,'season':r'YTD '+_N+_Q}),
 'spokane':(0,{'n24':r'New Snow in Last 24 Hours '+_N+_Q,'n48':r'New Snow in Last 48 Hours '+_N+_Q,'top':r'Summit Depth '+_N+_Q,'mid':r'Base Depth '+_N+_Q}),
 'fortynine':(0,{'n24':r'Summit 12 Hours \S+ 24 Hours '+_N+_Q,'n48':r'Summit 12 Hours \S+ 24 Hours \S+ 48 Hours '+_N+_Q,'n72':r'Summit 12 Hours \S+ 24 Hours \S+ 48 Hours \S+ 72 Hours '+_N+_Q,'top':r'Summit 12 Hours .{0,60}?Snow Depth '+_N+_Q}),
 'whitewater':(1,{'n24':r'24 hr Snow '+_N+_C,'n7':r'7 day Snow '+_N+_C,'season':r'Total Snow '+_N+_C,'mid':r'Base Snow '+_N+_C,'d':r'Updated on '+_MD}),
 'dodgeridge':(0,{'n24':r'24 HRS: '+_N+_Q,'n72':r'72 HRS: '+_N+_Q,'season':r'SEASON TOTAL: '+_N+_Q,'d':r'POWERED BY '+_MD}),
 'silver':(0,{'n24':_N+r' in\. Last 24 Hours','n48':_N+r' in\. Last 48 Hours','top':_N+r' in\. Summit Snow Depth','season':_N+r' in\. Summit Snowfall YTD'}),
 'anthony':(0,{'n24':_N+_Q+r' 24 Hour Snowfall','n48':_N+_Q+r' 48 Hour Snowfall','n72':_N+_Q+r' 72 Hour Snowfall','mid':_N+_Q+r' Base Depth','d':r'Snow Report Last Updated: (\d+/\d+/\d{4})'}),
 'bluewood':(0,{'n24':r'Summit report Summit report 24-hour snow '+_N+r' in','n48':r'Summit report Summit report 24-hour snow \S+ in\. 48-hour snow '+_N+r' in','top':r'Summit report Summit report .{0,70}?Snow depth '+_N+r' in','d':r'Last updated '+_MD}),
 'wolfcreek':(0,{'n24':_N+_Q+r' 24 HOURS','n48':_N+_Q+r' 48 HOURS','n72':_N+_Q+r' 72 HOURS','season':_N+_Q+r' SEASON\b','top':_N+_Q+r' summit depth','mid':_N+_Q+r' midway depth'}),
 'bearvalley':(0,{'n24':r'24HR: '+_N+_Q,'n72':r'72HR: '+_N+_Q,'season':r'SEASON TOTAL: (?:\d+-)?'+_N+_Q}),
})
def sane(r):
    """a longer window can't hold less snow than a shorter one"""
    q=[r.get(x) for x in('n24','n48','n72','n7')]
    for j,x in enumerate(('n48','n72','n7'),1):
        if q[j] is not None and any(v is not None and v>q[j] for v in q[:j]): r[x]=None;q[j]=None
    return {x:v for x,v in r.items() if v is not None}
def snowonly(i):
    _TL.p=[];get(SNOWPAGE[i]);r=resortsnow(i,_TL.p);_TL.p=None;return sane(r)
def _day(s):
    if re.match(r'\d{4}-\d\d-\d\d',s): return s[:10]
    m=re.match(r'(\d+)/(\d+)/(\d{4})',s)
    if m: return '%s-%02d-%02d'%(m[3],int(m[1]),int(m[2]))
    m=re.match(r'(?i)([a-z]{3})\w*\.? (\d+)\D+(\d{4})',s);return '%s-%02d-%02d'%(m[3],['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'].index(m[1].lower())+1,int(m[2]))
def resortsnow(i,pages):
    cm,P=SNOW[i];best={}
    for s in pages:
        t=cl(re.sub(r'(?s)<(script|style|svg|noscript).*?</\1>',' ',s));o={}
        for k,p in P.items():
            m=re.search(p,t)
            if not m: continue
            if k=='d': o['_d']=_day(m[1])
            elif k=='week':   # one figure for each of the last seven days
                v=re.findall(r'(\d+(?:\.\d+)?)\s*[″"”] (?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\b',m[1])
                if len(v)==7: o['n7']=sum(map(float,v))
            else: o[k]=round(float(m[1])/(2.54 if cm else 1),1)
        if len([k for k in o if k!='_d'])>len([k for k in best if k!='_d']): best=o
    return best
def blacktail_snow(s):
    d=json.loads(s);d=d[0] if isinstance(d,list) else d
    def find(x):
        if isinstance(x,dict):
            if 'snow24' in x: return x
            x=list(x.values())
        for y in x if isinstance(x,list) else []:
            z=find(y)
            if z: return z
    r=find(d) or {};return {k:num(r[f]) for k,f in dict(n24='snow24',n48='snow48',mid='baseDepth').items() if str(r.get(f,'')).strip()}
def saddleback_snow(s):
    g=lambda f:(lambda m:float(m[1]) if m else None)(re.search('"'+f+r'":\{"value":(\d+(?:\.\d+)?),"unit":"INCH"\}',s));return {k:v for k,v in dict(n48=g('freshSnowFallDepth48H'),n72=g('freshSnowFallDepth72H'),n7=g('freshSnowFallDepth7D'),mid=g('snowTotalDepth')).items() if v is not None}
def report(i,NM):
    """(lifts, trails, snow) of one area; raises when nothing usable was read"""
    k,*a=SRC[i];_TL.p=[]
    if k=='rcr':
        _,T,r=r_rcr(*a)
        try: L=[x for x in r_page(i,NM,a[0]+'snow-report/')[0]]
        except Exception: L=[]
    else: L,T,r=r_page(i,NM,*a) if k=='page' else globals()['r_'+k](*a)
    if i in SNOW:
        if i in SNOWPAGE:
            try: get(SNOWPAGE[i])
            except Exception: pass
        r=resortsnow(i,_TL.p)
    elif i in('blacktail','saddleback'): r=globals()[i+'_snow'](_TL.p[0])
    _TL.p=None
    if i in LIFTS and k=='page': L+=[(t[0],t[1],'') for t in T if lnorm(t[0]) in {lnorm(x) for x in NM[i][1]}];T=[]
    L=[(cl(l[0]),l[1],(l[2] or '')[:30]) for l in L if l[0]];T=[(cl(t[0]),*t[1:]) for t in T if t[0]]
    if not any(x[1]!='unknown' for x in L+T) or len(L)+len(T)<3: raise ValueError('no lift or trail status on the page')
    return L,T,sane(r)

SRC.pop('snowbowlmt',None)
def r_alta(u):
    s=html.unescape(get(u));L={n:(n,'open' if o=='true' else 'closed',(h or '')[:8]) for n,h,o in re.findall(r'"name":"([^"]+)","slug":"[^"]*","capacity":[^,]*,"opening_at":[^,]*,"opening_at_formatted":(?:"([^"]*)"|null),"closing_at":[^,]*,"closing_at_formatted":[^,]*,"open":(true|false)',s)}
    T={n:(n,'open' if o=='true' else 'closed',g=='true',None) for n,o,g in re.findall(r'"name":"([^"]+)","slug":"[^"]*","open":(true|false),"groomed":(true|false)',s)};return [(n,z,'') for n,z,_ in L.values()],list(T.values()),{}
def r_madriver(u):
    s=get(u);T=[]
    for r in re.findall(r'(?s)<tr>(.*?)</tr>',s):
        c=re.findall(r'(?s)<td[^>]*>(.*?)</td>',r)
        if len(c)==2 and cl(c[0]):
            i=re.findall(r'images?/[^"]*?/?img/([\w-]+)\.png|/img/([\w-]+)\.png',c[1]);i=[x or y for x,y in i]
            if i: T.append((cl(c[0]),'closed' if i[0]=='cross' else 'open',False,None))
    return [],T,{}
SRC.update(alta=('alta',SRC['alta'][1]),madriver=('madriver',SRC['madriver'][1]))
LIFTS.add('timberline')
GROOMCLASS={'telluride','norquay'}   # these mark a groomed run by its style only
HAND={'jaypeak','snowbowlaz','sundance'}   # their printed total counts trails another way; compared by hand
PAGE_SNOW={'angelfire','beavermt','bohemia','camelback','granitepeak','killington','lutsen','norquay','redlodge','sunlight'}   # pages whose snow figures were checked by hand
def total_ok(s,n,size):
    """does the open-trail count agree with a total the page prints itself? None when it prints none"""
    t=cl(re.sub(r'(?s)<(script|style|svg|noscript).*?</\1>',' ',s));w=r'(?:trails?|runs?|pistes?)';O=set()
    for p in(r'(\d+)\s*(?:/|of|out of)\s*(\d+)[^0-9.]{0,16}\b'+w,r'\b'+w+r'\b[^0-9.]{0,20}?(\d+)\s*(?:/|of|out of)\s*(\d+)'):
        O|={int(x) for x,y in re.findall(p,t,re.I) if int(y)>=.5*size and int(y)<2*size+10 and int(x)<=int(y)}
    O|={int(x) for x in re.findall(r'\b'+w+r' open(?: today)?:? (\d+)(?!\s*[%/.])',t,re.I)}
    q={(m[0],m[1]) for m in re.findall(r'(\d+)\s*/\s*(\d+)[^0-9.]{0,16}\b'+w,t,re.I) if int(m[0])<=int(m[1])}
    if len(q)>2: O.add(sum(int(x) for x,y in q))
    return None if not O else any(abs(x-n)<=max(8,.2*max(x,n)) for x in O)

PAGE={k:v[1] for k,v in SRC.items() if v[0] in('vail','page','alta','burke','cannon','taos','apex','mission','madriver','baker','sunpeaks')}
PAGE.update(bachelor='https://www.mtbachelor.com/the-mountain/lift-trail-report/',snowbird='https://www.snowbird.com/the-mountain/mountain-report/lift-trail-report/',copper='https://www.coppercolorado.com/the-mountain/trail-lift-info/winter-trail-report/',eldora='https://www.eldora.com/the-mountain/current-conditions/trail-lift-status/',schweitzer='https://www.schweitzer.com/mountain-info/mountain-report',silverstar='https://www.skisilverstar.com/the-mountain/weather-conditions/lift-trail-status/',lakelouise='https://www.skilouise.com/explore-winter/winter-ski-ride/lift-runs-parks-status/',redmtn='https://www.redresort.com/report/',saddleback='https://www.saddlebackmaine.com/mountain-report/',meadows='https://www.skihood.com/mountain-report',whitewater='https://whitewatermountainresort.com/lift-grooming-status/',pebble='https://pebblecreekskiarea.com/the-mountain/trails-grooming/',blacktail='https://adventure.blacktailmountain.com/mountain-report/',greatdivide='https://www.skigd.com/weather-and-conditions',saintanne='https://mont-sainte-anne.com/conditions-de-neige-ski-alpin/',stoneham='https://ski-stoneham.com/montagne/conditions/conditions-generales/',dodgeridge='https://dodgeridge.com/lift-status/',camelback='https://www.camelbackresort.com/snow-report-conditions',waterville='https://www.waterville.com/snow-report-maps',**{k:SRC[k][1].split('/api/')[0]+'/mountain-report' for k in SRC if SRC[k][0]=='pal'},**{k:SRC[k][1]+'snow-report/' for k in SRC if SRC[k][0]=='rcr'})
def hrs(s):
    """any way of writing lift hours -> "9:00am - 4:00pm"; nothing when it isn't one plain range"""
    m=re.search(r'(\d{1,2})(?::(\d\d))?\s*([ap])?\.?m?\.?\s*(?:-|–|to)\s*(\d{1,2})(?::(\d\d))?\s*([ap])?',s or '',re.I)
    if not m: return ''
    a=int(m[1])%24+int(m[2] or 0)/60;b=int(m[4])%24+int(m[5] or 0)/60
    if (m[3] or '').lower()=='p' and a<12: a+=12
    if (m[6] or '').lower()=='p' and b<12: b+=12
    if b<=a and b<12: b+=12
    f=lambda v:'%d:%02d%s'%(int(v)%12 or 12,round(v%1*60),'am' if v<12 else 'pm')
    return f(a)+' - '+f(b) if 5<=a<b<=23.5 else ''
def names():
    N=json.loads(NAMES)
    try: N.update(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'names.json'))))
    except Exception as e: print('names.json | missing, so only a few areas get lift and trail status:',e)
    return N
def reports():
    """lift, trail and snow reports of the other areas, eight at a time: {id: (lifts, trails, snow) or the error}"""
    N=names();K=[i for i in SRC if i in N];return dict(zip(K,pool(lambda i:report(i,N),K,8)))
for _k in CLOSED: SRC.pop(_k,None);SNOWPAGE.pop(_k,None)
ONLY=[k for k in SNOWPAGE if k not in SRC]
def est(o,r):   # x24 and x7: weather-service estimates, only where the resort gives no figure
    v=o['i'][:7];e={}
    if r.get('n24') is None and v[6] is not None: e['x24']=round(v[6],1)
    if r.get('n7') is None and sum(x is not None for x in v)>=5: e['x7']=round(sum(x or 0 for x in v),1)
    return e
def finder(od,pd,now):
    A=[dict(zip(('id','cc','lat','lon','base','top','grid','sn','feed','tz','pk'),x)) for x in json.loads(AR)];err=[];P={}
    try: P=json.load(open(f'{pd}/finder.json'))
    except Exception: pass
    for a in A:
        if a['id'] in CLOSED:   # nor keep what was read before
            a['feed']=None
            for x in('h','r'): (P.get('areas',{}).get(a['id']) or {}).pop(x,None)
    day=now.astimezone(ZoneInfo('America/Boise')).date();d0=dt.datetime(day.year,day.month,day.day,12,tzinfo=dt.timezone.utc);t0=d0.timestamp();US=[a for a in A if a['cc']=='US' and a['id']!='alyeska'];CA=[a for a in A if a not in US]
    I={a['id']:[None]*12 for a in A};X={a['id']:dict(t=[None]*6,w=[None]*6) for a in A};pi=P.get('areas',{}) if P.get('day')==day.isoformat() else {}
    # what fell, United States: National Snowfall Analysis, observed, 4 km cells
    R={a['id']:(int((55-a['lat'])/.04),int((a['lon']+126)/.04)) for a in US};asof=None
    def snow(i):
        for h in((12,0) if i==0 else (12,)):
            z=(d0-dt.timedelta(days=i)).replace(hour=h)
            try: return h,tifrow(get(z.strftime('https://www.nohrsc.noaa.gov/snowfall/data/%Y%m/sfav2_CONUS_24h_%Y%m%d%H.tif'),True),sorted({r+k for r,c in R.values() for k in(-1,0,1)}))
            except Exception as e: q=e
        raise q
    for i,s in enumerate(pool(snow,range(7),3)):
        if isinstance(s,Exception): err.append('snowfall analysis, %d days back: %s'%(i,s));continue
        if i==0: asof=s[0]
        for k,(r,c) in R.items():
            v=[s[1][r+a][c+b] for a in(-1,0,1) for b in(-1,0,1)]
            if s[1][r][c]>=0: I[k][6-i]=(s[1][r][c]+max(v))/2
    # what fell, Canada and Alaska: precipitation analysis times a snow ratio, with nearby station temperatures moved up the mountain
    W='https://geo.weather.gc.ca/geomet?service=WMS&version=1.3.0&request=GetFeatureInfo&layers=%s&query_layers=%s&crs=EPSG:4326&bbox=%.3f,%.3f,%.3f,%.3f&width=11&height=11&i=5&j=5&info_format=application/json&time=%s'
    def rain(q):
        a,i=q
        for L in('HRDPA-Prelim_2.5km_Precip-Accum24h-T12Z','RDPA_10km_Precip-Accum24h-T12Z'):
            try: return float(J(W%(L,L,a['lat']-.05,a['lon']-.05,a['lat']+.05,a['lon']+.05,(d0-dt.timedelta(days=i)).strftime('%Y-%m-%dT%H:%M:%SZ')))['features'][0]['properties']['value'])
            except Exception as e: z=e
        raise z
    def temps(a):
        if a['cc']!='CA': return {}
        b=(a['lon']-1,a['lat']-.7,a['lon']+1,a['lat']+.7);D={}
        for f in J('https://api.weather.gc.ca/collections/climate-daily/items?f=json&bbox=%.2f,%.2f,%.2f,%.2f&datetime=%s/%s&limit=2000&properties=LOCAL_DATE,MEAN_TEMPERATURE,CLIMATE_IDENTIFIER'%(*b,day-dt.timedelta(days=8),day))['features']:
            p=f['properties']
            if p['MEAN_TEMPERATURE'] is not None: D.setdefault(p['LOCAL_DATE'][:10],[]).append(p['MEAN_TEMPERATURE'])
        return {k:sorted(v)[len(v)//2] for k,v in D.items()}   # valley stations, middle value
    TT=pool(temps,CA,4);Q=[(a,i) for a in CA for i in range(7)];V=pool(rain,Q,6);bad=0
    for (a,i),v in zip(Q,V):
        if isinstance(v,Exception): bad+=1;continue
        T=TT[CA.index(a)];T=T if isinstance(T,dict) else {};s=[T[x] for x in((day-dt.timedelta(days=i+1)).isoformat(),(day-dt.timedelta(days=i)).isoformat()) if x in T];t=sum(s)/len(s)-6.5*max(0,(a['top']-a['base'])*.6)/1000 if s else -5
        I[a['id']][6-i]=v/25.4*frac(t)*ratio(t)
    if bad: err.append('Canadian precipitation analysis: %d of %d reads failed'%(bad,len(Q)))
    # what is coming: National Weather Service in the United States, MET Norway in Canada
    RAW={}
    def fc(a):
        up=a['base']+(a['top']-a['base'])*.75;n=144;S=[0.0]*n
        if a['grid']:
            g=J('https://api.weather.gov/gridpoints/'+a['grid'])['properties'];RAW[a['id']]=g;dz=-6.5*(up-g['elevation']['value'])/1000;S=[v or 0 for v in series(g['snowfallAmount'],t0,n,lambda v:v/25.4,True)];T=[None if v is None else v+dz for v in series(g['temperature'],t0,n)];G=series(g['windGust'],t0,n,lambda v:v/1.609)
        else:
            T=[None]*n;G=[None]*n
            RAW[a['id']]=J('https://api.met.no/weatherapi/locationforecast/2.0/complete?lat=%.3f&lon=%.3f&altitude=%d'%(a['lat'],a['lon'],up))['properties']['timeseries']
            for x in RAW[a['id']]:
                k=round((dt.datetime.fromisoformat(x['time'].replace('Z','+00:00')).timestamp()-t0)/3600);d=x['data'];h=1 if 'next_1_hours' in d else 6;q=d.get('next_%d_hours'%h)
                if not q: continue
                i=d['instant']['details'];t=i['air_temperature']
                for j in range(k,k+h):
                    if 0<=j<n: S[j]=q['details'].get('precipitation_amount',0)/h/25.4*frac(t)*ratio(t);T[j]=t;G[j]=i['wind_speed_of_gust']*2.237 if 'wind_speed_of_gust' in i else None   # valley-scale wind says little about a ridge, so no gust means no wind figure
        return S,T,G
    F=pool(fc,A,6);bad=[];el=max(0,min(24,int((now.timestamp()-t0)//3600)))
    for a,f in zip(A,F):
        k=a['id'];x=X[k]
        if isinstance(f,Exception): bad.append(k);continue
        S,T,G=f;pe=(pi.get(k) or {}).get('e')
        if pe:   # hours already gone keep the last forecast made for them
            for j in range(el): S[j]=max(S[j],pe[j])
        x['e']=[round(v,2) for v in S[:24]]
        for d in range(6):
            if d<6: I[k][7+d:8+d]=[sum(S[d*24:d*24+24])] if 7+d<12 else I[k][12:]
            m=[v for v in T[d*24+2:d*24+10] if v is not None];g=[v for v in G[d*24+2:d*24+10] if v is not None];p=(pi.get(k) or {})
            x['t'][d]=round(max(m)*1.8+32) if m else (p.get('t') or [None]*6)[d];x['w'][d]=round(max(g)) if g else (p.get('w') or [None]*6)[d]
    if bad: err.append('no forecast: '+', '.join(bad))
    # measured snow on the ground at the nearest SNOTEL station
    dep={}
    try:
        for e in J('https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data?'+urllib.parse.urlencode(dict(stationTriplets=','.join(sorted({a['sn'] for a in A if a['sn']})),elements='SNWD',duration='DAILY',beginDate=str(day-dt.timedelta(days=2)),endDate=str(day)))):
            v=[x['value'] for q in e['data'] for x in q['values'] if x.get('value') is not None]
            if v: dep[e['stationTriplet']]=v[-1]
    except Exception as e: err.append('snotel: %s'%e)
    # resort snow reports, where one is published openly and is from today
    feeds={}
    def feed(a):
        q=J('https://www.mtnpowder.com/feed?resortId=%d'%a['feed']);s=q['SnowReport']
        if s['LastUpdate'][:10]>=(day-dt.timedelta(days=1)).isoformat(): feeds[a['id']]=q
        if s['LastUpdate'][:10]!=day.isoformat(): return None
        for q in('SummitArea','MidMountainArea','BaseArea'):
            b=s.get(q) or {}
            if num(b.get('Last24HoursIn','')) is not None: return {k:v for k,v in dict(n24=num(b['Last24HoursIn']),n48=num(b.get('Last48HoursIn','')),n72=num(b.get('Last72HoursIn','')),n7=num(b.get('Last7DaysIn','')),top=num(b.get('BaseIn',''))).items() if v is not None}
    fa=[a for a in A if a['feed']];rep={a['id']:r for a,r in zip(fa,pool(feed,fa,3)) if isinstance(r,dict)}
    RP=reports();tz={a['id']:a['tz'] for a in A};old={};local=lambda k:now.astimezone(ZoneInfo(tz[k])).date().isoformat()
    for k,v in list((k,v[2]) for k,v in RP.items() if isinstance(v,tuple))+[(k,x) for k,x in zip(ONLY,pool(snowonly,ONLY,5)) if isinstance(x,dict)]:
        r=dict(v);d_=r.pop('_d',None)
        if not any(r.get(x) is not None for x in('n24','n7','top','mid')): continue
        if d_ is None or d_>=local(k): rep[k]=r
        else: old[k]=(d_,r)   # an older report is not today's; its 24-hour figure still belongs to its own day
    for k in RS:
        try:
            d=json.load(open(f'{od}/{k}.json'));x=d.get('report')
            if d['status'].get('src') and d['day']==day.isoformat() and x:
                if x.get('on') and x['on']<d['day']: old[k]=(x['on'],x);rep[k]={y:x[y] for y in('top','mid') if x.get(y) is not None}
                else: rep[k]=x
        except Exception: pass
    DY=[(day-dt.timedelta(days=6-i)).isoformat() for i in range(7)];PD=P.get('day')
    out={}
    for a in A:
        k=a['id'];v=I[k];r=dict(rep.get(k,{}));p=P.get('areas',{}).get(k) or {};got=sum(x or 0 for x in v[:7])
        if r.get('n7')==0 and got>=8:   # a week of zeros beside a clear storm is a report nobody filled in
            for x in('n24','n48','n72','n7'): r.pop(x,None)
        # h: each day's 24-hour figure and the season total, as the resort gave them
        h={d:x for d,x in (p.get('h') or {}).items() if d>=DY[0]}
        if not p.get('h') and PD and PD>=DY[0] and (p.get('r') or {}).get('n24') is not None: h[PD]=[p['r']['n24'],None]
        for d,x in((old[k],) if k in old else ()):
            if d>=DY[0] and x.get('n24') is not None: h[d]=[x['n24'],x.get('season')]
        if r.get('n24') is not None: h[DY[6]]=[r['n24'],r.get('season')]
        K={i:h[d][0] for i,d in enumerate(DY) if d in h};c=[r.get(x) for x in('n24','n48','n72')]
        if None not in c[:2] and c[1]>=c[0]: K[5]=c[1]-c[0]
        if None not in c and c[2]>=c[1]: K[4]=c[2]-c[1]
        S=[(i,h[d][1]) for i,d in enumerate(DY) if d in h and h[d][1]]   # the season total shows what fell on a day between two reports
        for (i,x),(j,y) in zip(S,S[1:]):
            gap=[q for q in range(i+1,j) if q not in K];w=y-x-sum(K[q] for q in range(i+1,j+1) if q in K)
            if len(gap)==1 and w>=0: K[gap[0]]=w
        est7=[None if x is None else round(x,1) for x in v]   # weather-service figures alone, before the resort's are mixed in
        g=[i for i in range(7) if i not in K and v[i] is not None];left=sum(v[i] for i in g)
        if r.get('n7') is not None and left>0:   # days without a report share what the resort's week leaves over
            f=max(0,r['n7']-sum(K.values()))/left
            for i in g: v[i]*=f
        for i,x in K.items(): v[i]=x
        o=dict(i=[None if x is None else round(x,1) for x in v],**X[k])
        o['raw']=est7
        if g: o['g']=g   # mornings that are an estimate
        if h: o['h']=h
        if any(r.get(x) is not None for x in('n24','n7','top','mid')): o['r']={x:r[x] for x in('n24','n48','n72','n7','top','mid') if r.get(x) is not None}
        if a['sn'] in dep: o['sd']=dep[a['sn']]
        out[k]=o
    json.dump(dict(id='finder',at=now.isoformat(timespec='seconds'),day=day.isoformat(),asof=asof,areas=out,errors=err),open(f'{od}/finder.json','w'),separators=(',',':'))
    print('finder | %d areas, %d with a resort report, %d with a 24-hour figure, %d with a forecast'%(len(out),len(rep),sum(o['i'][6] is not None for o in out.values()),sum(o['i'][7] is not None for o in out.values())),err)
    for k in RS:
        try:
            d=json.load(open(f'{od}/{k}.json'));x=d.get('report') or {};e=est(out[k],x)
            if e or out[k].get('h'): d['report']={**x,**e};json.dump(d,open(f'{od}/{k}.json','w'),separators=(',',':'))
        except Exception: pass
    try: packs(od,pd,now,A,RAW,out,feeds,RP)
    except Exception as e: print('weather packs | failed:',repr(e))

# ---- hourly weather for the 3D maps without a resort page of their own: live/wx0, wx1, ... each {areas:{id: the same shape as a resort document}}
def packs(od,pd,now,A,RAW,F,feeds,RP):
    err=[];P={};Z=[a for a in A if a['pk'] is not None];NM=names()
    for n in sorted({a['pk'] for a in Z}):
        try: P.update(json.load(open(f'{pd}/wx{n}.json'))['areas'])
        except Exception: pass
    # snow stations, a week of hours, twenty stations a call
    H={};S=sorted({a['sn'] for a in Z if a['sn']});d=now.astimezone(ZoneInfo('America/Denver')).date();U='https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/'
    def sta(q):
        m={x['stationTriplet']:x for x in J(U+'stations?stationTriplets='+','.join(q))};o={}
        for e in J(U+'data?'+urllib.parse.urlencode(dict(stationTriplets=','.join(q),elements='SNWD,TOBS,WTEQ',duration='HOURLY',beginDate=str(d-dt.timedelta(days=7)),endDate=str(d+dt.timedelta(days=1))))):
            t=e['stationTriplet'];h=dict(name=m[t]['name'],elev=round(m[t]['elevation']*.3048),url='https://wcc.sc.egov.usda.gov/nwcc/site?sitenum='+t.split(':')[0]);T=[]
            for x in e['data']:
                c=x['stationElement']['elementCode'];v={y['date']:y.get('value') for y in x['values']}
                if not T: T=sorted(v)
                h[{'SNWD':'depth','TOBS':'temp','WTEQ':'swe'}[c]]=[v.get(y) if c!='TOBS' or v.get(y) is None else round((v[y]-32)/1.8,1) for y in T]
            if T: h['from']=T[0];o[t]=h
        return o
    for q in pool(sta,[S[i:i+20] for i in range(0,len(S),20)],3):
        if isinstance(q,Exception): err.append('snotel: %s'%q)
        else: H.update(q)
    out={}
    for a in Z:
        k=a['id'];g=RAW.get(k)
        if not g: err.append(k+': no weather');continue
        try:
            day=now.astimezone(ZoneInfo(a['tz'])).replace(hour=0,minute=0,second=0,microsecond=0);t0=day.timestamp();n=96;ms=lambda v:v/3.6;R=lambda L,p:[None if v is None else round(v,p) for v in L]
            if isinstance(g,dict):
                e0=g['elevation']['value'];T=series(g['temperature'],t0,n);C=series(g['skyCover'],t0,n);W=series(g['windSpeed'],t0,n,ms);X=series(g['windGust'],t0,n,ms);D=series(g['windDirection'],t0,n);N=series(g['snowfallAmount'],t0,n,lambda v:v/25.4,True)
            else:
                e0=a['base']+(a['top']-a['base'])*.75;T,C,W,X,D,N=([None]*n for _ in range(6))
                for x in g:
                    i=round((dt.datetime.fromisoformat(x['time'].replace('Z','+00:00')).timestamp()-t0)/3600);d_=x['data'];h=1 if 'next_1_hours' in d_ else 6;q=d_.get('next_%d_hours'%h)
                    if not q: continue
                    v=d_['instant']['details'];t=v['air_temperature']
                    for j in range(max(i,0),min(i+h,n)): T[j]=t;C[j]=v['cloud_area_fraction'];W[j]=v['wind_speed'];D[j]=v['wind_from_direction'];N[j]=q['details'].get('precipitation_amount',0)/h/25.4*frac(t)*ratio(t)
            kn=next((i for i,v in enumerate(T) if v is not None),None)
            if kn is None: err.append(k+': no weather');continue
            up=[None if v is None else v-6.5*(a['top']-e0)/1000 for v in T];lo=[None if v is None else v-6.5*(a['base']-e0)/1000 for v in T]
            top=dict(elev=a['top'],temp=R(fill(up),1),cloud=R(fill(C),0),wind=R(fill(W),1),gust=R(fill(X),1) if any(v is not None for v in X) else None,dir=R(fill(D),0),snow=R([v or 0 for v in N],2),known=kn);base=dict(elev=a['base'],temp=R(fill(lo),1))
            p=P.get(k)
            if p:   # hours already gone keep the last forecast made for them
                for i in range(n):
                    j=round((t0-p['t0'])/3600)+i
                    if i<kn and 0<=j<n:
                        for f in('temp','cloud','wind','gust','dir','snow'):
                            if top[f] and p['wx']['top'].get(f): top[f][i]=p['wx']['top'][f][j]
                        base['temp'][i]=p['wx']['base']['temp'][j]
            f=F[k];v=f['i'];r=dict(f['r']) if f.get('r') else {}
            if r.get('n24') is None and r.get('n7') is None and v[6] is not None: r=dict({x:r[x] for x in('top','mid') if x in r},est=1,n24=v[6],n48=round(v[6]+(v[5] or 0),1),n72=round(v[6]+(v[5] or 0)+(v[4] or 0),1),n7=round(sum(x or 0 for x in v[:7]),1))
            if r and not r.get('est'): r.update(est(f,r))
            if f.get('sd') is not None: r['sd']=f['sd']
            o=dict(id=k,at=now.isoformat(timespec='seconds'),tz=a['tz'],day=day.date().isoformat(),t0=int(t0),wx=dict(top=top,base=base),report=r,status=dict(src=None,url=PAGE.get(k),lifts={},groups={},note=CLOSED.get(k,'')))
            if a['sn'] in H: o['hist']=H[a['sn']]
            src=url=note='';L=Y=None;v=RP.get(k)
            if k in feeds and k in NM:   # resorts whose public snow feed also lists lifts and trails
                L=[];Y=[];M=feeds[k];src='Resort snow report feed'
                for m in M['MountainAreas']:
                    for l in m['Lifts']: L.append((l['Name'],'school' if 'School' in l['Status'] else st(l['Status']),''))
                    for t in m['Trails']: Y.append((t['Name'],st(t['Status']),t['Grooming']=='Yes',m['Name']))
            elif isinstance(v,tuple):
                L,Y=v[0],v[1];src='Resort lift and trail report';url=PAGE.get(k,'');note='The resort lists only its open runs, so the rest show as not reported.' if SRC[k][0]=='rcr' else ''
            if src:
                G=[dict(n=x[0],k='nordic' if x[1] else 'downhill',runs=[0]) for x in NM[k][0]];mg,pks,un=mtrails(G,Y,k);ml,ul=match(NM[k][1],L,lnorm);Q={}
                for i,j in enumerate(mg):
                    if j: q=[Y[b] for b in j];Q[str(i)]=[roll(q),int(any(z[2] for z in q))]+([str(q[0][3])[:32]] if q[0][3] not in(None,'','Nordic','Parks') else [])
                LS={str(i):[L[j[0]][1],hrs(L[j[0]][2])] for i,j in enumerate(ml) if j}
                if any(x[0]!='unknown' for x in list(Q.values())+list(LS.values())): o['status']=dict(src=src,url=url,at=o['at'],lifts=LS,groups=Q,note=note,counts=dict(trails=len(Y),open=sum(y[1]=='open' for y in Y),groomed=sum(bool(y[2]) for y in Y),lifts=len(L),liftsOpen=sum(l[1]=='open' for l in L)),unmatched=sorted(set(un))[:40])
            if not o['status']['src'] and k not in CLOSED and p and p.get('day')==o['day'] and (p.get('status') or {}).get('src'): o['status']=p['status']   # a later miss never costs today's earlier report
            if p:   # wind and sky of the past days, for the snow model
                try:
                    pw=p['wx']['top'];past={int(a_):b_ for a_,b_ in p.get('past',{}).items()}
                    for i in range(len(pw['wind'])):
                        t=p['t0']+i*3600
                        if t<now.timestamp() and pw['wind'][i] is not None: past[t]=[pw['wind'][i],pw['dir'][i],pw['cloud'][i]]
                    o['past']={str(a_):b_ for a_,b_ in past.items() if t0-6*86400<a_<t0}
                except Exception: pass
            out[k]=o
        except Exception as e: err.append('%s: %r'%(k,e))
    for n in sorted({a['pk'] for a in Z}):
        o={a['id']:out[a['id']] for a in Z if a['pk']==n and a['id'] in out}
        if o: json.dump(dict(id='wx%d'%n,at=now.isoformat(timespec='seconds'),areas=o),open(f'{od}/wx{n}.json','w'),separators=(',',':'))
    print('weather packs | %d of %d areas, %d with lift or trail status, %d with trails'%(len(out),len(Z),sum(bool(o['status']['src']) for o in out.values()),sum(bool(o['status']['groups']) for o in out.values())),err)
    print('    not read this time:',', '.join('%s (%s)'%(k,str(v)[:50]) for k,v in RP.items() if isinstance(v,Exception)) or 'none')
def main(td,od,pd=None):
    import faulthandler;faulthandler.dump_traceback_later(480,repeat=True)   # a stuck run says where
    os.makedirs(od,exist_ok=True);now=dt.datetime.now(dt.timezone.utc)
    for k,r in RS.items():
        if not os.path.exists(f'{td}/{k}/trails.json'): print(k,'| skipped: no trails.json');continue
        N=json.load(open(f'{td}/{k}/trails.json'));z=ZoneInfo(r['tz']);day=now.astimezone(z).replace(hour=0,minute=0,second=0,microsecond=0);t0=day.timestamp();o=dict(id=k,at=now.isoformat(timespec='seconds'),tz=r['tz'],day=day.date().isoformat(),t0=int(t0));err=[]
        try:
            if k in CLOSED: raise PermissionError('not read, by its terms')
            s=globals()[k]();mg,pks,mt=mtrails(N['groups'],s['trails'],k);ml,ul=match([l['n'] for l in N['lifts']],s['lifts'],lnorm,True)
            tr=s['trails'];G={}
            for i,j in enumerate(mg):
                if j: q=[tr[a] for a in j];G[str(i)]=[roll(q),int(any(r[2] for r in q))]+([q[0][3]] if q[0][3] not in(None,'Nordic','Parks') else [])
            LS={str(i):[s['lifts'][j[0]][1],s['lifts'][j[0]][2]] for i,j in enumerate(ml) if j}
            if s.get('areas'):   # no lift list: a lift counts as open when its own trail list has open trails
                an=[(a,'open' if v else 'closed','inferred from its open trails') for a,v in s['areas'].items()];ml,_=match([l['n'] for l in N['lifts']],an,lnorm,True);LS={str(i):[an[j[0]][1],an[j[0]][2]] for i,j in enumerate(ml) if j}
            rep=s['rep'];rep.pop('_flat',None);rep.pop('raw',None);rep['on']=s.get('on')
            o['status']=dict(src=s['src'],url=s['url'],at=o['at'],lifts=LS,groups=G,note=s.get('note',''),counts=dict(trails=len(s['trails']),open=sum(t[1]=='open' for t in s['trails']),groomed=sum(bool(t[2]) for t in s['trails']),lifts=len(s['lifts']),liftsOpen=sum(l[1]=='open' for l in s['lifts'])),unmatched=sorted(set(mt)),parks={str(a):b for a,b in pks.items()},unmatchedLifts=ul);o['report']={a:b for a,b in rep.items() if b is not None}
            if o['report'].get('top') is None and o['report'].get('mid') is None and pd:   # a feed that drops the base for a while keeps the one read earlier today
                try:
                    q=json.load(open(f'{pd}/{k}.json'))
                    if q['day']==o['day']: o['report'].update({x:q['report'][x] for x in('top','mid') if q['report'].get(x) is not None})
                except Exception: pass
        except Exception as e:
            err.append('status: %s'%e);o['status']=dict(src=None,url={'brundage':'https://brundage.com/'}.get(k),lifts={},groups={},note=CLOSED[k] if k in CLOSED else 'The resort site did not allow an automated read.' if getattr(e,'code',0)==403 else 'Status could not be read this time.')
        for nm,ll in(('top',r['top']),('base',r['base'])):
            try: o.setdefault('wx',{})[nm]=weather(ll,t0,96)
            except Exception as e: err.append('weather %s: %s'%(nm,e))
        try: o['hist']=snotel(r['sn'],(day-dt.timedelta(days=7)).date().isoformat(),(day+dt.timedelta(days=1)).date().isoformat())
        except Exception as e: err.append('snotel: %s'%e)
        try:   # keep wind and sky from earlier refreshes, which the forecast feed drops
            p=json.load(open(f'{pd}/{k}.json')) if pd else None;w=o.get('wx',{}).get('top')
            if p and w:
                pw=p['wx']['top'];past={int(a):b for a,b in p.get('past',{}).items()}
                for i in range(96):
                    t=p['t0']+i*3600
                    if t<now.timestamp(): past[t]=[pw['wind'][i],pw['dir'][i],pw['cloud'][i]]
                    if t>=t0 and (t-t0)/3600<w['known']:
                        for q in('top','base'):
                            for f in('temp','cloud','wind','gust','dir','rh','snow'): o['wx'][q][f][int((t-t0)/3600)]=p['wx'][q][f][i]
                o['past']={str(a):b for a,b in past.items() if a>t0-6*86400}
        except Exception as e: err.append('history: %s'%e)
        o['errors']=err;json.dump(o,open(f'{od}/{k}.json','w'),separators=(',',':'))
        S=o['status'];print(k,'| lifts %d/%d'%(len(S['lifts']),len(N['lifts'])),'trails matched %d/%d'%(len(S['groups']),sum(1 for g in N['groups'] if g['n'])),S.get('counts'),o.get('report'),'| wx',list(o.get('wx',{})),'| hist',(o.get('hist')or{}).get('name'),err);print('    not on map:',S.get('unmatched'),S.get('unmatchedLifts'))
    try: finder(od,pd,now)   # last, so a failure here never costs the resort documents
    except Exception as e: print('finder | failed:',repr(e))
main(*sys.argv[1:])
