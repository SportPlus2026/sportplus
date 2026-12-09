"""Archivio delle partite di calcio finite (tutte le competizioni seguite).

Uso: python pipeline/soccer/archive.py --data data --years 2025 2026 [--leagues ita.1 eng.1]
Scrive soccer/matches/{campionato}/{anno}.json = {id: partita compatta}. Salta quelle già presenti.
"""
import argparse, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import run_nba as R   # stesso accesso alla rete (tentativi, pause) già collaudato
from soccer import parse as SP
from soccer.leagues import LEAGUES


def archive_league(store, league, year, workers=8):
    path = ('soccer', 'matches', league, f'{year}.json')
    have = store.read(*path, default={}) or {}
    sb = R.get(f'{SP.SITE}/{league}/scoreboard?dates={year}&limit=1000')
    if sb is None:
        return {'league': league, 'year': year, 'error': 'tabellone non disponibile'}
    games = [g for g in SP.parse_scoreboard(sb, league) if g['completed'] and g['id'] not in have]

    def fetch(g):
        sm = R.get(f'{SP.SITE}/{league}/summary?event={g["id"]}')
        return g, (SP.compact_match(sm, league) if sm else None)

    bad = 0
    with ThreadPoolExecutor(workers) as ex:
        for g, m in ex.map(fetch, games):
            if m:
                have[g['id']] = m
            else:
                bad += 1
    if games:
        store.write(have, *path)
    full = sum(1 for m in have.values() if m.get('stats'))
    return {'league': league, 'year': year, 'total': len(have), 'new': len(games) - bad, 'bad': bad, 'withStats': full,
            'withOdds': sum(1 for m in have.values() if (m.get('odds') or {}).get('home'))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--years', nargs='+', required=True)
    ap.add_argument('--leagues', nargs='*')
    a = ap.parse_args()
    store = R.Store(a.data)
    t0 = time.time()
    report = store.read('soccer', 'coverage.json', default={}) or {}
    for lg in (a.leagues or list(LEAGUES)):
        for y in a.years:
            try:
                r = archive_league(store, lg, y)
            except Exception as e:   # un campionato con dati strani non ferma gli altri
                r = {'league': lg, 'year': y, 'error': f'{type(e).__name__}: {str(e)[:120]}'}
            report[f'{lg}/{y}'] = r
            print(json.dumps(r, ensure_ascii=False), flush=True)
        store.write(report, 'soccer', 'coverage.json')
    print(f'fatto in {time.time() - t0:.0f}s, richieste {R.STATS["requests"]}, errori {R.STATS["errors"]}', flush=True)


if __name__ == '__main__':
    main()
