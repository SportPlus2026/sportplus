"""Lavoro giornaliero NBA di Sport+ (gira su GitHub Actions).

1. Archivio della stagione: scarica i box score delle partite finite non ancora salvate.
2. Partite di oggi (calendario di New York): squadre, infortuni, linee DraftKings.
3. Storico dei giocatori in rotazione (stagione in corso, precedente, carriera per H2H).
4. Ritmo, difesa di squadra, DvP, assenze, seconda sera di fila.
5. Tabellone per ogni partita → Firestore (o file, in modalità prova).

Uso:  python pipeline/run_nba.py --data DIR [--dry-run] [--date YYYY-MM-DD]"""
from __future__ import annotations
import argparse, datetime as dt, json, os, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(__file__))
from sportplus import parse as P, season as S, board as B

SITE = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba'
CORE = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba'
WEB = 'https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba'
SEASON = 2027                     # stagione 2026-27 (ESPN la chiama con l'anno di fine)
SEASON_START = dt.date(2026, 10, 20)
UA = {'User-Agent': 'Mozilla/5.0 (compatible; SportPlus/1.0)'}
STATS = {'requests': 0, 'errors': 0}

# ── Rete (con tentativi ripetuti) ────────────────────────────

def get(url, tries=4):
    for i in range(tries):
        try:
            STATS['requests'] += 1
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(1.5 * (i + 1))
        except Exception:
            time.sleep(1.5 * (i + 1))
    STATS['errors'] += 1
    print('ERRORE rete', url, flush=True)
    return None

def pmap(fn, items, workers=6):
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(fn, items))

# ── Archivio su disco (ramo "data" del repository) ───────────

class Store:
    def __init__(self, root):
        self.root = root

    def path(self, *p):
        full = os.path.join(self.root, *p)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        return full

    def read(self, *p, default=None):
        try:
            with open(os.path.join(self.root, *p)) as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return default

    def write(self, data, *p):
        with open(self.path(*p), 'w') as f:
            json.dump(data, f, separators=(',', ':'), ensure_ascii=False)

def ny_today():
    # Le date NBA seguono il fuso di New York (ora legale USA inclusa)
    from zoneinfo import ZoneInfo
    return dt.datetime.now(ZoneInfo('America/New_York')).date()

# ── 1. Archivio della stagione ───────────────────────────────

def update_archive(store: Store, until: dt.date, max_new=600):
    done = set(store.read('nba', 'dates_done.json', default=[]))
    d, new = SEASON_START, 0
    while d <= until and new < max_new:
        ds = d.strftime('%Y%m%d')
        if ds not in done:
            sb = get(f'{SITE}/scoreboard?dates={ds}')
            if sb is not None:
                games = P.parse_scoreboard(sb)
                finals = [g for g in games if g['completed']]
                todo = [g for g in finals if not store.read('nba', 'games', str(SEASON), g['id'] + '.json')]
                def fetch(g):
                    s = get(f'{SITE}/summary?event={g["id"]}')
                    return g, (S.compact_game(s, g['id'], d.isoformat()) if s else None)
                ok = True
                for g, cg in pmap(fetch, todo):
                    if cg:
                        store.write(cg, 'nba', 'games', str(SEASON), g['id'] + '.json'); new += 1
                    else:
                        ok = False
                if ok and len(finals) == len(games) and d < until:
                    done.add(ds)
        d += dt.timedelta(days=1)
    store.write(sorted(done), 'nba', 'dates_done.json')
    folder = os.path.join(store.root, 'nba', 'games', str(SEASON))
    archive = []
    for fn in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        archive.append(store.read('nba', 'games', str(SEASON), fn))
    print(f'archivio: {len(archive)} partite (+{new} nuove)', flush=True)
    return archive

# ── 3. Storico giocatori ─────────────────────────────────────

def player_logs(store: Store, pid: str):
    """Partite della stagione in corso (sempre aggiornate) e delle passate (in cache)."""
    cur = get(f'{WEB}/athletes/{pid}/gamelog?season={SEASON}')
    if not cur:
        return None
    seasons = []
    for f in cur.get('filters', []):
        if f.get('name') == 'season':
            seasons = [o['value'] for o in f.get('options', [])]
    logs = {str(SEASON): P.parse_gamelog(cur)}
    for s in seasons:
        if s == str(SEASON):
            continue
        cached = store.read('nba', 'gamelogs', pid, s + '.json')
        if cached is None:
            g = get(f'{WEB}/athletes/{pid}/gamelog?season={s}')
            if g is None:
                continue  # errore di rete: non salvo nulla, riprovo al prossimo giro
            cached = P.parse_gamelog(g)
            store.write(cached, 'nba', 'gamelogs', pid, s + '.json')
        logs[s] = cached
    return logs

def compact_rows(rows, q1_by_event, current_ids):
    """Righe compatte per il telefono: [data, avv, casa, min, pts, reb, ast, stl, blk,
    fga, fgm, tpa, tpm, fta, ftm, q1pts, q1reb, q1ast, stagioneInCorso]."""
    out = []
    for r in rows:
        q = q1_by_event.get(r['eventId'])
        out.append([r['date'], r.get('oppAbbr'), 1 if r.get('home') else 0] +
                   [r.get(k) for k in ('min', 'pts', 'reb', 'ast', 'stl', 'blk', 'fga', 'fgm', 'tpa', 'tpm', 'fta', 'ftm')] +
                   ([q['q1pts'], q['q1reb'], q['q1ast']] if q else [None, None, None]) +
                   [1 if r['eventId'] in current_ids else 0])
    return out

# ── 2 + 4 + 5. Partite di oggi ───────────────────────────────

def all_props(eid):
    items, page = [], 1
    while True:
        d = get(f'{CORE}/events/{eid}/competitions/{eid}/odds/100/propBets?limit=1000&page={page}')
        if not d:
            break
        items += d.get('items', [])
        if page >= (d.get('pageCount') or 1):
            break
        page += 1
    return P.parse_propbets(items)

def build_day(store: Store, day: dt.date, archive: list[dict]):
    sb = get(f'{SITE}/scoreboard?dates={day.strftime("%Y%m%d")}')
    games = P.parse_scoreboard(sb or {})
    injuries = P.parse_injuries(get(f'{SITE}/injuries') or {})
    tables = S.team_tables(archive)
    dvp_tab = S.dvp_table(archive)
    yesterday = (day - dt.timedelta(days=1)).isoformat()
    # 1° quarto per giocatore e partita, dall'archivio
    q1 = {}
    for g in archive:
        for p in g['players']:
            q1.setdefault(p['id'], {})[g['id']] = p
    out_games = []
    for gm in games:
        if not gm['home'] or not gm['away']:
            continue
        props = all_props(gm['id'])
        pace = S.pace_factor(tables, gm['home']['id'], gm['away']['id'])
        players_out = []
        for side, other in (('home', 'away'), ('away', 'home')):
            team = gm[side]; opp = gm[other]
            roster = get(f'{SITE}/teams/{team["id"]}/roster') or {}
            ath = [{'id': a['id'], 'name': a.get('fullName') or a.get('displayName'),
                    'pos': (a.get('position') or {}).get('abbreviation'),
                    'headshot': (a.get('headshot') or {}).get('href')} for a in roster.get('athletes', [])]
            out_ids = {a['id'] for a in ath if (injuries.get(a['id']) or {}).get('status') == 'Out'}
            absence = B.team_absence(archive, team['id'], out_ids)
            b2b = B.played_yesterday(archive, team['id'], yesterday)
            logs = pmap(lambda a: (a, player_logs(store, a['id'])), ath)
            for a, lg in logs:
                if not lg:
                    continue
                cur = lg.get(str(SEASON), [])
                prev = lg.get(str(SEASON - 1), [])
                recent = cur + prev
                if not B.rotation(cur or recent):
                    continue
                q1_games = [{**r, 'q1pts': q1[a['id']][r['eventId']]['q1pts'], 'q1reb': q1[a['id']][r['eventId']]['q1reb'],
                             'q1ast': q1[a['id']][r['eventId']]['q1ast']}
                            for r in cur if r['eventId'] in q1.get(a['id'], {})][:30]
                career = [r for s_, rows in lg.items() for r in rows]
                vs_opp = [r for r in sorted(career, key=lambda r: r['date'], reverse=True) if r.get('oppId') == opp['id']]
                st = (injuries.get(a['id']) or {}).get('status')
                b = B.build_player(a, recent, season_games=cur, q1_games=q1_games, opp_id=opp['id'], home=(side == 'home'),
                                   props=props.get(a['id']), status=st, pace=pace, tables=tables, dvp_tab=dvp_tab,
                                   absence=absence, b2b=b2b, career_vs_opp=vs_opp)
                b['team'] = team['abbr']; b['teamId'] = team['id']; b['opp'] = opp['abbr']; b['home'] = side == 'home'
                b['injury'] = injuries.get(a['id'])
                cur_ids = {r['eventId'] for r in cur}
                b['log'] = compact_rows(recent[:82], q1.get(a['id'], {}), cur_ids)
                b['h2hLog'] = compact_rows(vs_opp[:40], q1.get(a['id'], {}), cur_ids)
                b['seasons'] = sorted(lg.keys(), reverse=True)
                players_out.append(b)
            gm[side]['b2b'] = b2b
        players_out.sort(key=lambda b: -(b['min'] or 0))
        out_games.append({'game': gm, 'players': players_out, 'pace': round(pace, 4)})
        print(f"{gm['away']['abbr']} @ {gm['home']['abbr']}: {len(players_out)} giocatori, "
              f"{sum(1 for p in players_out if p['bestStar'])} stelle, linee DK per {len(props)}", flush=True)
    # infortuni importanti per la Home: giocatori fuori o in dubbio delle squadre di oggi
    return out_games, injuries

def summarize(day, out_games, injuries):
    picks = []
    for og in out_games:
        for p in og['players']:
            if p['bestStar']:
                m = p['markets'][p['bestStar']]
                picks.append({'gameId': og['game']['id'], 'playerId': p['id'], 'name': p['name'], 'team': p['team'],
                              'opp': p['opp'], 'market': p['bestStar'], 'line': m['line'], 'p': m['p'], 'ev': m['ev'],
                              'minOdds': m['minOdds'], 'headshot': p.get('headshot')})
    picks.sort(key=lambda x: -(x['ev'] or 0))
    return {'date': day.isoformat(), 'games': [og['game'] for og in out_games], 'picks': picks,
            'updatedAt': dt.datetime.now(dt.timezone.utc).isoformat()}

# ── Scrittura ────────────────────────────────────────────────

def write_firestore(day_doc, out_games):
    import firebase_admin
    from firebase_admin import credentials, firestore
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.ApplicationDefault())
    db = firestore.client()
    base = db.collection('sports').document('nba').collection('days').document(day_doc['date'])
    for og in out_games:
        base.collection('games').document(og['game']['id']).set(og)
    base.set(day_doc)
    db.collection('sports').document('nba').collection('suggestions').document(day_doc['date']).set(
        {'date': day_doc['date'], 'picks': day_doc['picks'], 'createdAt': firestore.SERVER_TIMESTAMP}, merge=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--date')
    a = ap.parse_args()
    store = Store(a.data)
    day = dt.date.fromisoformat(a.date) if a.date else ny_today()
    t0 = time.time()
    archive = update_archive(store, day - dt.timedelta(days=1))
    out_games, injuries = build_day(store, day, archive)
    day_doc = summarize(day, out_games, injuries)
    if a.dry_run:
        store.write(day_doc, 'out', 'day.json')
        for og in out_games:
            store.write(og, 'out', 'game_' + og['game']['id'] + '.json')
    else:
        write_firestore(day_doc, out_games)
    print(f"fatto in {time.time() - t0:.0f}s: {len(out_games)} partite, {len(day_doc['picks'])} stelle, "
          f"{STATS['requests']} richieste, {STATS['errors']} errori", flush=True)

if __name__ == '__main__':
    main()
