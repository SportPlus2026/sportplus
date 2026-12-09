"""Prova temporanea: quali campionati di calcio ESPN copre e con quali dati."""
import json, sys, urllib.request, concurrent.futures as cf
H = {'User-Agent': 'Mozilla/5.0'}
def get(u):
    try:
        return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=25))
    except Exception as e:
        return None
SITE = 'https://site.api.espn.com/apis/site/v2/sports/soccer'
# elenco ufficiale dei campionati ESPN
lg = get('https://sports.core.api.espn.com/v2/sports/soccer/leagues?limit=1000')
slugs = []
if lg:
    def slug(ref):
        d = get(ref['$ref'])
        return (d.get('slug'), d.get('name'), d.get('abbreviation')) if d else None
    with cf.ThreadPoolExecutor(16) as ex:
        slugs = [x for x in ex.map(slug, lg.get('items', [])) if x and x[0]]
print('CAMPIONATI_ESPN', len(slugs), slugs[:5])
for u in [f'{SITE}/eng.1/scoreboard', f'{SITE}/eng.1/scoreboard?dates=20261206', f'{SITE}/eng.1/scoreboard?dates=20261128-20261208', f'{SITE}/ita.1/scoreboard?dates=20261206']:
    d = get(u); print('TEST', u, None if d is None else len(d.get('events', [])))
def probe(s):
    sl, name, ab = s
    evs = []
    for dd in ['20261129', '20261130', '20261202', '20261203', '20261205', '20261206', '20261207']:
        evs += (get(f'{SITE}/{sl}/scoreboard?dates={dd}') or {}).get('events', [])
    done = [e for e in evs if e['competitions'][0]['status']['type'].get('completed')]
    info = {'slug': sl, 'name': name, 'events': len(evs), 'done': len(done)}
    if done:
        e = done[-1]
        sm = get(f'{SITE}/{sl}/summary?event={e["id"]}') or {}
        bt = (sm.get('boxscore') or {}).get('teams') or []
        stats = sorted({x.get('name') for t in bt for x in t.get('statistics', [])})
        rost = sm.get('rosters') or []
        pstats = sorted({st.get('name') for r in rost for p in r.get('roster', []) for st in (p.get('stats') or [])})
        info.update(teamStats=len(stats), hasCorners='wonCorners' in stats, hasCards='yellowCards' in stats or 'foulsCommitted' in stats,
                    hasShots='totalShots' in stats, playerStats=len(pstats), lineups=bool(rost), keyEvents=len(sm.get('keyEvents') or []),
                    odds=[(o.get('provider') or {}).get('name') for o in sm.get('pickcenter') or []] or [(o.get('provider') or {}).get('name') for o in (sm.get('odds') or [])])
        info['statNames'] = stats[:40]; info['playerStatNames'] = pstats[:30]
    return info
with cf.ThreadPoolExecutor(12) as ex:
    res = list(ex.map(probe, slugs))
res = [r for r in res if r['events']]
res.sort(key=lambda r: -r['done'])
print('CON_PARTITE', len(res))
for r in res:
    print('RIGA', json.dumps({k: v for k, v in r.items() if k not in ('statNames', 'playerStatNames')}, ensure_ascii=False))
ex1 = next((r for r in res if r.get('statNames')), None)
if ex1: print('STAT_SQUADRA', ex1['slug'], ex1['statNames']); print('STAT_GIOCATORE', ex1['playerStatNames'])
