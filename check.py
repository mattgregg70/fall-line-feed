import re,json,datetime as dt,urllib.request,concurrent.futures as c,ahead,os
src=open('refresh.py').read();AR=json.loads(re.search(r"AR='''(.*?)'''",src,re.S)[1]);ns={'re':re,'dt':dt};exec(src[src.index('def series('):src.index('def fill(')],ns)
def J(u): return json.loads(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':re.search(r"^UA='?\"?(.*?)['\"]$",src,re.M)[1]}),timeout=40).read())
n=dt.datetime.now(dt.timezone.utc);t0=dt.datetime(n.year,n.month,1 if n.day<3 else n.day,12,tzinfo=dt.timezone.utc).timestamp()
def f(a):
    try:
        up=a[4]+(a[5]-a[4])*.75;g=J('https://api.weather.gov/gridpoints/'+a[6])['properties'];S=ns['series'](g['snowfallAmount'],t0,192,lambda v:v/25.4,True);Q=ns['series'](g['quantitativePrecipitation'],t0,192,lambda v:v/25.4,True)
        M=ahead.met(J('https://api.met.no/weatherapi/locationforecast/2.0/complete?lat=%.3f&lon=%.3f&altitude=%d'%(a[2],a[3],up))['properties']['timeseries'],t0,192)[0];d=lambda v:[None if (x:=ahead.snow(v,i)) is None else round(x,2) for i in range(8)]
        return dict(id=a[0],o=a[6].split('/')[0],reach=ahead.reach(S),q=ahead.reach(Q),nws=d(S),qpf=d(Q),met=d(M))
    except Exception as e: return dict(id=a[0],err=repr(e))
with c.ThreadPoolExecutor(6) as p: R=list(p.map(f,[a for a in AR if a[6]]))
os.makedirs('out',exist_ok=True);json.dump(R,open('out/check.json','w'))
