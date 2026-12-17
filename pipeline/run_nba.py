"""Lavoro giornaliero NBA di Sport+ (gira su GitHub Actions).

1. Archivio della stagione: scarica i box score delle partite finite non ancora salvate.
2. Partite di oggi (calendario di New York): squadre, infortuni, linee DraftKings.
3. Storico dei giocatori in rotazione (stagione in corso, precedente, carriera per H2H).
4. Ritmo, difesa di squadra, DvP, assenze, seconda sera di fila.
5. Tabellone per ogni partita → Firestore (o file, in modalità prova).

Uso:  python pipeline/run_nba.py --data DIR [--dry-run] [--date YYYY-MM-DD]"""
from __future__ import annotations
import argparse, datetime as dt, json, math, os, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(__file__))
from sportplus import parse as P, season as S, board as B, model as M, model2 as M2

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

def update_lines(store: Store, archive: list[dict], max_new=150) -> dict:
    """Linee di riferimento (DraftKings) delle partite già giocate della stagione: una richiesta per partita, una volta sola.
    nba/lines/{stagione}/{partita}.json = {giocatore: {mercato: linea}}. Restituisce tutte quelle in archivio."""
    todo = [g['id'] for g in sorted(archive, key=lambda g: g['date'], reverse=True)
            if store.read('nba', 'lines', str(SEASON), g['id'] + '.json') is None][:max_new]
    def fetch(gid):
        try:
            return gid, {pid: {mk: v['line'] for mk, v in ms.items() if v.get('line') is not None} for pid, ms in all_props(gid).items()}
        except Exception:
            return gid, None
    n = 0
    for gid, ln in pmap(fetch, todo):
        if ln is not None:
            store.write(ln, 'nba', 'lines', str(SEASON), gid + '.json'); n += 1
    out = {g['id']: store.read('nba', 'lines', str(SEASON), g['id'] + '.json') or {} for g in archive}
    print(f'linee delle partite giocate: {sum(1 for v in out.values() if v)} partite con linee (+{n} nuove)', flush=True)
    return out

def team_abbrs():
    teams = (get(f'{SITE}/teams') or {}).get('sports', [{}])[0].get('leagues', [{}])[0].get('teams', [])
    return {t['team']['id']: t['team']['abbreviation'] for t in teams if t.get('team')}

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

def photo_map(store: Store, today: dt.date) -> dict:
    """{espnId: nbaId} per le foto; si aggiorna una volta a settimana, se Wikidata non risponde si usa l'ultimo."""
    import urllib.parse, urllib.request
    from sportplus import photos as PH
    cached = store.read('photos', 'espn_nba.json')
    if not PH.needs_refresh(cached, today):
        return cached['map']
    try:
        url = PH.WIKIDATA + '?format=json&query=' + urllib.parse.quote(PH.QUERY)
        req = urllib.request.Request(url, headers={'User-Agent': 'SportPlus/1.0 (sportplus.appweb.2026@gmail.com)', 'Accept': 'application/sparql-results+json'})
        m = PH.parse_wikidata(json.load(urllib.request.urlopen(req, timeout=60)))
        if len(m) > 1000:
            store.write({'fetched': today.isoformat(), 'map': m}, 'photos', 'espn_nba.json')
            return m
    except Exception as e:
        print(f'foto: Wikidata non raggiungibile ({str(e)[:80]}), uso l\'ultimo elenco', flush=True)
    return (cached or {}).get('map', {})

def team_ratings(store: Store, archive: list[dict]):
    """Rendimento delle squadre per i mercati di squadra: stagione precedente come partenza + stagione in corso."""
    from sportplus import team as T
    def ordered(games):
        return sorted([g for g in games if g and len(g.get('teams', {})) == 2], key=lambda g: (g['date'], g['id']))
    prev_dir = os.path.join(store.root, 'nba', 'games', str(SEASON - 1))
    prior = None
    if os.path.isdir(prev_dir):
        prior = T.Ratings()
        for g in ordered([store.read('nba', 'games', str(SEASON - 1), f) for f in os.listdir(prev_dir)]):
            prior.add(g)
    r = T.Ratings(prior=prior)
    for g in ordered(archive):
        r.add(g)
    return r

def build_day(store: Store, day: dt.date, archive: list[dict], playing_yesterday: set | None = None, past_lines: dict | None = None, abbrs: dict | None = None):
    """playing_yesterday: squadre che giocano il giorno prima ma non ancora in archivio
    (quando si prepara in anticipo la giornata di domani), per la seconda partita in due giorni."""
    sb = get(f'{SITE}/scoreboard?dates={day.strftime("%Y%m%d")}')
    games = P.parse_scoreboard(sb or {})
    injuries = P.parse_injuries(get(f'{SITE}/injuries') or {})
    photos = photo_map(store, day)
    ratings = team_ratings(store, archive)
    tables = S.team_tables(archive)
    dvp_tab = S.dvp_table(archive)
    yesterday = (day - dt.timedelta(days=1)).isoformat()
    # 1° quarto per giocatore e partita, dall'archivio
    q1 = {}
    for g in archive:
        for p in g['players']:
            q1.setdefault(p['id'], {})[g['id']] = p
    abbrs = dict(abbrs or {})
    for gm in games:
        for s_ in ('home', 'away'):
            if gm[s_]:
                abbrs.setdefault(gm[s_]['id'], gm[s_]['abbr'])
    out_games = []
    for gm in games:
        if not gm['home'] or not gm['away']:
            continue
        props = all_props(gm['id'])
        pace = S.pace_factor(tables, gm['home']['id'], gm['away']['id'])
        players_out = []
        presence, vs_role = {}, {}
        for side, other in (('home', 'away'), ('away', 'home')):
            team = gm[side]; opp = gm[other]
            roster = get(f'{SITE}/teams/{team["id"]}/roster') or {}
            ath = [{'id': a['id'], 'name': a.get('fullName') or a.get('displayName'),
                    'pos': (a.get('position') or {}).get('abbreviation'),
                    'headshot': (a.get('headshot') or {}).get('href'), 'jersey': a.get('jersey')} for a in roster.get('athletes', [])]
            out_ids = {a['id'] for a in ath if (injuries.get(a['id']) or {}).get('status') == 'Out'}
            absence = B.team_absence(archive, team['id'], out_ids)
            b2b = B.played_yesterday(archive, team['id'], yesterday) or team['id'] in (playing_yesterday or set())
            ctx2 = context_v2(archive, gm, side, out_ids)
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
                vs_opp = [r for r in sorted(career, key=lambda r: r['date'], reverse=True) if r.get('oppId') == opp['id']][:100]
                st = (injuries.get(a['id']) or {}).get('status')
                b = B.build_player(a, recent, season_games=cur, q1_games=q1_games, opp_id=opp['id'], home=(side == 'home'),
                                   props=props.get(a['id']), status=st, pace=pace, tables=tables, dvp_tab=dvp_tab,
                                   absence=absence, b2b=b2b, career_vs_opp=vs_opp, ctx2=ctx2)
                b['team'] = team['abbr']; b['teamId'] = team['id']; b['opp'] = opp['abbr']; b['home'] = side == 'home'
                b['injury'] = injuries.get(a['id'])
                cur_ids = {r['eventId'] for r in cur}
                b['log'] = compact_rows(recent[:82], q1.get(a['id'], {}), cur_ids)
                # partita di ogni riga (solo stagione in corso): serve al filtro con/senza un compagno
                b['ev'] = [r['eventId'] if r['eventId'] in cur_ids else None for r in recent[:82]]
                b['h2hLog'] = compact_rows(vs_opp, q1.get(a['id'], {}), cur_ids)
                b['seasons'] = sorted(lg.keys(), reverse=True)
                b['nbaId'] = photos.get(str(b['id']))
                players_out.append(b)
            gm[side]['b2b'] = b2b
            gm[side]['five'] = B.probable_five(archive, team['id'], ath, injuries, photos)
            presence[team['id']] = B.teammates_presence(archive, team['id'], injuries)
            vs_role[team['id']] = B.role_vs_opp(archive, past_lines or {}, opp['id'], abbrs)
        players_out.sort(key=lambda b: -(b['min'] or 0))
        gm['paceInfo'] = B.pace_info(tables, gm['home']['id'], gm['away']['id'])
        gm['roleD'] = {tid: B.role_defense(dvp_tab, tables, tid) for tid in (gm['home']['id'], gm['away']['id'])}
        gm['matchups'] = B.matchups(players_out)
        from sportplus import team as T
        gm['team'] = T.team_board(ratings, gm['home']['id'], gm['away']['id'], gm.get('odds'),
                                  bool(gm['home'].get('b2b')), bool(gm['away'].get('b2b')))
        out_games.append({'game': gm, 'players': players_out, 'pace': round(pace, 4), 'presence': presence, 'vsRole': vs_role})
        print(f"{gm['away']['abbr']} @ {gm['home']['abbr']}: {len(players_out)} giocatori ({sum(1 for p in players_out if p.get('nbaId'))} con foto), "
              f"{sum(1 for p in players_out if p['bestStar'])} stelle, linee DK per {len(props)}", flush=True)
    # infortuni importanti per la Home: giocatori fuori o in dubbio delle squadre di oggi
    return out_games, injuries

def key_absences(out_games, injuries, archive, min_minutes=15.0):
    """Assenze importanti delle squadre di oggi: chi è fuori o in dubbio e quanto pesa
    (punti e minuti a partita in stagione, tipo di infortunio)."""
    teams = {}
    for og in out_games:
        for side in ('home', 'away'):
            t = og['game'][side]
            teams[t['name']] = t
    avg = {}
    for g in archive:
        for p in g['players']:
            a = avg.setdefault(p['id'], [0, 0.0, 0.0])
            a[0] += 1; a[1] += p['pts']; a[2] += p['min']
    out = []
    for pid, inj in injuries.items():
        t = teams.get(inj.get('team'))
        if not t or (inj.get('status') or '').lower() not in ('out', 'questionable', 'doubtful', 'day-to-day'):
            continue
        a = avg.get(pid)
        if not a or a[2] / a[0] < min_minutes:
            continue  # conta solo chi ha un ruolo vero
        out.append({'playerId': pid, 'name': inj.get('name'), 'team': t['abbr'], 'status': inj['status'],
                    'detail': inj.get('it'), 'returnDate': inj.get('returnDate'), 'ppg': round(a[1] / a[0], 1), 'mpg': round(a[2] / a[0], 1)})
    out.sort(key=lambda x: (x['status'].lower() != 'out', -x['ppg']))
    return out

def context_v2(archive, gm, side, out_ids):
    """Contesto della partita per il modello v2: punti attesi della squadra (totale e spread), sua media recente,
    spread dal suo punto di vista, volume dei titolari fuori stasera."""
    tid = gm[side]['id']
    odds = gm.get('odds') or {}
    sp, total = odds.get('spreadLine'), odds.get('totalLine')
    spread = None if sp is None else (sp if side == 'home' else -sp)
    implied = None if (spread is None or total is None) else total / 2 - spread / 2
    pts = [g['teams'][tid].get('pts') or 0 for g in sorted([g for g in archive if tid in (g.get('teams') or {})],
                                                          key=lambda g: (g['date'], g['id']))[-15:]]
    return {'implied': implied, 'team_avg_pts': (sum(pts) / len(pts)) if len(pts) >= 5 else None, 'spread': spread,
            'freed': M2.freed_by_absent(archive, tid, out_ids)}


def summarize(day, out_games, injuries, archive=()):
    picks = []
    for og in out_games:
        for p in og['players']:
            if p['bestStar']:
                m = p['markets'][p['bestStar']]
                under = p.get('bestSide') == 'under'
                pu = round(1 - m['p'], 4)
                picks.append({'gameId': og['game']['id'], 'playerId': p['id'], 'nbaId': p.get('nbaId'), 'name': p['name'], 'team': p['team'],
                              'opp': p['opp'], 'market': p['bestStar'], 'line': m['line'], 'side': 'under' if under else 'over',
                              'p': pu if under else m['p'], 'ev': m.get('evUnder') if under else m['ev'],
                              'minOdds': M.min_odds(pu) if under else m['minOdds'],
                              'odds': (m['dk'] or {}).get('under' if under else 'over') if m.get('dk') and m['dk'].get('line') == m['line'] else None})
    picks.sort(key=lambda x: -(x['ev'] or 0))
    return {'date': day.isoformat(), 'games': [og['game'] for og in out_games], 'picks': picks, 'safe': safe_picks(out_games),
            'absences': key_absences(out_games, injuries, archive),
            'updatedAt': dt.datetime.now(dt.timezone.utc).isoformat()}

SAFE_MIN = 24.0


def safe_picks(out_games, n=10):
    """NBA sicure: per ogni giocatore disponibile la linea più alta con probabilità calibrata ≥ 90%
    (fino al 95%: sopra la quota non la paga nessuno). Una per giocatore, quella con la quota più alta; 10 al giorno,
    prima le quote più alte. Nel test sulla seconda metà di questa stagione, con la linea minima: 213 giocate, 91,5% vinte (promesso 90,7%)."""
    from sportplus.board import DOUBTFUL
    out = []
    for og in out_games:
        for p in og['players']:
            if (p.get('status') or 'Active').lower() in DOUBTFUL or (p.get('status') or 'Active').lower() == 'out' or p.get('injury'):
                continue
            if (p.get('min') or 0) < SAFE_MIN:
                continue      # solo chi gioca davvero: con 24+ minuti di media il test sale dal 90,7% al 94,8%
            safes = [(mk, m['safe']) for mk, m in p['markets'].items() if m.get('safe') and f'safe|{mk}|over' not in B.SUSPENDED]
            if not safes:
                continue
            mk, sf = min(safes, key=lambda x: (x[1]['p'], -x[1]['line']))      # la quota più alta tra le sicure
            out.append({'gameId': og['game']['id'], 'playerId': p['id'], 'nbaId': p.get('nbaId'), 'name': p['name'], 'team': p['team'],
                        'opp': p['opp'], 'market': mk, 'line': sf['line'], 'side': 'over', 'p': sf['p'], 'minOdds': sf['minOdds']})
    out.sort(key=lambda x: x['p'])
    return out[:n]

# ── Verifica dei suggerimenti ────────────────────────────────

def _started(g: dict, now: dt.datetime) -> bool:
    if g.get('state') not in (None, 'pre'):
        return True
    try:
        return dt.datetime.fromisoformat(g['date'].replace('Z', '+00:00')) <= now
    except (KeyError, TypeError, ValueError):
        return False


def freeze_started(store: Store, day_doc: dict, now: dt.datetime | None = None) -> dict:
    """Giri vicini alla palla a due: per le partite già cominciate restano i consigli registrati prima (quelli che si
    verificano); il nuovo giro cambia solo le partite ancora da giocare."""
    now = now or dt.datetime.now(dt.timezone.utc)
    prev = store.read('nba', 'suggestions', day_doc['date'] + '.json')
    gone = {g['id'] for g in day_doc.get('games', []) if _started(g, now)}
    if not prev or not gone:
        return day_doc
    old_p = [p for p in prev.get('picks', []) if p['gameId'] in gone]
    new_p = [p for p in day_doc['picks'] if p['gameId'] not in gone]
    day_doc['picks'] = sorted(old_p + new_p, key=lambda x: -(x.get('ev') or 0))
    old_s = [p for p in prev.get('safe', []) if p['gameId'] in gone]
    new_s = [p for p in day_doc.get('safe', []) if p['gameId'] not in gone and p['playerId'] not in {x['playerId'] for x in old_s}]
    day_doc['safe'] = sorted(old_s + new_s[:max(0, 10 - len(old_s))], key=lambda x: x['p'])
    return day_doc


def mark_pre(day_doc: dict, now: dt.datetime | None = None, within_min: int = 50) -> dict:
    """Partite che iniziano entro 50 minuti (la finestra dell'orologio): il giro pre-partita le ha aggiornate (l'orologio non lo richiede più)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    out = {}
    for g in day_doc.get('games', []):
        try:
            tip = dt.datetime.fromisoformat(g['date'].replace('Z', '+00:00'))
        except (KeyError, TypeError, ValueError):
            continue
        if g.get('state') in (None, 'pre') and 0 < (tip - now).total_seconds() <= within_min * 60:
            out[g['id']] = now.isoformat(timespec='seconds')
    return out


def save_suggestions(store: Store, day_doc: dict):
    """Registra i suggerimenti del giorno (l'ultimo giro prima delle partite vince)."""
    store.write({'date': day_doc['date'], 'picks': day_doc['picks'], 'safe': day_doc.get('safe') or []}, 'nba', 'suggestions', day_doc['date'] + '.json')

def verify_suggestions(store: Store, archive: list[dict], extra: dict | None = None) -> dict:
    """Controlla com'è andato ogni suggerimento delle partite già finite.
    Esito: vinto se il valore reale supera la linea; 'non giocato' se il giocatore
    non è sceso in campo (come un rimborso, escluso dal conto)."""
    from sportplus import model as M
    by_game = {g['id']: g for g in archive}
    by_game.update(extra or {})      # partite appena finite lette dal giro di verifica immediata
    folder = os.path.join(store.root, 'nba', 'suggestions')
    days = []
    for fn in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        d = store.read('nba', 'suggestions', fn)
        changed = False
        for p in d['picks'] + d.get('safe', []):
            if 'result' in p:
                continue
            g = by_game.get(p['gameId'])
            if not g:
                continue  # partita non ancora finita/archiviata
            row = next((x for x in g['players'] if x['id'] == p['playerId']), None)
            if row is None:
                p['result'] = 'non giocato'; p['actual'] = None
            else:
                v = M.market_value(M.add_derived(row), p['market'])
                p['actual'] = v
                won = v is not None and (v < p['line'] if p.get('side') == 'under' else v > p['line'])
                p['result'] = 'vinto' if won else 'perso'
            changed = True
        if changed:
            store.write(d, 'nba', 'suggestions', fn)
        days.append(d)
    return summarize_verification(days)

# ── Pagella automatica dei mercati ───────────────────────────
REPORT_MIN, REPORT_GAP, REPORT_Z = 30, 0.08, -1.65


def report_card(days: list[dict]) -> dict:
    """Per ogni tipo di consiglio (★ Over/Under e sicure) e mercato: giocate chiuse, vinte, probabilità promessa media.
    Sospeso se dopo almeno 30 giocate vince più di 8 punti sotto il promesso e lo scarto non è un caso (z ≤ −1,65)."""
    acc = {}
    for d in days:
        for field, kind in (('picks', 'star'), ('safe', 'safe')):
            for p in d.get(field, []):
                if p.get('result') not in ('vinto', 'perso') or p.get('p') is None:
                    continue
                a = acc.setdefault(f"{kind}|{p['market']}|{p.get('side') or 'over'}", [0, 0, 0.0, 0.0])
                a[0] += 1; a[1] += p['result'] == 'vinto'; a[2] += p['p']; a[3] += p['p'] * (1 - p['p'])
    out = {}
    for k, (n, w, ps, var) in sorted(acc.items()):
        prom, rate = ps / n, w / n
        z = (w - ps) / math.sqrt(var) if var > 0 else 0.0
        off = n >= REPORT_MIN and rate < prom - REPORT_GAP and z <= REPORT_Z
        out[k] = {'n': n, 'won': w, 'rate': round(rate, 4), 'promised': round(prom, 4), 'z': round(z, 2),
                  'status': 'sospeso' if off else 'attivo' if n >= REPORT_MIN else 'in prova'}
    return out


def suspended_from(report: dict) -> dict:
    return {k: f"mercato sospeso dalla pagella: vinte {v['won']} su {v['n']} ({round(v['rate'] * 100)}%) contro il {round(v['promised'] * 100)}% promesso"
            for k, v in report.items() if v['status'] == 'sospeso'}


def load_report(store: Store) -> dict:
    folder = os.path.join(store.root, 'nba', 'suggestions')
    days = [store.read('nba', 'suggestions', fn) for fn in sorted(os.listdir(folder))] if os.path.isdir(folder) else []
    return report_card([d for d in days if d])


def summarize_verification(days: list[dict]) -> dict:
    """Totali per mercato e per periodo (7 e 30 giorni, tutto)."""
    import datetime as _dt
    today = _dt.date.today()
    def agg(picks):
        done = [p for p in picks if p.get('result') in ('vinto', 'perso')]
        won = sum(1 for p in done if p['result'] == 'vinto')
        return {'n': len(done), 'won': won, 'rate': round(won / len(done), 4) if done else None}

    def quality(picks):
        """Rendimento alla quota DraftKings (1 unità a giocata) e fedeltà delle probabilità per fascia."""
        done = [p for p in picks if p.get('result') in ('vinto', 'perso')]
        wo = [p for p in done if p.get('odds')]
        profit = sum((p['odds'] - 1) if p['result'] == 'vinto' else -1 for p in wo)
        bands = []
        for lo in (0.5, 0.55, 0.6, 0.65, 0.7):
            b = [p for p in done if lo <= (p.get('p') or 0) < lo + 0.05 or (lo == 0.7 and (p.get('p') or 0) >= 0.7)]
            if b:
                bands.append({'from': lo, 'n': len(b), 'expected': round(sum(p['p'] for p in b) / len(b), 4),
                              'real': round(sum(p['result'] == 'vinto' for p in b) / len(b), 4)})
        return {'nOdds': len(wo), 'roi': round(profit / len(wo), 4) if wo else None, 'bands': bands}
    out = {}
    for label, n_days in (('7', 7), ('30', 30), ('tutto', 100000)):
        sel = [p for d in days if (today - _dt.date.fromisoformat(d['date'])).days <= n_days for p in d['picks']]
        out[label] = {'total': agg(sel), 'byMarket': {mk: agg([p for p in sel if p['market'] == mk]) for mk in sorted({p['market'] for p in sel})},
                      'bySide': {s: agg([p for p in sel if (p.get('side') or 'over') == s]) for s in ('over', 'under')}, **quality(sel),
                      'safe': agg([p for d in days if (today - _dt.date.fromisoformat(d['date'])).days <= n_days for p in d.get('safe', [])])}
    out['days'] = [{'date': d['date'], 'picks': d['picks'], 'safe': d.get('safe', [])} for d in days[-30:]]
    out['report'] = report_card(days)
    return out

# ── Scrittura nel database ───────────────────────────────────

def write_firestore(day_doc, out_games, verification):
    import firebase_admin
    from firebase_admin import credentials, firestore
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.ApplicationDefault())
    db = firestore.client()
    nba = db.collection('sports').document('nba')
    base = nba.collection('days').document(day_doc['date'])
    for og in out_games:
        gref = base.collection('games').document(og['game']['id'])
        gref.set({'game': og['game'], 'pace': og['pace'], 'teams': [og['game']['home']['id'], og['game']['away']['id']],
                  'updatedAt': day_doc['updatedAt']})
        for tid in (og['game']['home']['id'], og['game']['away']['id']):
            # un documento per squadra: sempre lontano dal limite di 1 MB
            gref.collection('teams').document(tid).set({'players': [p for p in og['players'] if p['teamId'] == tid],
                                                        'presence': (og.get('presence') or {}).get(tid),
                                                        'vsRole': (og.get('vsRole') or {}).get(tid)})
    base.set(day_doc)
    nba.collection('meta').document('verification').set(verification)

def with_photos(players, photos):
    """Aggiunge il codice NBA.com (foto) ai giocatori; ritorna quanti sono cambiati. Nient'altro viene toccato."""
    n = 0
    for p in players:
        nid = photos.get(str(p.get('id') if 'id' in p else p.get('playerId')))
        if nid and p.get('nbaId') != nid:
            p['nbaId'] = nid; n += 1
    return n

def add_photos(store, day, dry=False):
    """Foto per una giornata già pubblicata: cambia solo il campo nbaId, il resto resta identico."""
    import firebase_admin
    from firebase_admin import credentials, firestore
    photos = photo_map(store, ny_today())
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.ApplicationDefault())
    db = firestore.client()
    base = db.collection('sports').document('nba').collection('days').document(day.isoformat())
    snap = base.get()
    if not snap.exists:
        print('giornata non trovata', day); return
    picks = snap.to_dict().get('picks') or []
    total = with_photos(picks, photos)
    if not dry and total:
        base.update({'picks': picks})
    for g in base.collection('games').stream():
        for t in g.reference.collection('teams').stream():
            players = t.to_dict().get('players') or []
            n = with_photos(players, photos)
            total += n
            if n and not dry:
                t.reference.update({'players': players})
    print(f'foto aggiunte a {total} giocatori ({day})', flush=True)

def build_index(store, archive, days):
    """Ricerca giocatori in tutta la lega (medie stagionali, ultime partite, prossima partita)."""
    teams = (get(f'{SITE}/teams') or {}).get('sports', [{}])[0].get('leagues', [{}])[0].get('teams', [])
    abbr = {t['team']['id']: t['team']['abbreviation'] for t in teams if t.get('team')}
    for _, games in days:
        for og in games:
            for s_ in ('home', 'away'):
                abbr.setdefault(og['game'][s_]['id'], og['game'][s_]['abbr'])
    upcoming = []
    for d, games in days:
        for og in games:
            upcoming.append({'date': d.isoformat(), 'gameId': og['game']['id'], 'players': [p['id'] for p in og['players']],
                             'opp': {p['id']: p['opp'] for p in og['players']}})
    idx = B.league_index(archive, abbr, photo_map(store, ny_today()), upcoming)
    print(f'ricerca: {len(idx)} giocatori nell\'indice', flush=True)
    return idx

def write_index(index):
    import firebase_admin
    from firebase_admin import credentials, firestore
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.ApplicationDefault())
    db = firestore.client()
    db.collection('sports').document('nba').collection('meta').document('players').set({'players': index, 'updatedAt': firestore.SERVER_TIMESTAMP})

def settle_open_bets(archive):
    """Chiude le giocate aperte di tutti gli utenti con i risultati dell'archivio."""
    import firebase_admin
    from firebase_admin import credentials, firestore
    from sportplus import bets as BT
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.ApplicationDefault())
    db = firestore.client()
    by_id = {g['id']: g for g in archive}
    from google.api_core import exceptions as gexc
    n_open = n_done = 0
    settled = []
    for snap in db.collection_group('bets').where('status', '==', 'open').stream():
        n_open += 1
        upd = BT.settle_bet(snap.to_dict(), by_id)
        if not upd:
            continue
        fields = dict(upd)
        if upd.get('status'):
            fields['settledAt'] = firestore.SERVER_TIMESTAMP; fields['settledBy'] = 'auto'
        try:
            # solo se nessuno l'ha cambiata nel frattempo (utente o servizio live)
            snap.reference.update(fields, option=db.write_option(last_update_time=snap.update_time))
        except (gexc.FailedPrecondition, gexc.NotFound):
            continue
        if upd.get('status'):
            settled.append((snap.reference.parent.parent.id, {**snap.to_dict(), '_id': snap.id}, dict(upd)))
            n_done += 1
    print(f'giocate: {n_open} aperte, {n_done} chiuse in automatico', flush=True)
    return settled


# ── Notifiche push ───────────────────────────────────────────
def _db():
    import firebase_admin
    from firebase_admin import credentials, firestore
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.ApplicationDefault())
    return firestore.client()


def push_audience(db, now):
    """uid → {email, notify, tokens[]} per chi può ricevere (abbonato attivo o admin) e ha un telefono registrato."""
    from sportplus import notify as NT
    admins = {d.id.lower() for d in db.collection('admins').stream()}
    subs = {d.id.lower(): d.to_dict() for d in db.collection('subscriptions').stream()}
    out = {}
    for u in db.collection('users').stream():
        user = u.to_dict() or {}
        if not NT.can_receive(user.get('email'), admins, subs, now):
            continue
        toks = [t.to_dict().get('token') for t in u.reference.collection('pushTokens').stream()]
        toks = [t for t in toks if t]
        if toks:
            out[u.id] = {**user, 'tokens': toks}
    return out, subs


def push_send(db, uid, tokens, msg):
    from firebase_admin import messaging
    msgs = [messaging.Message(token=t, data={k: str(v) for k, v in msg.items()},
                              webpush=messaging.WebpushConfig(headers={'Urgency': 'high', 'TTL': '43200'}))
            for t in tokens]
    res = messaging.send_each(msgs)
    for t, r in zip(tokens, res.responses):
        if not r.success and isinstance(r.exception, (messaging.UnregisteredError, messaging.SenderIdMismatchError)):
            db.collection('users').document(uid).collection('pushTokens').document(t).delete()
    return res.success_count


def notify_all(day_doc, settled):
    """Invia le notifiche del giro: consigliati (una volta al giorno), giocate chiuse, scadenze (una volta al giorno)."""
    from sportplus import notify as NT
    db = _db()
    now = dt.datetime.now(dt.timezone.utc)
    flags_ref = db.collection('config').document('notify')
    flags = (flags_ref.get().to_dict() or {})
    aud, subs = push_audience(db, now)
    sent = {'picks': 0, 'bets': 0, 'expiry': 0}
    msg = NT.picks_message(day_doc)
    if msg and flags.get('picks') != day_doc['date']:
        for uid, u in aud.items():
            if NT.wants(u, 'picks'):
                sent['picks'] += push_send(db, uid, u['tokens'], msg)
        flags_ref.set({'picks': day_doc['date']}, merge=True)
    for uid, bet, upd in settled:
        u = aud.get(uid)
        m = NT.bet_message(bet, upd)
        if u and m and NT.wants(u, 'bets'):
            sent['bets'] += push_send(db, uid, u['tokens'], m)
    today = now.astimezone(NT.ROME).date().isoformat()
    if flags.get('expiry') != today:
        by_email = {(u.get('email') or '').lower(): (uid, u) for uid, u in aud.items()}
        for email, m in NT.expiry_targets(subs, now):
            hit = by_email.get(email)
            if hit and NT.wants(hit[1], 'expiry'):
                sent['expiry'] += push_send(db, hit[0], hit[1]['tokens'], m)
        flags_ref.set({'expiry': today}, merge=True)
    print(f"notifiche: {len(aud)} telefoni registrati, inviate consigliati {sent['picks']}, giocate {sent['bets']}, scadenze {sent['expiry']}", flush=True)

def notify_sport_picks(sport, index):
    """Consigliati di calcio o tennis: una volta al giorno, a chi li vuole (preferenza picksSoccer / picksTennis)."""
    from sportplus import notify as NT
    msg = NT.sport_picks_message(sport, index)
    if not msg:
        return 0
    db = _db()
    kind = NT.PICK_KIND[sport]
    flags_ref = db.collection('config').document('notify')
    if (flags_ref.get().to_dict() or {}).get(kind) == index['date']:
        return 0
    aud, _ = push_audience(db, dt.datetime.now(dt.timezone.utc))
    sent = sum(push_send(db, uid, u['tokens'], msg) for uid, u in aud.items() if NT.wants(u, kind))
    flags_ref.set({kind: index['date']}, merge=True)
    print(f'notifiche consigliati {sport}: {sent}', flush=True)
    return sent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--date')
    ap.add_argument('--next', action='store_true', help='prepara anche la giornata di domani')
    ap.add_argument('--photos-only', action='store_true', help='aggiunge solo le foto a una giornata già pubblicata')
    a = ap.parse_args()
    store = Store(a.data)
    day = dt.date.fromisoformat(a.date) if a.date else ny_today()
    if a.photos_only:
        return add_photos(store, day, dry=a.dry_run)
    t0 = time.time()
    archive = update_archive(store, day - dt.timedelta(days=1))
    past_lines = update_lines(store, archive)
    abbrs = team_abbrs()
    B.SUSPENDED.clear(); B.SUSPENDED.update(suspended_from(load_report(store)))
    for k, why in B.SUSPENDED.items():
        print(f'  pagella: {k} → {why}', flush=True)
    out_games, injuries = build_day(store, day, archive, past_lines=past_lines, abbrs=abbrs)
    day_doc = summarize(day, out_games, injuries, archive)
    for x in day_doc['picks']:
        print(f"  ★ {x['name']} {'Under' if x['side'] == 'under' else 'Over'} {x['line']} {x['market']} · p {x['p']} · EV {x['ev']} · quota {x.get('odds')}", flush=True)
    for x in day_doc['safe']:
        print(f"  ✓ sicura {x['name']} Over {x['line']} {x['market']} · p {x['p']} · quota minima {x['minOdds']}", flush=True)
    if out_games:
        freeze_started(store, day_doc)
        save_suggestions(store, day_doc)
    # Una volta al giorno (giro delle 17 italiane) si prepara anche la giornata di domani,
    # così nell'app si vede in anticipo (linee quasi tutte stimate finché non escono quelle vere).
    nxt = None
    if a.next or (not a.date and dt.datetime.now(dt.timezone.utc).hour in (15, 16, 17)):
        teams_today = {g['game'][s]['id'] for g in out_games for s in ('home', 'away')}
        nxt_games, nxt_inj = build_day(store, day + dt.timedelta(days=1), archive, playing_yesterday=teams_today, past_lines=past_lines, abbrs=abbrs)
        nxt = (summarize(day + dt.timedelta(days=1), nxt_games, nxt_inj, archive), nxt_games)
    # selezioni per le schedine del giorno (stesso algoritmo dell'app)
    try:
        import slips as SL
        for doc, games in [(day_doc, out_games)] + ([nxt] if nxt else []):
            store.write(SL.nba_pool(doc, games), 'slips', f"pool_nba_{doc['date']}.json")
    except Exception as e:
        print('ATTENZIONE selezioni schedine NBA:', str(e)[:200], flush=True)
    verification = verify_suggestions(store, archive)
    index = build_index(store, archive, [(day, out_games)] + ([(day + dt.timedelta(days=1), nxt[1])] if nxt else []))
    if a.dry_run:
        store.write(day_doc, 'out', 'day.json')
        store.write(verification, 'out', 'verification.json')
        for og in out_games:
            store.write(og, 'out', 'game_' + og['game']['id'] + '.json')
        if nxt:
            store.write(nxt[0], 'out', 'day_next.json')
        store.write(index, 'out', 'index.json')
    else:
        write_firestore(day_doc, out_games, verification)
        pre = mark_pre(day_doc)
        if pre:     # giro pre-partita fatto per queste partite (l'orologio su Cloudflare lo legge)
            _db().collection('sports').document('nba').collection('days').document(day_doc['date']).collection('live').document('pre').set({'games': pre}, merge=True)
            print(f'pre-partita aggiornate: {sorted(pre)}', flush=True)
        if nxt:
            write_firestore(nxt[0], nxt[1], verification)
        write_index(index)
        settled = []
        try:
            settled = settle_open_bets(archive)
        except Exception as e:  # i dati del giorno sono già scritti: la chiusura riprova al giro dopo
            print(f'ATTENZIONE chiusura giocate non riuscita, riprovo al prossimo giro: {str(e)[:200]}', flush=True)
        try:
            notify_all(day_doc, settled)
        except Exception as e:
            print(f'ATTENZIONE notifiche non inviate: {str(e)[:200]}', flush=True)
    print(f"fatto in {time.time() - t0:.0f}s: {len(out_games)} partite, {len(day_doc['picks'])} stelle, "
          f"{STATS['requests']} richieste, {STATS['errors']} errori", flush=True)

if __name__ == '__main__':
    main()
