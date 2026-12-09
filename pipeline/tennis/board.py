"""Tennis: tabellone di una partita (tutte le probabilità) e consigliati del giorno."""
from __future__ import annotations
from . import model as TM

PICK_BAND = (0.62, 0.80)
MIN_MATCHES = 20          # sotto, la forza del giocatore è troppo incerta per un consigliato
MAX_PER_DAY, MAX_PER_KIND = 12, 3
k_ = lambda x: str(x).replace('.', '_')
num = lambda x: (f'{x:.1f}'.replace('.', ',') if isinstance(x, float) else str(x))


def match_board(p3, g, surf, bo):
    """Mercati dal punto di vista del giocatore 1 (a)."""
    mk = TM.table(g, surf, bo).markets(p3)
    r = lambda x: round(x, 4)
    return {'win': r(mk['win']), 'set1': r(mk['set1']), 'tb': r(mk['tb']), 'expGames': round(mk['expGames'], 2),
            'sets': {k: r(v) for k, v in mk['sets'].items()}, 'total': {k: r(v) for k, v in mk['total'].items()},
            'hcp': {k: r(v) for k, v in mk['hcp'].items()}, 'setsOver': r(list(mk['sets_over'].values())[0]), 'bo': bo}


def candidates(fx, b):
    """Selezioni possibili con la loro probabilità (tutte calibrate nella verifica)."""
    A, B = fx['a']['sn'], fx['b']['sn']
    need = 3 if b['bo'] == 5 else 2
    out = [
        {'kind': 'win', 'side': 'a', 'p': b['win'], 'label': f'{A} vince'},
        {'kind': 'win', 'side': 'b', 'p': 1 - b['win'], 'label': f'{B} vince'},
        {'kind': 'set1', 'side': 'a', 'p': b['set1'], 'label': f'{A} vince il 1° set'},
        {'kind': 'set1', 'side': 'b', 'p': 1 - b['set1'], 'label': f'{B} vince il 1° set'},
        {'kind': 'sets_over', 'side': 'yes', 'p': b['setsOver'], 'label': f'Almeno {need + 1} set'},
        {'kind': 'sets_over', 'side': 'no', 'p': 1 - b['setsOver'], 'label': f'Finisce in {need} set'},
        {'kind': 'tb', 'side': 'yes', 'p': b['tb'], 'label': 'Almeno un tie-break'},
        {'kind': 'tb', 'side': 'no', 'p': 1 - b['tb'], 'label': 'Nessun tie-break'},
    ]
    for L in TM.GAME_LINES[b['bo']]:
        p = b['total'][k_(L)]
        out.append({'kind': 'total', 'side': 'over', 'line': L, 'p': p, 'label': f'Over {num(L)} giochi'})
        out.append({'kind': 'total', 'side': 'under', 'line': L, 'p': 1 - p, 'label': f'Under {num(L)} giochi'})
    for H in TM.HANDICAPS:
        m, pl = b['hcp']['m' + k_(H)], b['hcp']['p' + k_(H)]
        out.append({'kind': 'hcp', 'side': 'a', 'line': -H, 'p': m, 'label': f'{A} −{num(H)} giochi'})
        out.append({'kind': 'hcp', 'side': 'a', 'line': H, 'p': pl, 'label': f'{A} +{num(H)} giochi'})
        out.append({'kind': 'hcp', 'side': 'b', 'line': -H, 'p': 1 - pl, 'label': f'{B} −{num(H)} giochi'})
        out.append({'kind': 'hcp', 'side': 'b', 'line': H, 'p': 1 - m, 'label': f'{B} +{num(H)} giochi'})
    return out


def day_picks(items):
    """items: [(fixture, board, partite giocate a, partite giocate b)] → consigliati del giorno.
    Per ogni partita la selezione più probabile dentro la fascia (una sola), giocatori con abbastanza partite,
    al massimo 4 per tipo e 12 al giorno, prima le più probabili."""
    lo, hi = PICK_BAND
    per_match = []
    for fx, b, na, nb in items:
        if min(na, nb) < MIN_MATCHES:
            continue
        cs = [c for c in candidates(fx, b) if lo <= c['p'] <= hi and c['kind'] not in ('tb', 'sets_over')]  # meno precise nella verifica
        # niente "+X giochi" del favorito o "−X" dello sfavorito ridondanti: si tiene la più probabile per partita
        if cs:
            per_match.append((fx, sorted(cs, key=lambda c: -c['p'])))
    # le partite con la selezione più probabile prima; per ognuna la migliore selezione di un tipo non ancora pieno
    per_match.sort(key=lambda x: -x[1][0]['p'])
    out, kinds = [], {}
    for fx, cs in per_match:
        c = next((c for c in cs if kinds.get(c['kind'], 0) < MAX_PER_KIND), None)
        if c is None:
            continue
        kinds[c['kind']] = kinds.get(c['kind'], 0) + 1
        out.append({'matchId': fx['id'], 'date': fx['d'], 'a': fx['a']['sn'], 'b': fx['b']['sn'], 'kind': c['kind'], 'side': c['side'],
                    'line': c.get('line'), 'key': c.get('key'), 'label': c['label'], 'p': round(c['p'], 4), 'minOdds': round(1 / c['p'] + 0.005, 2)})
        if len(out) >= MAX_PER_DAY:
            break
    return out


# ── Selezioni per le schedine ───────────────────────────────
POOL_PER_MATCH = 2


def slip_pool(fx, b, na, nb, tname, tour):
    """Selezioni di una partita per le schedine: stesse regole dei consigliati (fascia verificata, giocatori con
    abbastanza partite, niente tie-break né numero di set), al massimo 2 per partita e di tipo diverso."""
    if min(na, nb) < MIN_MATCHES:
        return []
    lo, hi = PICK_BAND
    cs = sorted([c for c in candidates(fx, b) if lo <= c['p'] <= hi and c['kind'] not in ('tb', 'sets_over')], key=lambda c: -c['p'])
    out, kinds = [], set()
    match = f"{fx['a']['sn']} – {fx['b']['sn']}"
    for c in cs:
        if c['kind'] in kinds:
            continue
        kinds.add(c['kind'])
        price = (b.get('odds') or {}).get(c['side']) if c['kind'] == 'win' else None
        out.append({'sport': 'tennis', 'group': f"{tour}-{fx['t']}", 'groupName': f'{tour} {tname}', 'matchId': fx['id'], 'start': fx['d'],
                    'match': match, 'label': c['label'], 'p': round(c['p'], 4), 'odds': price[0] if price else None, 'book': price[1] if price else None,
                    'leg': {'sport': 'tennis', 'gameId': fx['id'], 'kind': c['kind'], 'side': c['side'], 'line': c.get('line'),
                            'key': c.get('key'), 'label': c['label'], 'gameLabel': match}})
        if len(out) >= POOL_PER_MATCH:
            break
    return out
