"""Prova temporanea: quali fonti gratuite dell'Eurolega rispondono da GitHub e com'è fatto il dato."""
import json, os, sys, urllib.request

H = {'User-Agent': 'Mozilla/5.0 (sportplus)', 'Accept': 'application/json'}


def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=30) as r:
            body = r.read()
            print(f'\n== {r.status} {url} ({len(body)} byte)')
            return json.loads(body)
    except Exception as e:
        print(f'\n== ERRORE {url}: {str(e)[:200]}')
        return None


def show(x, n=1500):
    print(json.dumps(x, ensure_ascii=False)[:n])


for season in ('E2026', 'E2025'):
    g = get(f'https://api-live.euroleague.net/v2/competitions/E/seasons/{season}/games')
    if g:
        data = g.get('data') if isinstance(g, dict) else g
        print('partite:', len(data) if isinstance(data, list) else type(data))
        if isinstance(data, list) and data:
            show(data[0], 2500)
            played = [x for x in data if x.get('played')]
            print('giocate:', len(played))
show(get('https://live.euroleague.net/api/Boxscore?gamecode=1&seasoncode=E2026'), 3000)
show(get('https://live.euroleague.net/api/Header?gamecode=1&seasoncode=E2026'), 800)
show(get('https://api-live.euroleague.net/v3/competitions/E/seasons/E2026/games/1/stats'), 2500)
show(get('https://feeds.incrowdsports.com/provider/euroleague-feeds/v2/competitions/E/seasons/E2026/games?teamCode=&phaseTypeCode=RS'), 1500)
show(get('https://api-live.euroleague.net/v2/competitions/E/seasons/E2026/people?personType=J'), 1200)
if "--odds" not in sys.argv: os.environ.pop("ODDS_API_KEY", None)
key = os.environ.get('ODDS_API_KEY')
if key:
    ev = get(f'https://api.the-odds-api.com/v4/sports/basketball_euroleague/events?apiKey={key}')
    show(ev, 800)
    if ev:
        e = ev[0]['id']
        o = get(f'https://api.the-odds-api.com/v4/sports/basketball_euroleague/events/{e}/odds?apiKey={key}&regions=eu,uk,us&markets=player_points,player_rebounds,player_assists&oddsFormat=decimal')
        show(o, 1500)
