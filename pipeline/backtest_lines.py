"""Test sul passato contro le linee VERE di DraftKings (stagione in corso, nba/lines/).

Per ogni giocatore e mercato con una linea DraftKings in una partita già giocata, calcola la probabilità
dell'Over usando SOLO le partite precedenti (anche della stagione prima), con varianti del modello,
e controlla com'è andata. Le varianti si tarano sulla prima metà delle partite e si giudicano sulla seconda.

Misure: Brier e log-loss (più basso = meglio), calibrazione, e soprattutto le giocate "scelte"
(probabilità ≥ soglia, Over e Under): quante, quante vinte. A quota ~1,90 serve vincere più del 52,6%.

Uso: python pipeline/backtest_lines.py DATA_DIR"""
from __future__ import annotations
import json, math, os, statistics, sys
sys.path.insert(0, os.path.dirname(__file__))
from sportplus import model as M, model2 as M2

MARKETS = ['pts', 'reb', 'ast', 'tpm', 'pa', 'pr', 'ra', 'pra', 'stl', 'blk', 'sb']
COMP = M.MARKETS


def load_games(root):
    games = []
    for season in sorted(os.listdir(os.path.join(root, 'nba', 'games'))):
        folder = os.path.join(root, 'nba', 'games', season)
        for fn in os.listdir(folder):
            with open(os.path.join(folder, fn)) as f:
                games.append(json.load(f))
    return sorted(games, key=lambda g: (g['date'], g['id']))


def load_lines(root):
    out = {}
    base = os.path.join(root, 'nba', 'lines')
    for season in os.listdir(base):
        for fn in os.listdir(os.path.join(base, season)):
            with open(os.path.join(base, season, fn)) as f:
                d = json.load(f)
            if d:
                out[fn[:-5]] = d
    return out


def build_cases(games, lines):
    """Contesto di ogni caso (solo informazioni note prima della partita)."""
    hist = {}            # giocatore → righe passate (dalla più vecchia)
    team_games = {}      # squadra → [(data, {giocatore: minuti})]
    team_pts = {}        # squadra → punti segnati partita per partita
    last_date = {}
    cases = []
    for g in games:
        gl = lines.get(g['id'])
        odds = g.get('odds') or {}
        tids = list(g['teams'])
        if gl and len(tids) == 2:
            for tid in tids:
                opp = g['teams'][tid].get('opp')
                home = g.get('home') == tid
                # assenti: titolari abituali (≥ 24 minuti di media nelle ultime 10 della squadra) che oggi non ci sono
                played = {p['id'] for p in g['players'] if p['team'] == tid}
                recent = team_games.get(tid, [])[-10:]
                avgmin = {}
                for _, mins in recent:
                    for pid, mn in mins.items():
                        avgmin[pid] = avgmin.get(pid, 0) + mn / len(recent)
                absent = [pid for pid, mn in avgmin.items() if mn >= 24 and pid not in played]
                sp = odds.get('spreadLine')
                team_spread = None if sp is None else (sp if home else -sp)      # negativo = favorita
                total = odds.get('totalLine')
                implied = None if (sp is None or total is None) else total / 2 - team_spread / 2
                tp = team_pts.get(tid, [])[-15:]
                b2b = last_date.get(tid) is not None and (_d(g['date']) - _d(last_date[tid])) == 1
                for p in g['players']:
                    if p['team'] != tid or p['id'] not in gl:
                        continue
                    past = list(reversed(hist.get(p['id'], [])))
                    if len([r for r in past if (r.get('min') or 0) > 0]) < 8:
                        continue
                    freed = {}
                    for a in absent:
                        ar = [r for r in reversed(hist.get(a, [])) if r['team'] == tid][:10]
                        for st in ('pts', 'reb', 'ast', 'tpm', 'stl', 'blk', 'min'):
                            vals = [r.get(st) or 0 for r in ar if (r.get('min') or 0) > 0]
                            if vals:
                                freed[st] = freed.get(st, 0) + sum(vals) / len(vals)
                    for mk, line in gl[p['id']].items():
                        if mk not in MARKETS or line is None:
                            continue
                        actual = M.market_value(M.add_derived(p), mk)
                        if actual is None or actual == line:
                            continue
                        cases.append({'date': g['date'], 'gid': g['id'], 'pid': p['id'], 'mk': mk, 'line': line, 'over': actual > line,
                                      'past': past, 'home': home, 'b2b': b2b, 'spread': team_spread, 'total': total, 'implied': implied,
                                      'team_avg_pts': (sum(tp) / len(tp)) if len(tp) >= 5 else None, 'freed': freed,
                                      'starter_rate': None, 'opp': opp, 'tid': tid})
        # aggiorna la storia dopo la partita
        for tid in tids:
            team_games.setdefault(tid, []).append((g['date'], {p['id']: p.get('min') or 0 for p in g['players'] if p['team'] == tid}))
            team_pts.setdefault(tid, []).append(g['teams'][tid].get('pts') or 0)
            last_date[tid] = g['date']
        for p in g['players']:
            r = dict(p); r['date'] = g['date']; r['home'] = g.get('home') == p['team']
            hist.setdefault(p['id'], []).append(r)
    return cases


def _d(s):
    import datetime as dt
    return dt.date.fromisoformat(s).toordinal()


# ── Varianti ─────────────────────────────────────────────────

def p_current(c, prm):
    pr = M.project(c['past'], c['mk'], home=c['home'], back_to_back=c['b2b'])
    if not pr:
        return None
    return M.p_over_model(M.series(c['past'], c['mk']), c['line'], pr['projection'], pr['base'], pr['sd'])


def p_current_plus(c, prm):
    """Modello attuale + punti attesi della squadra e partita a senso unico, con calibrazione nuova
    (k = quanto credere al modello, più la tendenza del mercato verso l'Under)."""
    f = 1.0
    if c['implied'] and c['team_avg_pts']:
        f *= 1 + prm['team'] * (c['implied'] / c['team_avg_pts'] - 1)
    pr = M.project(c['past'], c['mk'], home=c['home'], back_to_back=c['b2b'], pace_factor=f)
    if not pr:
        return None
    proj = pr['projection']
    if prm['blow'] > 0 and c['spread'] is not None and (sum((r.get('min') or 0) for r in c['past'][:10]) / 10) >= 24:
        proj *= 1 - prm['blow'] * max(0.0, abs(c['spread']) - 6) / 10
    vals = M.series(c['past'], c['mk'])
    last = vals[:20]
    scale = proj / pr['base'] if pr['base'] else 1.0
    over = sum(1 for v in last if v * scale > c['line'])
    p_norm = 1 - M.norm_cdf((c['line'] - proj) / (pr['sd'] * prm['sdk']))
    raw = (over + 6 * p_norm) / (len(last) + 6)
    return min(0.97, max(0.03, 0.5 + prm['k'] * (raw - 0.5) + prm['shift'] * (prm['mkt_over'].get(c['mk'], 0.5) - 0.5)))


def p_new(c, prm):
    """Modello v2 (sportplus/model2.py: lo stesso usato in produzione)."""
    pr = M2.project(c['past'], c['mk'], implied=c['implied'], team_avg_pts=c['team_avg_pts'], spread=c['spread'], b2b=c['b2b'],
                    freed=c['freed'], prm=prm)
    if not pr:
        return None
    return M2.p_over(c['line'], dict(pr, wm=prm['wm'], prior=prm['mkt_over'].get(c['mk'], 0.5)), None)


def score(cases, fn, prm):
    out = []
    for c in cases:
        p = fn(c, prm)
        if p is not None:
            out.append((c, p))
    return out


def report(name, res, thresholds=(0.56, 0.58, 0.60, 0.62)):
    if not res:
        print(name, 'nessun caso'); return {}
    brier = statistics.mean((p - c['over']) ** 2 for c, p in res)
    ll = statistics.mean(-math.log(p if c['over'] else 1 - p) for c, p in res)
    line = f'{name}: {len(res)} casi | Brier {brier:.4f} | log-loss {ll:.4f}'
    picks = {}
    for t in thresholds:
        ov = [c['over'] for c, p in res if p >= t]
        un = [not c['over'] for c, p in res if p <= 1 - t]
        picks[t] = (len(ov), sum(ov), len(un), sum(un))
        line += f'\n   soglia {t:.2f}: Over {sum(ov)}/{len(ov)} = {sum(ov) / len(ov) if ov else 0:.3f} · Under {sum(un)}/{len(un)} = {sum(un) / len(un) if un else 0:.3f}'
    print(line, flush=True)
    return {'brier': brier, 'll': ll, 'picks': picks}


def fit_dispersion(cases, prm):
    """k per mercato: quello che rende la sd più fedele ai risultati (sui dati di taratura)."""
    disp = {}
    for mk in MARKETS:
        best = None
        cs = [c for c in cases if c['mk'] == mk]
        if len(cs) < 100:
            continue
        for k in (0.8, 1.0, 1.2, 1.45, 1.7, 2.0, 2.3, 2.6, 3.0, 3.5, 4.0, 4.6):
            q = dict(prm, disp={mk: k}, wm=1.0)
            r = score(cs, p_new, q)
            ll = statistics.mean(-math.log(p if c['over'] else 1 - p) for c, p in r)
            if best is None or ll < best[0]:
                best = (ll, k)
        disp[mk] = best[1]
    return disp


def main(root):
    games = load_games(root)
    lines = load_lines(root)
    cases = build_cases(games, lines)
    dates = sorted({c['date'] for c in cases})
    cut = dates[len(dates) // 2]
    train = [c for c in cases if c['date'] < cut]
    test = [c for c in cases if c['date'] >= cut]
    if os.environ.get('FULL'):             # parametri per la produzione: taratura su tutto
        train = test = cases
    if os.environ.get('REVERSE'):          # prova di robustezza: taratura sulla seconda metà, verifica sulla prima
        train, test = test, train
    print(f'casi con linea vera: {len(cases)} (taratura {len(train)} fino al {cut}, verifica {len(test)})')
    mkt_over = {mk: statistics.mean(c['over'] for c in train if c['mk'] == mk) for mk in MARKETS if any(c['mk'] == mk for c in train)}
    print('frequenza dell\'Over sulle linee DraftKings (taratura):', {k: round(v, 3) for k, v in mkt_over.items()})
    base = {'n': 25, 'decay': 0.93, 'mdecay': 0.8, 'abs': 0.0, 'abs_min': 0.0, 'team': 0.0, 'blow': 0.0, 'b2b': 1.0,
            'disp': {}, 'wm': 1.0, 'mkt_over': mkt_over}
    base['disp'] = fit_dispersion(train, base)
    print('dispersione per mercato:', base['disp'])
    print('\n── VERIFICA (seconda metà) ──')
    report('modello attuale', score(test, p_current, base))
    report('mercato (frequenza Over per mercato)', [(c, mkt_over.get(c['mk'], 0.5)) for c in test])
    # ricerca dei parametri sulla taratura (una alla volta, poi tutto insieme)
    grid = {'decay': (0.88, 0.9, 0.93, 0.96, 1.0), 'mdecay': (0.6, 0.7, 0.8, 0.9), 'n': (15, 25, 40),
            'abs': (0.0, 0.5, 1.0, 1.5), 'abs_min': (0.0, 0.5, 1.0), 'team': (0.0, 0.5, 1.0), 'blow': (0.0, 0.03, 0.06, 0.1),
            'b2b': (0.95, 0.97, 1.0), 'wm': (0.15, 0.25, 0.35, 0.5, 0.7, 1.0)}
    grid['blow'] = (0.0, 0.05, 0.1, 0.15, 0.2); grid['team'] = (0.0, 0.5, 1.0, 1.5)
    best = dict(base)
    for rnd in range(2):
        for key, vals in grid.items():
            res = []
            for v in vals:
                q = dict(best, **{key: v})
                r = score(train, p_new, q)
                ll = statistics.mean(-math.log(p if c['over'] else 1 - p) for c, p in r)
                res.append((ll, v))
            best[key] = min(res)[1]
        print(f'giro {rnd + 1}:', {k: best[k] for k in grid})
    best['disp'] = fit_dispersion(train, best)
    report('nuovo modello (taratura)', score(train, p_new, best))
    print('\n── VERIFICA (seconda metà, mai vista in taratura) ──')
    r_new = report('NUOVO MODELLO', score(test, p_new, best))
    r_cur = report('modello attuale', score(test, p_current, base))
    for mk in MARKETS:
        cs = [c for c in test if c['mk'] == mk]
        a = score(cs, p_new, best); b = score(cs, p_current, base)
        if a and b:
            print(f'   {mk:4s} {len(a):5d} casi · log-loss nuovo {statistics.mean(-math.log(p if c["over"] else 1 - p) for c, p in a):.4f} '
                  f'attuale {statistics.mean(-math.log(p if c["over"] else 1 - p) for c, p in b):.4f}')
    # giocate scelte come in produzione: le migliori del giorno per distanza dal mercato, Over e Under
    def top_per_day(res, n):
        by = {}
        for c, p in res:
            edge = p - best['mkt_over'].get(c['mk'], 0.5)
            by.setdefault(c['date'], []).append((abs(edge), edge > 0, c))
        won = tot = 0
        for d, xs in by.items():
            seen = set()
            for e, is_over, c in sorted(xs, key=lambda x: -x[0]):
                if c['pid'] in seen:
                    continue
                seen.add(c['pid'])
                tot += 1; won += (c['over'] == is_over)
                if len(seen) >= n:
                    break
        return won, tot
    rt = score(test, p_new, best)
    for n in (5, 10, 20):
        w, t = top_per_day(rt, n)
        print(f'   migliori {n} al giorno (un mercato per giocatore): {w}/{t} = {w / t:.3f}')
    for mk in MARKETS:
        cs = [c for c in test if c['mk'] == mk]
        if cs:
            ll = statistics.mean(-math.log(best['mkt_over'][mk] if c['over'] else 1 - best['mkt_over'][mk]) for c in cs)
            print(f'   {mk:4s} mercato log-loss {ll:.4f}')
    # modello attuale migliorato (stessa struttura, facile da portare in produzione)
    b2 = {'team': 1.0, 'blow': 0.1, 'k': 0.8, 'sdk': 1.0, 'shift': 0.0, 'mkt_over': best['mkt_over']}
    g2 = {'team': (0.0, 0.5, 1.0, 1.5), 'blow': (0.0, 0.05, 0.1, 0.15, 0.2), 'k': (0.3, 0.4, 0.5, 0.6, 0.7, 0.8), 'sdk': (1.0, 1.2, 1.4, 1.7), 'shift': (0.0, 0.5, 1.0)}
    for rnd in range(2):
        for key, vals in g2.items():
            res = []
            for v in vals:
                r = score(train, p_current_plus, dict(b2, **{key: v}))
                res.append((statistics.mean(-math.log(p if c['over'] else 1 - p) for c, p in r), v))
            b2[key] = min(res)[1]
    print('\nmodello attuale migliorato, parametri:', {k: b2[k] for k in g2})
    r2 = score(test, p_current_plus, b2)
    report('ATTUALE MIGLIORATO (verifica)', r2)
    for n in (5, 10, 20):
        w, t = top_per_day(r2, n)
        print(f'   migliori {n} al giorno: {w}/{t} = {w / t:.3f}')
    for side in (True, False):
        for t in (0.55, 0.58):
            sel = [c for c, p in r2 if (p >= t if side else p <= 1 - t)]
            print(f'   {"Over" if side else "Under"} ≥{t}: {sum(c["over"] == side for c in sel)}/{len(sel)}')
    out = {k: v for k, v in best.items()}
    print('\nPARAMETRI', json.dumps(out))
    return out


if __name__ == '__main__':
    main(sys.argv[1])
