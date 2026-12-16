"""Calcio: lavoro giornaliero.

1. aggiorna l'archivio con le partite finite degli ultimi giorni (tutte le competizioni);
2. stima squadre (gol, statistiche) e giocatori sulle partite già giocate;
3. calcola il tabellone di ogni partita dei prossimi 3 giorni (date italiane) e i consigliati;
4. chiude le giocate di calcio e verifica i consigliati dei giorni passati;
5. scrive tutto nel database.
Uso: python pipeline/run_soccer.py --data data [--dry-run] [--days 3]
"""
from __future__ import annotations
import argparse, datetime as dt, json, os, sys, time
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(__file__))
import run_nba as R
from soccer import parse as SP, model as SM, stats_model as ST, players_model as PM, board as SB, settle as SS
from soccer import insights as IN, photos as PH, referees as RF
from soccer.leagues import LEAGUES, AREA

ROME = ZoneInfo('Europe/Rome')
CUP_PREFIX = ('uefa', 'fifa', 'conmebol', 'concacaf', 'afc', 'caf')


def rome_date(iso):
    return dt.datetime.fromisoformat(iso.replace('Z', '+00:00')).astimezone(ROME).date().isoformat()


def load_archive(store):
    base = os.path.join(store.root, 'soccer', 'matches')
    by_lg = {}
    for lg in os.listdir(base) if os.path.isdir(base) else []:
        ms = []
        for fn in os.listdir(os.path.join(base, lg)):
            ms += list((store.read('soccer', 'matches', lg, fn) or {}).values())
        by_lg[lg] = sorted([SP.clean(m) for m in ms if m.get('score') and m.get('date')], key=lambda m: (m['date'], m['id']))
    return by_lg


def fetch_window(today: dt.date, days: int):
    """Partite di tutte le competizioni nelle date ESPN da ieri a oggi+days (copre i fusi orari)."""
    dates = [(today + dt.timedelta(days=d)).strftime('%Y%m%d') for d in range(-3, days + 1)]
    jobs = [(lg, d) for lg in LEAGUES for d in dates]
    res = R.pmap(lambda j: (j, R.get(f'{SP.SITE}/{j[0]}/scoreboard?dates={j[1]}')), jobs, workers=8)
    fixtures = {}
    for (lg, _), sb in res:
        for f in SP.parse_scoreboard(sb or {}, lg):
            if f['home'] and f['away'] and f['date']:
                fixtures[f['id']] = f
    return list(fixtures.values())


def update_archive(store, fixtures):
    """Partite finite non ancora in archivio → riepilogo completo."""
    todo = []
    for f in fixtures:
        if not f['completed']:
            continue
        y = f['date'][:4]
        have = store.read('soccer', 'matches', f['league'], f'{y}.json', default={}) or {}
        if f['id'] not in have:
            todo.append(f)
    got = R.pmap(lambda f: (f, R.get(f'{SP.SITE}/{f["league"]}/summary?event={f["id"]}')), todo, workers=8)
    new = 0
    by_file = {}
    for f, sm in got:
        m = SP.compact_match(sm, f['league']) if sm else None
        if m:
            by_file.setdefault((f['league'], f['date'][:4]), []).append(m)
    for (lg, y), ms in by_file.items():
        have = store.read('soccer', 'matches', lg, f'{y}.json', default={}) or {}
        for m in ms:
            have[m['id']] = m; new += 1
        store.write(have, 'soccer', 'matches', lg, f'{y}.json')
    print(f'archivio calcio: +{new} partite finite', flush=True)
    return new


def build_models(by_lg, now_iso):
    """Gol e statistiche per campionato; per coppe e nazionali un modello su tutte le partite insieme."""
    goals, stats = {}, {}
    for lg, ms in by_lg.items():
        if lg.startswith(CUP_PREFIX) or len(ms) < 60:
            continue
        goals[lg] = SM.GoalRatings().fit(ms, now_iso)
        stats[lg] = ST.StatRatings().fit(ms, now_iso)
    allm = sorted([m for ms in by_lg.values() for m in ms], key=lambda m: (m['date'], m['id']))
    goals['*'] = SM.GoalRatings().fit(allm, now_iso)
    stats['*'] = ST.StatRatings().fit(allm, now_iso)
    rates = PM.PlayerRates()
    for m in allm:
        rates.add(m)
    rates.at(now_iso)
    return goals, stats, rates, allm


def team_league(by_lg):
    """Campionato di ogni squadra (il più recente in cui ha giocato), per usare il suo modello anche nelle coppe."""
    out = {}
    for lg, ms in by_lg.items():
        if lg.startswith(CUP_PREFIX):
            continue
        for m in ms:
            for s in ('home', 'away'):
                if out.get(m[s]['id'], ('', ''))[1] <= m['date']:
                    out[m[s]['id']] = (lg, m['date'])
    return {t: v[0] for t, v in out.items()}


def ensure_lineups(store, allm, team_ids, cap=600):
    """Schieramento (modulo e titolari) dell'ultima partita di ogni squadra: le partite archiviate prima di questa funzione
    non l'hanno, si legge una volta dal riepilogo ESPN e si salva nell'archivio. Se l'ultima non ce l'ha, si prova la precedente."""
    by_team = {}
    for m in allm:
        for s in ('home', 'away'):
            by_team.setdefault(m[s]['id'], []).append(m)
    todo = []
    for t in team_ids:
        for m in list(reversed(by_team.get(t, [])))[:3]:
            if m.get('lu'):
                break
            if 'lu' not in m:
                todo.append(m)
                break
    todo = list({m['id']: m for m in todo}.values())[:cap]
    got = R.pmap(lambda m: (m, R.get(f'{SP.SITE}/{m["league"]}/summary?event={m["id"]}')), todo, workers=8)
    files = {}
    for m, sm in got:
        if sm is None:
            continue
        m['lu'] = SP.lineups(sm) or {}
        files.setdefault((m['league'], m['date'][:4]), []).append(m)
    for (lg, y), ms in files.items():
        have = store.read('soccer', 'matches', lg, f'{y}.json', default={}) or {}
        for m in ms:
            if m['id'] in have:
                have[m['id']]['lu'] = m['lu']
        store.write(have, 'soccer', 'matches', lg, f'{y}.json')
    n = sum(len(v) for v in files.values())
    if n:
        print(f'schieramenti letti: {n} partite ({sum(1 for v in files.values() for m in v if m["lu"])} con formazione)', flush=True)
    # dopo la lettura, chi ha ancora l'ultima senza schieramento e non è stato letto riprova al giro dopo
    return by_team


def http_json(url, headers=None, timeout=60):
    import urllib.request
    req = urllib.request.Request(url, headers={'User-Agent': PH.UA, **(headers or {})})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def dob_photos(store, today, pids, league_of, mp, cap=3000):
    """Foto per chi non ha il codice ESPN su Wikidata: data di nascita da ESPN (una volta per giocatore) e abbinamento
    con i calciatori di Wikidata nati lo stesso giorno. Chi non si trova si riprova dopo qualche giorno.
    {giocatore: file}."""
    import urllib.parse
    dobs = store.read('soccer', 'photos', 'dob.json', default={}) or {}
    tried = store.read('soccer', 'photos', 'dob_match.json', default={}) or {}
    todo = [p for p in pids if p not in mp]
    need_dob = [p for p in todo if p not in dobs and league_of.get(p)][:cap]
    def fetch(p):
        d = R.get(f'https://sports.core.api.espn.com/v2/sports/soccer/leagues/{league_of[p]}/athletes/{p}')
        return p, ((d or {}).get('dateOfBirth') or '')[:10] if d is not None else None
    for p, d in R.pmap(fetch, need_dob, workers=8):
        if d is not None:
            dobs[p] = d
    if need_dob:
        store.write(dobs, 'soccer', 'photos', 'dob.json')
    names = {}
    ask = []
    for p in todo:
        t = tried.get(p) or {}
        if t.get('f'):
            continue
        if dobs.get(p) and (not t.get('t') or (today - dt.date.fromisoformat(t['t'])).days >= PH.RETRY_DAYS):
            ask.append(p)
    # le ricerche su Wikidata per anno di nascita sono lente: una volta al giorno basta (i nuovi giocatori aspettano domani)
    if (tried.get('_giro') or {}).get('d') == today.isoformat():
        ask = []
    years = sorted({int(dobs[p][:4]) for p in ask})
    index, ok_years = {}, set()
    for i, y in enumerate(years):
        try:
            if i:
                time.sleep(1)
            for d, people in PH.parse_year(http_json(PH.WIKIDATA + '?format=json&query=' + urllib.parse.quote(PH.year_query(y)),
                                                     {'Accept': 'application/sparql-results+json'}, 120)).items():
                index.setdefault(d, {}).update(people)
            ok_years.add(y)
        except Exception as e:
            print(f'foto calcio: Wikidata anno {y} non disponibile ({str(e)[:60]})', flush=True)
    new = 0
    for p in ask:
        if int(dobs[p][:4]) not in ok_years:
            continue
        f = PH.match_by_dob(league_of.get(('name', p)) or '', dobs[p], index)
        tried[p] = {'f': f or '', 't': today.isoformat()}
        new += bool(f)
    if ask:
        tried['_giro'] = {'d': today.isoformat()}
        store.write(tried, 'soccer', 'photos', 'dob_match.json')
        print(f'foto calcio per data di nascita: {new} nuove su {len(ask)} cercate', flush=True)
    return {p: t['f'] for p, t in tried.items() if p != '_giro' and t.get('f')}


def player_photos(store, today, pids, league_of=None, cap=1500):
    """{giocatore: {'u': miniatura, 'a': autore, 'l': licenza, 'p': pagina}} per i giocatori che hanno una foto libera."""
    import urllib.parse
    cached = store.read('soccer', 'photos', 'espn_commons.json')
    if PH.needs_refresh(cached, today):
        try:
            mp = PH.parse_wikidata(http_json(PH.WIKIDATA + '?format=json&query=' + urllib.parse.quote(PH.QUERY), {'Accept': 'application/sparql-results+json'}, 120))
            if len(mp) > 1000:
                cached = {'fetched': today.isoformat(), 'map': mp}
                store.write(cached, 'soccer', 'photos', 'espn_commons.json')
        except Exception as e:
            print(f'foto calcio: Wikidata non raggiungibile ({str(e)[:80]}), uso l\'ultimo elenco', flush=True)
    mp = dict((cached or {}).get('map', {}))
    if league_of is not None:
        for p, f in dob_photos(store, today, pids, league_of, mp).items():
            mp.setdefault(p, f)
    info = store.read('soccer', 'photos', 'info3.json', default={}) or {}
    want = sorted({mp[p] for p in pids if p in mp and mp[p] not in info})[:cap]
    for i in range(0, len(want), 50):
        chunk = want[i:i + 50]
        try:
            base = {'action': 'query', 'format': 'json', 'prop': 'imageinfo', 'iiprop': 'url|extmetadata', 'iiurlwidth': 120,
                    'iiextmetadatafilter': 'Artist|LicenseShortName', 'titles': '|'.join('File:' + f for f in chunk)}
            got = PH.imageinfo_all(lambda extra: http_json(f'{PH.COMMONS}?{urllib.parse.urlencode({**base, **extra})}'))
        except Exception as e:
            print(f'foto calcio: Commons non raggiungibile ({str(e)[:80]})', flush=True)
            break
        for f in chunk:
            info[f] = got.get(f) or {}    # vuoto = nessuna foto utilizzabile (non si richiede di nuovo)
    if want:
        store.write(info, 'soccer', 'photos', 'info3.json')
    out = {p: info[mp[p]] for p in pids if p in mp and info.get(mp[p])}
    print(f'foto calcio: {len(out)} giocatori su {len(set(pids))} con foto libera', flush=True)
    return out


def fd_matches(store, key):
    """Partite (con arbitro) delle competizioni del piano gratuito football-data: stagione in corso a ogni giro,
    la precedente una volta sola. {competizione ESPN: [partite]}."""
    out = {}
    if not key:
        return out
    hdr = {'X-Auth-Token': key}
    slim = lambda f: {'utcDate': f.get('utcDate'), 'status': f.get('status'), 'referees': f.get('referees') or [],
                      'homeTeam': {k: (f.get('homeTeam') or {}).get(k) for k in ('name', 'shortName', 'tla')},
                      'awayTeam': {k: (f.get('awayTeam') or {}).get(k) for k in ('name', 'shortName', 'tla')}}
    first = True
    for lg, code in RF.COMPS.items():
        try:
            if not first:
                time.sleep(6.5)      # piano gratuito: 10 richieste al minuto
            first = False
            d = http_json(f'{RF.API}/competitions/{code}/matches', hdr)
            cur = [slim(f) for f in d.get('matches') or [] if f.get('utcDate')]
            season = str((d.get('filters') or {}).get('season') or '')
            if season.isdigit():         # copia della stagione in corso: serve ai test sul passato dell'arbitro
                store.write(cur, 'soccer', 'referees', f'fd_{code}_cur{season}.json')
            prev = []
            if season.isdigit():
                ps = str(int(season) - 1)
                prev = store.read('soccer', 'referees', f'fd_{code}_{ps}.json')
                if prev is None:
                    time.sleep(6.5)
                    try:
                        prev = [slim(f) for f in (http_json(f'{RF.API}/competitions/{code}/matches?season={ps}', hdr).get('matches') or []) if f.get('utcDate')]
                    except Exception:
                        prev = []     # stagione non disponibile nel piano gratuito
                    store.write(prev, 'soccer', 'referees', f'fd_{code}_{ps}.json')
            out[lg] = (prev or []) + cur
        except Exception as e:
            print(f'arbitri: {code} non disponibile ({str(e)[:80]})', flush=True)
    n = sum(1 for v in out.values() for f in v if RF.referee_of(f))
    print(f'arbitri: {len(out)} competizioni, {n} partite con arbitro', flush=True)
    return out


def board_for(f, goals, stats, rates, allm, tl):
    lg = f['league']
    same = tl.get(f['home']['id']) == tl.get(f['away']['id']) == lg
    gm = goals.get(lg) if same and lg in goals else goals['*']
    sm = stats.get(lg) if same and lg in stats else stats['*']
    recent = [m for m in allm if f['home']['id'] in (m['home']['id'], m['away']['id']) or f['away']['id'] in (m['home']['id'], m['away']['id'])]
    return {'goals': SB.goal_board(f, gm), 'stats': SB.stats_board(f, sm), 'players': SB.players_board(f, rates, recent),
            'modelScope': lg if gm is goals.get(lg) else 'tutte le competizioni'}


def summary(f, b):
    g = b['goals']['ft']
    return {'id': f['id'], 'league': f['league'], 'date': f['date'], 'state': f['state'], 'status': f['status'], 'detail': f['detail'],
            'home': f['home'], 'away': f['away'], 'src': b['goals']['src'],
            'p': {k: g[k] for k in ('1', 'X', '2', 'o2_5', 'gg')}}


def verify_picks(picks, matches):
    """Esito dei consigliati delle partite finite (matches: id → partita dell'archivio). Restituisce quanti sono cambiati."""
    n = 0
    for date, lst in picks.items():
        for p in lst:
            if p.get('result'):
                continue
            leg = {'sport': 'soccer', 'gameId': p['matchId'], 'kind': {'goals': 'goals', 'stat': 'stat', 'player': 'player'}[p['kind']],
                   'key': p['key'], 'side': p['side'] if p['kind'] != 'goals' else p['side'], 'line': p['line'], 'playerId': p.get('playerId')}
            res, val = SS.settle(leg, matches.get(p['matchId']))
            if res:
                p['result'] = res; p['actual'] = val; n += 1
    return n


def settle_and_verify(store, by_lg, dry):
    """Chiude le giocate di calcio aperte e verifica i consigliati dei giorni passati."""
    matches = {m['id']: m for ms in by_lg.values() for m in ms}
    picks = store.read('soccer', 'picks.json', default={}) or {}
    verify_picks(picks, matches)
    store.write(picks, 'soccer', 'picks.json')
    if dry:
        return picks, []
    settled = []
    try:
        from google.api_core import exceptions as gexc
        db = R._db()
        from sportplus import bets as BT
        from firebase_admin import firestore
        for snap in db.collection_group('bets').where('status', '==', 'open').stream():
            b = snap.to_dict()
            if not any(l.get('sport') == 'soccer' for l in b.get('legs', [])):
                continue
            upd = BT.settle_bet(b, matches)
            if not upd:
                continue
            fields = dict(upd)
            if upd.get('status'):
                fields.update(settledAt=firestore.SERVER_TIMESTAMP, settledBy='auto')
            try:
                snap.reference.update(fields, option=db.write_option(last_update_time=snap.update_time))
            except (gexc.FailedPrecondition, gexc.NotFound):
                continue
            if upd.get('status'):
                settled.append((snap.reference.parent.parent.id, {**b, '_id': snap.id}, dict(upd)))
        print(f'giocate calcio chiuse: {len(settled)}', flush=True)
    except Exception as e:
        print('ATTENZIONE chiusura giocate calcio:', str(e)[:200], flush=True)
    return picks, settled


def verification(picks):
    out = {}
    today = dt.datetime.now(ROME).date()
    for period, days in (('7', 7), ('30', 30), ('tutto', 10000)):
        rows = [p for d, lst in picks.items() if (today - dt.date.fromisoformat(d)).days <= days for p in lst if p.get('result') in ('won', 'lost')]
        by = {}
        for p in rows:
            k = p['kind'] if p['kind'] != 'stat' else 'stat_' + p['key']
            x = by.setdefault(k, {'n': 0, 'won': 0}); x['n'] += 1; x['won'] += p['result'] == 'won'
        for x in by.values():
            x['rate'] = round(x['won'] / x['n'], 4)
        n = len(rows); w = sum(1 for p in rows if p['result'] == 'won')
        exp = sum(p['p'] for p in rows)
        out[period] = {'total': {'n': n, 'won': w, 'rate': round(w / n, 4) if n else None, 'expected': round(exp / n, 4) if n else None}, 'byKind': by}
    out['days'] = [{'date': d, 'picks': lst} for d, lst in sorted(picks.items())[-30:]]
    return out


LIVE_BEFORE_H, LIVE_AHEAD_H = 12, 36


def live_fixtures(fixtures, now):
    """Partite non ancora finite, iniziate da meno di 12 ore o che iniziano entro 36: il giro live
    le chiude a fine partita (sports/soccer/meta/live)."""
    out = {}
    for f in fixtures:
        if f['state'] == 'post' or not f.get('date'):
            continue
        h = (dt.datetime.fromisoformat(f['date'].replace('Z', '+00:00')) - now).total_seconds() / 3600
        if -LIVE_BEFORE_H <= h <= LIVE_AHEAD_H:
            out[f['id']] = {'t': f['date'], 'lg': f['league']}
    return out


def withdrawn_keys(items: list) -> set:
    return {(str(p['matchId']), str(p.get('playerId'))) for p in items or []}


def apply_withdrawn(day: str, picks: list, picks_store: dict, withdrawn: list) -> list:
    """Consigliati ritirati dal giro live (giocatore non titolare): non tornano nei consigliati del giorno
    e nel registro non contano (esito 'withdrawn', come un rimborso, ma deciso prima del calcio d'inizio)."""
    w = withdrawn_keys(withdrawn)
    if not w:
        return picks
    for p in picks_store.get(day, []):
        if (str(p['matchId']), str(p.get('playerId'))) in w and p.get('result') in (None, 'void'):
            p['result'] = 'withdrawn'; p['actual'] = None
    return [p for p in picks if (str(p['matchId']), str(p.get('playerId'))) not in w]


def read_withdrawn(dates) -> dict:
    """Ritirati già scritti dal giro live nei giorni da ripubblicare (si conservano a ogni giro)."""
    db = R._db()
    out = {}
    for d in dates:
        s = db.collection('sports').document('soccer').collection('days').document(d).get()
        out[d] = ((s.to_dict() or {}).get('withdrawn') or []) if s.exists else []
    return out


def write_firestore(days_out, verif, live=None):
    db = R._db()
    base = db.collection('sports').document('soccer')
    for date, (index, boards) in days_out.items():
        dref = base.collection('days').document(date)
        batch = db.batch(); n = 0
        for mid, b in boards.items():
            # campo per campo: la formazione ufficiale scritta dal giro live (official) resta
            batch.set(dref.collection('matches').document(mid), b, merge=list(b.keys())); n += 1
            if n % 400 == 0:
                batch.commit(); batch = db.batch()
        batch.commit()
        dref.set(index)
    base.collection('meta').document('verification').set(verif)
    if live is not None:
        base.collection('meta').document('live').set(live)


def enrich_boards(extras, allm, by_lg, by_team, tl, now_iso, photos_fn, fd, ref_stats, rates=None):
    """Aggiunge a ogni scheda partita: medie di squadra fatte/concesse (totale, casa, trasferta), medie dei giocatori,
    ultima formazione con i volti, le 3 giocate della partita, arbitro e sue medie."""
    lg_avg, ref_avg, lus, ref_lists = {}, {}, {}, {}
    for fx, boards in extras:
        for f in fx:
            for s in ('home', 'away'):
                t = f[s]['id']
                if t not in lus:
                    lus[t] = next(((m, 'home' if m['home']['id'] == t else 'away') for m in reversed(by_team.get(t, [])[-3:]) if m.get('lu')), (None, None))
    need = {p['id'] for _, boards in extras for b in boards.values() for s in ('home', 'away') for p in b['players'].get(s, [])}
    need |= {x[0] for t, (m, s) in lus.items() if m and m['lu'].get(s) for x in m['lu'][s]['xi']}
    pidx = IN.player_index(allm, need)
    league_of = {}
    for pid, apps in pidx.items():
        for m, row in reversed(apps):
            if not m['league'].startswith(CUP_PREFIX) or pid not in league_of:
                league_of[pid] = m['league']
                league_of[('name', pid)] = row[1]
                if not m['league'].startswith(CUP_PREFIX):
                    break
    photos = photos_fn(sorted(need), league_of)
    for fx, boards in extras:
        for f in fx:
            b = boards[f['id']]
            lg = tl.get(f['home']['id']) or f['league']
            if lg not in lg_avg:
                lg_avg[lg] = IN.league_average(by_lg.get(lg, []), now_iso)
            for l_ in (lg, f['league']):
                if l_ not in ref_avg:
                    ref_avg[l_] = RF.league_ref_average(by_lg.get(l_, []), now_iso)
            b['teams'] = {s: dict(IN.team_profile(f[s]['id'], by_team.get(f[s]['id'], []), now_iso), lgAvg=lg_avg[lg]) for s in ('home', 'away')}
            for s in ('home', 'away'):
                for pl in b['players'].get(s, []):
                    pl['form'] = IN.player_form(pidx.get(pl['id'], []), now_iso, opp_id=f['away' if s == 'home' else 'home']['id'])
                    if pl['id'] in photos:
                        pl['ph'] = photos[pl['id']]
            b['lineups'] = {s: IN.lineup_view(*lus[f[s]['id']], photos) if lus[f[s]['id']][0] else None for s in ('home', 'away')}
            # titolari del campetto che non sono tra i probabili: anche loro con le statistiche (fuori dai consigliati)
            b['others'] = {}
            for s in ('home', 'away'):
                lu = b['lineups'][s]
                rows = SB.other_starters(f[s]['id'], by_team.get(f[s]['id'], []), [x['id'] for x in lu['xi']] if lu else [],
                                         {p['id'] for p in b['players'].get(s, [])}, rates) if (lu and rates) else []
                for pl in rows:
                    pl['form'] = IN.player_form(pidx.get(pl['id'], []), now_iso, opp_id=f['away' if s == 'home' else 'home']['id'])
                    if pl['id'] in photos:
                        pl['ph'] = photos[pl['id']]
                b['others'][s] = rows
            b['top'] = IN.top_picks(SB.candidate_picks(f, b)) if f['state'] == 'pre' else []
            if 'ref' not in b:
                b['ref'] = RF.referee_view(f, fd.get(f['league'], []), ref_stats, ref_avg.get(f['league']) or ref_avg.get(lg)) if fd.get(f['league']) else None
            b['refCovered'] = f['league'] in RF.COMPS
            if b['refCovered'] and not b['ref']:
                if f['league'] not in ref_lists:
                    ref_lists[f['league']] = RF.league_referees(ref_stats, f['league'])
                b['refList'] = ref_lists[f['league']]
                b['refAvg'] = ref_avg.get(f['league'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--days', type=int, default=3)
    a = ap.parse_args()
    t0 = time.time()
    store = R.Store(a.data)
    now = dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(ROME).date()
    fixtures = fetch_window(today, a.days)
    update_archive(store, fixtures)
    by_lg = load_archive(store)
    try:
        import oddsapi as OA
        n_odds = OA.fill_soccer(OA.client_from_env(store, today), fixtures, {(today + dt.timedelta(days=d)).isoformat() for d in range(-1, 3)})
        if n_odds:
            print(f'quote gratuite (The Odds API): {n_odds} partite completate', flush=True)
    except Exception as e:
        print('ATTENZIONE quote The Odds API (calcio):', str(e)[:200], flush=True)
    now_iso = now.strftime('%Y-%m-%dT%H:%MZ')
    goals, stats, rates, allm = build_models(by_lg, now_iso)
    tl = team_league(by_lg)
    wanted = {(today + dt.timedelta(days=d)).isoformat() for d in range(a.days)}
    # schede più ricche: medie di squadra e giocatori, ultima formazione, volti, arbitro
    shown = [f for f in fixtures if rome_date(f['date']) in wanted]
    by_team = ensure_lineups(store, allm, {f[s]['id'] for f in shown for s in ('home', 'away')})
    fd = fd_matches(store, os.environ.get('FOOTBALL_DATA_KEY', '').strip())
    ref_stats = RF.referee_stats(by_lg, fd) if fd else {}
    if fd:
        done = sum(1 for v in fd.values() for x in v if x.get('status') == 'FINISHED' and RF.referee_of(x))
        nxt = [(lg, x) for lg, v in fd.items() for x in v if x.get('status') != 'FINISHED' and RF.referee_of(x)]
        print(f'arbitri già designati per partite da giocare: {len(nxt)}' + ''.join(f"\n  {lg} {x['utcDate']} {x['homeTeam'].get('name')} - {x['awayTeam'].get('name')}: {RF.referee_of(x)['name']}" for lg, x in nxt[:10]), flush=True)
        print(f'arbitri: {len(ref_stats)} arbitri con medie, {sum(x["n"] for x in ref_stats.values())} partite abbinate all\'archivio su {done} finite', flush=True)
    days_out = {}
    extras = []
    ref_avg0 = {}
    picks_store = store.read('soccer', 'picks.json', default={}) or {}
    withdrawn = {}
    if not a.dry_run:
        try:
            withdrawn = read_withdrawn(sorted(wanted | {(today - dt.timedelta(days=1)).isoformat()}))
        except Exception as e:
            print('ATTENZIONE ritirati non letti:', str(e)[:200], flush=True)
    for d, w in withdrawn.items():      # anche ieri: chiusi come ritirati, non come rimborsati
        apply_withdrawn(d, [], picks_store, w)
    for d in sorted(wanted):
        fx = sorted([f for f in fixtures if rome_date(f['date']) == d], key=lambda f: (f['date'], f['league']))
        boards, fb = {}, []
        for f in fx:
            b = board_for(f, goals, stats, rates, allm, tl)
            # arbitro già designato: falli e gialli attesi corretti prima dei consigliati
            if fd.get(f['league']):
                if f['league'] not in ref_avg0:
                    ref_avg0[f['league']] = RF.league_ref_average(by_lg.get(f['league'], []), now_iso)
                b['ref'] = RF.referee_view(f, fd[f['league']], ref_stats, ref_avg0[f['league']])
                RF.adjust_stats(b['stats'], b['ref'])
            boards[f['id']] = {'fixture': f, 'leagueName': LEAGUES.get(f['league'], f['league']), **b}
            if f['state'] == 'pre':
                fb.append((f, b))
        extras.append((fx, boards))
        picks = apply_withdrawn(d, SB.day_picks(fb), picks_store, withdrawn.get(d))
        # registro dei consigliati per la verifica: si aggiorna finché le partite non iniziano
        if picks:
            old = {(p['matchId'], p['label']): p for p in picks_store.get(d, [])}
            started = [p for p in picks_store.get(d, []) if any(f['id'] == p['matchId'] and f['state'] != 'pre' for f in fx)]
            picks_store[d] = started + [p for p in picks if (p['matchId'], p['label']) not in {(q['matchId'], q['label']) for q in started}]
            # i ritirati restano nel registro (esito 'withdrawn'), anche se il nuovo giro non li propone più
            picks_store[d] += [p for p in old.values() if p.get('result') == 'withdrawn' and p not in picks_store[d]]
        leagues = {}
        for f in fx:
            leagues.setdefault(f['league'], []).append(summary(f, boards[f['id']]))
        pool = [x for f, b in fb for x in SB.slip_pool(f, b, LEAGUES.get(f['league'], f['league']))]
        index = {'date': d, 'updatedAt': now_iso, 'picks': picks, 'pool': pool, 'withdrawn': withdrawn.get(d) or [],
                 'leagues': [{'slug': lg, 'name': LEAGUES.get(lg, lg), 'area': AREA.get(lg, 'Altro'), 'matches': ms} for lg, ms in leagues.items()]}
        days_out[d] = (index, boards)
        store.write(pool, 'slips', f'pool_soccer_{d}.json')   # per le schedine del giorno
        print(f'{d}: {len(fx)} partite in {len(leagues)} competizioni, {len(picks)} consigliati, '
              f'{sum(1 for f in fx if (f.get("odds") or {}).get("home"))} con quote', flush=True)
    # dettagli delle schede (dopo i consigliati: non cambiano nulla di quello che c'era)
    enrich_boards(extras, allm, by_lg, by_team, tl, now_iso, lambda pids, league_of: player_photos(store, today, pids, league_of), fd, ref_stats, rates)
    cov = [b for _, bs in extras for b in bs.values() if b.get('refCovered')]
    got = [b for b in cov if b.get('ref')]
    print(f'arbitri nelle schede: {len(got)} partite su {len(cov)} delle competizioni coperte'
          + ''.join(f"\n  {b['fixture']['home']['name']} - {b['fixture']['away']['name']}: {b['ref']['name']} ({b['ref']['n']} partite, falli {b['ref']['fo']}, gialli {b['ref']['yc']})" for b in got[:8]), flush=True)
    store.write(picks_store, 'soccer', 'picks.json')
    picks_store, settled = settle_and_verify(store, by_lg, a.dry_run)
    verif = verification(picks_store)
    if a.dry_run:
        for d, (index, boards) in days_out.items():
            store.write(index, 'out', f'soccer_{d}.json')
            store.write(dict(list(boards.items())[:5]), 'out', f'soccer_{d}_matches.json')
        store.write(verif, 'out', 'soccer_verification.json')
        store.write({'fixtures': live_fixtures(fixtures, now)}, 'out', 'soccer_live.json')
    else:
        write_firestore(days_out, verif, {'fixtures': live_fixtures(fixtures, now), 'at': now})
        try:
            R.notify_all({'date': '', 'picks': []}, settled)   # solo notifiche delle giocate chiuse
        except Exception as e:
            print('ATTENZIONE notifiche calcio:', str(e)[:200], flush=True)
        try:
            first = min(days_out)                                  # oggi
            R.notify_sport_picks('soccer', days_out[first][0])
        except Exception as e:
            print('ATTENZIONE notifiche consigliati calcio:', str(e)[:200], flush=True)
    print(f'fatto in {time.time() - t0:.0f}s, richieste {R.STATS["requests"]}, errori {R.STATS["errors"]}', flush=True)


if __name__ == '__main__':
    main()
