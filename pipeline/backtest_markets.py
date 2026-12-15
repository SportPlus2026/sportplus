"""Test sul passato di TUTTI i mercati NBA, anche quelli senza linea DraftKings (passo 2 e 3 del piano).

Per ogni giocatore in rotazione e ogni partita giocata usa SOLO le partite precedenti (anche della stagione prima)
e calcola, come fa l'app:
  - la proiezione (modello v2 per i mercati principali, modello precedente per gli altri);
  - la probabilità dell'Over sulla linea stimata (mezzo punto sotto la proiezione) e sulle linee più basse
    (scala: stimata − 1, − 2, ... fino a 0,5), che servono per le giocate "sicure".
Poi controlla com'è andata. Taratura sulla stagione passata (2026), verifica sulla stagione in corso (2027).

Uso: python pipeline/backtest_markets.py --data DATA_DIR [--out risultati.json]"""
from __future__ import annotations
import argparse, json, math, os, pickle, statistics, sys
sys.path.insert(0, os.path.dirname(__file__))
from sportplus import model as M, model2 as M2
from sportplus.board import estimate_line, APP_MARKETS, Q1
from backtest_lines import load_games, _d

MARKETS = list(APP_MARKETS)
LADDER = 8          # quanti gradini sotto la linea stimata


def cases(games):
    hist, team_games, team_pts, last_date = {}, {}, {}, {}
    out = []
    for g in games:
        odds = g.get('odds') or {}
        tids = list(g['teams'])
        season = g['date'][:4] if g['date'][5:7] < '08' else str(int(g['date'][:4]) + 1)
        if len(tids) == 2:
            for tid in tids:
                home = g.get('home') == tid
                played = {p['id'] for p in g['players'] if p['team'] == tid}
                recent = team_games.get(tid, [])[-10:]
                avgmin = {}
                for _, mins in recent:
                    for pid, mn in mins.items():
                        avgmin[pid] = avgmin.get(pid, 0) + mn / len(recent)
                absent = [pid for pid, mn in avgmin.items() if mn >= 24 and pid not in played]
                sp = odds.get('spreadLine'); total = odds.get('totalLine')
                spread = None if sp is None else (sp if home else -sp)
                implied = None if (spread is None or total is None) else total / 2 - spread / 2
                tp = team_pts.get(tid, [])[-15:]
                b2b = last_date.get(tid) is not None and (_d(g['date']) - _d(last_date[tid])) == 1
                freed = {}
                for a in absent:
                    ar = [r for r in reversed(hist.get(a, [])) if r['team'] == tid][:10]
                    for st in ('pts', 'reb', 'ast', 'tpm', 'stl', 'blk', 'min'):
                        vals = [r.get(st) or 0 for r in ar if (r.get('min') or 0) > 0]
                        if vals:
                            freed[st] = freed.get(st, 0) + sum(vals) / len(vals)
                ctx = {'implied': implied, 'team_avg_pts': (sum(tp) / len(tp)) if len(tp) >= 5 else None,
                       'spread': spread, 'freed': freed}
                for p in g['players']:
                    if p['team'] != tid or not (p.get('min') or 0) > 0:
                        continue
                    past = list(reversed(hist.get(p['id'], [])))
                    pl = [r for r in past if (r.get('min') or 0) > 0]
                    if len(pl) < 8 or sum(r['min'] for r in pl[:10]) / len(pl[:10]) < 10:
                        continue      # come nell'app: solo giocatori in rotazione con abbastanza partite
                    today = M.add_derived(p)
                    for mk in MARKETS:
                        actual = M.market_value(today, mk)
                        if actual is None:
                            continue
                        src = [r for r in past if r.get('q1pts') is not None] if mk in Q1 else past
                        vals = M.series(src, mk)
                        if len(vals) < 8:
                            continue
                        if mk in M2.MARKETS2:
                            v2 = M2.project(src, mk, b2b=b2b, **ctx)
                            if not v2:
                                continue
                            proj, sd, kind = v2['projection'], v2['sd'], 'v2'
                            pr = None
                        else:
                            pr = M.project(src, mk, home=None if mk in Q1 else home, back_to_back=b2b)
                            if not pr:
                                continue
                            proj, sd, kind = pr['projection'], pr['sd'], 'v1'
                        est = estimate_line(proj)
                        rows = []
                        for k in range(LADDER + 1):
                            line = est - k
                            if line < 0.5:
                                break
                            raw = M2.p_line(proj, sd, line)             # curva normale pura
                            if kind == 'v2':
                                app = M2.p_over(line, {'projection': proj, 'sd': sd, 'wm': M2.PARAMS['wm'], 'prior': M2.PARAMS['prior'][mk]}, None)
                            else:
                                app = M.p_over_model(vals, line, proj, pr['base'], sd)
                            hit20 = M.hit_rate(vals, line, 20)
                            rows.append((k, line, round(raw, 4), round(app, 4), round(hit20, 3), actual > line))
                        out.append((season, g['date'], g['id'], p['id'], mk, round(proj, 2), rows, round(sum(r['min'] for r in pl[:10]) / len(pl[:10]), 1)))
        for tid in tids:
            team_games.setdefault(tid, []).append((g['date'], {p['id']: p.get('min') or 0 for p in g['players'] if p['team'] == tid}))
            team_pts.setdefault(tid, []).append(g['teams'][tid].get('pts') or 0)
            last_date[tid] = g['date']
        for p in g['players']:
            r = dict(p); r['date'] = g['date']; r['home'] = g.get('home') == p['team']
            hist.setdefault(p['id'], []).append(r)
    return out


# ── calibrazione (Platt: p_vera = sigmoide(a + b·logit(p) + c·gradino)) ─────────────

def logit(p):
    p = min(0.995, max(0.005, p))
    return math.log(p / (1 - p))


def sig(x):
    return 1 / (1 + math.exp(-x))


def fit_platt(xs, ys, iters=300):
    """Regressione logistica con 2 variabili (logit della curva e quota delle ultime 20), discesa di Newton."""
    a, b, c = 0.0, 1.0, 0.0
    for _ in range(iters):
        g = [0.0, 0.0, 0.0]; H = [[0.0] * 3 for _ in range(3)]
        for (x1, x2), y in zip(xs, ys):
            p = sig(a + b * x1 + c * x2)
            f = (1, x1, x2); w = p * (1 - p)
            for i in range(3):
                g[i] += (p - y) * f[i]
                for j in range(3):
                    H[i][j] += w * f[i] * f[j]
        for i in range(3):
            H[i][i] += 1e-6
        d = _solve3(H, g)
        a, b, c = a - d[0], b - d[1], c - d[2]
        if max(abs(v) for v in d) < 1e-7:
            break
    return a, b, c


def _solve3(A, v):
    import copy
    A = copy.deepcopy(A); v = list(v)
    for i in range(3):
        piv = max(range(i, 3), key=lambda r: abs(A[r][i]))
        A[i], A[piv] = A[piv], A[i]; v[i], v[piv] = v[piv], v[i]
        for r in range(i + 1, 3):
            f = A[r][i] / A[i][i]
            for c in range(i, 3):
                A[r][c] -= f * A[i][c]
            v[r] -= f * v[i]
    x = [0.0] * 3
    for i in (2, 1, 0):
        x[i] = (v[i] - sum(A[i][c] * x[c] for c in range(i + 1, 3))) / A[i][i]
    return x


def feats(raw, hit20):
    return (logit(raw), logit(0.05 + 0.9 * hit20))


def ll(ps, ys):
    return statistics.mean(-math.log(min(0.999, max(0.001, p if y else 1 - p))) for p, y in zip(ps, ys))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--out', default='')
    ap.add_argument('--cache', default='')
    ap.add_argument('--full', action='store_true', help='taratura per la produzione su tutti i casi (stampa CAL)')
    a = ap.parse_args()
    if a.cache and os.path.exists(a.cache):
        cs = pickle.load(open(a.cache, 'rb'))
    else:
        cs = cases(load_games(a.data))
        if a.cache:
            pickle.dump(cs, open(a.cache, 'wb'))
    seasons = sorted({c[0] for c in cs})
    if a.full:
        cal = {}
        for mk in MARKETS:
            tr = [r for c in cs if c[4] == mk for r in c[6]]
            tr = tr[::max(1, len(tr) // 80000)]
            cal[mk] = [round(x, 4) for x in fit_platt([feats(r[2], r[4]) for r in tr], [r[5] for r in tr])]
        print('CAL =', json.dumps(cal))
        return
    test_season = seasons[-1]
    print(f'casi (giocatore × partita × mercato): {len(cs)} · stagioni {seasons} · verifica su {test_season}')
    results = {'markets': {}}

    print('\n── 1) LINEA STIMATA (quella che l\'app mostra senza DraftKings) — stagione in verifica ──')
    print('mercato   casi  Over reale | app p≥0,65: giocate  promesso  vinte | prob. media app')
    for mk in MARKETS:
        rows = [(c, c[6][0]) for c in cs if c[4] == mk and c[0] == test_season and c[6]]
        if not rows:
            continue
        over = statistics.mean(r[5] for _, r in rows)
        sel = [r for _, r in rows if r[3] >= 0.65]
        pr = statistics.mean(r[3] for r in sel) if sel else 0
        won = statistics.mean(r[5] for r in sel) if sel else 0
        print(f'{mk:6s} {len(rows):7d}   {over:.3f}    | {len(sel):6d}   {pr:.3f}   {won:.3f} | {statistics.mean(r[3] for _, r in rows):.3f}')
        results['markets'].setdefault(mk, {})['stimata'] = {'n': len(rows), 'over': over, 'n65': len(sel), 'promesso65': pr, 'vinte65': won}

    print('\n── 2) CALIBRAZIONE per mercato (tarata sul 2026, verificata sul 2027, tutte le linee della scala) ──')
    print('mercato  casi verifica | log-loss app → calibrato | fasce calibrate (prevista → reale, n)')
    cal = {}
    for mk in MARKETS:
        tr = [(r, c) for c in cs if c[4] == mk and c[0] != test_season for r in c[6]]
        te = [(r, c) for c in cs if c[4] == mk and c[0] == test_season for r in c[6]]
        if len(tr) < 2000 or len(te) < 500:
            print(f'{mk:6s} troppo pochi casi (taratura {len(tr)}, verifica {len(te)})')
            continue
        step = max(1, len(tr) // 60000)           # basta un campione per la taratura
        tr = tr[::step]
        abc = fit_platt([feats(r[2], r[4]) for r, _ in tr], [r[5] for r, _ in tr])
        cal[mk] = abc
        pc = [sig(abc[0] + abc[1] * feats(r[2], r[4])[0] + abc[2] * feats(r[2], r[4])[1]) for r, _ in te]
        ys = [r[5] for r, _ in te]
        bands = []
        for lo, hi in ((0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.85), (0.85, 0.9), (0.9, 1.0)):
            s = [(p, y) for p, y in zip(pc, ys) if lo <= p < hi]
            if len(s) >= 30:
                bands.append(f'{lo:.2f}-{hi:.2f}: {statistics.mean(p for p, _ in s):.3f}→{statistics.mean(y for _, y in s):.3f} ({len(s)})')
        print(f'{mk:6s} {len(te):7d}     | {ll([r[3] for r, _ in te], ys):.4f} → {ll(pc, ys):.4f} | ' + ' · '.join(bands))
        results['markets'].setdefault(mk, {})['cal'] = {'abc': abc, 'll_app': ll([r[3] for r, _ in te], ys), 'll_cal': ll(pc, ys)}

    print('\n── 3) GIOCATE SICURE (verifica 2027): linee della scala con probabilità calibrata alta ──')
    days = len({c[1] for c in cs if c[0] == test_season})
    for thr in (0.80, 0.85, 0.90):
        print(f'\n soglia {thr:.2f} (giorni di verifica: {days})')
        tot_n = tot_w = 0
        for mk in MARKETS:
            if mk not in cal:
                continue
            abc = cal[mk]
            best = {}      # una sola linea per giocatore-partita: la più alta che supera la soglia
            for c in cs:
                if c[4] != mk or c[0] != test_season:
                    continue
                for r in c[6]:          # dalla più alta alla più bassa
                    f = feats(r[2], r[4])
                    p = sig(abc[0] + abc[1] * f[0] + abc[2] * f[1])
                    if p >= thr:
                        best[(c[2], c[3])] = (p, r[5], r[1])
                        break
            if len(best) < 30:
                continue
            ps = [v[0] for v in best.values()]; ys = [v[1] for v in best.values()]
            tot_n += len(ys); tot_w += sum(ys)
            print(f'   {mk:6s} {len(ys):6d} giocate ({len(ys) / days:5.1f}/giorno) · promesso {statistics.mean(ps):.3f} · vinte {statistics.mean(ys):.3f}'
                  f' · quota minima {1 / statistics.mean(ys):.2f}')
            results['markets'][mk].setdefault('sicure', {})[str(thr)] = {'n': len(ys), 'p': statistics.mean(ps), 'w': statistics.mean(ys)}
        if tot_n:
            print(f'   TOTALE {tot_n} · vinte {tot_w / tot_n:.3f}')
    results['cal'] = cal
    if a.out:
        json.dump(results, open(a.out, 'w'), indent=1)


if __name__ == '__main__':
    main()
