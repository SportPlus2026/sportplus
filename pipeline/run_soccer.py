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


def settle_and_verify(store, by_lg, dry):
    """Chiude le giocate di calcio aperte e verifica i consigliati dei giorni passati."""
    matches = {m['id']: m for ms in by_lg.values() for m in ms}
    picks = store.read('soccer', 'picks.json', default={}) or {}
    for date, lst in picks.items():
        for p in lst:
            if p.get('result'):
                continue
            leg = {'sport': 'soccer', 'gameId': p['matchId'], 'kind': {'goals': 'goals', 'stat': 'stat', 'player': 'player'}[p['kind']],
                   'key': p['key'], 'side': p['side'] if p['kind'] != 'goals' else p['side'], 'line': p['line'], 'playerId': p.get('playerId')}
            res, val = SS.settle(leg, matches.get(p['matchId']))
            if res:
                p['result'] = res; p['actual'] = val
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


def write_firestore(days_out, verif, live=None):
    db = R._db()
    base = db.collection('sports').document('soccer')
    for date, (index, boards) in days_out.items():
        dref = base.collection('days').document(date)
        batch = db.batch(); n = 0
        for mid, b in boards.items():
            batch.set(dref.collection('matches').document(mid), b); n += 1
            if n % 400 == 0:
                batch.commit(); batch = db.batch()
        batch.commit()
        dref.set(index)
    base.collection('meta').document('verification').set(verif)
    if live is not None:
        base.collection('meta').document('live').set(live)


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
    days_out = {}
    picks_store = store.read('soccer', 'picks.json', default={}) or {}
    for d in sorted(wanted):
        fx = sorted([f for f in fixtures if rome_date(f['date']) == d], key=lambda f: (f['date'], f['league']))
        boards, fb = {}, []
        for f in fx:
            b = board_for(f, goals, stats, rates, allm, tl)
            boards[f['id']] = {'fixture': f, 'leagueName': LEAGUES.get(f['league'], f['league']), **b}
            if f['state'] == 'pre':
                fb.append((f, b))
        picks = SB.day_picks(fb)
        # registro dei consigliati per la verifica: si aggiorna finché le partite non iniziano
        if picks:
            old = {(p['matchId'], p['label']): p for p in picks_store.get(d, [])}
            started = [p for p in picks_store.get(d, []) if any(f['id'] == p['matchId'] and f['state'] != 'pre' for f in fx)]
            picks_store[d] = started + [p for p in picks if (p['matchId'], p['label']) not in {(q['matchId'], q['label']) for q in started}]
        leagues = {}
        for f in fx:
            leagues.setdefault(f['league'], []).append(summary(f, boards[f['id']]))
        pool = [x for f, b in fb for x in SB.slip_pool(f, b, LEAGUES.get(f['league'], f['league']))]
        index = {'date': d, 'updatedAt': now_iso, 'picks': picks, 'pool': pool,
                 'leagues': [{'slug': lg, 'name': LEAGUES.get(lg, lg), 'area': AREA.get(lg, 'Altro'), 'matches': ms} for lg, ms in leagues.items()]}
        days_out[d] = (index, boards)
        store.write(pool, 'slips', f'pool_soccer_{d}.json')   # per le schedine del giorno
        print(f'{d}: {len(fx)} partite in {len(leagues)} competizioni, {len(picks)} consigliati, '
              f'{sum(1 for f in fx if (f.get("odds") or {}).get("home"))} con quote', flush=True)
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
