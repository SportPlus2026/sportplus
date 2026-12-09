"""Verifica dei consigliati del tennis: regola applicata giorno per giorno alle partite passate
(Elo aggiornato solo con le partite precedenti), esito reale contro probabilità prevista."""
import argparse, collections, datetime as dt, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from zoneinfo import ZoneInfo
from tennis import model as TM, board as TB, settle as TS, parse as TP
from tennis.backtest import load

ROME = ZoneInfo('Europe/Rome')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--test-from', default='2024-07-01')
    a = ap.parse_args()
    ms = load(a.data)
    elo = TM.Elo()
    days = collections.defaultdict(list)
    for m in ms:
        ka, kb = m['g'] + m['a']['id'], m['g'] + m['b']['id']
        if m['d'] >= a.test_from:
            p3 = elo.prob(ka, kb, m['surf'])
            b = TB.match_board(p3, m['g'], m['surf'], m['bo'])
            day = dt.datetime.fromisoformat(m['d'].replace('Z', '+00:00')).astimezone(ROME).date().isoformat()
            days[day].append((m, b, elo.played(ka), elo.played(kb)))
        ga, gb = sum(x[0] for x in m['s']), sum(x[1] for x in m['s'])
        elo.update(ka, kb, m['surf'], m['w'] == 1, ga / (ga + gb))
    res = collections.defaultdict(lambda: [0, 0, 0.0])
    tot = [0, 0, 0.0]
    byband = collections.defaultdict(lambda: [0, 0, 0.0])
    m_by = {m['id']: m for m in ms}
    for d, items in days.items():
        fxs = [({**m, 'a': m['a'], 'b': m['b']}, b, na, nb) for m, b, na, nb in items]
        for p in TB.day_picks(fxs):
            r, _ = TS.settle({**p, 'sport': 'tennis'}, m_by[p['matchId']])
            if r not in ('won', 'lost'):
                continue
            for acc in (res[p['kind']], tot, byband[f"{int(p['p'] * 20) / 20:.2f}"]):
                acc[0] += 1; acc[1] += r == 'won'; acc[2] += p['p']
    show = lambda k, v: print(f'  {k:10s} {v[0]:5d} consigliati  riusciti {v[1] / v[0]:.3f}  previsto {v[2] / v[0]:.3f}')
    print(f'giorni {len(days)}')
    show('TOTALE', tot)
    for k, v in sorted(res.items()):
        show(k, v)
    for k, v in sorted(byband.items()):
        show('p ' + k, v)


if __name__ == '__main__':
    main()
