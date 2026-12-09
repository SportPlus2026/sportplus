"""Tennis: lavoro giornaliero.

1. legge i tabelloni ESPN (ATP e WTA) dei giorni vicini e aggiorna l'archivio con le partite finite;
2. ricostruisce la forza dei giocatori (Elo per superficie) su tutto l'archivio;
3. per ogni partita dei prossimi 3 giorni (date italiane): tutte le probabilità, forma, precedenti; consigliati;
4. chiude le giocate di tennis e verifica i consigliati dei giorni passati;
5. scrive tutto nel database.
Uso: python pipeline/run_tennis.py --data data [--dry-run] [--days 3]
"""
from __future__ import annotations
import argparse, collections, datetime as dt, json, os, sys, time
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(__file__))
import run_nba as R
from tennis import parse as TP, model as TM, board as TB, settle as TS
from tennis.surfaces import surface
import oddsapi as OA

ROME = ZoneInfo('Europe/Rome')
TOUR_NAME = {'M': 'ATP', 'W': 'WTA'}
SKIP = ('next gen',)          # formati speciali: niente mercati
LIVE_BEFORE_H, LIVE_AHEAD_H = 14, 40


def rome_date(iso):
    return dt.datetime.fromisoformat(iso.replace('Z', '+00:00')).astimezone(ROME).date().isoformat()


def fetch_window(today, days):
    """Tabelloni ATP e WTA da ieri l'altro a oggi+days: ogni giorno porta tutto il torneo in corso."""
    dates = [(today + dt.timedelta(days=d)).strftime('%Y%m%d') for d in range(-2, days + 1)]
    jobs = [(t, d) for t in TP.TOURS for d in dates]
    res = R.pmap(lambda j: R.get(f'{TP.SITE}/{j[0]}/scoreboard?dates={j[1]}'), jobs, workers=6)
    ms, tours = {}, {}
    for sb in res:
        a, t = TP.parse_scoreboard(sb or {})
        for m in a:
            ms[m['id']] = m
        tours.update(t)
    return list(ms.values()), tours


def update_archive(store, matches, tours):
    by_year = collections.defaultdict(dict)
    for m in matches:
        if m['state'] == 'post' and m.get('d'):
            by_year[m['d'][:4]][m['id']] = m
    for y, add in by_year.items():
        have = store.read('tennis', 'matches', f'{y}.json', default={}) or {}
        new = {k: v for k, v in add.items() if have.get(k) != v}
        if new:
            have.update(new)
            store.write(have, 'tennis', 'matches', f'{y}.json')
    all_t = store.read('tennis', 'tournaments.json', default={}) or {}
    if any(k not in all_t for k in tours):
        all_t.update({k: v for k, v in tours.items() if k not in all_t})
        store.write(all_t, 'tennis', 'tournaments.json')
    return all_t


def load_archive(store, tours):
    base = os.path.join(store.root, 'tennis', 'matches')
    ms = {}
    for fn in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        ms.update(store.read('tennis', 'matches', fn) or {})
    out = []
    for m in ms.values():
        if not m.get('d'):
            continue
        t = tours.get(m['t'], {})
        m['surf'] = surface(t.get('name'), t.get('venue'))
        m['tname'] = t.get('name', '')
        out.append(m)
    out.sort(key=lambda m: (m['d'], m['id']))
    return out


def build(archive):
    """Elo su tutte le partite regolari + forma recente e precedenti di ogni giocatore."""
    elo = TM.Elo()
    hist = collections.defaultdict(list)       # giocatore → [(data, avversario, vinto, punteggio, superficie, torneo, turno)]
    for m in archive:
        if any(k in m['tname'].lower() for k in SKIP):
            continue
        ka, kb = m['g'] + m['a']['id'], m['g'] + m['b']['id']
        if TP.is_valid_result(m):
            ga, gb = sum(x[0] for x in m['s']), sum(x[1] for x in m['s'])
            elo.update(ka, kb, m['surf'], m['w'] == 1, ga / (ga + gb) if ga + gb else None)
        if m['w'] in (1, 2):
            score = ' '.join(f'{x[0]}-{x[1]}' for x in m['s'])
            ret = ' rit.' if m['st'] in TP.RETIRED else ' w.o.' if m['st'] in TP.WALKOVER else ''
            for me, op, won, sc in ((ka, m['b'], m['w'] == 1, score), (kb, m['a'], m['w'] == 2, ' '.join(f'{x[1]}-{x[0]}' for x in m['s']))):
                hist[me].append({'d': m['d'][:10], 'op': op['n'], 'opId': op['id'], 'w': won, 's': sc + ret, 'surf': m['surf'], 't': m['tname'], 'r': m['r']})
    return elo, hist


def form(elo, hist, key, surf, now):
    h = hist.get(key, [])
    year_ago = (now - dt.timedelta(days=365)).date().isoformat()
    rec = [x for x in h if x['d'] >= year_ago]
    return {'elo': round(elo.rating(key, surf)), 'eloAll': round(elo.r.get(key, elo.p['start'])), 'n': elo.played(key),
            'year': [sum(x['w'] for x in rec), sum(not x['w'] for x in rec)],
            'surf': [sum(x['w'] for x in rec if x['surf'] == surf), sum(not x['w'] for x in rec if x['surf'] == surf)],
            'last': [{k: x[k] for k in ('d', 'op', 'w', 's', 'surf', 't', 'r')} for x in h[-10:][::-1]]}


def h2h(hist, ka, b_id):
    rows = [x for x in hist.get(ka, []) if x['opId'] == b_id]
    return {'a': sum(x['w'] for x in rows), 'b': sum(not x['w'] for x in rows),
            'last': [{k: x[k] for k in ('d', 'w', 's', 'surf', 't')} for x in rows[-5:][::-1]]}


def best_of(m, t):
    q = 'qualif' in (m.get('r') or '').lower()
    return 5 if m['g'] == 'M' and t.get('major') and not q else 3


def playable(m):
    return all(m[s]['id'] and m[s]['n'] not in ('?', 'TBD', 'Bye') for s in ('a', 'b'))


def summary(m, t, b, fa, fb):
    return {'id': m['id'], 'd': m['d'], 'g': m['g'], 'r': m['r'], 'state': m['state'], 'st': m['st'], 'detail': m['detail'],
            'a': {**m['a'], 'elo': fa['elo'] if fa else None}, 'b': {**m['b'], 'elo': fb['elo'] if fb else None},
            's': m['s'], 'w': m['w'], 'p': b['win'] if b else None, 'bo': b['bo'] if b else best_of(m, t)}


def settle_and_verify(store, archive, dry):
    by_id = {m['id']: m for m in archive}
    picks = store.read('tennis', 'picks.json', default={}) or {}
    for date, lst in picks.items():
        for p in lst:
            if p.get('result'):
                continue
            res, val = TS.settle({**p, 'sport': 'tennis'}, by_id.get(p['matchId']))
            if res:
                p['result'] = res; p['actual'] = val
    store.write(picks, 'tennis', 'picks.json')
    if dry:
        return picks, []
    settled = []
    try:
        from google.api_core import exceptions as gexc
        from firebase_admin import firestore
        from sportplus import bets as BT
        db = R._db()
        for snap in db.collection_group('bets').where('status', '==', 'open').stream():
            b = snap.to_dict()
            if not any(l.get('sport') == 'tennis' for l in b.get('legs', [])):
                continue
            upd = BT.settle_bet(b, by_id)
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
        print(f'giocate tennis chiuse: {len(settled)}', flush=True)
    except Exception as e:
        print('ATTENZIONE chiusura giocate tennis:', str(e)[:200], flush=True)
    return picks, settled


def verification(picks, today):
    out = {}
    for period, days in (('7', 7), ('30', 30), ('tutto', 10 ** 5)):
        rows = [p for d, lst in picks.items() if (today - dt.date.fromisoformat(d)).days <= days for p in lst if p.get('result') in ('won', 'lost')]
        by = {}
        for p in rows:
            x = by.setdefault(p['kind'], {'n': 0, 'won': 0}); x['n'] += 1; x['won'] += p['result'] == 'won'
        for x in by.values():
            x['rate'] = round(x['won'] / x['n'], 4)
        n = len(rows); w = sum(p['result'] == 'won' for p in rows)
        out[period] = {'total': {'n': n, 'won': w, 'rate': round(w / n, 4) if n else None, 'expected': round(sum(p['p'] for p in rows) / n, 4) if n else None},
                       'byKind': by}
    out['days'] = [{'date': d, 'picks': lst} for d, lst in sorted(picks.items())[-30:]]
    return out


def live_fixtures(matches, now):
    out = {}
    for m in matches:
        if m['state'] == 'post' or not m.get('d') or not playable(m):
            continue
        h = (dt.datetime.fromisoformat(m['d'].replace('Z', '+00:00')) - now).total_seconds() / 3600
        if -LIVE_BEFORE_H <= h <= LIVE_AHEAD_H:
            out[m['id']] = {'t': m['d'], 'tour': 'atp' if m['g'] == 'M' else 'wta'}
    return out


def write_firestore(days_out, verif, live):
    db = R._db()
    base = db.collection('sports').document('tennis')
    for date, (index, docs) in days_out.items():
        dref = base.collection('days').document(date)
        batch = db.batch(); n = 0
        for mid, d in docs.items():
            batch.set(dref.collection('matches').document(mid), d); n += 1
            if n % 400 == 0:
                batch.commit(); batch = db.batch()
        batch.commit()
        dref.set(index)
    base.collection('meta').document('verification').set(verif)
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
    fixtures, tours_new = fetch_window(today, a.days)
    tours = update_archive(store, fixtures, tours_new)
    archive = load_archive(store, tours)
    elo, hist = build(archive)
    client, events = None, []
    try:
        import oddsapi as OA
        client = OA.client_from_env(store, today)
        events = OA.tennis_events(client)
        if client:
            tk = [x['key'] for x in client.sports() if x.get('active') and x['key'].startswith('tennis_')]
            print(f'quote gratuite (The Odds API): chiave OK, tornei di tennis attivi {tk}, partite con quote {len(events)}, '
                  f'crediti rimasti {client.state.get("remaining")}, spendibili oggi {client.left_today()}', flush=True)
        else:
            print('quote gratuite (The Odds API): chiave non presente', flush=True)
    except Exception as e:
        print('ATTENZIONE quote The Odds API (tennis):', str(e)[:200], flush=True)
    wanted = [(today + dt.timedelta(days=d)).isoformat() for d in range(a.days)]
    picks_store = store.read('tennis', 'picks.json', default={}) or {}
    days_out = {}
    for d in wanted:
        fx = sorted([m for m in fixtures if m.get('d') and rome_date(m['d']) == d and playable(m)], key=lambda m: (m['d'], m['id']))
        docs, items, groups, pool = {}, [], {}, []
        for m in fx:
            t = tours.get(m['t'], {})
            surf = surface(t.get('name'), t.get('venue'))
            ka, kb = m['g'] + m['a']['id'], m['g'] + m['b']['id']
            fa, fb = form(elo, hist, ka, surf, now), form(elo, hist, kb, surf, now)
            special = any(k in (t.get('name') or '').lower() for k in SKIP)
            b = None
            if not special:
                bo = best_of(m, t)
                p_model = elo.prob(ka, kb, surf)
                to = OA.tennis_odds(m, events) if events else None
                if to:   # quote reali: probabilità del bookmaker più giusto, il resto dei mercati dal calcolo punto per punto
                    b = TB.match_board(TM.p3_for(to['pA'], m['g'], surf, bo), m['g'], surf, bo)
                    b.update(src='mercato', book=to['src'], pModel=round(p_model, 4), odds={'a': to['a'], 'b': to['b']})
                else:
                    b = TB.match_board(p_model, m['g'], surf, bo)
                    b['src'] = 'modello'
                if m['state'] == 'pre':
                    items.append((m, b, fa['n'], fb['n']))
                    pool += TB.slip_pool(m, b, fa['n'], fb['n'], t.get('name', ''), TOUR_NAME[m['g']])
            docs[m['id']] = {'fixture': {**m, 'surf': surf, 'tname': t.get('name', ''), 'venue': t.get('venue', '')},
                             'board': b, 'form': {'a': fa, 'b': fb}, 'h2h': h2h(hist, ka, m['b']['id'])}
            key = (m['t'], m['g'])
            groups.setdefault(key, {'id': m['t'], 'name': t.get('name', ''), 'venue': t.get('venue', ''), 'surface': surf, 'tour': TOUR_NAME[m['g']],
                                    'major': bool(t.get('major')), 'special': special, 'matches': []})['matches'].append(summary(m, t, b, fa, fb))
        picks = TB.day_picks(items)
        if picks:
            started = [p for p in picks_store.get(d, []) if any(m['id'] == p['matchId'] and m['state'] != 'pre' for m in fx)]
            keep = {(q['matchId'], q['label']) for q in started}
            picks_store[d] = started + [p for p in picks if (p['matchId'], p['label']) not in keep]
        order = lambda g: (not g['major'], g['tour'], g['name'])
        index = {'date': d, 'updatedAt': now.strftime('%Y-%m-%dT%H:%MZ'), 'picks': picks, 'pool': pool, 'tournaments': sorted(groups.values(), key=order)}
        days_out[d] = (index, docs)
        store.write(pool, 'slips', f'pool_tennis_{d}.json')   # per le schedine del giorno
        print(f'{d}: {len(fx)} partite in {len(groups)} tabelloni, {len(picks)} consigliati', flush=True)
    store.write(picks_store, 'tennis', 'picks.json')
    picks_store, settled = settle_and_verify(store, archive, a.dry_run)
    verif = verification(picks_store, today)
    live = {'fixtures': live_fixtures(fixtures, now), 'at': now}
    if a.dry_run:
        for d, (index, docs) in days_out.items():
            store.write(index, 'out', f'tennis_{d}.json')
            store.write(dict(list(docs.items())[:5]), 'out', f'tennis_{d}_matches.json')
        store.write(verif, 'out', 'tennis_verification.json')
    else:
        write_firestore(days_out, verif, live)
        try:
            u = OA.usage(client)
            if u:
                R._db().collection('sports').document('odds').collection('meta').document('usage').set({**u, 'at': now})
        except Exception as e:
            print('ATTENZIONE uso quote:', str(e)[:200], flush=True)
        try:
            R.notify_all({'date': '', 'picks': []}, settled)
        except Exception as e:
            print('ATTENZIONE notifiche tennis:', str(e)[:200], flush=True)
        try:
            first = min(days_out)                                  # oggi
            R.notify_sport_picks('tennis', days_out[first][0])
        except Exception as e:
            print('ATTENZIONE notifiche consigliati tennis:', str(e)[:200], flush=True)
    print(f'archivio {len(archive)} partite, giocatori con Elo {len(elo.n)}; fatto in {time.time() - t0:.0f}s, '
          f'richieste {R.STATS["requests"]}, errori {R.STATS["errors"]}', flush=True)


if __name__ == '__main__':
    main()
