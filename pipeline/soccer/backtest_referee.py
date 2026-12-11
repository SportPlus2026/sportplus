"""L'arbitro migliora la previsione di falli e cartellini? Test sul passato.

Per ogni partita della stagione scorsa con arbitro noto (football-data, in archivio soccer/referees/), il
modello di squadra (stats_model, stimato ogni settimana solo sul passato) dà falli e gialli attesi. Poi si
corregge con il "fattore arbitro": quanto quell'arbitro, nelle partite PRECEDENTI, ha fischiato più o meno
di quanto il modello si aspettava (con partite fittizie a 1 per chi ne ha poche).
Si confrontano log-loss sulle linee comuni con e senza correzione: taratura sulla prima metà, verifica sulla seconda.
Uso: python pipeline/soccer/backtest_referee.py --data DATA_DIR"""
import argparse, json, math, os, sys
from collections import defaultdict
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from soccer import stats_model as ST, referees as RF
from soccer.backtest import load, is_cup
from soccer.backtest_stats import predict, COMMON, MIN_HISTORY

STATS = ('yc', 'fo')
CODES = {v: k for k, v in RF.COMPS.items()}


def ll(p, y):
    p = min(max(p, 1e-9), 1 - 1e-9)
    return -math.log(p if y else 1 - p)


def rows_with_referee(root):
    data = {lg: ms for lg, ms in load(root).items() if not is_cup(lg)}
    out = []
    for fn in sorted(os.listdir(os.path.join(root, 'soccer', 'referees'))):
        code = fn.split('_')[1]
        lg = CODES.get(code)
        if not lg or lg not in data:
            continue
        fds = [f for f in json.load(open(os.path.join(root, 'soccer', 'referees', fn))) if f.get('status') == 'FINISHED' and RF.referee_of(f)]
        rows = predict(data[lg], ST.STAT_PARAMS)
        by_day = defaultdict(list)
        for m, pred, base in rows:
            by_day[m['date'][:10]].append((m, pred))
        for f in fds:
            d = f['utcDate'][:10]
            cands = by_day.get(d, [])
            m = RF.match_fd_reverse(f, [c[0] for c in cands])
            if not m:
                continue
            pred = next(p for mm, p in cands if mm is m)
            if not all(s in pred and m['stats']['home'].get(s) is not None and m['stats']['away'].get(s) is not None for s in STATS):
                continue
            out.append({'date': m['date'], 'lg': lg, 'ref': str(RF.referee_of(f)['id']),
                        'mu': {s: pred[s][0] + pred[s][1] for s in STATS},
                        'y': {s: m['stats']['home'][s] + m['stats']['away'][s] for s in STATS}})
    return sorted(out, key=lambda r: r['date'])


def evaluate(rows, k_ref, q, start=None):
    """Log-loss media sulle linee comuni, con fattore arbitro (k_ref partite fittizie, potenza q). k_ref=None: senza."""
    acc = defaultdict(lambda: {s: [0.0, 0.0] for s in STATS})        # arbitro → statistica → [reale, atteso]
    res = {s: [] for s in STATS}
    for r in rows:
        a = acc[r['ref']]
        for s in STATS:
            mu = r['mu'][s]
            if k_ref is not None:
                real, exp = a[s]
                # fattore con k partite fittizie "nella media": (reale + k·mu) / (atteso + k·mu)
                f = (real + k_ref * mu) / (exp + k_ref * mu)
                mu = mu * f ** q
            if start is None or r['date'] >= start:
                for L in COMMON[s]:
                    res[s].append(ll(ST.p_over(mu, L, 1e9)[0], r['y'][s] > L))
        for s in STATS:
            a[s][0] += r['y'][s]; a[s][1] += r['mu'][s]
    return {s: sum(v) / len(v) for s, v in res.items() if v}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--data', required=True); a = ap.parse_args()
    rows = rows_with_referee(a.data)
    refs = len({r['ref'] for r in rows})
    cut = rows[len(rows) // 2]['date']
    print(f'partite con arbitro e statistiche: {len(rows)} ({refs} arbitri); verifica dal {cut[:10]}')
    base = evaluate(rows, None, 1.0, cut)
    print('senza arbitro       ', {s: round(v, 4) for s, v in base.items()})
    best = None
    for k in (2, 5, 10, 20, 40):
        for q in (0.5, 0.75, 1.0):
            tr = evaluate([r for r in rows if r['date'] < cut], k, q)
            score = sum(tr.values())
            if best is None or score < best[0]:
                best = (score, k, q)
    _, k, q = best
    te = evaluate(rows, k, q, cut)
    print(f'con arbitro (k={k}, q={q})', {s: round(v, 4) for s, v in te.items()})
    print('miglioramento %', {s: round((base[s] - te[s]) / base[s] * 100, 2) for s in STATS})
    print('PARAMETRI', json.dumps({'k': k, 'q': q}))


if __name__ == '__main__':
    main()
