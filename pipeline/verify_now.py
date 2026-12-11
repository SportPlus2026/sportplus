"""Verifica subito, a fine partita (dal giro live, quando chiude almeno una partita).

Senza aspettare i lavori giornalieri aggiorna con gli stessi calcoli:
  - la verifica dei suggerimenti NBA (Verifica),
  - i consigliati del calcio verificati,
  - le schedine del giorno.
Legge da ESPN solo le partite finite che servono (niente modelli, niente archivi interi).
Gli archivi completi restano compito dei lavori giornalieri, che ritrovano gli stessi esiti.
"""
from __future__ import annotations
import argparse, datetime as dt, os, sys
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(__file__))
import run_nba as R
import run_soccer as RS
import run_slips as RSL
from sportplus import season as S, parse as P
from soccer import parse as SP

NY = ZoneInfo('America/New_York')
SOCCER_DUE_MIN = 105
LOOKBACK_DAYS = 4


def when(iso):
    return dt.datetime.fromisoformat(iso.replace('Z', '+00:00'))


class Finished:
    """Partite finite lette da ESPN quando servono (una volta sola)."""

    def __init__(self, get, now):
        self.get, self.now = get, now
        self.nba_boards, self.nba_games, self.soccer = {}, {}, {}

    def nba_completed(self, ny_date: str) -> set:
        if ny_date not in self.nba_boards:
            sb = self.get(f'{R.SITE}/scoreboard?dates={ny_date.replace("-", "")}') or {}
            self.nba_boards[ny_date] = {g['id'] for g in P.parse_scoreboard(sb) if g['completed']}
        return self.nba_boards[ny_date]

    def nba(self, gid: str, ny_date: str):
        if gid not in self.nba_games:
            g = None
            if gid in self.nba_completed(ny_date):
                sm = self.get(f'{R.SITE}/summary?event={gid}')
                g = S.compact_game(sm, gid, ny_date) if sm else None
            self.nba_games[gid] = g
        return self.nba_games[gid]

    def soccer_match(self, mid: str, league: str, start: str):
        if mid not in self.soccer:
            m = None
            if (self.now - when(start)).total_seconds() >= SOCCER_DUE_MIN * 60:
                sm = self.get(f'{SP.SITE}/{league}/summary?event={mid}')
                m = SP.compact_match(sm, league) if sm else None
                m = SP.clean(m) if m else None
            self.soccer[mid] = m
        return self.soccer[mid]

    # per le schedine del giorno (stessa interfaccia di run_slips.Results)
    def game(self, x):
        if x['sport'] == 'nba':
            return self.nba(x['matchId'], when(x['start']).astimezone(NY).date().isoformat())
        if x['sport'] == 'calcio':
            return self.soccer_match(x['matchId'], x['group'], x['start'])
        return None          # tennis: lo chiude il lavoro giornaliero


def recent(d: str, today: dt.date) -> bool:
    return (today - dt.date.fromisoformat(d)).days <= LOOKBACK_DAYS


def run(store, get, now, dry=False, publish=None):
    """Un giro di verifica. publish: funzioni di scrittura nel database (per i test)."""
    fin = Finished(get, now)
    today = now.astimezone(RSL.ROME).date()
    out = {}

    # NBA: suggerimenti ancora da verificare delle ultime giornate
    folder = os.path.join(store.root, 'nba', 'suggestions')
    extra = {}
    for fn in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        d = fn[:-5]
        if not recent(d, today):
            continue
        for p in (store.read('nba', 'suggestions', fn) or {}).get('picks', []):
            if 'result' not in p:
                g = fin.nba(p['gameId'], d)
                if g:
                    extra[p['gameId']] = g
    if extra:
        verif = R.verify_suggestions(store, [], extra)
        out['nba'] = len(extra)
        _pub(publish, dry, 'nba', publish_nba, verif)

    # calcio: consigliati delle partite finite
    picks = store.read('soccer', 'picks.json', default={}) or {}
    matches = {}
    for d, lst in picks.items():
        for p in lst:
            if not p.get('result') and p.get('league') and p.get('date'):
                m = fin.soccer_match(p['matchId'], p['league'], p['date'])
                if m:
                    matches[p['matchId']] = m
    if matches and RS.verify_picks(picks, matches):
        store.write(picks, 'soccer', 'picks.json')
        verif = RS.verification(picks)
        out['soccer'] = len(matches)
        _pub(publish, dry, 'soccer', publish_soccer, verif)

    # schedine del giorno
    daily = store.read('slips', 'daily.json', default={}) or {}
    before = {(d, i): s.get('result') for d, day in daily.items() for i, s in enumerate(day.get('slips', []))}
    legs_before = sum(1 for day in daily.values() for s in day.get('slips', []) for x in s['legs'] if x.get('result'))
    open_days = {d: day for d, day in daily.items() if recent(d, today)}
    RSL.settle(open_days, fin)
    legs_after = sum(1 for day in daily.values() for s in day.get('slips', []) for x in s['legs'] if x.get('result'))
    if legs_after != legs_before or any(s.get('result') != before.get((d, i)) for d, day in daily.items() for i, s in enumerate(day.get('slips', []))):
        store.write(daily, 'slips', 'daily.json')
        verif = RSL.verification(daily, today)
        out['slips'] = legs_after - legs_before
        _pub(publish, dry, 'slips', RSL.publish, daily, verif)
    return out


def _pub(publish, dry, key, real, *args):
    if publish is not None:
        if key in publish:
            publish[key](*args)
    elif not dry:
        real(*args)


def publish_nba(verif):
    R._db().collection('sports').document('nba').collection('meta').document('verification').set(verif)


def publish_soccer(verif):
    R._db().collection('sports').document('soccer').collection('meta').document('verification').set(verif)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    out = run(R.Store(a.data), R.get, dt.datetime.now(dt.timezone.utc), dry=a.dry_run)
    print('verifica immediata:', out or 'niente da aggiornare', flush=True)


if __name__ == '__main__':
    main()
