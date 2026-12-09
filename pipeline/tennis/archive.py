"""Archivio delle partite di tennis (singolari ATP e WTA) da ESPN: un tabellone per anno e circuito.

Uso: python pipeline/tennis/archive.py --data data --years 2023 2024 2025 2026
Scrive tennis/matches/{anno}.json = {id: partita} e tennis/tournaments.json.
"""
import argparse, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import run_nba as R
from tennis import parse as TP


def archive_year(store, year):
    have = store.read('tennis', 'matches', f'{year}.json', default={}) or {}
    tours = store.read('tennis', 'tournaments.json', default={}) or {}
    n0 = len(have)
    for tour in TP.TOURS:
        sb = R.get(f'{TP.SITE}/{tour}/scoreboard?dates={year}')
        ms, ts = TP.parse_scoreboard(sb)
        for m in ms:
            if m['state'] == 'post':
                have[m['id']] = m
        for k, v in ts.items():
            tours.setdefault(k, v)
    store.write(have, 'tennis', 'matches', f'{year}.json')
    store.write(tours, 'tennis', 'tournaments.json')
    ok = sum(1 for m in have.values() if TP.is_valid_result(m))
    return {'year': year, 'total': len(have), 'new': len(have) - n0, 'regolari': ok,
            'M': sum(1 for m in have.values() if m['g'] == 'M'), 'W': sum(1 for m in have.values() if m['g'] == 'W')}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--years', nargs='+', required=True)
    a = ap.parse_args()
    store = R.Store(a.data)
    t0 = time.time()
    # campioni veri per i test (piccoli)
    for name, q in (('atp_20261113', 'atp/scoreboard?dates=20261113'), ('wta_20260115', 'wta/scoreboard?dates=20260115'), ('atp_now', 'atp/scoreboard')):
        sb = R.get(f'{TP.SITE}/{q.split("/", 1)[0]}/{q.split("/", 1)[1]}')
        if sb:
            store.write(sb, 'tennis', 'samples', f'{name}.json')
    for y in a.years:
        print(json.dumps(archive_year(store, y)), flush=True)
    print(f'fatto in {time.time() - t0:.0f}s, richieste {R.STATS["requests"]}, errori {R.STATS["errors"]}', flush=True)


if __name__ == '__main__':
    main()
