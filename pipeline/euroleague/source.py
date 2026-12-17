"""Eurolega: lettura delle fonti ufficiali gratuite (calendario, tabellini, giocatori) e conversione
nel formato dell'archivio NBA, così si usano gli stessi calcoli (proiezioni, DvP, ritmo, stesso ruolo...).

Fonti: api-live.euroleague.net (calendario v2, giocatori v2) e live.euroleague.net/api/Boxscore (tabellini)."""
from __future__ import annotations
import datetime as dt, json, time, urllib.request
from zoneinfo import ZoneInfo

API = 'https://api-live.euroleague.net'
LIVE = 'https://live.euroleague.net/api'
ROME = ZoneInfo('Europe/Rome')
H = {'User-Agent': 'Mozilla/5.0 (sportplus)', 'Accept': 'application/json'}
STATS = {'requests': 0, 'errors': 0}
ROLE = {'guard': 'G', 'forward': 'F', 'center': 'C'}
Q1_ZERO = {'q1pts': 0.0, 'q1reb': 0.0, 'q1ast': 0.0}    # nei tabellini non c'è il 1° quarto per giocatore


PAUSE = 0.4         # tra una richiesta e l'altra: il sito limita chi chiede troppo in fretta (errore 429)


def get(url: str, tries: int = 4):
    import urllib.error
    for i in range(tries):
        STATS['requests'] += 1
        time.sleep(PAUSE)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=40) as r:
                return json.loads(r.read())
        except Exception as e:
            if i == tries - 1:
                STATS['errors'] += 1
                print(f'ATTENZIONE {url}: {str(e)[:120]}', flush=True)
                return None
            limited = isinstance(e, urllib.error.HTTPError) and e.code == 429
            time.sleep(30 * (i + 1) if limited else 2 * (i + 1))


def season_code(day: dt.date) -> str:
    """Stagione Eurolega di un giorno: da luglio a giugno (E2026 = 2026-27)."""
    return f'E{day.year if day.month >= 7 else day.year - 1}'


def rome_date(utc_iso: str) -> str:
    return dt.datetime.fromisoformat(utc_iso.replace('Z', '+00:00')).astimezone(ROME).date().isoformat()


def schedule(season: str) -> list[dict]:
    """Calendario della stagione: [{id, code, date (Roma), utc, round, phase, played, home, away}] con le squadre."""
    x = get(f'{API}/v2/competitions/E/seasons/{season}/games') or {}
    out = []
    for g in x.get('data') or []:
        if not g.get('local') or not g.get('road') or g['local']['club'].get('isVirtual') or g['road']['club'].get('isVirtual'):
            continue
        team = lambda s: {'id': g[s]['club']['code'], 'name': g[s]['club']['name'], 'short': g[s]['club'].get('editorialName') or g[s]['club'].get('abbreviatedName'),
                          'abbr': g[s]['club'].get('tvCode') or g[s]['club']['code'], 'crest': (g[s]['club'].get('images') or {}).get('crest'),
                          'score': g[s].get('score')}
        out.append({'id': f'{season}_{g["gameCode"]}', 'season': season, 'code': g['gameCode'], 'utc': g['utcDate'], 'date': rome_date(g['utcDate']),
                    'round': g.get('round'), 'phase': (g.get('phaseType') or {}).get('code'), 'played': bool(g.get('played')),
                    'home': team('local'), 'away': team('road')})
    return out


def people(season: str) -> dict:
    """Giocatori della stagione: {id: {name, pos (G/F/C), team, photo, active}} (id come nei tabellini: P + codice)."""
    x = get(f'{API}/v2/competitions/E/seasons/{season}/people?personType=J') or {}
    out = {}
    for r in x.get('data') or []:
        pid = 'P' + r['person']['code']
        name = _name(r['person'].get('name') or '')
        cur = out.get(pid)
        if cur and cur['active'] and not r.get('active'):
            continue          # chi ha cambiato squadra: conta il contratto attivo
        out[pid] = {'name': name, 'pos': ROLE.get((r.get('positionName') or '').lower()), 'team': (r.get('club') or {}).get('code'),
                    'photo': (r.get('images') or {}).get('headshot'), 'active': bool(r.get('active')), 'no': r.get('dorsal')}
    return out


def _name(s: str) -> str:
    """'MOTLEY, JOHNATHAN' → 'Johnathan Motley'."""
    s = s.strip()
    if ',' in s:
        last, first = [x.strip() for x in s.split(',', 1)]
        s = f'{first} {last}'
    return ' '.join(_word(w) for w in s.split())


ROMAN = {'II', 'III', 'IV', 'V'}


def _word(w: str) -> str:
    if w.upper() in ROMAN:
        return w.upper()
    out = w if not (w.isupper() or w.islower()) else '-'.join(x[:1].upper() + x[1:].lower() for x in w.split('-'))
    if out.startswith('Mc') and len(out) > 2:
        out = 'Mc' + out[2:3].upper() + out[3:]
    return out


def fix_name(name: str) -> str:
    """Nomi già salvati nell'archivio con la vecchia scrittura ('Jimmy Clark Iii' → 'Jimmy Clark III')."""
    return ' '.join(_word(w) for w in (name or '').split())


def _minutes(m) -> float:
    if not m or not isinstance(m, str) or ':' not in m:
        return 0.0
    a, b = m.split(':', 1)
    try:
        return round(int(a) + int(b) / 60, 2)
    except ValueError:
        return 0.0


def boxscore(game: dict, roles: dict) -> dict | None:
    """Tabellino ufficiale → partita dell'archivio (stesso formato NBA). None se incompleto."""
    x = get(f'{LIVE}/Boxscore?gamecode={game["code"]}&seasoncode={game["season"]}')
    return parse_boxscore(x, game, roles)


def parse_boxscore(x: dict | None, game: dict, roles: dict) -> dict | None:
    if not x or len(x.get('Stats') or []) != 2:
        return None
    home, away = game['home']['id'], game['away']['id']
    players, dnp, teams = [], [], {}
    for side in x['Stats']:
        rows = side.get('PlayersStats') or []
        if not rows:
            return None
        tid = (rows[0].get('Team') or '').strip()
        if tid not in (home, away):
            return None
        tot = {'pts': 0.0, 'fga': 0.0, 'oreb': 0.0, 'tov': 0.0, 'fta': 0.0}
        for r in rows:
            pid = (r.get('Player_ID') or '').strip()
            mins = _minutes(r.get('Minutes'))
            if mins <= 0:
                dnp.append({'id': pid, 'name': _name(r.get('Player') or ''), 'team': tid})
                continue
            fg2a, fg2m = r.get('FieldGoalsAttempted2') or 0, r.get('FieldGoalsMade2') or 0
            tpa, tpm = r.get('FieldGoalsAttempted3') or 0, r.get('FieldGoalsMade3') or 0
            p = {'id': pid, 'name': _name(r.get('Player') or ''), 'team': tid, 'role': (roles.get(pid) or {}).get('pos'),
                 'starter': bool(r.get('IsStarter')), 'min': mins, 'pts': float(r.get('Points') or 0), 'reb': float(r.get('TotalRebounds') or 0),
                 'ast': float(r.get('Assistances') or 0), 'stl': float(r.get('Steals') or 0), 'blk': float(r.get('BlocksFavour') or 0),
                 'fga': float(fg2a + tpa), 'fgm': float(fg2m + tpm), 'tpa': float(tpa), 'tpm': float(tpm),
                 'fta': float(r.get('FreeThrowsAttempted') or 0), 'ftm': float(r.get('FreeThrowsMade') or 0),
                 'tov': float(r.get('Turnovers') or 0), 'oreb': float(r.get('OffensiveRebounds') or 0), **Q1_ZERO}
            players.append(p)
            for k in tot:
                tot[k] += p[k]
        teams[tid] = tot
    if set(teams) != {home, away}:
        return None
    for tid, opp in ((home, away), (away, home)):
        t = teams[tid]
        t['poss'] = round(t['fga'] - t['oreb'] + t['tov'] + 0.44 * t['fta'], 2)
        t['opp'] = opp
    for p in players:
        p.pop('tov'); p.pop('oreb')
    return {'id': game['id'], 'date': game['date'], 'utc': game['utc'], 'teams': teams, 'home': home, 'players': players, 'dnp': dnp,
            'phase': game.get('phase'), 'round': game.get('round')}
