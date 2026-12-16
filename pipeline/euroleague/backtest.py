"""Eurolega: test sul passato di tutti i mercati (come pipeline/backtest_markets.py per l'NBA).

Per ogni giocatore in rotazione e ogni partita giocata, solo con le partite precedenti (anche delle stagioni prima):
proiezione (stesso modello dell'app), probabilità sulla linea stimata e sulle linee più basse (scala), esito vero.
Taratura su tutte le stagioni tranne la seconda metà di quella in corso; verifica su quella.

Uso: python pipeline/euroleague/backtest.py --data DATA [--full] [--cache file]"""
from __future__ import annotations
import argparse, glob, json, os, pickle, statistics, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from sportplus import model as M, model2 as M2
from sportplus.board import estimate_line, APP_MARKETS, Q1
from backtest_markets import fit_platt, feats, sig, ll

MARKETS = [m for m in APP_MARKETS if m not in Q1]
LADDER = 8


def load(data):
    gs = [json.load(open(f)) for f in glob.glob(os.path.join(data, 'euroleague', 'games', '*', '*.json'))]
    return sorted(gs, key=lambda g: (g['utc'], g['id']))


def cases(games):
    hist, last = {}, {}
    out = []
    for g in games:
        season = g['id'].split('_')[0]
        for tid in g['teams']:
            b2b = last.get(tid) is not None and g['date'] != last[tid] and (
                __import__('datetime').date.fromisoformat(g['date']) - __import__('datetime').date.fromisoformat(last[tid])).days == 1
            home = g['home'] == tid
            for p in g['players']:
                if p['team'] != tid:
                    continue
                past = list(reversed(hist.get(p['id'], [])))
                pl = [r for r in past if (r.get('min') or 0) > 0]
                if len(pl) < 8 or sum(r['min'] for r in pl[:10]) / len(pl[:10]) < 10:
                    continue
                today = M.add_derived(p)
                avgmin = sum(r['min'] for r in pl[:10]) / len(pl[:10])
                for mk in MARKETS:
                    actual = M.market_value(today, mk)
                    vals = M.series(past, mk)
                    if actual is None or len(vals) < 8:
                        continue
                    pr = M.project(past, mk, home=home, back_to_back=b2b)
                    if not pr:
                        continue
                    est = estimate_line(pr['projection'])
                    rows = []
                    for k in range(LADDER + 1):
                        line = est - k
                        if line < 0.5:
                            break
                        raw = M2.p_line(pr['projection'], pr['sd'], line)
                        app = M.p_over_model(vals, line, pr['projection'], pr['base'], pr['sd'])
                        rows.append((k, line, round(raw, 4), round(app, 4), round(M.hit_rate(vals, line, 20), 3), actual > line))
                    out.append((season, g['date'], g['id'], p['id'], mk, round(pr['projection'], 2), rows, round(avgmin, 1)))
        for tid in g['teams']:
            last[tid] = g['date']
        for p in g['players']:
            r = dict(p); r['date'] = g['date']; r['home'] = g['home'] == p['team']
            hist.setdefault(p['id'], []).append(r)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--cache', default='')
    ap.add_argument('--full', action='store_true')
    a = ap.parse_args()
    if a.cache and os.path.exists(a.cache):
        cs = pickle.load(open(a.cache, 'rb'))
    else:
        cs = cases(load(a.data))
        if a.cache:
            pickle.dump(cs, open(a.cache, 'wb'))
    seasons = sorted({c[0] for c in cs})
    cur = seasons[-1]
    dates = sorted({c[1] for c in cs if c[0] == cur})
    cut = dates[len(dates) // 2]
    test = lambda c: c[0] == cur and c[1] >= cut
    print(f'casi: {len(cs)} · stagioni {seasons} · verifica: {cur} dal {cut} ({sum(1 for c in cs if test(c))} casi)')
    if a.full:
        cal = {}
        for mk in MARKETS:
            tr = [r for c in cs if c[4] == mk for r in c[6]]
            tr = tr[::max(1, len(tr) // 80000)]
            if len(tr) >= 2000:
                cal[mk] = [round(x, 4) for x in fit_platt([feats(r[2], r[4]) for r in tr], [r[5] for r in tr])]
        print('CAL =', json.dumps(cal))
        return

    print('\n── 1) LINEA STIMATA, verifica ──\nmercato   casi  Over reale | prob. media app')
    for mk in MARKETS:
        rows = [c[6][0] for c in cs if c[4] == mk and test(c) and c[6]]
        if rows:
            print(f'{mk:6s} {len(rows):6d}   {statistics.mean(r[5] for r in rows):.3f}    | {statistics.mean(r[3] for r in rows):.3f}')

    print('\n── 2) CALIBRAZIONE per mercato (taratura prima, verifica dopo) ──')
    cal = {}
    for mk in MARKETS:
        tr = [r for c in cs if c[4] == mk and not test(c) for r in c[6]]
        te = [r for c in cs if c[4] == mk and test(c) for r in c[6]]
        if len(tr) < 2000 or len(te) < 300:
            print(f'{mk:6s} pochi casi ({len(tr)}, {len(te)})'); continue
        tr = tr[::max(1, len(tr) // 60000)]
        abc = fit_platt([feats(r[2], r[4]) for r in tr], [r[5] for r in tr])
        cal[mk] = abc
        pc = [sig(abc[0] + abc[1] * feats(r[2], r[4])[0] + abc[2] * feats(r[2], r[4])[1]) for r in te]
        ys = [r[5] for r in te]
        bands = []
        for lo, hi in ((0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.85), (0.85, 0.9), (0.9, 0.95), (0.95, 1.0)):
            s = [(p, y) for p, y in zip(pc, ys) if lo <= p < hi]
            if len(s) >= 30:
                bands.append(f'{lo:.2f}: {statistics.mean(p for p, _ in s):.3f}→{statistics.mean(y for _, y in s):.3f} ({len(s)})')
        print(f'{mk:6s} {len(te):6d} | log-loss {ll([r[3] for r in te], ys):.4f} → {ll(pc, ys):.4f} | ' + ' · '.join(bands))

    print('\n── 3) SICURE (verifica): una per giocatore-partita, la linea più alta tra 90% e 95% ──')
    SM = M2.SAFE_MARKETS
    days = len({c[1] for c in cs if test(c)})
    for minm in (0, 18, 20, 22, 24):
        by = {}
        for c in cs:
            if c[4] not in SM or c[4] not in cal or not test(c) or c[7] < minm:
                continue
            a_, b_, c_ = cal[c[4]]
            for r in c[6]:
                f = feats(r[2], r[4]); p = sig(a_ + b_ * f[0] + c_ * f[1])
                if p >= 0.90:
                    if p <= 0.95:
                        by.setdefault((c[1], c[3]), []).append((p, r[5], c[4], r[1]))
                    break
        day = {}
        for (d, _), xs in by.items():
            day.setdefault(d, []).append(min(xs))
        sel = [x for d, xs in day.items() for x in sorted(xs)[:10]]
        if sel:
            print(f'  minuti ≥ {minm:2d}: {len(sel)} giocate ({len(sel) / days:.1f}/giorno di partite) · promesso {statistics.mean(x[0] for x in sel):.3f} · vinte {statistics.mean(x[1] for x in sel):.3f}')


if __name__ == '__main__':
    main()
