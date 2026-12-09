"""Verifica del tennis sulle partite passate (in ordine di tempo: ogni previsione usa solo il prima).

Uso: python pipeline/tennis/backtest.py --data data [--grid] [--from 2024-07-01]
- Vincitore: log loss, Brier e precisione dell'Elo per superficie contro Elo generale e 50/50.
- Giochi, set, handicap: calibrazione (previsto contro accaduto) sulle partite regolari.
"""
from __future__ import annotations
import argparse, collections, itertools, json, math, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from tennis import parse as TP, model as TM
from tennis.surfaces import surface

LL = lambda p, y: -math.log(max(1e-9, p if y else 1 - p))


def load(root):
    ms, tours = {}, json.load(open(os.path.join(root, 'tennis', 'tournaments.json')))
    d = os.path.join(root, 'tennis', 'matches')
    for f in sorted(os.listdir(d)):
        ms.update(json.load(open(os.path.join(d, f))))
    out = []
    for m in ms.values():
        if not TP.is_valid_result(m) or not m.get('d'):
            continue
        t = tours.get(m['t'], {})
        if 'next gen' in t.get('name', '').lower():
            continue   # formato speciale (set ai 4 giochi)
        m['surf'] = surface(t.get('name'), t.get('venue'))
        m['bo'] = TP.best_of(m)
        out.append(m)
    out.sort(key=lambda m: (m['d'], m['id']))
    return out


def run_elo(matches, params, start):
    """Previsioni (p di vittoria del giocatore 1) per le partite da `start` in poi."""
    elo = TM.Elo(params)
    rows = []
    for m in matches:
        a, b, g = m['a']['id'], m['b']['id'], m['g']
        ka, kb = g + a, g + b
        if m['d'] >= start:
            rows.append((m, elo.prob(ka, kb, m['surf']), elo.played(ka), elo.played(kb)))
        ga, gb = sum(x[0] for x in m['s']), sum(x[1] for x in m['s'])
        elo.update(ka, kb, m['surf'], m['w'] == 1, ga / (ga + gb) if ga + gb else None)
    return rows


def score(rows, f=lambda p, *_: p):
    n = len(rows)
    ll = sum(LL(f(p, na, nb), m['w'] == 1) for m, p, na, nb in rows) / n
    br = sum((f(p, na, nb) - (m['w'] == 1)) ** 2 for m, p, na, nb in rows) / n
    acc = sum((f(p, na, nb) > 0.5) == (m['w'] == 1) for m, p, na, nb in rows) / n
    return {'n': n, 'logloss': round(ll, 4), 'brier': round(br, 4), 'acc': round(acc, 4)}


def calib(pairs, bins=10):
    b = collections.defaultdict(lambda: [0, 0.0, 0])
    for p, y in pairs:
        k = min(int(p * bins), bins - 1)
        b[k][0] += 1; b[k][1] += p; b[k][2] += y
    return [(f'{k / bins:.1f}', v[0], round(v[1] / v[0], 3), round(v[2] / v[0], 3)) for k, v in sorted(b.items())]


def fit_s0(rows, base_for, sigmas=(0.0, 0.02, 0.04, 0.06, 0.08, 0.10, 0.12), s0s=None):
    """(s0, sigma) per (circuito, superficie): i valori che prevedono meglio giochi totali, handicap e set
    (log loss sulle partite del periodo di prova, al meglio dei 3)."""
    s0s = s0s or [round(0.52 + 0.01 * i, 2) for i in range(19)]   # 0.52 … 0.70
    groups = collections.defaultdict(list)
    for m, p, *_ in rows:
        if TP.is_standard(m) and m['bo'] == 3:
            groups[(m['g'], m['surf'])].append((p, m))
    out = {}
    for key, xs in sorted(groups.items()):
        sample = xs[::max(1, len(xs) // 1200)]
        best = None
        for s0 in s0s:
            base = base_for(s0)
            for sg in sigmas:
                T = base.with_sigma(sg)
                ll = 0.0
                for p, m in sample:
                    mk = T.markets(p)
                    n = sum(x[0] + x[1] for x in m['s']); d = sum(x[0] - x[1] for x in m['s'])
                    for L in (19.5, 20.5, 21.5, 22.5, 23.5):
                        ll += LL(mk['total'][str(L).replace('.', '_')], n > L)
                    for H in (2.5, 3.5, 4.5):
                        ll += LL(mk['hcp']['m' + str(H).replace('.', '_')], d > H)
                    k = f'{TP.sets_won(m)[0]}-{TP.sets_won(m)[1]}'
                    ll -= math.log(max(1e-9, mk['sets'].get(k, 0)))
                ll /= len(sample)
                if best is None or ll < best[0]:
                    best = (ll, s0, sg)
        out[key] = (best[1], best[2])
        print(f'  {key}: s0 {best[1]}  sigma {best[2]}  (log loss {best[0]:.4f}, {len(xs)} partite)', flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--grid', action='store_true')
    ap.add_argument('--tune-from', default='2023-01-01')
    ap.add_argument('--test-from', default='2024-07-01')
    a = ap.parse_args()
    t0 = time.time()
    ms = load(a.data)
    print(f'partite regolari {len(ms)} ({ms[0]["d"][:10]} → {ms[-1]["d"][:10]})', collections.Counter(m['surf'] for m in ms), flush=True)

    # 1) parametri dell'Elo scelti sul periodo di prova, poi verificati sul periodo di test
    params = dict(TM.ELO)
    if a.grid:
        best = None
        for k, sh, bl, mov in itertools.product([60, 100, 150], [0.1, 0.2, 0.3], [0.6, 0.7, 0.8], [0.0, 0.3, 0.6]):
            pr = {'k': k, 'offset': 5, 'shape': sh, 'blend': bl, 'mov': mov}
            rows = [r for r in run_elo(ms, pr, a.tune_from) if r[0]['d'] < a.test_from]
            s = score(rows)
            if best is None or s['logloss'] < best[0]['logloss']:
                best = (s, pr)
            print('  griglia', pr, s, flush=True)
        params.update(best[1])
        print('migliore', best, flush=True)
    rows = run_elo(ms, params, a.test_from)
    print('TEST vincitore, Elo per superficie', params, score(rows), flush=True)
    print('   Elo generale', score(run_elo(ms, {**params, 'blend': 1.0}, a.test_from)))
    print('   50/50', score(rows, lambda p, *_: 0.5))
    for lo, hi in ((0, 5), (5, 20), (20, 10 ** 6)):
        sub = [r for r in rows if lo <= min(r[2], r[3]) < hi]
        if sub:
            print(f'   con partite giocate {lo}-{hi}:', score(sub))
    print('   calibrazione', calib([(p, m['w'] == 1) for m, p, *_ in rows]))
    for g in 'MW':
        print(f'   {g}', score([r for r in rows if r[0]['g'] == g]))

    # 2) modello punto per punto: s0 sul periodo di prova, verifica sul test
    bases = {}
    base_for = lambda s0: bases.setdefault(s0, TM.Table(s0, 3))
    tune = [r for r in run_elo(ms, params, a.tune_from) if r[0]['d'] < a.test_from]
    fit = fit_s0(tune, base_for)
    # al meglio dei 5 (uomini, Slam): stessa s0, sigma propria
    sig5, best5 = 0.06, None
    tune5 = [(p, m) for m, p, *_ in tune if TP.is_standard(m) and m['bo'] == 5]
    for sg in (0.0, 0.02, 0.03, 0.04, 0.05, 0.06):
        ll = 0.0
        for key in {(m['g'], m['surf']) for _, m in tune5}:
            T = base_for(fit[key][0]).with_sigma(sg, 5)
            for p, m in [x for x in tune5 if (x[1]['g'], x[1]['surf']) == key]:
                mk = T.markets(p); n = sum(x[0] + x[1] for x in m['s']); d = sum(x[0] - x[1] for x in m['s'])
                for L in (35.5, 37.5, 39.5):
                    ll += LL(mk['total'][str(L).replace('.', '_')], n > L)
                for H in (3.5, 5.5):
                    ll += LL(mk['hcp']['m' + str(H).replace('.', '_')], d > H)
        ll /= max(1, len(tune5))
        print(f'  al meglio dei 5, sigma {sg}: log loss {ll:.4f}  ({len(tune5)} partite)', flush=True)
        if best5 is None or ll < best5:
            best5, sig5 = ll, sg
    tabs = {}
    def tables_for(key, bo):
        s0_, sg = fit.get(key, (0.6, 0.06))
        if bo == 5:
            sg = sig5
        if (key, bo) not in tabs:
            tabs[(key, bo)] = base_for(s0_).with_sigma(sg, bo)
        return tabs[(key, bo)]
    out = collections.defaultdict(list)
    sets_ll, sets_base = [], []
    freq = collections.Counter(f"{TP.sets_won(m)[0]}-{TP.sets_won(m)[1]}" for m, *_ in tune if TP.is_standard(m) and m['bo'] == 3)
    tot = sum(freq.values())
    for m, p, *_ in rows:
        if not TP.is_standard(m):
            continue
        T = tables_for((m['g'], m['surf']), m['bo'])
        mk = T.markets(p)
        n = sum(x[0] + x[1] for x in m['s']); d = sum(x[0] - x[1] for x in m['s'])
        for L in TM.GAME_LINES[m['bo']]:
            out[f'totale {m["bo"]} o{L}'].append((mk['total'][str(L).replace('.', '_')], n > L))
        for H in TM.HANDICAPS:
            out[f'handicap −{H}'].append((mk['hcp']['m' + str(H).replace('.', '_')], d > H))
        out['primo set'].append((mk['set1'], m['s'][0][0] > m['s'][0][1]))
        out['tie-break sì'].append((mk['tb'], any(x[0] + x[1] == 13 for x in m['s'])))
        k = f'{TP.sets_won(m)[0]}-{TP.sets_won(m)[1]}'
        if m['bo'] == 3:
            sets_ll.append(-math.log(max(1e-9, mk['sets'].get(k, 0))))
            sets_base.append(-math.log(freq[k] / tot))
        out['vince'].append((mk['win'], m['w'] == 1))
    print('TEST mercati (previsto medio / accaduto):')
    for k, v in out.items():
        n = len(v); pm = sum(p for p, _ in v) / n; ym = sum(y for _, y in v) / n
        ll = sum(LL(p, y) for p, y in v) / n
        base = sum(LL(ym, y) for _, y in v) / n
        print(f'  {k:18s} n {n:6d}  previsto {pm:.3f}  accaduto {ym:.3f}  logloss {ll:.4f}  (solo frequenza {base:.4f})', flush=True)
    for k in ('totale 3 o21.5', 'totale 3 o22.5', 'handicap −3.5', 'primo set', 'tie-break sì'):
        print('  calibrazione', k, calib(out[k]))
    print(f'  esatto dei set (al meglio dei 3): logloss {sum(sets_ll) / len(sets_ll):.4f}  (solo frequenza {sum(sets_base) / len(sets_base):.4f})')
    print(json.dumps({'elo': params, 'points': {f'{g}_{s}': v for (g, s), v in fit.items()}, 'sigma5': sig5}))
    print(f'fatto in {time.time() - t0:.0f}s')


if __name__ == '__main__':
    main()
