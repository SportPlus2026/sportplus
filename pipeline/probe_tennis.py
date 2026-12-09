"""Prova temporanea: archivio tennis ESPN (anni interi), dati di una partita finita, quote."""
import json, urllib.request, collections, gzip, base64
H = {'User-Agent': 'Mozilla/5.0'}
def get(u):
    try:
        return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=120))
    except Exception as e:
        print('ERR', u, e); return None
B = 'https://site.api.espn.com/apis/site/v2/sports/tennis/'
for tour in ('atp', 'wta'):
    for y in ('2024', '2025', '2026'):
        d = get(f'{B}{tour}/scoreboard?dates={y}')
        if not d: continue
        n = collections.Counter(); stats = collections.Counter(); keys = collections.Counter(); lines = 0; odds = 0; ex = None
        for e in d['events']:
            for g in e.get('groupings', []):
                gn = g['grouping'].get('slug') or g['grouping'].get('displayName')
                for c in g.get('competitions', []):
                    n[(gn, c['status']['type']['name'])] += 1
                    keys.update(c.keys())
                    if 'odds' in c: odds += 1
                    for p in c['competitors']:
                        if p.get('linescores'): lines += 1
                        for s in p.get('statistics') or []: stats[s.get('name')] += 1
                    if ex is None and c['status']['type']['completed'] and 'singles' in str(gn).lower():
                        ex = c
        print('==', tour, y, 'tornei', len(d['events']), dict(n.most_common(8)), 'linescores', lines, 'odds', odds)
        print('   stats', dict(stats.most_common(15)))
        print('   chiavi extra', [k for k in keys if keys[k] < sum(keys.values()) / len(keys)])
        if y == '2025' and ex:
            print('   ESEMPIO', json.dumps(ex)[:3500])
            ev0 = d['events'][0]
            print('   EVENTO', json.dumps({k: v for k, v in ev0.items() if k not in ('groupings', 'calendar')})[:1500])
# quote per le partite di oggi (core API)
sb = get(B + 'atp/scoreboard')
if sb:
    e = sb['events'][0]; c = e['groupings'][0]['competitions'][0]
    print('== odds core', json.dumps(get(f'https://sports.core.api.espn.com/v2/sports/tennis/leagues/atp/events/{e["id"]}/competitions/{c["id"]}/odds'))[:1500])
    print('== comp core', json.dumps(get(f'https://sports.core.api.espn.com/v2/sports/tennis/leagues/atp/events/{e["id"]}/competitions/{c["id"]}'))[:2500])
