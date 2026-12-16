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

TEAM_MARKETS = ('ml', 'spread', 'total')


def team_value(leg: dict, game: dict):
    """Valore che decide una selezione di squadra: scarto (casa o trasferta) o totale punti. None se mancano dati."""
    home = game.get('home')
    if not home or home not in game.get('teams', {}):
        return None
    away = game['teams'][home]['opp']
    h, a = game['teams'][home]['pts'], game['teams'][away]['pts']
    if leg['market'] == 'total':
        return h + a
    return (h - a) if leg['side'] == 'home' else (a - h)


def settle_team_leg(leg: dict, game: dict) -> str | None:
    v = team_value(leg, game)
    if v is None:
        return None
    if leg['market'] == 'ml':
        return 'won' if v > 0 else 'lost'        # nel basket non si pareggia (supplementari)
    line = float(leg['line'])
    if leg['market'] == 'spread':                 # handicap della squadra scelta: vince se scarto + linea > 0
        x = v + line
        return 'void' if x == 0 else ('won' if x > 0 else 'lost')
    if v == line:
        return 'void'
    return 'won' if (v > line) == (leg['side'] == 'over') else 'lost'


def settle_leg(leg: dict, game: dict | None) -> str | None:
    """Esito di una selezione; None se la partita non è ancora nell'archivio."""
    if game is None:
        return None
    if leg.get('sport') == 'soccer':
        from soccer.settle import settle as _soccer
        return _soccer(leg, game)[0]
    if leg.get('sport') == 'tennis':
        from tennis.settle import settle as _tennis
        return _tennis(leg, game)[0]
    if leg.get('team') is True:   # selezione di squadra (nei giocatori 'team' è la sigla)
        return settle_team_leg(leg, game)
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

def game_sport(g: dict | None) -> str | None:
    """Sport di una partita archiviata (le chiavi sono diverse per ogni sport)."""
    if not g:
        return None
    if 'g' in g and 's' in g and 'a' in g:
        return 'tennis'
    if 'league' in g and 'score' in g:
        return 'soccer'
    if 'phase' in g and str(g.get('id', '')).startswith('E'):
        return 'euroleague'
    return 'nba'


def game_for(leg: dict, games_by_id: dict):
    """La partita della selezione, solo se è dello stesso sport (gli id di sport diversi possono coincidere)."""
    g = games_by_id.get(leg.get('gameId'))
    return g if g is not None and game_sport(g) == (leg.get('sport') or 'nba') else None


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
        g = game_for(l, games_by_id)
        r = settle_leg(l, g)
        if r:
            l['result'] = r; l['actual'] = _actual(l, g); changed = True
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
    if leg.get('sport') == 'soccer':
        from soccer.settle import settle as _soccer
        return _soccer(leg, game)[1]
    if leg.get('sport') == 'tennis':
        from tennis.settle import settle as _tennis
        return _tennis(leg, game)[1]
    if leg.get('team') is True:   # selezione di squadra (nei giocatori 'team' è la sigla)
        return team_value(leg, game)
    row = next((p for p in game['players'] if p['id'] == leg['playerId']), None)
    return M.market_value(M.add_derived(row), leg['market']) if row else None
