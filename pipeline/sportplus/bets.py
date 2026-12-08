"""Chiusura automatica delle giocate a fine partita (spec. §9).

Una selezione: Over/Under su giocatore e mercato, con linea.
- vinta: il valore supera la linea (Over) o resta sotto (Under);
- rimborsata: il giocatore non è sceso in campo, oppure il valore è esattamente uguale
  alla linea (possibile solo con linee intere);
- persa: altrimenti.
Una multipla: basta una selezione persa per perderla; le selezioni rimborsate escono
dal conto e la quota totale si ricalcola dividendo per la loro quota.
Le giocate riaperte a mano (manual=True) non vengono più toccate."""
from __future__ import annotations
from . import model as M

def settle_leg(leg: dict, game: dict | None) -> str | None:
    """Esito di una selezione; None se la partita non è ancora nell'archivio."""
    if game is None:
        return None
    row = next((p for p in game['players'] if p['id'] == leg['playerId']), None)
    if row is None:
        return 'void'  # non sceso in campo
    v = M.market_value(M.add_derived(row), leg['market'])
    if v is None:
        return None    # dato mancante: meglio aspettare che chiudere a caso
    line = float(leg['line'])
    if v == line:
        return 'void'
    over = v > line
    return 'won' if (over if leg['side'] == 'over' else not over) else 'lost'

def settle_bet(bet: dict, games_by_id: dict) -> dict | None:
    """Aggiornamento da scrivere sulla giocata, o None se non c'è niente da fare."""
    if bet.get('status') != 'open' or bet.get('manual') or bet.get('kind') in ('fantasy', 'manual'):
        return None
    legs = [dict(l) for l in bet.get('legs', [])]
    if not legs:
        return None
    changed = False
    for l in legs:
        if l.get('result') in ('won', 'lost', 'void'):
            continue
        r = settle_leg(l, games_by_id.get(l.get('gameId')))
        if r:
            l['result'] = r; l['actual'] = _actual(l, games_by_id.get(l.get('gameId'))); changed = True
    results = [l.get('result') for l in legs]
    upd = {'legs': legs} if changed else {}
    if 'lost' in results:
        upd.update(status='lost', payout=0.0)
    elif all(r in ('won', 'void') for r in results):
        if all(r == 'void' for r in results):
            upd.update(status='void', payout=round(bet['stake'], 2))
        else:
            odds = effective_odds(bet, legs)
            upd.update(status='won', payout=round(bet['stake'] * odds, 2), oddsSettled=odds)
    return upd or None

def effective_odds(bet: dict, legs: list[dict]) -> float:
    """Quota finale: si tolgono le selezioni rimborsate dividendo per la loro quota."""
    odds = float(bet['odds'])
    for l in legs:
        if l.get('result') == 'void' and l.get('odds'):
            odds /= float(l['odds'])
    return round(odds, 4)

def _actual(leg, game):
    if not game:
        return None
    row = next((p for p in game['players'] if p['id'] == leg['playerId']), None)
    return M.market_value(M.add_derived(row), leg['market']) if row else None
