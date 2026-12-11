"""Aggiornamento live NBA (ogni 15 minuti nelle ore delle partite, avviato da Cloudflare).

Scrive in sports/nba/days/{data}/live/:
  scores    → stato e punteggio di ogni partita (+ partite già chiuse: settled)
  injuries  → stato degli assenti (solo chi non è disponibile)
  {gameId}  → linee di riferimento dei giocatori (lines)
e a fine partita chiude le giocate aperte (stesse regole del lavoro giornaliero)
mandando la notifica. L'app unisce questi dati a quelli del giorno.
"""
from __future__ import annotations
import datetime as dt, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from sportplus import parse as P, season as S, bets as BT, notify as NT

NY = __import__('zoneinfo').ZoneInfo('America/New_York')
MAX_TRIES = 3          # box score illeggibile 3 volte: la chiude il lavoro giornaliero
LINES_AHEAD_H = 14     # linee aggiornate per le partite che iniziano entro 14 ore


def game_dates(now: dt.datetime) -> list[str]:
    """Giornate NBA da guardare: oggi a New York e, fino alle 6 del mattino, anche ieri."""
    ny = now.astimezone(NY)
    today = ny.date()
    return [(today - dt.timedelta(days=1)).isoformat(), today.isoformat()] if ny.hour < 6 else [today.isoformat()]


def scores_of(games: list[dict]) -> dict:
    return {g['id']: {'state': g['state'], 'statusName': g['statusName'], 'detail': g['detail'], 'completed': g['completed'],
                      'home': g['home']['score'], 'away': g['away']['score']} for g in games}


def run(now, store, get, props_of, notify) -> dict:
    """Un giro. store: accesso al database; get: lettura ESPN; props_of(id): linee della partita;
    notify(uid, bet, upd): notifica di giocata chiusa."""
    out = {'scores': 0, 'lines': 0, 'injuries': None, 'finals': []}
    injuries = None
    for date in game_dates(now):
        games = [g for g in P.parse_scoreboard(get(f'{SITE}/scoreboard?dates={date.replace("-", "")}') or {}) if g['home'] and g['away']]
        if not games:
            continue
        base = f'sports/nba/days/{date}/live'
        cur = store.get(f'{base}/scores')[0] or {}
        sc = scores_of(games)
        if sc != (cur.get('games') or {}):
            store.set_merge(f'{base}/scores', {'games': sc, 'at': now})
            out['scores'] += 1
        settled = dict(cur.get('settled') or {})

        # linee e assenti per le partite da giocare
        upcoming = [g for g in games if g['state'] == 'pre' and g['date'] and
                    (dt.datetime.fromisoformat(g['date'].replace('Z', '+00:00')) - now).total_seconds() < LINES_AHEAD_H * 3600]
        for g in upcoming:
            old = store.get(f'{base}/{g["id"]}')[0] or {}
            # prezzi dei mercati di squadra (dal tabellone): solo se ci sono e sono cambiati
            go = g.get('odds') or {}
            if go.get('mlHome') or go.get('spreadLine') is not None or go.get('totalLine') is not None:
                if go != old.get('gameOdds'):
                    store.set_merge(f'{base}/{g["id"]}', {'gameOdds': go, 'gameOddsAt': now})
                    out['gameOdds'] = out.get('gameOdds', 0) + 1
            lines = props_of(g['id'])
            if not lines:
                continue  # nessuna linea (ancora): non si cancella quella che c'era
            if lines != old.get('lines'):
                store.set_merge(f'{base}/{g["id"]}', {'lines': lines, 'linesAt': now})
                out['lines'] += 1
        if upcoming or any(g['state'] == 'in' for g in games):
            if injuries is None:
                injuries = {k: v['status'] for k, v in P.parse_injuries(get(f'{SITE}/injuries') or {}).items() if v['status'] != 'Active'}
            old = store.get(f'{base}/injuries')[0] or {}
            out['injured'] = len(injuries)
            if injuries and injuries != old.get('status'):
                store.set_merge(f'{base}/injuries', {'status': injuries, 'at': now})
                out['injuries'] = len(injuries)

        # chiusura delle giocate a fine partita
        for g in games:
            s = settled.get(g['id'])
            if not g['completed'] or s == 'done' or (isinstance(s, int) and s >= MAX_TRIES):
                continue
            out['finals'].append(settle_game(g, date, base, s or 0, store, get, notify, now))
    return out


def settle_game(g, date, base, tries, store, get, notify, now):
    summary = get(f'{SITE}/summary?event={g["id"]}')
    game = S.compact_game(summary, g['id'], date) if summary else None
    if not game:
        store.set_merge(f'{base}/scores', {'settled': {g['id']: tries + 1}})
        return {'game': g['id'], 'error': 'box score incompleto', 'tries': tries + 1}
    games = {g['id']: game}
    res = {'game': g['id'], 'bets': 0, 'closed': 0, 'partial': 0, 'conflicts': 0}
    for b in store.open_bets():
        if not any(l.get('gameId') == g['id'] and not l.get('result') for l in b['data'].get('legs', [])):
            continue
        res['bets'] += 1
        upd = BT.settle_bet(b['data'], games)
        if not upd:
            continue
        fields = dict(upd)
        if upd.get('status'):
            fields.update(settledAt=now, settledBy='auto')
        if not store.update_if(b['path'], fields, b['updateTime']):
            res['conflicts'] += 1   # cambiata nel frattempo (dall'utente o dal lavoro giornaliero): si rilegge al giro dopo
            continue
        if upd.get('status'):
            res['closed'] += 1
            try:
                notify(b['uid'], {**b['data'], '_id': b['id']}, upd)
            except Exception as e:
                print('notifica non inviata', str(e)[:120], flush=True)
        else:
            res['partial'] += 1
    if not res['conflicts']:
        store.set_merge(f'{base}/scores', {'settled': {g['id']: 'done'}})
    return res


def report_closed(out):
    """Se in questo giro si è chiusa almeno una partita, lo dice al flusso di GitHub (parte la verifica immediata)."""
    closed = any('error' not in f for f in out.get('finals') or [])
    path = os.environ.get('GITHUB_OUTPUT')
    if closed and path:
        with open(path, 'a') as fh:
            fh.write('closed=1\n')
    return closed


# ── Collegamenti reali (Firestore, ESPN, notifiche) ──────────
SITE = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba'


class FirestoreStore:
    def __init__(self, db):
        from google.api_core import exceptions
        self.db, self.exc = db, exceptions

    def get(self, path):
        s = self.db.document(path).get()
        return (s.to_dict() if s.exists else None), s.update_time

    def set_merge(self, path, data):
        self.db.document(path).set(data, merge=True)

    def set(self, path, data):
        self.db.document(path).set(data)

    def update_if(self, path, data, update_time):
        try:
            self.db.document(path).update(data, option=self.db.write_option(last_update_time=update_time))
            return True
        except (self.exc.FailedPrecondition, self.exc.NotFound):
            return False

    def open_bets(self):
        out = []
        for s in self.db.collection_group('bets').where('status', '==', 'open').stream():
            uid = s.reference.parent.parent.id
            out.append({'path': s.reference.path, 'uid': uid, 'id': s.id, 'data': s.to_dict(), 'updateTime': s.update_time})
        return out


def main():
    import run_nba as R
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

    out = run(now, store, R.get, R.all_props, notify)
    report_closed(out)
    print(json.dumps(out, default=str), f"richieste ESPN {R.STATS['requests']}, errori {R.STATS['errors']}", flush=True)


if __name__ == '__main__':
    main()
