"""Taratura e verifica dei mercati di squadra su partite vere.

Si allena sulla stagione 2025-26 e si verifica sulla stagione in corso (mai vista
in taratura). Per ogni partita il modello usa SOLO le partite giocate prima.
Uso: python pipeline/backtest_team.py --data data
"""
import argparse, datetime as dt, itertools, json, math, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from sportplus import team as T


def load(root, season):
    folder = os.path.join(root, 'nba', 'games', season)
    out = []
    for fn in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        g = json.load(open(os.path.join(folder, fn)))
        if g.get('home') and len(g.get('teams', {})) == 2 and g['home'] in g['teams']:
            out.append(g)
    out.sort(key=lambda g: (g['date'], g['id']))
    return out


def run_season(games, params, prior=None):
    """Previsioni partita per partita (prima di ogni giornata) e rating finali."""
    r = T.Ratings(params, prior)
    played = {}   # squadra → ultima data giocata
    rows = []
    by_date = {}
    for g in games:
        by_date.setdefault(g['date'], []).append(g)
    for date in sorted(by_date):
        yday = (dt.date.fromisoformat(date) - dt.timedelta(days=1)).isoformat()
        for g in by_date[date]:
            home = g['home']; away = g['teams'][home]['opp']
            n_h = r.t.get(home, {}).get('n', 0); n_a = r.t.get(away, {}).get('n', 0)
            h, a = r.predict(home, away, played.get(home) == yday, played.get(away) == yday)
            rows.append({'id': g['id'], 'date': date, 'mu_m': h - a, 'mu_t': h + a, 'n': min(n_h, n_a),
                         'margin': g['teams'][home]['pts'] - g['teams'][away]['pts'],
                         'total': g['teams'][home]['pts'] + g['teams'][away]['pts'], 'odds': g.get('odds') or {}})
        for g in by_date[date]:
            r.add(g)
            for tid in g['teams']:
                played[tid] = date
    return rows, r


def ll(p, y):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return -(y * math.log(p) + (1 - y) * math.log(1 - p))


def outcomes(rows, P):
    """Per ogni partita e mercato: p modello, p mercato (senza margine), esito (1/0), quote."""
    out = {'ml': [], 'spread': [], 'total': []}
    for x in rows:
        o = x['odds']
        pm = T.p_home_win(x['mu_m'], P['sd_margin'])
        out['ml'].append((pm, T.no_vig(o.get('mlHome'), o.get('mlAway')), 1 if x['margin'] > 0 else 0, o.get('mlHome'), o.get('mlAway'), x['n']))
        if o.get('spreadLine') is not None:
            L = o['spreadLine']
            if x['margin'] + L != 0:
                w, push = T.p_cover(x['mu_m'], L, P['sd_margin'])
                out['spread'].append((w / (1 - push), T.no_vig(o.get('spreadHomeOdds'), o.get('spreadAwayOdds')),
                                      1 if x['margin'] + L > 0 else 0, o.get('spreadHomeOdds'), o.get('spreadAwayOdds'), x['n']))
        if o.get('totalLine') is not None:
            L = o['totalLine']
            if x['total'] != L:
                w, push = T.p_over_total(x['mu_t'], L, P['sd_total'])
                out['total'].append((w / (1 - push), T.no_vig(o.get('overOdds'), o.get('underOdds')),
                                     1 if x['total'] > L else 0, o.get('overOdds'), o.get('underOdds'), x['n']))
    return out


def evaluate(rows, P, min_n=5, label=''):
    rows = [x for x in rows if x['n'] >= min_n]
    res_m = [x['margin'] - x['mu_m'] for x in rows]
    res_t = [x['total'] - x['mu_t'] for x in rows]
    mean = lambda v: sum(v) / len(v) if v else float('nan')
    sd = lambda v: math.sqrt(mean([(a - mean(v)) ** 2 for a in v])) if v else float('nan')
    print(f'\n== {label}: {len(rows)} partite (squadre con almeno {min_n} partite)')
    print(f'scarto: errore medio {mean(res_m):+.2f}, deviazione {sd(res_m):.2f} | totale: errore medio {mean(res_t):+.2f}, deviazione {sd(res_t):.2f}')
    oc = outcomes(rows, P)
    best = {}
    for mk, data in oc.items():
        both = [d for d in data if d[1] is not None]
        if not both:
            print(f'{mk}: nessun prezzo di mercato'); continue
        line = []
        for w in [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0]:
            line.append((w, mean([ll(T.blend(d[0], d[1], w), d[2]) for d in both])))
        bw = min(line, key=lambda t: t[1])
        best[mk] = bw[0]
        print(f'{mk}: {len(both)} con prezzi | log-loss per peso del modello: ' + '  '.join(f'{w:.1f}→{v:.4f}' for w, v in line) + f'  | migliore {bw[0]}')
        # calibrazione della probabilità finale (peso scelto in TEAM_PARAMS)
        w = P['w_' + mk]
        buckets = {}
        for d in both:
            p = T.blend(d[0], d[1], w)
            for p_, y in ((p, d[2]), (1 - p, 1 - d[2])):
                b = min(9, int(p_ * 10))
                buckets.setdefault(b, []).append((p_, y))
        cal = '  '.join(f'{b*10}-{b*10+10}%: prev {mean([a for a, _ in v])*100:.0f} reale {mean([y for _, y in v])*100:.0f} (n {len(v)})'
                        for b, v in sorted(buckets.items()) if len(v) >= 20)
        print(f'   calibrazione (peso {w}): {cal}')
        # giocate ipotetiche: solo dove la nostra probabilità dà valore atteso >= 3% alle quote di chiusura
        bets = []
        for d in both:
            p = T.blend(d[0], d[1], w)
            for p_, y, odd in ((p, d[2], d[3]), (1 - p, 1 - d[2], d[4])):
                if odd and p_ * odd - 1 >= 0.03:
                    bets.append(y * odd - 1)
        if bets:
            print(f'   giocate con valore >= 3%: {len(bets)}, rendimento reale {mean(bets)*100:+.1f}% (alle quote di chiusura)')
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    a = ap.parse_args()
    prev, cur = load(a.data, '2026'), load(a.data, '2027')
    print(f'partite: stagione 2025-26 {len(prev)}, stagione in corso {len(cur)}; con prezzi '
          f'{sum(1 for g in prev if (g.get("odds") or {}).get("spreadLine") is not None)} / '
          f'{sum(1 for g in cur if (g.get("odds") or {}).get("spreadLine") is not None)}')
    # 1) parametri del rating: scelti sull'errore dello scarto nella stagione 2025-26
    grid = []
    for k, decay in itertools.product([4, 8, 12, 20], [1.0, 0.99, 0.98, 0.96]):
        rows, _ = run_season(prev, {'k': k, 'decay': decay, 'hca': 0, 'b2b': 0})
        rows = [x for x in rows if x['n'] >= 5]
        mse = sum((x['margin'] - x['mu_m']) ** 2 for x in rows) / len(rows)
        mse_t = sum((x['total'] - x['mu_t']) ** 2 for x in rows) / len(rows)
        grid.append((mse, mse_t, k, decay))
    grid.sort()
    print('\nrating (stagione 2025-26, senza campo): migliori per errore dello scarto')
    for mse, mse_t, k, d in grid[:6]:
        print(f'  k {k:>2} decay {d:.2f}: scarto rmse {math.sqrt(mse):.2f}, totale rmse {math.sqrt(mse_t):.2f}')
    _, _, k, decay = grid[0]
    # 2) campo e seconda sera: medie dei residui
    rows, _ = run_season(prev, {'k': k, 'decay': decay, 'hca': 0, 'b2b': 0})
    rows = [x for x in rows if x['n'] >= 5]
    hca = sum(x['margin'] - x['mu_m'] for x in rows) / len(rows)
    print(f'\nvantaggio del campo misurato: {hca:+.2f} punti')
    P = dict(T.TEAM_PARAMS, k=k, decay=decay, hca=round(hca, 2))
    rows, end_prev = run_season(prev, P)
    sd_m = math.sqrt(sum((x['margin'] - x['mu_m']) ** 2 for x in rows if x['n'] >= 5) / sum(1 for x in rows if x['n'] >= 5))
    sd_t = math.sqrt(sum((x['total'] - x['mu_t'] - sum(y['total'] - y['mu_t'] for y in rows if y['n'] >= 5) / sum(1 for y in rows if y['n'] >= 5)) ** 2
                         for x in rows if x['n'] >= 5) / sum(1 for x in rows if x['n'] >= 5))
    P.update(sd_margin=round(sd_m, 2), sd_total=round(sd_t, 2))
    best = evaluate(rows, P, label='TARATURA · stagione 2025-26')
    P.update({('w_' + k_): v for k_, v in best.items()})
    # 3) inizio stagione dalla precedente: scelta sulle prime 20 giornate della stagione in corso? No:
    #    si sceglie sulla 2025-26 non essendoci una stagione prima → valori fissi, verificati sotto.
    print('\nPARAMETRI SCELTI:', json.dumps(P))
    # 4) verifica sulla stagione in corso, mai usata per tarare
    rows_cur, _ = run_season(cur, P, prior=end_prev)
    evaluate(rows_cur, P, min_n=0, label='VERIFICA · stagione in corso (tutte, con partenza dalla stagione prima)')
    evaluate(rows_cur, P, min_n=5, label='VERIFICA · stagione in corso (squadre con almeno 5 partite)')


if __name__ == '__main__':
    main()
