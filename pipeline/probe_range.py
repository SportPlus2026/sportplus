"""Prova temporanea: intervallo di date nel tabellone ESPN del calcio."""
import json, urllib.request
for u in ['https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/scoreboard?dates=20261205-20261207&limit=200',
          'https://site.api.espn.com/apis/site/v2/sports/soccer/uefa.champions/scoreboard?dates=20261208-20261210&limit=200',
          'https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/scoreboard?dates=20261206']:
    d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=20))
    ev = d.get('events', [])
    print(u.split('soccer/')[1], len(ev), sorted({e['date'][:10] for e in ev}), [(e['id'], e['competitions'][0]['status']['type']['name']) for e in ev][:4])
