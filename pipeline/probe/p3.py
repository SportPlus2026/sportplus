import json, urllib.request, gzip, base64, io, tarfile
H={'User-Agent':'Mozilla/5.0'}
def raw(u): return urllib.request.urlopen(urllib.request.Request(u,headers=H),timeout=30).read()
S='https://site.api.espn.com/apis/site/v2/sports/soccer'
files={}
sb=raw(f'{S}/ita.1/scoreboard?dates=20261206'); files['scoreboard_ita1_20261206.json']=sb
evs=json.loads(sb)['events']
for e in evs[:2]: files[f'summary_ita1_{e["id"]}.json']=raw(f'{S}/ita.1/summary?event={e["id"]}')
files['scoreboard_ita1_season2025.json']=raw(f'{S}/ita.1/scoreboard?season=2025')
files['scoreboard_ucl_20261209.json']=raw(f'{S}/uefa.champions/scoreboard?dates=20261209')
files['scoreboard_ita1_20261213.json']=raw(f'{S}/ita.1/scoreboard?dates=20261213')
buf=io.BytesIO()
with tarfile.open(fileobj=buf, mode='w:gz') as t:
    for n,b in files.items():
        ti=tarfile.TarInfo(n); ti.size=len(b); t.addfile(ti, io.BytesIO(b))
print('BEGIN64'); s=base64.b64encode(buf.getvalue()).decode()
for i in range(0,len(s),76): print(s[i:i+76])
print('END64')
