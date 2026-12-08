"""Scarica un campione di dati ESPN reali (NBA) da usare nei test.
Gira su GitHub Actions; salva i file in tests/fixtures/espn/."""
import json, os, sys, urllib.request, datetime as dt

OUT = os.path.join(os.path.dirname(__file__), '..', 'tests', 'fixtures', 'espn')
os.makedirs(OUT, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0 (Sport+ data check)'}
SITE = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba'
CORE = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba'
WEB = 'https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba'

def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))

def save(name, data):
    with open(os.path.join(OUT, name + '.json'), 'w') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print('salvato', name)

def safe(name, url):
    try:
        d = get(url); save(name, d); return d
    except Exception as e:
        print('ERRORE', name, url, e); return None

# Date: fuso di New York (le partite NBA si contano così)
ny = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=5)
today = ny.strftime('%Y%m%d'); yday = (ny - dt.timedelta(days=1)).strftime('%Y%m%d')

sb_today = safe('scoreboard_today', f'{SITE}/scoreboard?dates={today}')
sb_yday = safe('scoreboard_yesterday', f'{SITE}/scoreboard?dates={yday}')
safe('injuries', f'{SITE}/injuries')

def first_event(sb):
    return (sb or {}).get('events', [{}])[0] if (sb or {}).get('events') else None

ev_t = first_event(sb_today); ev_y = first_event(sb_yday)
if ev_y:
    s = safe('summary_final', f'{SITE}/summary?event={ev_y["id"]}')
if ev_t:
    eid = ev_t['id']
    safe('summary_upcoming', f'{SITE}/summary?event={eid}')
    safe('propbets', f'{CORE}/events/{eid}/competitions/{eid}/odds/100/propBets?limit=1000')
    safe('odds', f'{CORE}/events/{eid}/competitions/{eid}/odds')
    teams = [c['team']['id'] for c in ev_t['competitions'][0]['competitors']]
    roster = safe('roster', f'{SITE}/teams/{teams[0]}/roster')
    safe('team_stats', f'{SITE}/teams/{teams[0]}/statistics')
    # un giocatore del roster: game log della stagione e della precedente
    try:
        ath = roster['athletes'][0]['id']
        for season in (ny.year + (1 if ny.month >= 9 else 0), ny.year + (0 if ny.month >= 9 else -1)):
            safe(f'gamelog_{season}', f'{WEB}/athletes/{ath}/gamelog?season={season}')
        safe('athlete', f'{WEB}/athletes/{ath}')
    except Exception as e:
        print('ERRORE roster', e)
print('fatto', today, yday)
