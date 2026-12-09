"""Verifica del modello dei gol sulle partite passate (campionati, non coppe).

Per ogni giornata: il modello si stima SOLO sulle partite giocate prima, poi prevede
quelle del giorno. Si confronta con i risultati veri e con le quote di chiusura
(dove ci sono). Uso: python pipeline/soccer/backtest.py --data data [--grid]
"""
import argparse, json, math, os, sys, time
from collections import defaultdict
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from soccer import model as SM
from soccer.leagues import LEAGUES

CUPS = ('cup', 'coppa', 'copa', 'fa', 'pokal', 'coupe', 'taca', 'uefa', 'fifa', 'conmebol', 'concacaf', 'afc', 'caf', 'league_cup')
MIN_HISTORY = 80


def is_cup(lg):
    return any(w in lg.split('.', 1)[1] if '.' in lg else False for w in CUPS) or lg.startswith(('uefa', 'fifa', 'conmebol', 'concacaf', 'afc', 'caf'))


def load(root):
    base = os.path.join(root, 'soccer', 'matches')
    out = {}
    for lg in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        ms = []
        for fn in os.listdir(os.path.join(base, lg)):
            ms += list(json.load(open(os.path.join(base, lg, fn))).values())
        from soccer.parse import clean
        ms = [clean(m) for m in ms if m.get('score') and m.get('date')]
        ms.sort(key=lambda m: (m['date'], m['id']))
        out[lg] = ms
    return out


def predict_league(ms, params):
    # una stima a settimana (lunedì), con solo le partite giocate prima: abbastanza fine e molto più rapido
    from datetime import date as _d
    rows = []
    by_day = defaultdict(list)
    for m in ms:
        y, mo, dd = map(int, m['date'][:10].split('-'))
        wk = _d(y, mo, dd).isocalendar()
        by_day[f'{wk[0]}-{wk[1]:02d}'].append(m)
    days = sorted(by_day)
    seen = 0
    r = SM.GoalRatings(params)
    for d in days:
        if seen >= MIN_HISTORY:
            first = min(m['date'] for m in by_day[d])
            r.fit(ms, first[:10] + 'T00:00Z')
            for m in by_day[d]:
                pr = SM.match_probs(r, m['home']['id'], m['away']['id'], m.get('neutral'))
                rows.append((m, pr, min(r.n.get(m['home']['id'], 0), r.n.get(m['away']['id'], 0))))
        seen += len(by_day[d])
    return rows


def ll(p, y):
    p = min(max(p, 1e-9), 1 - 1e-9)
    return -math.log(p if y else 1 - p)


def evaluate(rows, label, weights=(0, 0.2, 0.35, 0.5, 0.7, 1.0)):
    mean = lambda v: sum(v) / len(v) if v else float('nan')
    out = {'n': len(rows)}
    # 1X2
    l_model = []; l_mkt = {w: [] for w in weights}; l_unif = []
    o25 = []; o25m = {w: [] for w in weights}; gg = []
    cal = defaultdict(list)
    bets = []
    for m, pr, _ in rows:
        h, a = m['score']
        res = 0 if h > a else 1 if h == a else 2
        p = (pr['ft']['1'], pr['ft']['X'], pr['ft']['2'])
        l_model.append(-math.log(max(p[res], 1e-9))); l_unif.append(math.log(3))
        for k, pk in zip(('1', 'X', '2'), p):
            cal[min(9, int(pk * 10))].append((pk, (k == '1' and res == 0) or (k == 'X' and res == 1) or (k == '2' and res == 2)))
        o = m.get('odds') or {}
        nv = SM.no_vig3(o.get('home'), o.get('draw'), o.get('away'))
        if nv:
            for w in weights:
                q = [w * a_ + (1 - w) * b_ for a_, b_ in zip(p, nv)]
                l_mkt[w].append(-math.log(max(q[res], 1e-9)))
        y25 = h + a > 2.5
        o25.append(ll(pr['ft']['o2.5'], y25)); gg.append(ll(pr['ft']['gg'], h > 0 and a > 0))
        if o.get('totalLine') == 2.5:
            pm = SM.no_vig2(o.get('over'), o.get('under'))
            if pm:
                for w in weights:
                    o25m[w].append(ll(w * pr['ft']['o2.5'] + (1 - w) * pm, y25))
    out['logloss_1x2_model'] = round(mean(l_model), 4); out['logloss_1x2_uniform'] = round(mean(l_unif), 4)
    out['logloss_o25_model'] = round(mean(o25), 4); out['logloss_gg_model'] = round(mean(gg), 4)
    out['with_odds_1x2'] = len(l_mkt[0]); out['with_odds_o25'] = len(o25m[0])
    if l_mkt[0]:
        out['1x2_weight_vs_logloss'] = {w: round(mean(v), 4) for w, v in l_mkt.items()}
    if o25m[0]:
        out['o25_weight_vs_logloss'] = {w: round(mean(v), 4) for w, v in o25m.items()}
    out['calibration_1x2'] = {f'{b*10}-{b*10+10}%': (round(mean([p for p, _ in v]) * 100), round(mean([y for _, y in v]) * 100), len(v))
                              for b, v in sorted(cal.items()) if len(v) >= 30}
    print(label, json.dumps(out, ensure_ascii=False), flush=True)
    return out


def secondary(rows, label):
    """Mercati che il riferimento non quota: modello da solo contro gol attesi ricavati dalle quote."""
    mean = lambda v: sum(v) / len(v) if v else float('nan')
    keys = {'gg': lambda m: m['score'][0] > 0 and m['score'][1] > 0,
            'h_o0.5': lambda m: m['score'][0] > 0.5, 'a_o0.5': lambda m: m['score'][1] > 0.5,
            'h_o1.5': lambda m: m['score'][0] > 1.5, 'a_o1.5': lambda m: m['score'][1] > 1.5,
            'o1.5': lambda m: sum(m['score']) > 1.5, 'o3.5': lambda m: sum(m['score']) > 3.5}
    ht = {'ht_o0.5': lambda m: sum(m['ht']) > 0.5, 'ht_o1.5': lambda m: sum(m['ht']) > 1.5, 'ht_1': lambda m: m['ht'][0] > m['ht'][1]}
    res = {k: ([], []) for k in list(keys) + list(ht)}
    n = 0
    for m, pr, _ in rows:
        o = m.get('odds') or {}
        nv = SM.no_vig3(o.get('home'), o.get('draw'), o.get('away'))
        if not nv:
            continue
        po = SM.no_vig2(o.get('over'), o.get('under')) if o.get('totalLine') in (1.5, 2.5, 3.5) else None
        lh, la = SM.implied_goals(*nv, p_over=po, line=o.get('totalLine') or 2.5)
        mk = SM.markets(SM.score_matrix(lh, la))
        n += 1
        for k, f in keys.items():
            y = f(m)
            res[k][0].append(ll(pr['ft'][k], y)); res[k][1].append(ll(mk[k], y))
        if m.get('ht'):
            s_ = pr.get('ht_share', 0.44)
            mh = SM.markets(SM.score_matrix(lh * 0.44, la * 0.44, SM.SOCCER_PARAMS['rho'] * 0.5, 8))
            for k, f in ht.items():
                y = f(m); kk = k[3:] if k != 'ht_1' else '1'
                res[k][0].append(ll(pr['ht'][kk], y)); res[k][1].append(ll(mh[kk], y))
    print(label, 'partite con quote', n, json.dumps({k: {'modello': round(mean(a), 4), 'dalle_quote': round(mean(b), 4), 'n': len(a)} for k, (a, b) in res.items()}), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--grid', action='store_true')
    ap.add_argument('--implied', action='store_true')
    a = ap.parse_args()
    t0 = time.time()
    data = load(a.data)
    leagues = {lg: ms for lg, ms in data.items() if not is_cup(lg) and len(ms) >= MIN_HISTORY + 50}
    print('campionati verificabili:', len(leagues), 'partite:', sum(len(v) for v in leagues.values()),
          '| coppe escluse:', [lg for lg in data if is_cup(lg)], flush=True)
    grid = [{}]
    if a.grid:
        grid = [{'half_life_days': hl, 'prior_games': k, 'rho': rho} for hl in (90, 180, 365) for k in (2, 5) for rho in (0.0, -0.08)]
    best = None
    for params in grid:
        allrows = []
        for lg, ms in leagues.items():
            allrows += predict_league(ms, params)
        res = evaluate(allrows, 'TUTTI ' + json.dumps(params))
        score = res['logloss_1x2_model'] + res['logloss_o25_model']
        if best is None or score < best[0]:
            best = (score, params, allrows)
    _, params, allrows = best
    print('MIGLIORI PARAMETRI', json.dumps(params), flush=True)
    if a.implied:
        secondary(allrows, 'SECONDARI')
    by_lg = defaultdict(list)
    for row in allrows:
        by_lg[row[0]['league']].append(row)
    for lg in sorted(by_lg, key=lambda x: -len(by_lg[x])):
        evaluate(by_lg[lg], f'CAMPIONATO {lg} ({LEAGUES.get(lg, lg)})')
    print(f'fatto in {time.time() - t0:.0f}s', flush=True)


if __name__ == '__main__':
    main()
