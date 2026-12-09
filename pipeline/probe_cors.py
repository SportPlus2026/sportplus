"""Prova temporanea: ESPN permette la lettura dal browser (CORS)?"""
import urllib.request, sys
for url in ['https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/scoreboard',
            'https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard',
            'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard']:
    for method in ('GET', 'OPTIONS'):
        req = urllib.request.Request(url, method=method, headers={'Origin': 'https://sportplus-20-26.web.app', 'Access-Control-Request-Method': 'GET',
                                                                    'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148'})
        try:
            r = urllib.request.urlopen(req, timeout=20); body = r.read()
            print(method, url, r.status, {k: v for k, v in r.headers.items() if k.lower().startswith(('access-control', 'cache-control', 'age'))}, len(body))
        except Exception as e:
            print(method, url, 'ERR', e, getattr(e, 'headers', {}) and {k: v for k, v in e.headers.items() if k.lower().startswith('access-control')})
