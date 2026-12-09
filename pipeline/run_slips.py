"""Schedine del giorno (verificate pubblicamente).

Ogni sport scrive le sue selezioni in slips/pool_{sport}_{data}.json (lavori giornalieri). Una volta al giorno, dalle 11
italiane, si fissano due schedine da 3 selezioni sulle prossime 24 ore — "Più sicura" e "Quota 2–3" — con lo stesso
algoritmo dell'app. A partite finite si controlla l'esito con gli archivi dei risultati (calcio, tennis, NBA).
Scrive sports/slips/days/{data} e sports/slips/meta/verification.
Uso: python pipeline/run_slips.py --data data [--dry-run] [--force]
"""
from __future__ import annotations
import argparse, datetime as dt, json, os, sys
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(__file__))
import run_nba as R
import slips as SL
from sportplus import bets as BT
from soccer import parse as SP

ROME = ZoneInfo('Europe/Rome')
DAILY = [('safe', 'Più sicura', dict(mode='safe')), ('t23', 'Quota 2–3', dict(mode='target', lo=2, hi=3))]
BUILD_FROM_HOUR = 11
# giocatori e statistiche solo nelle competizioni dove i siti italiani li offrono di sicuro; esito e gol ovunque
MAJOR = {'ita.1', 'ita.2', 'eng.1', 'esp.1', 'ger.1', 'fra.1', 'uefa.champions', 'uefa.europa', 'uefa.europa.conf', 'ita.coppa_italia'}


def playable(x):
    """Selezione adatta alla schedina del giorno (proposta a tutti, quindi giocabile su qualsiasi sito)."""
    if x['sport'] == 'calcio' and x['leg'].get('kind') in ('player', 'stat'):
        return x['group'] in MAJOR
    return True


def load_pools(store, today):
    pool, seen = [], set()
    for d in range(-1, 3):
        day = (today + dt.timedelta(days=d)).isoformat()
        for sport in ('soccer', 'tennis', 'nba'):
            for x in store.read('slips', f'pool_{sport}_{day}.json', default=[]) or []:
                k = SL.leg_id(x)
                if k not in seen:
                    seen.add(k); pool.append(x)
    return pool


def build_daily(pool, now):
    pool = [x for x in pool if playable(x)]
    out = []
    for key, name, opts in DAILY:
        got = SL.propose(pool, now, n=3, count=1, window_h=24, **opts)
        if got:
            s = got[0]
            out.append({'style': key, 'name': name, 'p': round(s['p'], 6), 'minOdds': s['minOdds'], 'bookOdds': s['bookOdds'],
                        'legs': [{k: x.get(k) for k in ('sport', 'group', 'groupName', 'matchId', 'start', 'match', 'label', 'p', 'odds', 'book', 'leg')}
                                 for x in s['legs']]})
    return out


class Results:
    """Partite finite per sport, lette dagli archivi solo quando servono."""
    def __init__(self, store):
        self.store, self._soccer, self._tennis = store, None, None

    def soccer(self, mid):
        if self._soccer is None:
            self._soccer = {}
            base = os.path.join(self.store.root, 'soccer', 'matches')
            for lg in os.listdir(base) if os.path.isdir(base) else []:
                for fn in os.listdir(os.path.join(base, lg)):
                    data = self.store.read('soccer', 'matches', lg, fn) or {}
                    for m in (data.values() if isinstance(data, dict) else data):
                        if m.get('score') and m.get('date'):
                            self._soccer[m['id']] = SP.clean(m)   # come nel lavoro del calcio
        return self._soccer.get(mid)

    def tennis(self, mid):
        if self._tennis is None:
            self._tennis = {}
            base = os.path.join(self.store.root, 'tennis', 'matches')
            for fn in os.listdir(base) if os.path.isdir(base) else []:
                self._tennis.update(self.store.read('tennis', 'matches', fn) or {})
        return self._tennis.get(mid)

    def nba(self, gid):
        for season in (R.SEASON, R.SEASON + 1):
            g = self.store.read('nba', 'games', str(season), gid + '.json')
            if g:
                return g
        return None

    def game(self, x):
        return {'calcio': self.soccer, 'tennis': self.tennis, 'nba': self.nba}[x['sport']](x['matchId'])


def settle(daily, results):
    for date, day in daily.items():
        for s in day.get('slips', []):
            if s.get('result'):
                continue
            for x in s['legs']:
                if x.get('result'):
                    continue
                g = results.game(x)
                r = BT.settle_leg(x['leg'], g) if g else None
                if r:
                    x['result'] = r
            s['result'] = SL.slip_result([x.get('result') for x in s['legs']])
    return daily


def verification(daily, today):
    out = {}
    for period, days in (('7', 7), ('30', 30), ('tutto', 10 ** 5)):
        rows = [s for d, day in daily.items() if (today - dt.date.fromisoformat(d)).days <= days for s in day.get('slips', []) if s.get('result') in ('won', 'lost')]
        by = {}
        for s in rows:
            x = by.setdefault(s['style'], {'n': 0, 'won': 0, 'name': s['name']}); x['n'] += 1; x['won'] += s['result'] == 'won'
        for x in by.values():
            x['rate'] = round(x['won'] / x['n'], 4)
        n = len(rows); w = sum(s['result'] == 'won' for s in rows)
        out[period] = {'total': {'n': n, 'won': w, 'rate': round(w / n, 4) if n else None,
                                 'expected': round(sum(s['p'] for s in rows) / n, 4) if n else None}, 'byStyle': by}
    out['days'] = [{'date': d, **day} for d, day in sorted(daily.items())[-30:]]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--force', action='store_true', help='fissa le schedine di oggi anche prima delle 11')
    a = ap.parse_args()
    store = R.Store(a.data)
    now = dt.datetime.now(dt.timezone.utc)
    rn = now.astimezone(ROME)
    today = rn.date()
    daily = store.read('slips', 'daily.json', default={}) or {}
    if today.isoformat() not in daily and (rn.hour >= BUILD_FROM_HOUR or a.force):
        pool = load_pools(store, today)
        slips = build_daily(pool, now)
        daily[today.isoformat()] = {'createdAt': now.strftime('%Y-%m-%dT%H:%MZ'), 'slips': slips}
        print(f'schedine del giorno: {len(slips)} da {len(pool)} selezioni', flush=True)
    daily = settle(daily, Results(store))
    store.write(daily, 'slips', 'daily.json')
    verif = verification(daily, today)
    print('verifica 30 giorni:', json.dumps(verif['30']['total']), flush=True)
    if a.dry_run:
        store.write(verif, 'out', 'slips_verification.json')
        return
    db = R._db()
    base = db.collection('sports').document('slips')
    for d, day in list(daily.items())[-3:]:
        base.collection('days').document(d).set({'date': d, **day})
    base.collection('meta').document('verification').set(verif)


if __name__ == '__main__':
    main()
