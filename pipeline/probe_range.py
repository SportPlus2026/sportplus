"""Prova temporanea: forme del parametro date nel tabellone ESPN del calcio."""
import json, urllib.request
B = 'https://site.api.espn.com/apis/site/v2/sports/soccer/'
for q in ['ita.1/scoreboard?dates=20261205-20261207&limit=200', 'ita.1/scoreboard?dates=20261205-20261207', 'ita.1/scoreboard?dates=20261206&limit=200',
          'ita.1/scoreboard?dates=20261206', 'ita.1/scoreboard?dates=20261206&limit=100', 'ita.1/scoreboard?dates=20261205-20261207&limit=100',
          'uefa.champions/scoreboard?dates=20261209', 'ita.1/scoreboard']:
    try:
        d = json.load(urllib.request.urlopen(urllib.request.Request(B + q, headers={'User-Agent': 'Mozilla/5.0'}), timeout=20))
        ev = d.get('events', [])
        print('OK ', q, len(ev), sorted({e['date'][:16] for e in ev})[:6])
    except Exception as e:
        print('ERR', q, e)
