"""Costruzione del tabellone di una partita: per ogni giocatore e mercato,
proiezione, linea, probabilità, quota minima, EV, percentuali, H2H, DvP e stella.
Funzioni pure: tutti i dati arrivano già scaricati."""
from __future__ import annotations
import math
from . import model as M
from . import model2 as M2
from . import season as S

# Mercati dell'app: chiave → (gruppo, etichetta, statistiche di base per difesa/DvP)
APP_MARKETS = {
    'pts': ('Principali', 'Punti', ['pts']), 'reb': ('Principali', 'Rimbalzi', ['reb']), 'ast': ('Principali', 'Assist', ['ast']),
    'pr': ('Combo', 'Punti + Rimbalzi', ['pts', 'reb']), 'pa': ('Combo', 'Punti + Assist', ['pts', 'ast']),
    'ra': ('Combo', 'Rimbalzi + Assist', ['reb', 'ast']), 'pra': ('Combo', 'Punti + Rimbalzi + Assist', ['pts', 'reb', 'ast']),
    'q1pts': ('1° quarto', 'Punti 1° quarto', ['q1pts']), 'q1reb': ('1° quarto', 'Rimbalzi 1° quarto', ['q1reb']),
    'q1ast': ('1° quarto', 'Assist 1° quarto', ['q1ast']),
    'stl': ('Difesa', 'Rubate', ['stl']), 'blk': ('Difesa', 'Stoppate', ['blk']), 'sb': ('Difesa', 'Rubate + Stoppate', ['stl', 'blk']),
    'fga': ('Tiri', 'Tiri dal campo tentati', ['fga']), 'fgm': ('Tiri', 'Tiri dal campo realizzati', ['fgm']),
    'fg2a': ('Tiri', 'Tiri da 2 tentati', ['fga']), 'fg2m': ('Tiri', 'Tiri da 2 realizzati', ['fgm']),
    'tpa': ('Tiri', 'Tiri da 3 tentati', ['tpa']), 'tpm': ('Tiri', 'Tiri da 3 realizzati', ['tpm']),
    'fta': ('Tiri', 'Tiri liberi tentati', ['fta']), 'ftm': ('Tiri', 'Tiri liberi realizzati', ['ftm']),
}
Q1 = {'q1pts', 'q1reb', 'q1ast'}
DOUBTFUL = {'questionable', 'doubtful', 'day-to-day', 'game-time decision'}

def estimate_line(projection: float) -> float:
    """Linea stimata dall'app quando manca quella del bookmaker: il mezzo punto
    più vicino alla proiezione (es. 6,2 → 6,5; 6,8 → 6,5), mai sotto 0,5."""
    return max(0.5, math.floor(projection) + 0.5)

def rotation(games: list[dict], min_minutes: float = 10.0, window: int = 10) -> bool:
    """Giocatore in rotazione: media di almeno 10 minuti nelle ultime 10 partite giocate."""
    played = [g for g in games if (g.get('min') or 0) > 0][:window]
    return bool(played) and sum(g['min'] for g in played) / len(played) >= min_minutes

def build_player(player: dict, games: list[dict], *, season_games: list[dict], q1_games: list[dict],
                 opp_id: str, home: bool, props: dict | None, status: str | None,
                 pace: float, tables: dict, dvp_tab: dict, absence: dict, b2b: bool,
                 career_vs_opp: list[dict] | None = None, ctx2: dict | None = None,
                 use_v2: bool = True, cal: dict | None = None) -> dict:
    """Scheda di un giocatore per stasera.

    games: ultime partite (stagione in corso + precedente), dalla più recente.
    season_games: solo stagione in corso. q1_games: partite con statistiche del 1° quarto.
    absence: {stat: effetto} per i compagni assenti. props: linee DraftKings del giocatore.
    Eurolega: use_v2=False (il modello v2 è tarato sulle linee DraftKings NBA) e cal = taratura dell'Eurolega."""
    cal = M2.CAL if cal is None else cal
    role = S.role(player.get('pos'))
    out = {'id': player['id'], 'name': player['name'], 'pos': player.get('pos'), 'role': role,
           'status': status or 'Active', 'headshot': player.get('headshot'),
           'min': _avg([g['min'] for g in games[:10] if (g.get('min') or 0) > 0]),
           'gamesSeason': len([g for g in season_games if (g.get('min') or 0) > 0]), 'markets': {}}
    for mk, (_grp, _lab, def_stats) in APP_MARKETS.items():
        src = q1_games if mk in Q1 else games
        vals = M.series(src, mk)
        if len(vals) < 3:
            continue  # troppo poche partite: nessun numero piuttosto che numeri inaffidabili
        d = S.dvp(dvp_tab, opp_id, role, def_stats, tables) if role else None
        eff = sum(absence.get(k, 0.0) for k in M.MARKETS[mk]) / len(M.MARKETS[mk])
        proj = M.project(src, mk, home=None if mk in Q1 else home, pace_factor=pace,
                         team_def_factor=S.team_def_factor(tables, opp_id, def_stats),
                         dvp_factor=d['factor'] if d else 1.0, absence_effect=eff, back_to_back=b2b)
        if not proj:
            continue
        dk = (props or {}).get(mk)
        # modello v2 (tarato sulle linee vere DraftKings) per i mercati principali
        v2 = M2.project(src, mk, b2b=b2b, **(ctx2 or {})) if use_v2 and mk in M2.MARKETS2 else None
        if v2:
            v2 = {'projection': v2['projection'], 'sd': v2['sd'], 'wm': M2.PARAMS['wm'], 'prior': M2.PARAMS['prior'][mk]}
            proj = dict(proj, projection=v2['projection'], sd=v2['sd'])
        line = dk['line'] if dk else estimate_line(proj['projection'])
        if not dk and mk in cal:
            # senza linea DraftKings: probabilità calibrata sul passato (stesso calcolo sul telefono)
            p_model = M2.p_cal(mk, proj['projection'], proj['sd'], line, M.hit_rate(vals, line, 20), cal)
            fin = {'p': p_model, 'pMarket': None}
        elif v2:
            p_model = M2.p_line(v2['projection'], v2['sd'], line)
            fin = {'p': M2.p_over(line, v2, dk), 'pMarket': dk.get('pOverMarket') if dk else None}
        else:
            p_model = M.p_over_model(vals, line, proj['projection'], proj['base'], proj['sd'])
            fin = M.p_over_final(p_model, dk, line, p_model)
        p_fin = _r(fin['p'])  # tutti i numeri mostrati partono dalla stessa probabilità arrotondata
        season_vals = M.series(season_games, mk) if mk not in Q1 else vals
        h2h_src = career_vs_opp if career_vs_opp is not None else [g for g in games if g.get('oppId') == opp_id]
        h2h_vals = M.series(h2h_src, mk) if mk not in Q1 else []
        rates = {f'L{n}': M.hit_rate(vals, line, n) for n in (5, 10, 20, 30, 50)}
        rates['season'] = M.hit_rate(season_vals, line)
        rates['h2h'] = M.hit_rate(h2h_vals, line)
        star_in = {'p': p_fin, 'hasDK': bool(dk), 'odds': dk['over'] if dk else None, 'projection': proj['projection'],
                   'line': line, 'l10': rates['L10'], 'season': rates['season'], 'dvpRank': d['rank'] if d else None,
                   'status': status, 'games': out['gamesSeason']}
        fails = M.star_fails(star_in)
        under_in = {'pUnder': _r(1 - p_fin) if p_fin is not None else None, 'hasDK': bool(dk), 'odds': dk['under'] if dk else None,
                    'projection': proj['projection'], 'line': line, 'l10': _under_rate(vals, line, 10),
                    'season': _under_rate(season_vals, line), 'dvpRank': d['rank'] if d else None, 'status': status, 'games': out['gamesSeason']}
        ufails = M.under_star_fails(under_in) if v2 else ['solo mercati principali']
        sus, sus_u = SUSPENDED.get(f'star|{mk}|over'), SUSPENDED.get(f'star|{mk}|under')
        if sus:
            fails = fails + [sus]
        if sus_u:
            ufails = ufails + [sus_u]
        out['markets'][mk] = {
            'projection': proj['projection'], 'base': proj['base'], 'sd': proj['sd'], 'seasonAvg': proj['seasonAvg'],
            'factors': proj['factors'], 'line': line, 'lineSource': 'dk' if dk else 'stima', 'dk': dk,
            'pModel': _r(p_model), 'p': p_fin, 'pMarket': _r(fin.get('pMarket')),
            'minOdds': M.min_odds(p_fin), 'ev': _r(M.ev(p_fin, dk['over'])) if dk else None,
            'rates': {k: _r(v) for k, v in rates.items()}, 'h2hGames': len(h2h_vals),
            'dvp': {k: v for k, v in d.items() if k != 'factor'} if d else None,
            'star': not fails, 'starFails': fails, 'starUnder': not ufails, 'underFails': ufails,
            'evUnder': _r(M.ev(1 - p_fin, dk['under'])) if dk and p_fin is not None else None,
            **({'v2': v2} if v2 else {}),
            **({'suspended': sus} if sus else {}),
            **({'cal': cal[mk]} if cal is not M2.CAL and mk in cal else {}),     # il telefono ricalcola con la stessa taratura
        }
        safe = M2.safe_line(mk, proj['projection'], proj['sd'], estimate_line(proj['projection']), vals, cal)
        if safe:
            out['markets'][mk]['safe'] = dict(safe, minOdds=M.min_odds(safe['p']))
    # al massimo un suggerimento per giocatore (Over o Under): quello con il valore migliore
    stars = [(mk, 'over', m['ev'], m['p']) for mk, m in out['markets'].items() if m['star']]
    stars += [(mk, 'under', m['evUnder'], 1 - m['p']) for mk, m in out['markets'].items() if m.get('starUnder')]
    best = max(stars, key=lambda x: ((x[2] if x[2] is not None else -1), x[3])) if stars else None
    for mk, m in out['markets'].items():
        m['star'] = bool(best and mk == best[0] and best[1] == 'over')
        m['starUnder'] = bool(best and mk == best[0] and best[1] == 'under')
    out['bestStar'] = best[0] if best else None
    out['bestSide'] = best[1] if best else None
    return out


def _under_rate(vals, line, n=None):
    xs = vals[:n] if n else vals
    return (sum(1 for v in xs if v < line) / len(xs)) if xs else None

def team_absence(season_archive: list[dict], team_id: str, out_ids: set[str],
                 recent_games: int = 10, min_played: int = 5, min_minutes: float = 20.0) -> dict:
    """Effetto assenze per statistica: volume a partita dei compagni "Out" rispetto
    al resto della squadra.

    Contano solo le assenze NUOVE: compagni che hanno giocato almeno 5 delle ultime
    10 partite della squadra con almeno 20 minuti di media. Chi è fuori da tempo è
    già "dentro" le partite recenti dei compagni: contarlo di nuovo gonfierebbe le
    proiezioni (doppio conteggio)."""
    games = sorted([g for g in season_archive if team_id in g['teams']], key=lambda g: g['date'], reverse=True)[:recent_games]
    if not games or not out_ids:
        return {}
    n = len(games)
    team_tot = {k: 0.0 for k in S.STATS}
    per_player: dict[str, list] = {}
    for g in games:
        for p in g['players']:
            if p['team'] != team_id:
                continue
            for k in S.STATS:
                team_tot[k] += p[k]
            if p['id'] in out_ids:
                per_player.setdefault(p['id'], []).append(p)
    regulars = {pid: rows for pid, rows in per_player.items()
                if len(rows) >= min_played and sum(r['min'] for r in rows) / len(rows) >= min_minutes}
    if not regulars:
        return {}
    eff = {}
    for k in S.STATS:
        freed = sum(sum(r[k] for r in rows) / len(rows) for rows in regulars.values())
        rest = team_tot[k] / n - freed
        eff[k] = M.absence_effect(freed, rest, k) if rest > 0 else 0.0
    return eff

def played_yesterday(archive: list[dict], team_id: str, yesterday: str) -> bool:
    return any(g['date'] == yesterday and team_id in g['teams'] for g in archive)

def _avg(xs):
    return round(sum(xs) / len(xs), 1) if xs else None

def _r(x, n=4):
    return round(x, n) if x is not None else None


def teammates_presence(season_archive: list[dict], team_id: str, injuries: dict | None = None,
                       min_games: int = 3, min_minutes: float = 15.0) -> dict:
    """Per il filtro "con / senza" un compagno: partite della squadra nella stagione in corso
    e, per i compagni importanti (almeno 3 partite e 15 minuti di media), le partite giocate."""
    games = sorted([g for g in season_archive if team_id in g['teams']], key=lambda g: g['date'])
    played: dict[str, dict] = {}
    for g in games:
        for p in g['players']:
            if p['team'] == team_id:
                x = played.setdefault(p['id'], {'name': p['name'], 'ev': [], 'min': 0.0})
                x['ev'].append(g['id']); x['min'] += p['min']
    mates = []
    for pid, x in played.items():
        n = len(x['ev'])
        if n >= min_games and x['min'] / n >= min_minutes:
            st = ((injuries or {}).get(pid) or {}).get('status') or 'Active'
            mates.append({'id': pid, 'name': x['name'], 'min': round(x['min'] / n, 1), 'games': n, 'status': st, 'ev': x['ev']})
    mates.sort(key=lambda m: -m['min'])
    return {'games': [g['id'] for g in games], 'mates': mates}


def league_index(season_archive: list[dict], team_abbr: dict, photos: dict, upcoming: list[dict]) -> list[dict]:
    """Elenco di tutti i giocatori della stagione per la ricerca nell'app: squadra attuale,
    medie stagionali, ultime 5 partite e, se c'è, la prossima partita già preparata."""
    rows: dict[str, dict] = {}
    for g in sorted(season_archive, key=lambda g: (g['date'], g['id'])):
        for p in g['players']:
            x = rows.setdefault(p['id'], {'id': p['id'], 'name': p['name'], 'g': []})
            x['name'] = p['name']; x['team'] = p['team']
            opp = g['teams'].get(p['team'], {}).get('opp')
            x['g'].append([g['date'], team_abbr.get(opp, ''), p['min'], p['pts'], p['reb'], p['ast'], p['tpm']])
    nxt = {}
    for u in upcoming:   # {'date', 'gameId', 'players': [ids], 'opp': {pid: abbr}}
        for pid in u['players']:
            nxt.setdefault(pid, {'date': u['date'], 'gameId': u['gameId'], 'opp': u['opp'].get(pid, '')})
    out = []
    for pid, x in rows.items():
        gs = x['g']
        n = len(gs)
        avg = lambda i: round(sum(r[i] for r in gs) / n, 1)
        out.append({'id': pid, 'name': x['name'], 'team': team_abbr.get(x['team'], ''), 'nbaId': photos.get(str(pid)),
                    'gp': n, 'min': avg(2), 'pts': avg(3), 'reb': avg(4), 'ast': avg(5), 'tpm': avg(6),
                    'last': [r[:2] + r[3:] for r in gs[-5:]][::-1], 'next': nxt.get(pid)})
    out.sort(key=lambda r: (-r['min'], r['name']))
    return out


# ── Pagella dei mercati ──────────────────────────────────────
# Mercati sospesi dalla pagella automatica (run_nba.report_card): {'star|pts|over': 'motivo', 'safe|reb|over': ...}
SUSPENDED: dict[str, str] = {}


# ── Stesso ruolo contro l'avversario ─────────────────────────
ROLES = ('G', 'F', 'C')


def role_vs_opp(season_archive: list[dict], lines: dict, opp_id: str, team_abbr: dict, max_games: int = 100, min_minutes: float = 10.0) -> dict:
    """Per ogni ruolo (G, F, C): i giocatori avversari che hanno affrontato questa squadra in tutte le sue partite
    della stagione, con le statistiche (stesse colonne del registro del giocatore) e le linee di riferimento
    di quella partita, se c'erano. {ruolo: [{'n': nome, 't': squadra, 'r': riga, 'l': {mercato: linea}}]}."""
    games = sorted([g for g in season_archive if opp_id in (g.get('teams') or {})], key=lambda g: (g['date'], g['id']), reverse=True)[:max_games]
    out = {r: [] for r in ROLES}
    for g in games:
        gl = lines.get(g['id']) or {}
        for p in g['players']:
            if p['team'] == opp_id or p.get('role') not in out or (p.get('min') or 0) < min_minutes:
                continue
            row = [g['date'], team_abbr.get(opp_id, ''), 1 if g.get('home') == p['team'] else 0] + \
                  [p.get(k) for k in ('min', 'pts', 'reb', 'ast', 'stl', 'blk', 'fga', 'fgm', 'tpa', 'tpm', 'fta', 'ftm', 'q1pts', 'q1reb', 'q1ast')] + [1]
            out[p['role']].append({'n': p['name'], 'id': p['id'], 't': team_abbr.get(p['team'], ''), 'r': row,
                                   'l': {k: v for k, v in (gl.get(p['id']) or {}).items()}})
    return out


# ── Probabile quintetto ──────────────────────────────────────
def probable_five(archive: list[dict], team_id: str, roster: list[dict], injuries: dict, photos: dict | None = None, last_n: int = 5) -> dict:
    """Quintetto probabile: i giocatori ancora a roster partiti più spesso titolari nelle ultime partite della squadra
    (a parità, chi gioca più minuti), senza chi stasera è fuori. Il quintetto vero si sa solo poco prima della palla a due.
    {'n': partite guardate, 'five': [{id, name, pos, no, nbaId, status, starts, min}]}"""
    games = sorted([g for g in archive if team_id in (g.get('teams') or {})], key=lambda g: (g['date'], g['id']), reverse=True)[:last_n]
    starts, mins = {}, {}
    for g in games:
        for p in g['players']:
            if p['team'] == team_id:
                starts[p['id']] = starts.get(p['id'], 0) + (1 if p.get('starter') else 0)
                mins.setdefault(p['id'], []).append(p.get('min') or 0)
    cands = []
    for a in roster:
        st = (injuries.get(a['id']) or {}).get('status')
        if st == 'Out' or a['id'] not in mins:
            continue
        cands.append((starts.get(a['id'], 0), sum(mins[a['id']]) / len(mins[a['id']]), a, st))
    cands.sort(key=lambda c: (-c[0], -c[1], c[2]['name'] or ''))
    five = [{'id': a['id'], 'name': a['name'], 'pos': a.get('pos'), 'no': a.get('jersey'), 'nbaId': (photos or {}).get(str(a['id'])),
             'status': st or 'Active', 'starts': s, 'min': round(m, 1)} for s, m, a, st in cands[:5]]
    return {'n': len(games), 'five': five}


# ── Ritmo e matchup della partita ────────────────────────────
MATCH_STATS = (('pts', 'Punti'), ('reb', 'Rimbalzi'), ('ast', 'Assist'), ('tpm', 'Triple'))
MATCH_MARKETS = ('pts', 'reb', 'ast', 'tpm', 'pra')
MATCH_MIN_AVG = {'pts': 10, 'reb': 4, 'ast': 3, 'tpm': 1.2, 'pra': 18}   # solo mercati in cui il giocatore conta davvero


def pace_info(tables: dict, home_id: str, away_id: str) -> dict | None:
    """Possessi medi a partita di ogni squadra (posizione 1–30: 1 = la più veloce) e ritmo previsto della partita."""
    t = (tables or {}).get('teams') or {}
    if home_id not in t or away_id not in t:
        return None
    order = sorted(t, key=lambda k: (-t[k]['pace'], k))
    scale = lambda r: round(1 + (r - 1) * 29 / max(len(order) - 1, 1)) if len(order) != 30 else r
    one = lambda k: {'pace': round(t[k]['pace'], 1), 'rank': scale(order.index(k) + 1)}
    return {'home': one(home_id), 'away': one(away_id), 'league': round(tables['league']['pace'], 1),
            'expected': round((t[home_id]['pace'] + t[away_id]['pace']) / 2, 1)}


def role_defense(dvp_tab: dict, tables: dict, team_id: str) -> dict | None:
    """Quanto concede la squadra a ogni ruolo (G, F, C): punti, rimbalzi, assist, triple a partita, con la posizione
    1–30 (30 = concede di più) e la media di lega."""
    if team_id not in (dvp_tab or {}).get('teams', {}):
        return None
    out = {}
    for r in S.ROLES:
        out[r] = {}
        for k, _ in MATCH_STATS:
            d = S.dvp(dvp_tab, team_id, r, [k], tables)
            if d:
                out[r][k] = {'v': d['perGame'], 'lg': d['leaguePerGame'], 'rank': d['rank']}
    return out


def matchups(players: list[dict], n: int = 6, min_minutes: float = 20.0) -> list[dict]:
    """Matchup migliori: giocatori con almeno 20 minuti di media il cui ruolo è concesso più della media dall'avversario
    (difesa contro il ruolo 20ª o peggio, almeno +8%). Un mercato per giocatore, il più favorevole."""
    out = []
    for p in players:
        if (p.get('min') or 0) < min_minutes or (p.get('status') or 'Active') in ('Out', 'Doubtful'):
            continue
        best = None
        for mk in MATCH_MARKETS:
            m = p['markets'].get(mk)
            d = m and m.get('dvp')
            if not d or d['rank'] < 20 or d['diffPct'] < 8 or (m.get('seasonAvg') or 0) < MATCH_MIN_AVG[mk]:
                continue
            if not best or d['diffPct'] > best[1]['diffPct']:
                best = (mk, d, m)
        if best:
            mk, d, m = best
            out.append({'playerId': p['id'], 'name': p['name'], 'team': p['team'], 'teamId': p.get('teamId'), 'opp': p['opp'], 'role': p.get('role'),
                        'nbaId': p.get('nbaId'), 'market': mk, 'rank': d['rank'], 'diffPct': d['diffPct'], 'perGame': d['perGame'],
                        'leaguePerGame': d['leaguePerGame'], 'avg': m.get('seasonAvg'), 'line': m.get('line')})
    out.sort(key=lambda x: -x['diffPct'])
    return out[:n]
