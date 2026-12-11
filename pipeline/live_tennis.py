"""Tennis a fine partita (giro live, avviato dall'orologio su Cloudflare).

Il lavoro giornaliero scrive in sports/tennis/meta/live l'elenco delle partite vicine
(fixtures: id → {t: orario previsto, tour: atp|wta}). Gli orari del tennis sono indicativi
(«a seguire»): una partita si guarda da 90 minuti dopo l'orario previsto e fino a 16 ore dopo.
Il tabellone ESPN ha già il punteggio completo: niente riepilogo. A partita finita si chiudono le
giocate (ritiro o walkover: rimborso) con notifica. Scrive in sports/tennis/meta/livestate.
"""
from __future__ import annotations
import datetime as dt, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from tennis import parse as TP
from sportplus import bets as BT

NY = __import__('zoneinfo').ZoneInfo('America/New_York')

DUE_MIN = 90
GIVE_UP_H = 16
MAX_TRIES = 6        # la partita può slittare: si riprova più volte (una all'ora)
OFF = ('STATUS_POSTPONED', 'STATUS_CANCELED', 'STATUS_ABANDONED')
LIVE_DOC, STATE_DOC = 'sports/tennis/meta/live', 'sports/tennis/meta/livestate'


def when(iso: str) -> dt.datetime:
    return dt.datetime.fromisoformat(iso.replace('Z', '+00:00'))


def due(fixtures: dict, settled: dict, now: dt.datetime) -> dict:
    """Partite da guardare ora: previste da almeno 90 minuti, non chiuse."""
    out = {}
    for mid, f in (fixtures or {}).items():
        s = (settled or {}).get(mid)
        if s == 'done' or (isinstance(s, int) and s >= MAX_TRIES):
            continue
        age = (now - when(f['t'])).total_seconds() / 60
        if DUE_MIN <= age <= GIVE_UP_H * 60:
            out[mid] = f
    return out


def espn_dates(iso: str) -> list[str]:
    """Date per il tabellone ESPN (accetta un giorno solo, non intervalli): il giorno a New York,
    con cui ESPN raggruppa le partite, e se diverso quello UTC."""
    t = when(iso)
    out = [t.astimezone(NY).strftime('%Y%m%d'), t.strftime('%Y%m%d')]
    return list(dict.fromkeys(out))


def run(now, store, get, notify) -> dict:
    live = store.get(LIVE_DOC)[0] or {}
    st = store.get(STATE_DOC)[0] or {}
    settled = dict(st.get('settled') or {})
    todo = due(live.get('fixtures'), settled, now)
    out = {'due': len(todo), 'finals': [], 'scores': 0}
    if not todo:
        return out

    # tabelloni dei circuiti interessati (il tabellone ha già il punteggio)
    by_tour = {}
    for mid, f in todo.items():
        by_tour.setdefault(f['tour'], []).append(mid)
    seen = {}
    for tour, ids in by_tour.items():
        dates = list(dict.fromkeys(d for i in ids for d in espn_dates(todo[i]['t'])))
        for d in dates:
            ms, _ = TP.parse_scoreboard(get(f'{TP.SITE}/{tour}/scoreboard?dates={d}') or {})
            for m in ms:
                if m['id'] in todo:
                    seen[m['id']] = m
            if all(i in seen for i in ids):
                break
    scores = {mid: {'state': m['state'], 'st': m['st'], 'detail': m['detail'], 's': m['s'], 'w': m['w']} for mid, m in seen.items()}

    finals, upd_settled = {}, {}
    for mid in todo:
        m = seen.get(mid)
        if m is None:
            upd_settled[mid] = (settled.get(mid) or 0) + 1
            continue
        if m['st'] in OFF:
            upd_settled[mid] = 'done'
            out['finals'].append({'match': mid, 'stato': m['st']})
            continue
        if m['state'] != 'post':
            continue                    # da giocare o in corso: si riguarda al giro dopo
        finals[mid] = m

    if finals:
        res = settle_bets(finals, store, notify, now)
        out['finals'].append(res)
        for mid in finals:
            if mid not in res['conflicts']:
                upd_settled[mid] = 'done'
    if scores or upd_settled:
        keep = set(live.get('fixtures') or {})          # solo le partite ancora in elenco: il documento resta piccolo
        new_scores = {k: v for k, v in {**(st.get('scores') or {}), **scores}.items() if k in keep}
        new_settled = {k: v for k, v in {**settled, **upd_settled}.items() if k in keep}
        store.set(STATE_DOC, {'scores': new_scores, 'settled': new_settled, 'at': now})
        out['scores'] = len(scores)
    return out


def settle_bets(finals, store, notify, now):
    res = {'matches': sorted(finals), 'bets': 0, 'closed': 0, 'partial': 0, 'conflicts': set()}
    for b in store.open_bets():
        mids = {l.get('gameId') for l in b['data'].get('legs', []) if l.get('sport') == 'tennis' and not l.get('result')}
        if not mids & set(finals):
            continue
        res['bets'] += 1
        upd = BT.settle_bet(b['data'], finals)
        if not upd:
            continue
        fields = dict(upd)
        if upd.get('status'):
            fields.update(settledAt=now, settledBy='auto')
        if not store.update_if(b['path'], fields, b['updateTime']):
            res['conflicts'] |= mids & set(finals)   # cambiata nel frattempo: si riprova al giro dopo
            continue
        if upd.get('status'):
            res['closed'] += 1
            try:
                notify(b['uid'], {**b['data'], '_id': b['id']}, upd)
            except Exception as e:
                print('notifica non inviata', str(e)[:120], flush=True)
        else:
            res['partial'] += 1
    return res


def main():
    import run_nba as R
    from live_nba import FirestoreStore
    from sportplus import notify as NT
    db = R._db()
    store = FirestoreStore(db)
    now = dt.datetime.now(dt.timezone.utc)
    aud = {}

    def notify(uid, bet, upd):
        if not aud:
            aud.update(R.push_audience(db, now)[0] or {'-': None})
        u = aud.get(uid)
        msg = NT.bet_message(bet, upd)
        if u and msg and NT.wants(u, 'bets'):
            R.push_send(db, uid, u['tokens'], msg)

    out = run(now, store, R.get, notify)
    from live_nba import report_closed
    report_closed(out)
    print('tennis:', json.dumps(out, default=str), flush=True)


if __name__ == '__main__':
    main()
