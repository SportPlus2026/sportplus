"""Schedine: stesso algoritmo dell'app (app/js/lib/slips.js), provato con gli stessi dati (tests/fixtures/slips).

- una sola selezione per partita; solo partite che iniziano tra almeno 10 minuti e dentro la finestra;
- probabilità della schedina = prodotto; quota minima = 1 / probabilità;
- "Più sicura": per ogni partita la più probabile, poi le n più probabili;
- "Quota obiettivo": quota minima tra lo e hi, con la selezione più debole più forte possibile;
- più proposte: ogni nuova schedina non riusa le selezioni delle precedenti.
"""
from __future__ import annotations
import datetime as dt
import math

MIN_AHEAD_MIN = 10
NBA_BAND = (0.56, 0.88)
SHORT_NBA = {'pts': 'Punti', 'reb': 'Rimbalzi', 'ast': 'Assist', 'pr': 'P+R', 'pa': 'P+A', 'ra': 'R+A', 'pra': 'PRA', 'tpm': 'Triple',
             'stl': 'Rubate', 'blk': 'Stoppate', 'sb': 'Rub.+Stop.', 'q1pts': 'Punti 1Q', 'q1reb': 'Rimb. 1Q', 'q1ast': 'Assist 1Q',
             'tpa': 'Triple tent.', 'fga': 'Tiri tentati', 'fgm': 'Tiri segnati', 'fg2a': 'Tiri da 2 tent.', 'fg2m': 'Tiri da 2 segn.',
             'fta': 'Liberi tent.', 'ftm': 'Liberi segn.'}


def when(iso):
    return dt.datetime.fromisoformat(iso.replace('Z', '+00:00'))


def num1(x):
    s = f'{x:.1f}'.replace('.', ',')
    return s[:-2] if s.endswith(',0') else s


def min_odds(p):
    return math.floor(100 / p + 0.5) / 100


def leg_id(x):
    return f"{x['sport']}|{x['matchId']}|{x['label']}"


def js_round4(x):
    """Math.round(x * 1e4) / 1e4 come in JavaScript (mezzi verso l'alto)."""
    return math.floor(x * 1e4 + 0.5) / 1e4


def nba_pool(day, games):
    """Selezioni NBA: Over/Under sulle linee di riferimento con probabilità nella fascia (le ★ sempre), max 2 per partita."""
    stars = {f"{x['gameId']}|{x['playerId']}|{x['market']}": x.get('side') or 'over' for x in (day or {}).get('picks') or []}
    out = []
    for g in games or []:
        gm = g.get('game')
        if not gm or gm.get('state') != 'pre':
            continue
        match = f"{gm['away']['abbr']} @ {gm['home']['abbr']}"
        cands = []
        for p in g.get('players') or []:
            if str(p.get('status') or '').lower() in ('out', 'doubtful'):
                continue
            for mk, m in (p.get('markets') or {}).items():
                if m.get('p') is None:
                    continue
                star_side = stars.get(f"{gm['id']}|{p['id']}|{mk}")
                star = star_side is not None
                ref = bool(m.get('dk')) and m['dk'].get('line') == m.get('line')
                if not ref and not star:
                    continue          # senza linea di riferimento solo gli Over ★ (linea stimata, già verificati)
                sides = (('over', m['p'], m['dk'].get('over')), ('under', 1 - m['p'], m['dk'].get('under'))) if ref else ((star_side, m['p'] if star_side == 'over' else 1 - m['p'], None),)
                for side, prob, odds in sides:
                    if not (NBA_BAND[0] <= prob <= NBA_BAND[1]) and not (star and side == star_side):
                        continue
                    label = f"{p['name']} {'Over' if side == 'over' else 'Under'} {num1(m['line'])} {SHORT_NBA.get(mk, mk)}"
                    cands.append({'sport': 'nba', 'group': 'nba', 'groupName': 'NBA', 'matchId': gm['id'], 'start': gm['date'], 'match': match,
                                  'label': label, 'p': js_round4(prob), 'odds': odds or None, 'book': 'DraftKings' if odds else None,
                                  'star': bool(star and side == star_side), 'player': p['id'],
                                  'leg': {'gameId': gm['id'], 'playerId': p['id'], 'name': p['name'], 'team': p.get('team'), 'opp': p.get('opp'),
                                          'market': mk, 'line': m['line'], 'side': side, 'gameLabel': match}})
        cands.sort(key=lambda c: (-int(c['star']), -c['p']))   # ordinamento stabile come in JavaScript
        seen, n = set(), 0
        for c in cands:
            if c['player'] in seen:
                continue
            seen.add(c['player']); out.append(c); n += 1
            if n >= 2:
                break
    return out


def eligible(pool, now, window_h=24, sports=None, groups=None):
    t0 = now + dt.timedelta(minutes=MIN_AHEAD_MIN)
    t1 = now + dt.timedelta(hours=window_h)
    return [x for x in pool if t0 <= when(x['start']) <= t1 and (not sports or x['sport'] in sports) and (not groups or x['group'] in groups)]


def by_p(x):
    return (-x['p'], x['label'])


def summarize(legs):
    p = 1.0
    for x in legs:
        p *= x['p']
    book = None
    if all(x.get('odds') for x in legs):
        book = 1.0
        for x in legs:
            book *= x['odds']
    return {'legs': legs, 'p': p, 'minOdds': min_odds(p), 'bookOdds': math.floor(book * 100 + 0.5) / 100 if book else None,
            'ev': p * book - 1 if book else None}


def safest(cands, n, req=()):
    best = {}
    for x in sorted(cands, key=by_p):
        best.setdefault(x['sport'] + x['matchId'], x)
    ranked = sorted(best.values(), key=by_p)
    # sport richiesti (schedina mista): prima la selezione migliore di ognuno, poi le più probabili
    must = sorted([next(x for x in ranked if x['sport'] == s) for s in req], key=by_p)[:n]
    legs = sorted(must + [x for x in ranked if x not in must][:n - len(must)], key=by_p)
    return legs if len(legs) == n else None


def targeted(cands, n, lo, hi, req=()):
    ideal = (1 / math.sqrt(lo * hi)) ** (1 / n)
    near = sorted(cands, key=lambda x: (abs(math.log(x['p'] / ideal)), -x['p'], x['label']))
    best = {}
    for x in near:
        best.setdefault(x['sport'] + x['matchId'], x)
    top = list(best.values())[:30]
    for s in req:                       # sport richiesti: anche le loro 6 selezioni più adatte
        top += [x for x in best.values() if x['sport'] == s and x not in top][:6]
    top = sorted(top, key=by_p)
    need = set(req) if len(req) <= n else set()
    win = None
    pick = []

    def rec(start, prod):
        nonlocal win
        if len(pick) == n:
            o = 1 / prod
            if o < lo or o > hi or not need <= {x['sport'] for x in pick}:
                return
            weakest = pick[-1]['p']
            if win is None or weakest > win[0] + 1e-12 or (abs(weakest - win[0]) <= 1e-12 and prod > win[1] + 1e-12):
                win = (weakest, prod, list(pick))
            return
        for i in range(start, len(top) - (n - len(pick)) + 1):
            np_ = prod * top[i]['p']
            if 1 / np_ > hi:
                break
            pick.append(top[i]); rec(i + 1, np_); pick.pop()
    rec(0, 1.0)
    return win[2] if win else None


def required(cands, mix):
    """Sport che devono esserci tutti (schedina mista): mix=True → tutti quelli disponibili; mix=lista → quelli
    (None se uno manca). Con un solo sport non serve nulla."""
    have = sorted({x['sport'] for x in cands})
    if mix is True:
        req = have
    elif mix:
        if any(s not in have for s in mix):
            return None
        req = sorted(mix)
    else:
        req = []
    return req if len(req) > 1 else []


def propose(pool, now, n=3, mode='safe', lo=2, hi=3, count=3, window_h=24, sports=None, groups=None, mix=None):
    cands = eligible(pool, now, window_h, sports, groups)
    out = []
    for _ in range(count):
        req = required(cands, mix)
        if req is None:
            break
        legs = safest(cands, n, req) if mode == 'safe' else targeted(cands, n, lo, hi, req)
        if not legs:
            break
        out.append(summarize(sorted(legs, key=lambda x: (when(x['start']), -x['p'], x['label']))))
        used = {leg_id(x) for x in legs}
        cands = [x for x in cands if leg_id(x) not in used]
    return out


# ── Esito di una schedina proposta ──────────────────────────
def slip_result(results):
    """results: esiti delle selezioni ('won'|'lost'|'void'|None) → esito della schedina o None se non ancora decisa."""
    if 'lost' in results:
        return 'lost'
    if any(r is None for r in results):
        return None
    return 'void' if all(r == 'void' for r in results) else 'won'
