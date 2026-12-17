"""Eurolega: archivio delle partite (tre stagioni) e, per i giorni con partite, il tabellone come per l'NBA.

Uso: python pipeline/run_euroleague.py --data DATA [--archive-only] [--dry-run] [--date AAAA-MM-GG]"""
from __future__ import annotations
import argparse, datetime as dt, json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from euroleague import source as E

SEASONS_BACK = 2          # stagioni passate in archivio oltre a quella in corso


class Store:
    def __init__(self, root):
        self.root = root

    def path(self, *p):
        full = os.path.join(self.root, *p)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        return full

    def read(self, *p, default=None):
        try:
            with open(os.path.join(self.root, *p)) as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return default

    def write(self, data, *p):
        with open(self.path(*p), 'w') as f:
            json.dump(data, f, separators=(',', ':'), ensure_ascii=False)

    def exists(self, *p):
        return os.path.exists(os.path.join(self.root, *p))


def seasons_for(day: dt.date) -> list[str]:
    cur = int(E.season_code(day)[1:])
    return [f'E{y}' for y in range(cur - SEASONS_BACK, cur + 1)]


def update_archive(store: Store, day: dt.date) -> tuple[list[dict], dict, dict]:
    """Scarica i tabellini delle partite giocate che mancano. Restituisce (archivio di tutte le stagioni,
    calendario della stagione in corso, giocatori della stagione in corso)."""
    archive, cur_sched, cur_people = [], [], {}
    for season in seasons_for(day):
        sched = E.schedule(season)
        roles = store.read('euroleague', 'people', season + '.json') or {}
        if season == E.season_code(day) or not roles:
            fresh = E.people(season)
            if fresh:
                roles = {**roles, **fresh}
                store.write(roles, 'euroleague', 'people', season + '.json')
        if season == E.season_code(day):
            cur_sched, cur_people = sched, roles
        new = 0
        todo = [g for g in sched if g['played'] and not store.exists('euroleague', 'games', season, f"{g['id']}.json")]
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(2) as ex:        # tabellini mancanti, due alla volta (il sito limita chi chiede troppo in fretta)
            for g, got in zip(todo, ex.map(lambda g: E.boxscore(g, roles), todo)):
                if got:
                    store.write(got, 'euroleague', 'games', season, f"{g['id']}.json"); new += 1
        for g in sched:
            if not g['played']:
                continue
            got = store.read('euroleague', 'games', season, f"{g['id']}.json")
            if got:
                # ruoli aggiornati (un giocatore senza ruolo all'inizio può averlo dopo)
                for p in got['players']:
                    p['name'] = E.fix_name(p['name'])
                    if not p.get('role') and (roles.get(p['id']) or {}).get('pos'):
                        p['role'] = roles[p['id']]['pos']
                archive.append(got)
        print(f'{season}: {len(sched)} partite in calendario, {sum(g["played"] for g in sched)} giocate, {new} nuove in archivio', flush=True)
    archive.sort(key=lambda g: (g['utc'], g['id']))
    return archive, cur_sched, cur_people


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--archive-only', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--date')
    ap.add_argument('--save-raw', action='store_true', help='salva esempi delle risposte originali (per i test)')
    a = ap.parse_args()
    store = Store(a.data)
    day = dt.date.fromisoformat(a.date) if a.date else dt.datetime.now(E.ROME).date()
    t0 = time.time()
    if a.save_raw:
        s = E.season_code(day)
        store.write(E.get(f'{E.LIVE}/Boxscore?gamecode=1&seasoncode={s}'), 'euroleague', 'raw', 'boxscore_1.json')
        x = E.get(f'{E.API}/v2/competitions/E/seasons/{s}/games') or {}
        store.write({'data': (x.get('data') or [])[:3] + [g for g in x.get('data') or [] if g.get('gameCode') == 1]}, 'euroleague', 'raw', 'games.json')
        x = E.get(f'{E.API}/v2/competitions/E/seasons/{s}/people?personType=J') or {}
        store.write({'data': (x.get('data') or [])[:40]}, 'euroleague', 'raw', 'people.json')
    archive, sched, people = update_archive(store, day)
    print(f'archivio: {len(archive)} partite, {E.STATS["requests"]} richieste, {E.STATS["errors"]} errori, {time.time() - t0:.0f}s', flush=True)
    if a.archive_only:
        return 0
    import euroleague_board as EB
    return EB.publish(store, day, archive, sched, people, dry=a.dry_run)


if __name__ == '__main__':
    sys.exit(main())
