"""Dati di stagione: archivio compatto delle partite, ritmo, difesa di squadra e
DvP (difesa contro il ruolo), dalla specifica §5 e §14.

Tutti i valori di difesa sono "depurati dal ritmo": si misurano per 100 possessi,
così una squadra che gioca veloce non sembra concedere di più solo perché ha
più azioni."""
from __future__ import annotations
from .parse import parse_boxscore, first_quarter_stats

ROLE_OF = {'PG': 'G', 'SG': 'G', 'G': 'G', 'SF': 'F', 'PF': 'F', 'F': 'F', 'C': 'C',
           'G-F': 'G', 'F-G': 'F', 'F-C': 'F', 'C-F': 'C'}
ROLES = ('G', 'F', 'C')
# Statistiche di base da cui si ricavano tutti i mercati
STATS = ('pts', 'reb', 'ast', 'stl', 'blk', 'fga', 'fgm', 'tpa', 'tpm', 'fta', 'ftm', 'q1pts', 'q1reb', 'q1ast')

def role(pos: str | None) -> str | None:
    return ROLE_OF.get((pos or '').upper())

def possessions(t: dict) -> float:
    """Stima dei possessi di una squadra in una partita (formula standard)."""
    return t['fga'] - t['oreb'] + t['tov'] + 0.44 * t['fta']

def compact_game(summary: dict, event_id: str, date: str) -> dict | None:
    """Riassunto di una partita finita: righe giocatore (con 1° quarto) e totali squadra.
    None se il box score è incompleto (meglio nessun dato che dati sbagliati)."""
    rows = parse_boxscore(summary)
    if not rows:
        return None
    q1 = first_quarter_stats(summary)
    teams: dict[str, dict] = {}
    players = []
    for r in rows:
        if r['didNotPlay'] or not r.get('min'):
            continue
        if any(r.get(k) is None for k in ('pts', 'reb', 'ast', 'stl', 'blk', 'fga', 'fgm', 'tpa', 'tpm', 'fta', 'ftm', 'oreb', 'tov')):
            return None
        q = q1.get(r['athleteId'], {'pts': 0.0, 'reb': 0.0, 'ast': 0.0})
        p = {'id': r['athleteId'], 'name': r['name'], 'team': r['teamId'], 'pos': r['pos'], 'role': role(r['pos']),
             'starter': r['starter'], 'min': r['min'], 'q1pts': q['pts'], 'q1reb': q['reb'], 'q1ast': q['ast']}
        for k in ('pts', 'reb', 'ast', 'stl', 'blk', 'fga', 'fgm', 'tpa', 'tpm', 'fta', 'ftm', 'oreb', 'tov'):
            p[k] = r[k]
        players.append(p)
        t = teams.setdefault(r['teamId'], {k: 0.0 for k in ('pts', 'fga', 'oreb', 'tov', 'fta')})
        for k in t:
            t[k] += r[k]
    if len(teams) != 2:
        return None
    # Totali ufficiali di squadra (includono rimbalzi e palle perse "di squadra")
    for bt in summary.get('boxscore', {}).get('teams', []):
        tid = (bt.get('team') or {}).get('id')
        if tid not in teams:
            continue
        st = {x.get('name'): x.get('displayValue') for x in bt.get('statistics', [])}
        fg = (st.get('fieldGoalsMade-fieldGoalsAttempted') or '').split('-')
        ft = (st.get('freeThrowsMade-freeThrowsAttempted') or '').split('-')
        try:
            teams[tid].update({'fga': float(fg[1]), 'fta': float(ft[1]), 'oreb': float(st['offensiveRebounds']),
                               'tov': float(st.get('totalTurnovers') or st['turnovers'])})
        except (KeyError, IndexError, ValueError, TypeError):
            pass  # restano le somme dei giocatori
    a, b = list(teams)
    for me, opp in ((a, b), (b, a)):
        teams[me]['poss'] = round(possessions(teams[me]), 2)
        teams[me]['opp'] = opp
    played = {p['id'] for p in players}
    dnp = [{'id': r['athleteId'], 'team': r['teamId']} for r in rows if r['athleteId'] not in played]
    out = {'id': event_id, 'date': date, 'teams': teams, 'players': players, 'dnp': dnp}
    out.update(game_meta(summary))
    return out


def game_meta(summary: dict) -> dict:
    """Squadra di casa e prezzi di chiusura DraftKings (per i mercati di squadra)."""
    from .parse import game_market
    home = None
    for c in ((summary.get('header') or {}).get('competitions') or [{}])[0].get('competitors', []):
        if c.get('homeAway') == 'home':
            home = (c.get('team') or {}).get('id')
    odds = None
    for o in summary.get('pickcenter') or []:
        if str((o.get('provider') or {}).get('id')) == '100':
            odds = game_market(o)
    return {'home': home, 'odds': odds}

# ── Ritmo e difesa di squadra ────────────────────────────────

def team_tables(games: list[dict]) -> dict:
    """Per ogni squadra: possessi medi (ritmo) e statistiche concesse per 100 possessi
    degli avversari, per ogni statistica di base. Più le medie di lega."""
    acc: dict[str, dict] = {}
    for g in games:
        for tid, t in g['teams'].items():
            opp = t['opp']
            a = acc.setdefault(tid, {'games': 0, 'poss': 0.0, 'opp_poss': 0.0, 'allowed': {k: 0.0 for k in STATS}})
            a['games'] += 1
            a['poss'] += t['poss']
            a['opp_poss'] += g['teams'][opp]['poss']
            for p in g['players']:
                if p['team'] == opp:
                    for k in STATS:
                        a['allowed'][k] += p[k]
    out = {}
    for tid, a in acc.items():
        if not a['games'] or not a['opp_poss']:
            continue
        out[tid] = {'games': a['games'], 'pace': a['poss'] / a['games'],
                    'allowed100': {k: a['allowed'][k] / a['opp_poss'] * 100 for k in STATS}}
    league = {'pace': _avg([t['pace'] for t in out.values()]),
              'allowed100': {k: _avg([t['allowed100'][k] for t in out.values()]) for k in STATS}}
    return {'teams': out, 'league': league}

def pace_factor(tables: dict, team_a: str, team_b: str) -> float:
    """Ritmo previsto della partita rispetto alla media di lega."""
    t = tables['teams']; lg = tables['league']['pace']
    if team_a not in t or team_b not in t or not lg:
        return 1.0
    return ((t[team_a]['pace'] + t[team_b]['pace']) / 2) / lg

def team_def_factor(tables: dict, defense: str, stats: list[str]) -> float:
    """Quanto concede una difesa per le statistiche del mercato, rispetto alla lega."""
    t = tables['teams'].get(defense); lg = tables['league']['allowed100']
    if not t:
        return 1.0
    num = sum(t['allowed100'][k] for k in stats); den = sum(lg[k] for k in stats)
    return num / den if den else 1.0

# ── DvP: difesa contro il ruolo ──────────────────────────────

def dvp_table(games: list[dict]) -> dict:
    """Per ogni squadra e ruolo (G, F, C): quanto concede per 100 possessi degli
    avversari, per statistica di base. Con medie di lega e numero di partite."""
    acc: dict[tuple, dict] = {}
    poss: dict[str, float] = {}
    count: dict[str, int] = {}
    for g in games:
        for tid, t in g['teams'].items():
            opp = t['opp']
            poss[tid] = poss.get(tid, 0.0) + g['teams'][opp]['poss']
            count[tid] = count.get(tid, 0) + 1
            for p in g['players']:
                if p['team'] != opp or p['role'] not in ROLES:
                    continue
                a = acc.setdefault((tid, p['role']), {k: 0.0 for k in STATS})
                for k in STATS:
                    a[k] += p[k]
    table: dict[str, dict] = {}
    for tid in poss:
        table[tid] = {}
        for r in ROLES:
            a = acc.get((tid, r), {k: 0.0 for k in STATS})
            table[tid][r] = {k: a[k] / poss[tid] * 100 for k in STATS}
    league = {r: {k: _avg([table[t][r][k] for t in table]) for k in STATS} for r in ROLES}
    return {'teams': table, 'league': league, 'games': count}

def dvp(dvp_tab: dict, defense: str, role_: str, stats: list[str], tables: dict | None = None) -> dict | None:
    """DvP per un mercato: posizione 1–30 (30 = concede di più), valore concesso a
    partita, media di lega, differenza %, fattore, etichetta a parole."""
    teams = dvp_tab['teams']
    if defense not in teams or role_ not in ROLES:
        return None
    vals = {t: sum(teams[t][role_][k] for k in stats) for t in teams}
    league = sum(dvp_tab['league'][role_][k] for k in stats)
    if not league:
        return None
    mine = vals[defense]
    # rank: 1 = concede meno, N = concede di più (in parità si ordina per id: stabile)
    order = sorted(vals, key=lambda t: (vals[t], t))
    rank = order.index(defense) + 1
    n = len(order)
    if n != 30:
        rank = round(1 + (rank - 1) * 29 / max(n - 1, 1))  # riportato su scala 1–30
    pace = tables['teams'][defense]['pace'] if tables and defense in tables['teams'] else 100.0
    lg_pace = tables['league']['pace'] if tables else 100.0
    return {'rank': rank, 'per100': round(mine, 3), 'leaguePer100': round(league, 3),
            'perGame': round(mine * pace / 100, 2), 'leaguePerGame': round(league * lg_pace / 100, 2),
            'diffPct': round((mine / league - 1) * 100, 1), 'factor': mine / league, 'label': dvp_label(rank)}

def dvp_label(rank: int) -> str:
    if rank >= 24: return 'La soffre molto'
    if rank >= 18: return 'La soffre'
    if rank >= 13: return 'Nella media'
    if rank >= 7: return 'La limita'
    return 'La limita molto'

def _avg(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else 0.0
