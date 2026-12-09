"""Verifica dei mercati giocatore (titolari) sulle partite passate.

Ogni settimana il modello usa solo le partite precedenti; si prevedono i titolari delle
partite della settimana e si confronta con quello che hanno fatto. Confronto con la
semplice media del ruolo. Uso: python pipeline/soccer/backtest_players.py --data data
"""
import argparse, json, math, os, sys, time
from collections import defaultdict
from datetime import date as _d
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from soccer import players_model as PM
from soccer.backtest import load, is_cup

MARKETS = [('g', 1), ('a', 1), ('sh', 1), ('sh', 2), ('sh', 3), ('sot', 1), ('sot', 2), ('yc', 1), ('fo', 1), ('fo', 2)]
MIN_HISTORY = 80


def ll(p, y):
    p = min(max(p, 1e-9), 1 - 1e-9)
    return -math.log(p if y else 1 - p)


def run(data, params):
    out = defaultdict(lambda: {'m': [], 'b': [], 'cal': defaultdict(list), 'mu': [], 'y': []})
    n = 0
    for lg, ms in data.items():
        ms = [m for m in ms if m.get('players')]
        if len(ms) < MIN_HISTORY + 50:
            continue
        by_wk = defaultdict(list)
        for m in ms:
            y, mo, dd = map(int, m['date'][:10].split('-'))
            wk = _d(y, mo, dd).isocalendar(); by_wk[f'{wk[0]}-{wk[1]:02d}'].append(m)
        r = PM.PlayerRates(params)
        seen = 0
        for wk in sorted(by_wk):
            week = by_wk[wk]
            if seen >= MIN_HISTORY:
                r.at(min(m['date'] for m in week))
                for m in week:
                    for row in m['players']:
                        if not row[PM.I['start']]:
                            continue
                        pid = row[PM.I['id']]
                        x = r.p.get(pid)
                        if not x or x['min'] < 1:   # mai visto: niente previsione (all'inizio di carriera/arrivo)
                            continue
                        rl = x.get('role') or PM.role(row[PM.I['pos']])
                        y_ = r.roles.get(rl) or {'min': 1}
                        n += 1
                        for s, k in MARKETS:
                            v = row[PM.I[s]]
                            if v is None:
                                continue
                            mu = r.expected(pid, s)
                            if k == 1:
                                out[s]['mu'].append(mu); out[s]['y'].append(v)
                            base = 90 * y_.get(s, 0) / max(y_['min'], 1) * params.get('start_minutes', 80) / 90
                            pm, pb = PM.p_at_least(mu, k), PM.p_at_least(base, k)
                            key = f'{s}>={k}'
                            out[key]['m'].append(ll(pm, v >= k)); out[key]['b'].append(ll(pb, v >= k))
                            out[key]['cal'][min(9, int(pm * 10))].append((pm, v >= k))
            for m in week:
                r.add(m)
            seen += len(week)
    mean = lambda v: sum(v) / len(v) if v else float('nan')
    res = {f'media_{k}': {'prevista': round(mean(v['mu']), 4), 'reale': round(mean(v['y']), 4)} for k, v in out.items() if v['mu']}
    res.update({k: {'logloss_modello': round(mean(v['m']), 4), 'logloss_media_ruolo': round(mean(v['b']), 4), 'n': len(v['m']),
               'calibrazione': {f'{b*10}-{b*10+10}%': (round(mean([p for p, _ in c]) * 100, 1), round(mean([y for _, y in c]) * 100, 1), len(c))
                                for b, c in sorted(v['cal'].items()) if len(c) >= 100}} for k, v in out.items() if v['m']})
    return n, res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    a = ap.parse_args()
    t0 = time.time()
    data = {lg: ms for lg, ms in load(a.data).items() if not is_cup(lg)}
    for params in [{'half_life_days': 240, 'prior_minutes': 450}, {'half_life_days': 365, 'prior_minutes': 900},
                   {'half_life_days': 365, 'prior_minutes': 1800}, {'half_life_days': 240, 'prior_minutes': 900}]:
        n, res = run(data, dict(PM.PLAYER_PARAMS, **params))
        print('GIOCATORI', json.dumps(params), n, json.dumps(res, ensure_ascii=False), flush=True)
    print(f'fatto in {time.time() - t0:.0f}s', flush=True)


if __name__ == '__main__':
    main()
