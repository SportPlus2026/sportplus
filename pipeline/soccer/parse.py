"""Calcio: lettura dei dati ESPN (tabellone, riepilogo partita, quote).

Una partita finita diventa un record compatto con tutto quello che serve ai modelli:
gol e risultato al primo tempo, statistiche di squadra (tiri, tiri in porta, angoli,
cartellini, falli, possesso...), minuti e statistiche di ogni giocatore, gol con minuto,
quote di chiusura del mercato di riferimento. Se mancano dati essenziali: None.
"""
from __future__ import annotations
import re

SITE = 'https://site.api.espn.com/apis/site/v2/sports/soccer'

TEAM_STATS = {'totalShots': 'sh', 'shotsOnTarget': 'sot', 'wonCorners': 'cor', 'yellowCards': 'yc', 'redCards': 'rc',
              'foulsCommitted': 'fo', 'possessionPct': 'poss', 'offsides': 'off', 'saves': 'sav', 'blockedShots': 'blk',
              'totalPasses': 'pas', 'accuratePasses': 'apas', 'totalTackles': 'tkl', 'interceptions': 'int', 'totalCrosses': 'crs'}
PLAYER_STATS = {'totalGoals': 'g', 'goalAssists': 'a', 'totalShots': 'sh', 'shotsOnTarget': 'sot', 'foulsCommitted': 'fo',
                'foulsSuffered': 'fs', 'yellowCards': 'yc', 'redCards': 'rc', 'offsides': 'off', 'saves': 'sav', 'ownGoals': 'og'}
# colonne del giocatore nel record compatto
PCOLS = ['id', 'name', 'side', 'pos', 'start', 'min_in', 'min_out', 'g', 'a', 'sh', 'sot', 'fo', 'fs', 'yc', 'rc', 'off', 'sav', 'og']


def num(v):
    if v is None:
        return None
    try:
        x = float(str(v).replace('%', '').strip())
        return x
    except ValueError:
        return None


def minute(clock: str | None) -> int | None:
    """"72'" → 72, "90'+3'" → 90, "45'+1'" → 45 (il recupero conta come ultimo minuto del tempo)."""
    if not clock:
        return None
    m = re.match(r"\s*(\d+)", str(clock))
    return int(m.group(1)) if m else None


def american_to_decimal(am):
    a = num(am)
    if a is None or a == 0:
        return None
    return round(1 + (a / 100 if a > 0 else 100 / abs(a)), 4)


def parse_scoreboard(sb: dict, league: str) -> list[dict]:
    out = []
    for ev in (sb or {}).get('events', []):
        comp = (ev.get('competitions') or [{}])[0]
        t = {}
        for c in comp.get('competitors', []):
            tm = c.get('team') or {}
            t[c.get('homeAway')] = {'id': tm.get('id'), 'name': tm.get('displayName') or tm.get('name'), 'short': tm.get('shortDisplayName') or tm.get('name'),
                                    'abbr': tm.get('abbreviation'), 'logo': tm.get('logo'), 'color': ('#' + tm['color']) if tm.get('color') else None,
                                    'alt': ('#' + tm['alternateColor']) if tm.get('alternateColor') else None,
                                    'score': num(c.get('score'))}
        st = (comp.get('status') or ev.get('status') or {}).get('type', {})
        odds = None
        for o in comp.get('odds') or []:
            if isinstance(o, dict) and str((o.get('provider') or {}).get('id')) == '100':
                odds = match_odds(o)
        out.append({'id': ev.get('id'), 'league': league, 'date': ev.get('date'), 'state': st.get('state'), 'status': st.get('name'),
                    'detail': st.get('shortDetail'), 'completed': bool(st.get('completed')), 'home': t.get('home'), 'away': t.get('away'),
                    'odds': odds, 'venue': ((comp.get('venue') or {}).get('fullName')), 'neutral': bool(comp.get('neutralSite'))})
    return out


def match_odds(o: dict) -> dict:
    """Quote di chiusura (decimali): 1X2, totale gol (linea + Over/Under), handicap asiatico casa."""
    ml, tot, ps = o.get('moneyline') or {}, o.get('total') or {}, o.get('pointSpread') or {}
    cl = lambda d, s: ((d.get(s) or {}).get('close') or {})
    line = lambda v: num(str(v).lstrip('ou')) if v is not None else None
    out = {'home': american_to_decimal(cl(ml, 'home').get('odds')), 'draw': american_to_decimal(cl(ml, 'draw').get('odds')),
           'away': american_to_decimal(cl(ml, 'away').get('odds')),
           'totalLine': line(cl(tot, 'over').get('line')), 'over': american_to_decimal(cl(tot, 'over').get('odds')),
           'under': american_to_decimal(cl(tot, 'under').get('odds')),
           'spreadLine': line(cl(ps, 'home').get('line')), 'spreadHome': american_to_decimal(cl(ps, 'home').get('odds')),
           'spreadAway': american_to_decimal(cl(ps, 'away').get('odds'))}
    # vecchio formato (solo campi piatti)
    if out['home'] is None and (o.get('homeTeamOdds') or {}).get('moneyLine') is not None:
        out['home'] = american_to_decimal(o['homeTeamOdds']['moneyLine']); out['away'] = american_to_decimal((o.get('awayTeamOdds') or {}).get('moneyLine'))
        out['draw'] = american_to_decimal((o.get('drawOdds') or {}).get('moneyLine'))
    if out['totalLine'] is None and o.get('overUnder') is not None:
        out['totalLine'] = num(o['overUnder']); out['over'] = american_to_decimal(o.get('overOdds')); out['under'] = american_to_decimal(o.get('underOdds'))
    if line(cl(tot, 'under').get('line')) not in (None, out['totalLine']):
        out.update(totalLine=None, over=None, under=None)
    return out


def compact_match(sm: dict, league: str) -> dict | None:
    comp = ((sm.get('header') or {}).get('competitions') or [{}])[0]
    st = (comp.get('status') or {}).get('type', {})
    if not st.get('completed'):
        return None
    sides, score, ht = {}, {}, {}
    for c in comp.get('competitors', []):
        side = c.get('homeAway'); tm = c.get('team') or {}
        sides[tm.get('id')] = side
        score[side] = num(c.get('score'))
        ls = [num(x.get('displayValue')) for x in c.get('linescores') or []]
        ht[side] = ls[0] if ls else None
    if set(sides.values()) != {'home', 'away'} or None in score.values():
        return None
    teams = {s: {'id': tid} for tid, s in sides.items()}
    for c in comp.get('competitors', []):
        tm = c.get('team') or {}
        teams[c['homeAway']].update(name=tm.get('displayName') or tm.get('name'), abbr=tm.get('abbreviation'))
    # statistiche di squadra
    stats = {}
    for bt in (sm.get('boxscore') or {}).get('teams', []):
        side = sides.get((bt.get('team') or {}).get('id')) or bt.get('homeAway')
        if side not in ('home', 'away'):
            continue
        stats[side] = {TEAM_STATS[x['name']]: num(x.get('displayValue')) for x in bt.get('statistics', []) if x.get('name') in TEAM_STATS}
    if len(stats) != 2 or any(stats[s].get(k) is None for s in stats for k in ('sh', 'sot', 'cor', 'yc', 'fo')):
        stats = None   # statistiche incomplete: la partita vale per i gol, non per tiri/angoli/cartellini
    end = 120 if re.search(r'AET|PEN|EXTRA', str(st.get('name', '')).upper()) else 90
    players = []
    for r in sm.get('rosters') or []:
        side = r.get('homeAway') or sides.get((r.get('team') or {}).get('id'))
        for p in r.get('roster') or []:
            ath = p.get('athlete') or {}
            s = {PLAYER_STATS[x['name']]: num(x.get('value')) for x in p.get('stats') or [] if x.get('name') in PLAYER_STATS}
            subs = [minute((x.get('clock') or {}).get('displayValue')) for x in p.get('plays') or [] if x.get('substitution')]
            red = [minute((x.get('clock') or {}).get('displayValue')) for x in p.get('plays') or [] if x.get('redCard')]
            starter = bool(p.get('starter'))
            if starter:
                mi = 0
                mo = subs[0] if p.get('subbedOut') and subs else end
            elif p.get('subbedIn') and subs:
                mi = subs[0]
                mo = subs[1] if p.get('subbedOut') and len(subs) > 1 else end
            else:
                continue   # in panchina senza entrare
            if red and red[0] is not None:
                mo = min(mo, red[0])
            row = {'id': ath.get('id'), 'name': ath.get('displayName'), 'side': side, 'pos': ((p.get('position') or {}).get('abbreviation')),
                   'start': 1 if starter else 0, 'min_in': mi, 'min_out': mo}
            for k in PLAYER_STATS.values():
                row[k] = s.get(k)
            players.append([row[c] for c in PCOLS])
    lu = lineups(sm, sides)
    goals = []
    for k in sm.get('keyEvents') or []:
        if not k.get('scoringPlay'):
            continue
        typ = str((k.get('type') or {}).get('text') or '')
        who = [((x.get('athlete') or {}).get('id')) for x in k.get('participants') or []]
        goals.append([minute((k.get('clock') or {}).get('displayValue')), (k.get('period') or {}).get('number'),
                      sides.get((k.get('team') or {}).get('id')), who[0] if who else None, who[1] if len(who) > 1 else None,
                      'og' if 'own' in typ.lower() else 'pen' if 'penalty' in typ.lower() else ''])
    odds = None
    for o in sm.get('pickcenter') or []:
        if isinstance(o, dict) and str((o.get('provider') or {}).get('id')) == '100':
            odds = match_odds(o)
    return clean({'id': (sm.get('header') or {}).get('id'), 'league': league, 'date': comp.get('date'), 'status': st.get('name'),
            'neutral': bool(comp.get('neutralSite')), 'home': teams['home'], 'away': teams['away'],
            'score': [score['home'], score['away']], 'ht': [ht.get('home'), ht.get('away')] if None not in (ht.get('home'), ht.get('away')) else None,
            'stats': stats, 'players': players, 'goals': goals, 'odds': odds, **({'lu': lu} if lu else {})})


def lineups(sm: dict, sides: dict | None = None) -> dict | None:
    """Schieramenti titolari: {lato: {'f': modulo, 'xi': [[id, ruolo, numero di maglia, posto nel modulo]]}} (solo con 11 titolari)."""
    out = {}
    for r in sm.get('rosters') or []:
        side = r.get('homeAway') or (sides or {}).get((r.get('team') or {}).get('id'))
        xi = [[(p.get('athlete') or {}).get('id'), (p.get('position') or {}).get('abbreviation'), p.get('jersey'), p.get('formationPlace')]
              for p in r.get('roster') or [] if p.get('starter')]
        if side in ('home', 'away') and len(xi) == 11:
            out[side] = {'f': r.get('formation'), 'xi': xi}
    return out or None


def clean(m: dict) -> dict:
    """ESPN a volte mette a zero le statistiche di squadra che non ha (es. 0 tiri in una partita finita 2-1).
    Regola: se i tiri totali sono 0 le statistiche di squadra mancano. Si ricostruiscono dai giocatori
    (tiri, tiri in porta, falli, cartellini: le somme coincidono con i totali quando ci sono); gli angoli,
    che i giocatori non hanno, restano mancanti (None). Si applica anche all'archivio già scaricato."""
    st = m.get('stats')
    if not st:
        return m
    if (st['home'].get('sh') or 0) + (st['away'].get('sh') or 0) > 0:
        return m
    i = {c: k for k, c in enumerate(PCOLS)}
    rebuilt = {}
    for side in ('home', 'away'):
        ps = [p for p in m.get('players') or [] if p[i['side']] == side]
        tot = lambda k: sum(p[i[k]] or 0 for p in ps)
        rebuilt[side] = {'sh': tot('sh'), 'sot': tot('sot'), 'fo': tot('fo'), 'yc': tot('yc'), 'rc': tot('rc'), 'cor': None}
    if rebuilt['home']['sh'] + rebuilt['away']['sh'] > 0:
        m = dict(m, stats=rebuilt, statsFrom='giocatori')
    else:
        m = dict(m, stats=None)
    return m
