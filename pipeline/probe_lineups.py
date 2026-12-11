"""Prova temporanea: ESPN pubblica le formazioni prima del calcio d'inizio? (partite nelle prossime 3 ore)"""
import argparse, datetime as dt, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import run_nba as R
from soccer import parse as SP, leagues as L
ap = argparse.ArgumentParser(); ap.add_argument('--data'); ap.parse_args()
now = dt.datetime.now(dt.timezone.utc)
for lg in L.LEAGUES:
    for day in (now.date(), (now + dt.timedelta(days=1)).date()):
        sb = R.get(f'{SP.SITE}/{lg}/scoreboard?dates={day.strftime("%Y%m%d")}') or {}
        for ev in sb.get('events', []):
            t = dt.datetime.fromisoformat(ev['date'].replace('Z', '+00:00'))
            mins = (t - now).total_seconds() / 60
            if -10 <= mins <= 240 and ev['status']['type']['state'] == 'pre':
                sm = R.get(f'{SP.SITE}/{lg}/summary?event={ev["id"]}') or {}
                ro = sm.get('rosters') or []
                print(lg, ev['shortName'], f'tra {mins:.0f} min', [(r.get('formation'), sum(1 for p in r.get('roster') or [] if p.get('starter'))) for r in ro], flush=True)
