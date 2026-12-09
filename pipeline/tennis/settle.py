"""Tennis: esito di una selezione a partita finita (stesse regole per giocate e verifica dei consigliati).

Selezione: {'sport': 'tennis', 'gameId', 'kind', 'side', 'line', 'key'}
  win       side 'a'|'b'                      vince la partita
  set1      side 'a'|'b'                      vince il 1° set
  sets      key '2-1' (set di A – set di B)   risultato esatto in set
  total     side 'over'|'under', line         giochi totali
  hcp       side 'a'|'b', line (es. -3.5)     handicap giochi del giocatore scelto
  sets_over side 'yes'|'no'                   si gioca oltre il minimo di set (3° set al meglio dei 3)
  tb        side 'yes'|'no'                   almeno un tie-break
Ritiro o walkover: rimborso (void) di tutte le selezioni.
Restituisce (esito, valore): 'won' | 'lost' | 'void' | None (partita non finita).
"""
from .parse import is_valid_result, sets_won, best_of, RETIRED, WALKOVER


def settle(leg, m):
    if not m or m.get('state') != 'post':
        return None, None
    if m.get('st') in RETIRED + WALKOVER or not is_valid_result(m):
        return 'void', None
    kind, side = leg.get('kind'), leg.get('side')
    s = m['s']
    ga, gb = sum(x[0] for x in s), sum(x[1] for x in s)
    sa, sb = sets_won(m)
    mine = lambda x, y: x if side == 'a' else y
    if kind == 'win':
        ok = (m['w'] == 1) == (side == 'a'); val = mine(sa, sb)
    elif kind == 'set1':
        a1 = s[0][0] > s[0][1]
        ok = a1 == (side == 'a'); val = mine(s[0][0], s[0][1])
    elif kind == 'sets':
        val = f'{sa}-{sb}'; ok = val == leg.get('key')
    elif kind == 'total':
        val = ga + gb; line = float(leg['line'])
        if val == line:
            return 'void', val
        ok = val > line if side == 'over' else val < line
    elif kind == 'hcp':
        val = mine(ga - gb, gb - ga); line = float(leg['line'])
        if val + line == 0:
            return 'void', val
        ok = val + line > 0
    elif kind == 'sets_over':
        need = 3 if best_of(m) == 5 else 2
        val = sa + sb; ok = (val > need) == (side == 'yes')
    elif kind == 'tb':
        val = sum(1 for x in s if x[0] + x[1] == 13); ok = (val > 0) == (side == 'yes')
    else:
        return None, None
    return ('won' if ok else 'lost'), val
