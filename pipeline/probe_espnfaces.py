"""Prova temporanea: quanti giocatori hanno la foto ESPN e quanti di questi non hanno già quella libera."""
import argparse, json, os, sys, datetime as dt
sys.path.insert(0, os.path.dirname(__file__))
import run_nba as R
ap = argparse.ArgumentParser(); ap.add_argument('--data'); a = ap.parse_args()
store = R.Store(a.data)
mp = (store.read('soccer', 'photos', 'espn_commons.json') or {}).get('map', {})
dm = {p for p, t in (store.read('soccer', 'photos', 'dob_match.json') or {}).items() if t.get('f')}
SITE = 'https://site.api.espn.com/apis/site/v2/sports/soccer'
tot = {}
for lg in ('ita.1', 'eng.1', 'esp.1', 'ger.1', 'fra.1', 'ned.1', 'por.1', 'bra.1', 'arg.1', 'usa.1', 'ita.2', 'mex.1', 'uefa.champions'):
    ids = []
    for d in range(-10, 0):
        sb = R.get(f'{SITE}/{lg}/scoreboard?dates={(dt.date.today() + dt.timedelta(days=d)).strftime("%Y%m%d")}') or {}
        ids += [e['id'] for e in sb.get('events', []) if e['status']['type']['state'] == 'post']
    n = hs = new = 0
    for sm in R.pmap(lambda i: R.get(f'{SITE}/{lg}/summary?event={i}'), ids[:6], workers=6):
        for r in (sm or {}).get('rosters') or []:
            for p in r.get('roster') or []:
                ath = p.get('athlete') or {}
                n += 1
                if ath.get('headshot'):
                    hs += 1
                    if ath.get('id') not in mp and ath.get('id') not in dm:
                        new += 1
    print(lg, 'giocatori', n, 'con foto ESPN', hs, 'di cui senza foto libera', new, flush=True)
