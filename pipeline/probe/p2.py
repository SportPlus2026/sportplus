import json, urllib.request
H={'User-Agent':'Mozilla/5.0'}
def get(u):
    try: return json.load(urllib.request.urlopen(urllib.request.Request(u,headers=H),timeout=25))
    except Exception as e: return {'ERR': str(e)[:100]}
S='https://site.api.espn.com/apis/site/v2/sports/soccer'
sb=get(f'{S}/ita.1/scoreboard?dates=20261206')
L=sb['leagues'][0]; print('LEAGUE_KEYS', list(L.keys())); print('SEASON', L.get('season')); cal=L.get('calendar'); print('CAL', type(cal).__name__, len(cal or []), json.dumps(cal[:3] if cal else None)[:600])
for u in [f'{S}/ita.1/scoreboard?dates=20250901-20250930', f'{S}/ita.1/scoreboard?dates=2025', f'{S}/ita.1/scoreboard?season=2025&limit=1000']:
    d=get(u); print('TRY', u, d.get('ERR') or len(d.get('events',[])))
t=get(f'{S}/ita.1/teams'); teams=t['sports'][0]['leagues'][0]['teams']; tid=teams[0]['team']['id']; print('TEAMS', len(teams), tid)
sch=get(f'{S}/ita.1/teams/{tid}/schedule?season=2025'); print('SCHED', sch.get('ERR') or len(sch.get('events',[])), json.dumps((sch.get('events') or [{}])[0].get('date')))
e=sb['events'][0]; sm=get(f"{S}/ita.1/summary?event={e['id']}")
print('SUMMARY_KEYS', list(sm.keys()))
print('HEADER_COMP', json.dumps({k:v for k,v in sm['header']['competitions'][0].items() if k in ('date','neutralSite')}), [ (c['homeAway'], c['team']['id'], c.get('score'), [x.get('displayValue') for x in c.get('linescores',[])]) for c in sm['header']['competitions'][0]['competitors']])
pc=sm.get('pickcenter') or []; print('PICK', json.dumps([{k:v for k,v in p.items() if k not in ('links','header','footer')} for p in pc])[:1500])
print('ODDS', json.dumps(sm.get('odds'))[:800])
ke=sm.get('keyEvents') or []; print('KEYEV', json.dumps([{ 'type': k.get('type',{}).get('text'), 'clock': k.get('clock',{}).get('displayValue'), 'period': k.get('period',{}).get('number'), 'team': (k.get('team') or {}).get('id'), 'who': [p.get('athlete',{}).get('id') for p in k.get('participants',[])], 'scoring': k.get('scoringPlay')} for k in ke])[:2500])
r=sm['rosters'][0]['roster'][0]; print('ROSTER_ENTRY', json.dumps({k:v for k,v in r.items() if k!='athlete'})[:800], r['athlete'].get('id'), r['athlete'].get('displayName'))
print('ROSTER_SUBS', json.dumps([{k: p.get(k) for k in ('starter','subbedIn','subbedOut','position')} for p in sm['rosters'][0]['roster']][:20])[:1200])
cb=get(f"https://sports.core.api.espn.com/v2/sports/soccer/leagues/ita.1/events/{e['id']}/competitions/{e['id']}/odds"); print('CORE_ODDS', cb.get('ERR') or json.dumps([ (i.get('provider',{}).get('name'), list(i.keys())) for i in cb.get('items',[])])[:600])
pb=get(f"https://sports.core.api.espn.com/v2/sports/soccer/leagues/ita.1/events/{e['id']}/competitions/{e['id']}/odds/100/propBets?limit=50"); print('PROPS', pb.get('ERR') or (pb.get('count'), sorted({(i.get('type') or {}).get('name') for i in pb.get('items',[])})))
