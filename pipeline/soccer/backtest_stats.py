"""Verifica di angoli, cartellini, tiri, tiri in porta e falli sulle partite passate.

Ogni settimana il modello si stima solo sulle partite precedenti e prevede quelle della
settimana. Si misura: errore rispetto alla semplice media di lega, dispersione reale
(per la binomiale negativa), e calibrazione delle probabilità Over.
Uso: python pipeline/soccer/backtest_stats.py --data data
"""
import argparse, json, math, os, sys, time
from collections import defaultdict
from datetime import date as _d
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from soccer import stats_model as ST
from soccer.backtest import load, is_cup

MIN_HISTORY = 80
COMMON = {'cor': [8.5, 9.5, 10.5], 'yc': [3.5, 4.5, 5.5], 'sh': [22.5, 24.5], 'sot': [7.5, 8.5, 9.5], 'fo': [21.5, 23.5]}


def predict(ms, params):
    ms = [m for m in ms if m.get('stats')]
    by_wk = defaultdict(list)
    for m in ms:
        y, mo, dd = map(int, m['date'][:10].split('-'))
        wk = _d(y, mo, dd).isocalendar(); by_wk[f'{wk[0]}-{wk[1]:02d}'].append(m)
    rows, seen = [], 0
    r = ST.StatRatings(params)
    for wk in sorted(by_wk):
        if seen >= MIN_HISTORY:
            r.fit(ms, min(m['date'] for m in by_wk[wk])[:10] + 'T00:00Z')
            for m in by_wk[wk]:
                pred = {s: r.expected(s, m['home']['id'], m['away']['id']) for s in ST.STATS if s in r.lg}
                base = {s: r.lg[s] for s in ST.STATS if s in r.lg}
                rows.append((m, pred, base))
        seen += len(by_wk[wk])
    return rows


def ll(p, y):
    p = min(max(p, 1e-9), 1 - 1e-9)
    return -math.log(p if y else 1 - p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    a = ap.parse_args()
    t0 = time.time()
    data = {lg: ms for lg, ms in load(a.data).items() if not is_cup(lg)}
    mean = lambda v: sum(v) / len(v) if v else float('nan')
    variants = json.loads(os.environ['VARIANTS']) if os.environ.get('VARIANTS') else [{'half_life_days': 120, 'prior_games': 15, 'power': 0.6}]
    for params in variants:
        rows = []
        for lg, ms in data.items():
            if sum(1 for m in ms if m.get('stats')) >= MIN_HISTORY + 50:
                rows += predict(ms, params)
        out = {'n': len(rows)}
        for s in ST.STATS:
            ok = [(m, p, bb) for m, p, bb in rows if m['stats']['home'].get(s) is not None and m['stats']['away'].get(s) is not None and bb.get(s)]
            y = [m['stats']['home'][s] + m['stats']['away'][s] for m, _, _ in ok]
            mu = [p[s][0] + p[s][1] for _, p, _ in ok]
            b = [bb[s][0] + bb[s][1] for _, _, bb in ok]
            yh = [m['stats']['home'][s] for m, _, _ in ok]; muh = [p[s][0] for _, p, _ in ok]
            rmse = math.sqrt(mean([(a_ - c) ** 2 for a_, c in zip(y, mu)])); rmse_b = math.sqrt(mean([(a_ - c) ** 2 for a_, c in zip(y, b)]))
            resid_var = mean([(a_ - c) ** 2 for a_, c in zip(y, mu)])
            # dispersione k: var = mu + mu²/k  →  k = E[mu²] / (var - E[mu])
            extra = resid_var - mean(mu)
            k_tot = mean([c * c for c in mu]) / extra if extra > 0 else 1e9
            extra_h = mean([(a_ - c) ** 2 for a_, c in zip(yh, muh)]) - mean(muh)
            k_team = mean([c * c for c in muh]) / extra_h if extra_h > 0 else 1e9
            # dispersione scelta per massima verosimiglianza sulle linee comuni (più robusta del metodo dei momenti)
            def tot_ll(kk):
                return mean([ll(ST.p_over(c, L, kk)[0], yy > L) for L in COMMON[s] for yy, c in zip(y[::3], mu[::3])])
            ks = [4, 6, 8, 12, 16, 24, 35, 50, 80, 1e9]
            k_tot = min(ks, key=tot_ll)
            lls = {}
            cal = defaultdict(list)
            for L in COMMON[s]:
                lm, lb = [], []
                for yy, c, bb in zip(y, mu, b):
                    pm = ST.p_over(c, L, k_tot)[0]; pb = ST.p_over(bb, L, k_tot)[0]
                    lm.append(ll(pm, yy > L)); lb.append(ll(pb, yy > L))
                    cal[min(9, int(pm * 10))].append((pm, yy > L))
                lls[L] = (round(mean(lm), 4), round(mean(lb), 4))
            out[s] = {'media_reale': round(mean(y), 2), 'media_prevista': round(mean(mu), 2), 'rmse_modello': round(rmse, 3),
                      'rmse_media_lega': round(rmse_b, 3), 'k_totale': round(k_tot, 1), 'k_squadra': round(k_team, 1),
                      'logloss_over(modello,media)': lls,
                      'calibrazione': {f'{b_*10}-{b_*10+10}%': (round(mean([p for p, _ in v]) * 100), round(mean([q for _, q in v]) * 100), len(v)) for b_, v in sorted(cal.items()) if len(v) >= 50}}
        print('STATISTICHE', json.dumps(params), json.dumps(out, ensure_ascii=False), flush=True)
    print(f'fatto in {time.time() - t0:.0f}s', flush=True)


if __name__ == '__main__':
    main()
