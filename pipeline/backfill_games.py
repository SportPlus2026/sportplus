"""Archivio partite con squadra di casa e prezzi di chiusura DraftKings,
per tarare i mercati di squadra (handicap, totale, vincente).

Uso: python pipeline/backfill_games.py --data data --season 2026 --start 2025-10-21 --end 2026-04-12
Scrive nba/games/{stagione}/{id}.json (stesso formato dell'archivio della stagione in corso).
"""
import argparse, datetime as dt, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import run_nba as R
from sportplus import parse as P, season as S


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--season', required=True)
    ap.add_argument('--start', required=True)
    ap.add_argument('--end', required=True)
    ap.add_argument('--refresh', action='store_true', help='rifà anche le partite già presenti senza squadra di casa')
    a = ap.parse_args()
    store = R.Store(a.data)
    d, end = dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end)
    n_new = n_upd = n_bad = n_odds = 0
    while d <= end:
        sb = R.get(f'{R.SITE}/scoreboard?dates={d.strftime("%Y%m%d")}')
        finals = [g for g in P.parse_scoreboard(sb or {}) if g['completed']]
        todo = []
        for g in finals:
            old = store.read('nba', 'games', a.season, g['id'] + '.json')
            if old is None or (a.refresh and 'home' not in old):
                todo.append((g, old))

        def fetch(item):
            g, old = item
            s = R.get(f'{R.SITE}/summary?event={g["id"]}')
            return g, old, (S.compact_game(s, g['id'], d.isoformat()) if s else None)

        for g, old, cg in R.pmap(fetch, todo):
            if not cg:
                n_bad += 1; continue
            if old is not None:
                # partita già in archivio: si aggiungono solo casa e prezzi, il resto resta identico
                old.update(home=cg['home'], odds=cg['odds']); cg = old; n_upd += 1
            else:
                n_new += 1
            n_odds += bool(cg.get('odds') and cg['odds'].get('spreadLine') is not None)
            store.write(cg, 'nba', 'games', a.season, g['id'] + '.json')
        d += dt.timedelta(days=1)
    print(f'stagione {a.season}: {n_new} nuove, {n_upd} aggiornate, {n_bad} illeggibili, {n_odds} con prezzi; '
          f'richieste {R.STATS["requests"]}, errori {R.STATS["errors"]}', flush=True)


if __name__ == '__main__':
    main()
