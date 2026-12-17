"""Eurolega: tabellone del giorno con gli stessi calcoli dell'NBA (proiezioni, stesso ruolo, con/senza compagno,
ritmo e matchup, quintetti probabili, sicure) e pubblicazione nel database (sports/euroleague/...).

Differenze dall'NBA:
- nessuna linea di riferimento dei giocatori (i siti non le pubblicano per l'Eurolega): linea stimata e
  probabilità tarata sulle partite passate dell'Eurolega (euroleague/calib.py); niente ★;
- nessun bollettino infortuni ufficiale: chi ha un ruolo vero e ha saltato l'ultima partita è "in dubbio";
- niente 1° quarto per giocatore nei tabellini."""
from __future__ import annotations
import datetime as dt, hashlib, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from sportplus import board as B, season as S, model as M
from euroleague import source as E, calib as C

SAFE_MIN = C.SAFE_MIN          # minuti di media per le sicure (tarato nel test)
SAFE_N = C.SAFE_N          # 0: per l'Eurolega le sicure non hanno passato il test (euroleague/calib.py)
PALETTE = ('#0E4C92', '#B3121F', '#0B6E4F', '#6A1B9A', '#C25E00', '#1F2A37', '#00838F', '#8E244D', '#2E7D32', '#5D4037')


def color(team_id: str) -> str:
    return PALETTE[int(hashlib.md5(team_id.encode()).hexdigest(), 16) % len(PALETTE)]


def player_rows(archive: list[dict], abbr: dict) -> dict:
    """Partite di ogni giocatore nel formato dei registri NBA, dalla più recente."""
    out: dict[str, list] = {}
    for g in archive:
        season = g['id'].split('_')[0]
        for p in g['players']:
            opp = g['teams'][p['team']]['opp']
            r = {k: p.get(k) for k in ('min', 'pts', 'reb', 'ast', 'stl', 'blk', 'fga', 'fgm', 'tpa', 'tpm', 'fta', 'ftm')}
            r.update(eventId=g['id'], date=g['date'], home=g['home'] == p['team'], oppId=opp, oppAbbr=abbr.get(opp, opp), season=season,
                     starter=p.get('starter'))
            out.setdefault(p['id'], []).append(r)
    for rows in out.values():
        rows.sort(key=lambda r: (r['date'], r['eventId']), reverse=True)
    return out


def compact_rows(rows: list[dict], season: str) -> list:
    """Come run_nba.compact_rows (1° quarto assente)."""
    return [[r['date'], r.get('oppAbbr'), 1 if r.get('home') else 0] +
            [r.get(k) for k in ('min', 'pts', 'reb', 'ast', 'stl', 'blk', 'fga', 'fgm', 'tpa', 'tpm', 'fta', 'ftm')] +
            [None, None, None, 1 if r['season'] == season else 0] for r in rows]


def missing_last(cur_arch: list[dict], team_id: str, pid: str, rows_cur: list[dict], min_minutes: float = 15.0) -> bool:
    """Ha un ruolo vero (15+ minuti di media in stagione) ma non ha giocato l'ultima partita della squadra."""
    games = [g for g in cur_arch if team_id in g['teams']]
    if not games or len(rows_cur) < 3:
        return False
    last = max(games, key=lambda g: (g['utc'], g['id']))
    avg = sum(r['min'] for r in rows_cur) / len(rows_cur)
    return avg >= min_minutes and not any(p['id'] == pid for p in last['players'])


def game_state(g: dict, now: dt.datetime) -> str:
    if g['played']:
        return 'post'
    t = dt.datetime.fromisoformat(g['utc'].replace('Z', '+00:00'))
    return 'in' if t <= now <= t + dt.timedelta(hours=3) else 'pre'


def build_game(g: dict, archive: list[dict], cur_arch: list[dict], rows: dict, people: dict, tables: dict, dvp_tab: dict,
               abbr: dict, season: str, now: dt.datetime) -> dict:
    yesterday = (dt.date.fromisoformat(g['date']) - dt.timedelta(days=1)).isoformat()
    state = game_state(g, now)
    gm = {'id': g['id'], 'league': 'euroleague', 'date': g['utc'], 'state': state, 'completed': g['played'],
          'statusName': 'STATUS_FINAL' if g['played'] else 'STATUS_SCHEDULED', 'detail': 'Finale' if g['played'] else '',
          'round': g.get('round'), 'phase': g.get('phase'), 'odds': None, 'team': None}
    for s in ('home', 'away'):
        t = g[s]
        gm[s] = {'id': t['id'], 'name': t['name'], 'short': t['short'], 'abbr': t['abbr'], 'color': color(t['id']), 'logo': t['crest'],
                 'score': t['score'] if g['played'] else None}
    pace = S.pace_factor(tables, g['home']['id'], g['away']['id'])
    players_out, presence, vs_role = [], {}, {}
    for side, other in (('home', 'away'), ('away', 'home')):
        tid, opp = g[side]['id'], g[other]['id']
        roster = [{'id': pid, 'name': x['name'], 'pos': x.get('pos'), 'jersey': x.get('no'), 'headshot': x.get('photo')}
                  for pid, x in people.items() if x.get('team') == tid and x.get('active')]
        b2b = B.played_yesterday(archive, tid, yesterday)
        absent = {}
        for a in roster:
            lg = rows.get(a['id']) or []
            cur = [r for r in lg if r['season'] == season]
            if not lg or not B.rotation(cur or lg):
                continue
            st = 'Questionable' if missing_last(cur_arch, tid, a['id'], cur) else None
            if st:
                absent[a['id']] = {'status': st}
            vs = [r for r in lg if r['oppId'] == opp][:100]
            b = B.build_player(a, lg[:82], season_games=cur, q1_games=[], opp_id=opp, home=(side == 'home'), props=None, status=st,
                               pace=pace, tables=tables, dvp_tab=dvp_tab, absence={}, b2b=b2b, career_vs_opp=vs,
                               ctx2=None, use_v2=False, cal=C.CAL)
            b.update(team=g[side]['abbr'], teamId=tid, opp=g[other]['abbr'], home=side == 'home',
                     injury={'status': st, 'it': 'assente nell’ultima partita'} if st else None,
                     log=compact_rows(lg[:82], season), ev=[r['eventId'] if r['season'] == season else None for r in lg[:82]],
                     h2hLog=compact_rows(vs, season), seasons=sorted({str(int(r['season'][1:]) + 1) for r in lg}, reverse=True),
                     nbaId=a.get('headshot'))
            players_out.append(b)
        gm[side]['b2b'] = b2b
        gm[side]['five'] = B.probable_five(cur_arch, tid, roster, absent, {a['id']: a.get('headshot') for a in roster})
        presence[tid] = B.teammates_presence(cur_arch, tid, absent)
        vs_role[tid] = B.role_vs_opp(cur_arch, {}, opp, abbr)
    players_out.sort(key=lambda b: -(b['min'] or 0))
    gm['paceInfo'] = B.pace_info(tables, g['home']['id'], g['away']['id'])
    gm['roleD'] = {t: B.role_defense(dvp_tab, tables, t) for t in (g['home']['id'], g['away']['id'])}
    gm['matchups'] = B.matchups(players_out)
    return {'game': gm, 'players': players_out, 'pace': round(pace, 4), 'presence': presence, 'vsRole': vs_role}


def safe_picks(out_games: list[dict], suspended: dict | None = None, n: int = SAFE_N) -> list[dict]:
    """Come le NBA sicure, con soglie dell'Eurolega (euroleague/calib.py)."""
    out = []
    for og in out_games:
        if og['game']['state'] != 'pre':
            continue
        for p in og['players']:
            if p.get('injury') or (p.get('min') or 0) < SAFE_MIN:
                continue
            safes = [(mk, m['safe']) for mk, m in p['markets'].items() if m.get('safe') and f'safe|{mk}|over' not in (suspended or {})]
            if not safes:
                continue
            mk, sf = min(safes, key=lambda x: (x[1]['p'], -x[1]['line']))
            out.append({'gameId': og['game']['id'], 'playerId': p['id'], 'nbaId': p.get('nbaId'), 'name': p['name'], 'team': p['team'],
                        'opp': p['opp'], 'market': mk, 'line': sf['line'], 'side': 'over', 'p': sf['p'], 'minOdds': sf['minOdds']})
    out.sort(key=lambda x: x['p'])
    return out[:n]


def absences(out_games: list[dict]) -> list[dict]:
    out = []
    for og in out_games:
        for p in og['players']:
            if p.get('injury'):
                pts = p['markets'].get('pts', {}).get('seasonAvg')
                out.append({'playerId': p['id'], 'name': p['name'], 'team': p['team'], 'status': 'Questionable', 'detail': p['injury']['it'],
                            'ppg': round(pts, 1) if pts else None, 'mpg': p.get('min')})
    out.sort(key=lambda x: -(x['ppg'] or 0))
    return out


def day_doc(day: dt.date, out_games: list[dict], suspended: dict | None = None) -> dict:
    return {'date': day.isoformat(), 'league': 'euroleague', 'games': [og['game'] for og in out_games], 'picks': [],
            'safe': safe_picks(out_games, suspended), 'absences': absences(out_games),
            'updatedAt': dt.datetime.now(dt.timezone.utc).isoformat()}


# ── Verifica delle sicure ────────────────────────────────────
def verify(store, archive: list[dict]) -> list[dict]:
    """Esito delle sicure registrate (come le NBA): vinto se supera la linea; 'non giocato' se non è sceso in campo."""
    by = {g['id']: g for g in archive}
    folder = os.path.join(store.root, 'euroleague', 'suggestions')
    days = []
    for fn in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        d = store.read('euroleague', 'suggestions', fn)
        changed = False
        for p in d.get('safe', []):
            if 'result' in p or p['gameId'] not in by:
                continue
            row = next((x for x in by[p['gameId']]['players'] if x['id'] == p['playerId']), None)
            if row is None:
                p['result'] = 'non giocato'; p['actual'] = None
            else:
                v = M.market_value(M.add_derived(row), p['market'])
                p['result'] = 'vinto' if v > p['line'] else 'perso'; p['actual'] = v
            changed = True
        if changed:
            store.write(d, 'euroleague', 'suggestions', fn)
        days.append(d)
    return days


def freeze_started(store, doc: dict, now: dt.datetime | None = None) -> dict:
    """Le sicure delle partite già iniziate restano quelle registrate prima."""
    now = now or dt.datetime.now(dt.timezone.utc)
    prev = store.read('euroleague', 'suggestions', doc['date'] + '.json')
    gone = {g['id'] for g in doc['games'] if g['state'] != 'pre' or dt.datetime.fromisoformat(g['date'].replace('Z', '+00:00')) <= now}
    if not prev or not gone:
        return doc
    old = [p for p in prev.get('safe', []) if p['gameId'] in gone]
    new = [p for p in doc['safe'] if p['gameId'] not in gone and p['playerId'] not in {x['playerId'] for x in old}]
    doc['safe'] = sorted(old + new[:max(0, SAFE_N - len(old))], key=lambda x: x['p'])
    return doc


def publish(store, day: dt.date, archive: list[dict], sched: list[dict], people: dict, dry: bool = False, days_ahead: int = 1) -> int:
    import run_nba as R
    season = E.season_code(day)
    cur_arch = [g for g in archive if g['id'].startswith(season + '_')]
    abbr = {}
    for g in sched:
        for s in ('home', 'away'):
            abbr[g[s]['id']] = g[s]['abbr']
    tables, dvp_tab = S.team_tables(cur_arch), S.dvp_table(cur_arch)
    rows = player_rows(archive, abbr)
    now = dt.datetime.now(dt.timezone.utc)
    days_out = []
    for k in range(days_ahead + 1):
        d = day + dt.timedelta(days=k)
        todays = sorted([g for g in sched if g['date'] == d.isoformat()], key=lambda g: (g['utc'], g['id']))
        if not todays:
            continue
        out_games = [build_game(g, archive, cur_arch, rows, people, tables, dvp_tab, abbr, season, now) for g in todays]
        # pagella automatica delle sicure (stesse regole dell'NBA)
        report = R.report_card(verify(store, archive))
        doc = day_doc(d, out_games, R.suspended_from(report))
        freeze_started(store, doc, now)
        store.write({'date': doc['date'], 'picks': [], 'safe': doc['safe']}, 'euroleague', 'suggestions', doc['date'] + '.json')
        days_out.append((doc, out_games))
        for og in out_games:
            gm = og['game']
            print(f"{gm['away']['abbr']} @ {gm['home']['abbr']} ({gm['state']}): {len(og['players'])} giocatori, "
                  f"matchup {len(gm['matchups'])}, ritmo {gm['paceInfo']['expected'] if gm['paceInfo'] else '—'}", flush=True)
        for x in doc['safe']:
            print(f"  ✓ sicura {x['name']} Over {x['line']} {x['market']} · p {x['p']} · quota minima {x['minOdds']}", flush=True)
    days = verify(store, archive)
    verification = R.summarize_verification(days)
    upcoming = [{'date': doc['date'], 'gameId': og['game']['id'], 'players': [p['id'] for p in og['players']],
                 'opp': {p['id']: p['opp'] for p in og['players']}} for doc, ogs in days_out for og in ogs]
    photos = {pid: x.get('photo') for pid, x in people.items() if x.get('photo')}
    index = B.league_index(cur_arch, abbr, photos, upcoming)
    if dry:
        for doc, ogs in days_out:
            store.write(doc, 'out', f"el_day_{doc['date']}.json")
            for og in ogs:
                store.write(og, 'out', f"el_game_{og['game']['id']}.json")
        store.write(verification, 'out', 'el_verification.json')
        print(f'prova: {len(days_out)} giornate, indice {len(index)} giocatori', flush=True)
        return 0
    db = R._db()
    base = db.collection('sports').document('euroleague')
    for doc, ogs in days_out:
        dref = base.collection('days').document(doc['date'])
        for og in ogs:
            gref = dref.collection('games').document(og['game']['id'])
            gref.set({'game': og['game'], 'pace': og['pace'], 'teams': [og['game']['home']['id'], og['game']['away']['id']]})
            for tid in (og['game']['home']['id'], og['game']['away']['id']):
                gref.collection('teams').document(tid).set({'players': [p for p in og['players'] if p['teamId'] == tid],
                                                             'presence': og['presence'].get(tid), 'vsRole': og['vsRole'].get(tid)})
        dref.set(doc)
    base.collection('meta').document('verification').set(verification)
    from firebase_admin import firestore
    base.collection('meta').document('players').set({'players': index, 'updatedAt': firestore.SERVER_TIMESTAMP})
    try:
        R.settle_open_bets(archive)      # giocate con selezioni dell'Eurolega
    except Exception as e:
        print(f'ATTENZIONE chiusura giocate Eurolega: {str(e)[:200]}', flush=True)
    print(f'pubblicate {len(days_out)} giornate', flush=True)
    return 0
