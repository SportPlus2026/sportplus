"""Prova temporanea: arbitri, formazioni prima della partita, foto libere (Wikidata/Commons)."""
import argparse, json, os, sys, urllib.parse, urllib.request, datetime as dt
sys.path.insert(0, os.path.dirname(__file__))
import run_nba as R
SITE = 'https://site.api.espn.com/apis/site/v2/sports/soccer'
CORE = 'https://sports.core.api.espn.com/v2/sports/soccer/leagues'
ap = argparse.ArgumentParser(); ap.add_argument('--data'); a = ap.parse_args()
store = R.Store(a.data)
today = dt.date.today()
for lg in ('ita.1', 'eng.1', 'esp.1', 'ger.1', 'fra.1', 'uefa.champions', 'ned.1', 'por.1', 'ita.2'):
    done, pre = [], []
    for d in range(-4, 3):
        sb = R.get(f'{SITE}/{lg}/scoreboard?dates={(today + dt.timedelta(days=d)).strftime("%Y%m%d")}') or {}
        for ev in sb.get('events', []):
            st = ev['status']['type']['state']
            (done if st == 'post' else pre if st == 'pre' else []).append(ev['id'])
    print('==', lg, 'finite', len(done), 'da giocare', len(pre))
    for eid in done[:2] + pre[:2]:
        sm = R.get(f'{SITE}/{lg}/summary?event={eid}') or {}
        off = (sm.get('gameInfo') or {}).get('officials')
        core = R.get(f'{CORE}/{lg}/events/{eid}/competitions/{eid}/officials')
        rost = sm.get('rosters') or []
        print(eid, 'summary officials:', json.dumps(off)[:200] if off else None,
              '| core:', json.dumps([(i.get('displayName'), (i.get('position') or {}).get('name')) for i in (core or {}).get('items', [])])[:200],
              '| rosters:', [(r.get('formation'), sum(1 for p in r.get('roster') or [] if p.get('starter'))) for r in rost])
# foto libere
def sparql(q):
    url = 'https://query.wikidata.org/sparql?format=json&query=' + urllib.parse.quote(q)
    req = urllib.request.Request(url, headers={'User-Agent': 'SportPlus/1.0 (sportplus.appweb.2026@gmail.com)', 'Accept': 'application/sparql-results+json'})
    return json.load(urllib.request.urlopen(req, timeout=120))['results']['bindings']
for prop in ('P3681', 'P7231'):
    try:
        rows = sparql(f'SELECT ?e ?img ?l WHERE {{ ?p wdt:{prop} ?e . OPTIONAL {{ ?p wdt:P18 ?img }} ?p rdfs:label ?l FILTER(LANG(?l)="en") }}')
        m = {r['e']['value']: (r['l']['value'], 'img' in r) for r in rows}
        print(prop, 'giocatori', len(m), 'con foto', sum(1 for v in m.values() if v[1]))
        base = os.path.join(store.root, 'soccer', 'matches')
        names = {}
        for lg in ('ita.1', 'eng.1', 'esp.1'):
            for fn in os.listdir(os.path.join(base, lg)):
                if fn.startswith('2026'):
                    for mm in (store.read('soccer', 'matches', lg, fn) or {}).values():
                        for p in mm.get('players') or []:
                            names[str(p[0])] = p[1]
        hit = [(i, n, m[i]) for i, n in names.items() if i in m]
        print('  archivio 2026 (3 campionati):', len(names), 'giocatori; trovati', len(hit), 'con foto', sum(1 for x in hit if x[2][1]))
        print('  esempi:', hit[:8])
    except Exception as e:
        print(prop, 'errore', e)
