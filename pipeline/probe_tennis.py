"""Prova temporanea: cosa offrono le fonti per il tennis."""
import json, urllib.request, sys
H = {'User-Agent': 'Mozilla/5.0'}
def get(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=30)
        return r.status, r.read()
    except Exception as e:
        return str(e), b''
B = 'https://site.api.espn.com/apis/site/v2/sports/tennis/'
for q in ['atp/scoreboard', 'atp/scoreboard?dates=20261113', 'wta/scoreboard?dates=20261031', 'atp/scoreboard?dates=20260710', 'atp/scoreboard?dates=2026']:
    st, b = get(B + q)
    print('==', q, st, len(b))
    if b:
        d = json.loads(b)
        evs = d.get('events', [])
        print(' events', len(evs), [ (e.get('name'), e.get('date')) for e in evs[:3]])
        if evs:
            e = evs[0]
            print(' keys', list(e.keys()))
            gs = e.get('groupings') or []
            print(' groupings', len(gs), [g.get('grouping', {}).get('displayName') for g in gs])
            for g in gs[:1]:
                cs = g.get('competitions', [])
                print(' comps', len(cs))
                if cs:
                    c = cs[0]
                    print(' comp keys', list(c.keys()))
                    print(json.dumps(c)[:2500])
        if q == 'atp/scoreboard?dates=20261113':
            open('/tmp/x.json', 'wb').write(b)
# summary di una partita
try:
    d = json.load(open('/tmp/x.json'))
    c = d['events'][0]['groupings'][0]['competitions'][0]
    for path in [f'atp/summary?event={c["id"]}', f'atp/summary?event={d["events"][0]["id"]}&competition={c["id"]}']:
        st, b = get(B + path)
        print('== summary', path, st, len(b))
        if b:
            print(json.dumps(json.loads(b))[:3000])
except Exception as e:
    print('summary', e)
# altre fonti
for u in ['https://raw.githubusercontent.com/JeffSackmann/tennis_atp/master/atp_matches_2025.csv',
          'https://www.tennis-data.co.uk/2025/2025.xlsx', 'http://www.tennis-data.co.uk/alldata.php',
          'https://sports.core.api.espn.com/v2/sports/tennis/leagues/atp/events?limit=5']:
    st, b = get(u)
    print('==', u, st, len(b), b[:400])
