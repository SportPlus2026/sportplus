"""Calcio a fine partita (giro live, avviato dall'orologio su Cloudflare insieme all'NBA).

Il lavoro giornaliero scrive in sports/soccer/meta/live l'elenco delle partite vicine
(fixtures: id → {t: calcio d'inizio, lg: competizione}). Questo giro guarda solo le
partite che dovrebbero essere finite (da 105 minuti dopo l'inizio): legge il risultato,
chiude le giocate aperte di quelle partite (stesse regole del lavoro giornaliero) e manda
la notifica. Scrive in sports/soccer/meta/livestate:
  scores  → stato e risultato delle partite lette
  settled → 'done' (chiusa) oppure numero di tentativi falliti
  lineups → partite di cui ha già letto la formazione ufficiale
Tra 55 e 25 minuti prima del calcio d'inizio legge anche la formazione ufficiale (ESPN la pubblica di solito
un'ora prima) e la aggiunge alla scheda della partita: campetto vero, titolari e panchinari segnati.
Il risultato minuto per minuto, nell'app, arriva direttamente da ESPN sul telefono.
"""
from __future__ import annotations
import datetime as dt, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from soccer import parse as SP
from sportplus import bets as BT

NY = __import__('zoneinfo').ZoneInfo('America/New_York')

DUE_MIN = 105        # una partita si guarda da 105 minuti dopo l'inizio
GIVE_UP_H = 10       # dopo 10 ore senza esito la si lascia al lavoro giornaliero
MAX_TRIES = 3
OFF = ('STATUS_POSTPONED', 'STATUS_CANCELED', 'STATUS_ABANDONED', 'STATUS_SUSPENDED', 'STATUS_FORFEIT')
LIVE_DOC, STATE_DOC = 'sports/soccer/meta/live', 'sports/soccer/meta/livestate'
LINEUP_FROM, LINEUP_TO = 25, 55      # minuti prima del calcio d'inizio (uguale nell'orologio: live/src/index.js)
ROME = __import__('zoneinfo').ZoneInfo('Europe/Rome')


def lineups_due(fixtures: dict, done: dict, now: dt.datetime) -> dict:
    """Partite di cui cercare la formazione ufficiale: calcio d'inizio tra 25 e 55 minuti, non ancora lette."""
    out = {}
    for mid, f in (fixtures or {}).items():
        to_kick = (when(f['t']) - now).total_seconds() / 60
        if LINEUP_FROM <= to_kick <= LINEUP_TO and not (done or {}).get(mid):
            out[mid] = f
    return out


def official_lineups(sm: dict) -> dict | None:
    """Formazioni ufficiali dal riepilogo ESPN: {lato: {'f': modulo, 'xi': [{id, n, pos, no, fp}]}} (tutte e due, 11 a testa)."""
    lu = SP.lineups(sm or {})
    if not lu or set(lu) != {'home', 'away'}:
        return None
    names = {(p.get('athlete') or {}).get('id'): (p.get('athlete') or {}).get('displayName') for r in sm.get('rosters') or [] for p in r.get('roster') or []}
    return {s: {'f': v['f'], 'xi': [{'id': i, 'n': names.get(i) or '', 'pos': pos, 'no': no, 'fp': fp} for i, pos, no, fp in v['xi']]}
            for s, v in lu.items()}


def withdraw_nonstarters(picks: list, mid: str, off: dict) -> tuple[list, list]:
    """Consigliati sui giocatori: con la formazione ufficiale si ritirano quelli di chi non parte titolare
    (le probabilità valgono se il giocatore parte titolare; in panchina la giocata finirebbe quasi sempre rimborsata)."""
    xi = {str(p['id']) for side in off.values() for p in side['xi']}
    keep, out = [], []
    for p in picks or []:
        if p.get('kind') == 'player' and str(p.get('matchId')) == str(mid) and str(p.get('playerId')) not in xi:
            out.append({**p, 'withdrawn': 'non titolare'})
        else:
            keep.append(p)
    return keep, out


def read_lineups(fixtures, done, store, get, now) -> list:
    """Legge le formazioni ufficiali uscite e le scrive nella scheda della partita. Restituisce le partite aggiornate."""
    got = []
    for mid, f in lineups_due(fixtures, done, now).items():
        off = official_lineups(get(f'{SP.SITE}/{f["lg"]}/summary?event={mid}'))
        if not off:
            continue
        day = when(f['t']).astimezone(ROME).date().isoformat()
        store.set_merge(f'sports/soccer/days/{day}/matches/{mid}', {'official': off, 'officialAt': now.isoformat()})
        idx = store.get(f'sports/soccer/days/{day}')[0] or {}
        keep, out = withdraw_nonstarters(idx.get('picks'), mid, off)
        if out:
            store.set_merge(f'sports/soccer/days/{day}', {'picks': keep, 'withdrawn': (idx.get('withdrawn') or []) + out})
            print(f'calcio {mid}: ritirati {len(out)} consigliati (non titolari): ' + ', '.join(p['label'] for p in out), flush=True)
        got.append(mid)
    return got


def when(iso: str) -> dt.datetime:
    return dt.datetime.fromisoformat(iso.replace('Z', '+00:00'))


def due(fixtures: dict, settled: dict, now: dt.datetime) -> dict:
    """Partite da guardare ora: iniziate da almeno 105 minuti, non chiuse, non abbandonate."""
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
    lu_done = dict(st.get('lineups') or {})
    new_lu = read_lineups(live.get('fixtures'), lu_done, store, get, now)
    out['lineups'] = new_lu
    if new_lu and not todo:
        keep = set(live.get('fixtures') or {})
        store.set(STATE_DOC, {**st, 'lineups': {k: v for k, v in {**lu_done, **{m: True for m in new_lu}}.items() if k in keep}, 'at': now})
    if not todo:
        return out

    # tabelloni delle competizioni interessate (uno per competizione)
    by_lg = {}
    for mid, f in todo.items():
        by_lg.setdefault(f['lg'], []).append(mid)
    seen = {}
    for lg, ids in by_lg.items():
        dates = list(dict.fromkeys(d for i in ids for d in espn_dates(todo[i]['t'])))
        for d in dates:
            for g in SP.parse_scoreboard(get(f'{SP.SITE}/{lg}/scoreboard?dates={d}') or {}, lg):
                if g['id'] in todo:
                    seen[g['id']] = g
            if all(i in seen for i in ids):
                break
    scores = {mid: {'state': g['state'], 'status': g['status'], 'detail': g['detail'], 'completed': g['completed'],
                    'home': (g['home'] or {}).get('score'), 'away': (g['away'] or {}).get('score')} for mid, g in seen.items()}

    # partite finite → riepilogo completo
    finals, upd_settled = {}, {}
    for mid, f in todo.items():
        g = seen.get(mid)
        if g is None:
            upd_settled[mid] = (settled.get(mid) or 0) + 1   # non trovata nel tabellone
            continue
        if g['status'] in OFF:
            upd_settled[mid] = 'done'                         # rinviata o sospesa: la giocata resta aperta
            out['finals'].append({'match': mid, 'stato': g['status']})
            continue
        if not g['completed']:
            continue                                          # ancora in corso (recupero, supplementari)
        m = SP.compact_match(get(f'{SP.SITE}/{f["lg"]}/summary?event={mid}'), f['lg'])
        if m:
            finals[mid] = m
        else:
            upd_settled[mid] = (settled.get(mid) or 0) + 1
            out['finals'].append({'match': mid, 'error': 'riepilogo incompleto'})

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
        new_lu = {k: v for k, v in {**lu_done, **{m: True for m in out['lineups']}}.items() if k in keep}
        store.set(STATE_DOC, {'scores': new_scores, 'settled': new_settled, 'lineups': new_lu, 'at': now})
        out['scores'] = len(scores)
    return out


def settle_bets(finals, store, notify, now):
    res = {'matches': sorted(finals), 'bets': 0, 'closed': 0, 'partial': 0, 'conflicts': set()}
    for b in store.open_bets():
        mids = {l.get('gameId') for l in b['data'].get('legs', []) if l.get('sport') == 'soccer' and not l.get('result')}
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
    print('calcio:', json.dumps(out, default=str), flush=True)


if __name__ == '__main__':
    main()
