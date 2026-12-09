"""Lettura dei dati ESPN (NBA) in strutture semplici.
Funzioni pure: ricevono il JSON di ESPN, restituiscono dizionari puliti.
Se un dato manca si restituisce None, mai un valore inventato."""
from __future__ import annotations
import re

# ── Utilità ──────────────────────────────────────────────────

def _num(v):
    """'31' → 31.0, '--' o '' → None."""
    try:
        if v is None:
            return None
        s = str(v).strip()
        if s in ('', '--', '-'):
            return None
        return float(s)
    except ValueError:
        return None

def _pair(v):
    """'7-11' → (7.0, 11.0); valori non validi → (None, None)."""
    if not v or '-' not in str(v):
        return None, None
    a, b = str(v).split('-', 1)
    return _num(a), _num(b)

def american_to_decimal(am) -> float | None:
    """Quota americana → decimale (-118 → 1.847, +150 → 2.5)."""
    a = _num(am)
    if a is None or a == 0:
        return None
    return round(1 + (100 / abs(a) if a < 0 else a / 100), 4)

def no_vig(over_dec, under_dec):
    """Probabilità dell'Over senza il margine del bookmaker."""
    if not over_dec or not under_dec:
        return None
    io, iu = 1 / over_dec, 1 / under_dec
    return io / (io + iu)

# ── Partite del giorno ───────────────────────────────────────

def parse_scoreboard(sb: dict) -> list[dict]:
    games = []
    for ev in sb.get('events', []):
        comp = ev['competitions'][0]
        teams = {}
        for c in comp.get('competitors', []):
            t = c.get('team', {})
            teams[c['homeAway']] = {
                'id': t.get('id'), 'abbr': t.get('abbreviation'), 'name': t.get('displayName'),
                'short': t.get('shortDisplayName') or t.get('name'),
                'color': '#' + t['color'] if t.get('color') else None,
                'logo': t.get('logo'), 'score': _num(c.get('score')),
            }
        st = comp.get('status', {}).get('type', {})
        odds = None
        for o in comp.get('odds', []) or []:
            if str(o.get('provider', {}).get('id')) == '100':  # DraftKings
                odds = {
                    'total': _num(o.get('overUnder')),
                    'spreadHome': _spread_home(o, teams),
                    'details': o.get('details'),
                    **game_market(o),
                }
        games.append({
            'id': ev['id'], 'date': ev.get('date'),
            'state': st.get('state'),            # pre | in | post
            'statusName': st.get('name'), 'detail': st.get('shortDetail'),
            'completed': bool(st.get('completed')),
            'home': teams.get('home'), 'away': teams.get('away'),
            'odds': odds,
        })
    return games

def _line(v):
    """'o232.5' / 'u232.5' / '+3.5' / '-3.5' → numero"""
    if v is None:
        return None
    return _num(str(v).lstrip('ou'))

def game_market(o: dict) -> dict:
    """Prezzi di chiusura DraftKings dei mercati di squadra (stessa forma nel tabellone e nel riepilogo).
    Quote decimali; None dove mancano. Il campo 'spreadHome' è l'handicap della squadra di casa."""
    ps, tot, ml = o.get('pointSpread') or {}, o.get('total') or {}, o.get('moneyline') or {}
    cl = lambda d, side: ((d.get(side) or {}).get('close') or {})
    out = {
        'spreadLine': _line(cl(ps, 'home').get('line')),
        'spreadHomeOdds': american_to_decimal(cl(ps, 'home').get('odds')),
        'spreadAwayOdds': american_to_decimal(cl(ps, 'away').get('odds')),
        'totalLine': _line(cl(tot, 'over').get('line')),
        'overOdds': american_to_decimal(cl(tot, 'over').get('odds')),
        'underOdds': american_to_decimal(cl(tot, 'under').get('odds')),
        'mlHome': american_to_decimal(cl(ml, 'home').get('odds')),
        'mlAway': american_to_decimal(cl(ml, 'away').get('odds')),
    }
    # coerenza: la linea del totale deve essere la stessa per Over e Under, l'handicap opposto tra le squadre
    if _line(cl(tot, 'under').get('line')) not in (None, out['totalLine']):
        out.update(totalLine=None, overOdds=None, underOdds=None)
    al = _line(cl(ps, 'away').get('line'))
    if out['spreadLine'] is not None and al is not None and abs(al + out['spreadLine']) > 1e-9:
        out.update(spreadLine=None, spreadHomeOdds=None, spreadAwayOdds=None)
    return out

def _spread_home(o, teams):
    """Handicap della squadra di casa (negativo = favorita)."""
    sp = _num(o.get('spread'))
    if sp is None:
        return None
    home_fav = (o.get('homeTeamOdds') or {}).get('favorite')
    away_fav = (o.get('awayTeamOdds') or {}).get('favorite')
    if home_fav:
        return -abs(sp)
    if away_fav:
        return abs(sp)
    return sp

# ── Box score di una partita ─────────────────────────────────

BOX_MAP = {'MIN': 'min', 'PTS': 'pts', 'REB': 'reb', 'AST': 'ast', 'TO': 'tov', 'STL': 'stl',
           'BLK': 'blk', 'OREB': 'oreb', 'DREB': 'dreb', 'PF': 'pf'}
BOX_PAIRS = {'FG': ('fgm', 'fga'), '3PT': ('tpm', 'tpa'), 'FT': ('ftm', 'fta')}

def parse_boxscore(summary: dict) -> list[dict]:
    """Una riga per giocatore. didNotPlay=True per chi non è sceso in campo."""
    out = []
    for team in summary.get('boxscore', {}).get('players', []):
        tid = team.get('team', {}).get('id')
        for block in team.get('statistics', []):
            labels = block.get('labels') or block.get('names') or []
            for a in block.get('athletes', []):
                ath = a.get('athlete', {})
                row = {'athleteId': ath.get('id'), 'name': ath.get('displayName'), 'teamId': tid,
                       'pos': (ath.get('position') or {}).get('abbreviation'),
                       'starter': bool(a.get('starter')),
                       'didNotPlay': bool(a.get('didNotPlay')) or not a.get('stats')}
                for lab, val in zip(labels, a.get('stats') or []):
                    if lab in BOX_MAP:
                        row[BOX_MAP[lab]] = _num(val)
                    elif lab in BOX_PAIRS:
                        m, t = _pair(val)
                        row[BOX_PAIRS[lab][0]], row[BOX_PAIRS[lab][1]] = m, t
                out.append(row)
    return out

def first_quarter_stats(summary: dict) -> dict[str, dict]:
    """Punti, rimbalzi e assist del 1° quarto dalla cronaca azione per azione.
    Punti: dal valore del canestro (scoreValue) attribuito al primo partecipante.
    Assist: secondo partecipante di un canestro con 'assists' nel testo.
    Rimbalzi: azioni di tipo rimbalzo con un giocatore."""
    stats: dict[str, dict] = {}
    def add(pid, k, v=1):
        if not pid:
            return
        s = stats.setdefault(pid, {'pts': 0.0, 'reb': 0.0, 'ast': 0.0})
        s[k] += v
    for p in summary.get('plays', []):
        if (p.get('period') or {}).get('number') != 1:
            continue
        parts = [x.get('athlete', {}).get('id') for x in p.get('participants', []) or []]
        typ = ((p.get('type') or {}).get('text') or '').lower()
        text = (p.get('text') or '').lower()
        if p.get('scoringPlay') and parts:
            add(parts[0], 'pts', float(p.get('scoreValue') or 0))
            if len(parts) > 1 and 'assist' in text:
                add(parts[1], 'ast')
        elif 'rebound' in typ and parts and 'team' not in typ:
            add(parts[0], 'reb')
    return stats

# ── Storico di un giocatore ──────────────────────────────────

GL_MAP = {'MIN': 'min', 'REB': 'reb', 'AST': 'ast', 'BLK': 'blk', 'STL': 'stl', 'PF': 'pf', 'TO': 'tov', 'PTS': 'pts'}
GL_PAIRS = {'FG': ('fgm', 'fga'), '3PT': ('tpm', 'tpa'), 'FT': ('ftm', 'fta')}

def parse_gamelog(g: dict, season_type: str = 'Regular Season') -> list[dict]:
    """Partite giocate nella stagione (solo il tipo richiesto), dalla più recente.
    Ogni riga: data, avversario, casa/trasferta, risultato e statistiche."""
    labels = g.get('labels', [])
    meta = g.get('events', {})
    rows = []
    for st in g.get('seasonTypes', []):
        if season_type not in (st.get('displayName') or ''):
            continue
        for cat in st.get('categories', []):
            for ev in cat.get('events', []):
                m = meta.get(ev.get('eventId'), {})
                row = {'eventId': ev.get('eventId'), 'date': (m.get('gameDate') or '')[:10],
                       'home': m.get('atVs') == 'vs', 'oppId': (m.get('opponent') or {}).get('id'),
                       'oppAbbr': (m.get('opponent') or {}).get('abbreviation'), 'result': m.get('gameResult')}
                for lab, val in zip(labels, ev.get('stats', [])):
                    if lab in GL_MAP:
                        row[GL_MAP[lab]] = _num(val)
                    elif lab in GL_PAIRS:
                        a, b = _pair(val)
                        row[GL_PAIRS[lab][0]], row[GL_PAIRS[lab][1]] = a, b
                rows.append(row)
    # dedup (una partita compare una sola volta) e ordine dalla più recente
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: r['date'], reverse=True):
        if r['eventId'] in seen:
            continue
        seen.add(r['eventId']); out.append(r)
    return out

# ── Infortuni ────────────────────────────────────────────────

INJURY_IT = {
    'shoulder': 'spalla', 'toe': 'dito del piede', 'calf': 'polpaccio', 'foot': 'piede', 'knee': 'ginocchio',
    'hamstring': 'bicipite femorale', 'hand': 'mano', 'illness': 'malattia', 'back': 'schiena', 'leg': 'gamba',
    'ankle': 'caviglia', 'heel': 'tallone', 'thumb': 'pollice', 'groin': 'inguine', 'achilles': "tendine d'Achille",
    'not injury related': 'motivi non legati a infortuni', 'personal': 'motivi personali', 'hip': 'anca',
    'suspension': 'squalifica', 'wrist': 'polso', 'elbow': 'gomito', 'finger': 'dito', 'concussion': 'commozione cerebrale',
    'rest': 'riposo', 'quadriceps': 'quadricipite', 'quad': 'quadricipite', 'abdomen': 'addome', 'ribs': 'costole',
    'neck': 'collo', 'face': 'viso', 'eye': 'occhio', 'chest': 'petto', 'oblique': 'obliquo', 'shin': 'tibia',
    'adductor': 'adduttore', 'lower body': 'parte inferiore del corpo', 'upper body': 'parte superiore del corpo',
}
DETAIL_IT = {
    'strain': 'stiramento', 'sprain': 'distorsione', 'soreness': 'dolore', 'fracture': 'frattura', 'surgery': 'operazione',
    'contusion': 'contusione', 'tear': 'lesione', 'tendinitis': 'tendinite', 'inflammation': 'infiammazione',
    'bruise': 'contusione', 'tightness': 'contrattura', 'spasms': 'spasmi', 'dislocation': 'lussazione', 'torn': 'lesione',
    'impingement': 'conflitto articolare', 'bone bruise': 'edema osseo', 'stress reaction': 'reazione da stress',
}

def injury_status(it: dict) -> str:
    """Stato affidabile: ESPN a volte marca "Out" chi in realtà è una decisione
    dell'ultimo momento (fantasyStatus GTD). Si usa il campo più preciso."""
    fs = (((it.get('details') or {}).get('fantasyStatus') or {}).get('abbreviation') or '').upper()
    raw = (it.get('status') or '').strip()
    if fs == 'GTD':
        return 'Questionable'
    if fs == 'OUT':
        return 'Out'
    return raw or 'Active'

def injury_it(it: dict) -> str | None:
    """Tipo di infortunio in italiano, es. "polpaccio (stiramento)"."""
    d = it.get('details') or {}
    typ = INJURY_IT.get((d.get('type') or '').strip().lower())
    det = DETAIL_IT.get((d.get('detail') or '').strip().lower())
    if not typ:
        return None
    return f'{typ} ({det})' if det else typ

def parse_injuries(inj: dict) -> dict[str, dict]:
    """athleteId → {status, it (tipo in italiano), returnDate, date, name, team}."""
    out = {}
    for team in inj.get('injuries', []):
        for it in team.get('injuries', []):
            ath = it.get('athlete', {})
            pid = None
            for l in ath.get('links', []):
                m = re.search(r'/id/(\d+)', l.get('href', ''))
                if m:
                    pid = m.group(1); break
            if not pid:
                continue
            out[pid] = {'status': injury_status(it), 'it': injury_it(it), 'returnDate': (it.get('details') or {}).get('returnDate'),
                        'date': it.get('date'), 'name': ath.get('displayName'), 'team': team.get('displayName')}
    return out

# ── Linee DraftKings sui giocatori ───────────────────────────

PROP_MARKETS = {
    'Total Points': 'pts', 'Total Rebounds': 'reb', 'Total Assists': 'ast',
    'Total 3-Point Field Goals': 'tpm', 'Total Steals': 'stl', 'Total Blocks': 'blk',
    'Total Points and Rebounds': 'pr', 'Total Points and Assists': 'pa',
    'Total Assists and Rebounds': 'ra', 'Total Points, Rebounds, and Assists': 'pra',
    'Total Steals and Blocks': 'sb',
}

def _athlete_id(ref: str | None):
    m = re.search(r'/athletes/(\d+)', ref or '')
    return m.group(1) if m else None

def parse_propbets(items: list[dict]) -> dict[str, dict]:
    """athleteId → {mercato: {line, over, under, pOverMarket}}.
    ESPN dà ogni mercato come due righe con la stessa linea: prima l'Over,
    poi l'Under. Le coppie non pulite (linee diverse, righe dispari) si scartano."""
    groups: dict[tuple, list] = {}
    for it in items:
        mk = PROP_MARKETS.get((it.get('type') or {}).get('name'))
        pid = _athlete_id((it.get('athlete') or {}).get('$ref'))
        if not mk or not pid:
            continue
        groups.setdefault((pid, mk), []).append(it)
    out: dict[str, dict] = {}
    for (pid, mk), rows in groups.items():
        if len(rows) != 2:
            continue
        lines = [_num(((r.get('odds') or {}).get('total') or {}).get('value')) for r in rows]
        if lines[0] is None or lines[0] != lines[1]:
            continue
        dec = [american_to_decimal(((r.get('odds') or {}).get('american') or {}).get('value')) for r in rows]
        if not all(dec):
            continue
        out.setdefault(pid, {})[mk] = {'line': lines[0], 'over': dec[0], 'under': dec[1],
                                       'pOverMarket': round(no_vig(dec[0], dec[1]), 4)}
    return out
