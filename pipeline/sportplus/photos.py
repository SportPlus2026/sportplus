"""Foto dei giocatori: collegamento tra il codice ESPN e quello NBA.com.

Le foto ufficiali stanno su cdn.nba.com e si chiamano con il codice NBA.com;
il collegamento ESPN → NBA.com lo prendiamo da Wikidata (dati aperti, liberi),
che ha entrambi i codici per migliaia di giocatori. Chi non c'è (spesso i
rookie appena arrivati) nell'app ha le iniziali al posto della foto.
"""
import datetime as dt

WIKIDATA = 'https://query.wikidata.org/sparql'
QUERY = 'SELECT ?espn ?nba WHERE { ?p wdt:P3685 ?espn ; wdt:P3647 ?nba . }'
REFRESH_DAYS = 7


def parse_wikidata(data):
    """Risposta SPARQL → {espnId: nbaId}; scarta codici non numerici e doppioni in conflitto."""
    out, bad = {}, set()
    for row in (data or {}).get('results', {}).get('bindings', []):
        e = str(row.get('espn', {}).get('value', '')).strip()
        n = str(row.get('nba', {}).get('value', '')).strip()
        if not (e.isdigit() and n.isdigit()):
            continue
        if e in out and out[e] != n:
            bad.add(e)
        out[e] = n
    for e in bad:   # stesso giocatore ESPN con due codici NBA diversi: meglio le iniziali che la foto sbagliata
        out.pop(e, None)
    return out


def needs_refresh(cached, today: dt.date):
    if not cached or not cached.get('map'):
        return True
    try:
        return (today - dt.date.fromisoformat(cached['fetched'])).days >= REFRESH_DAYS
    except (KeyError, ValueError):
        return True
