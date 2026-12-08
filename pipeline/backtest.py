"""Test sul passato del modello di probabilità.

Per ogni giocatore e partita della stagione, usa SOLO le partite precedenti per
calcolare proiezione e probabilità dell'Over su una linea al mezzo punto vicino
alla sua mediana recente (come fanno i bookmaker), poi controlla com'è andata.
Confronta varianti del modello e riporta: probabilità media prevista contro
frequenza reale, punteggio di Brier (più basso = meglio) e calibrazione per fasce.

Uso: python pipeline/backtest.py ARCHIVIO_DIR"""
from __future__ import annotations
import json, math, os, statistics, sys
sys.path.insert(0, os.path.dirname(__file__))
from sportplus import model as M

MARKETS = ['pts', 'reb', 'ast', 'pra', 'tpm', 'stl', 'blk', 'q1pts']

def load(folder):
    games = []
    for fn in os.listdir(folder):
        with open(os.path.join(folder, fn)) as f:
            games.append(json.load(f))
    return sorted(games, key=lambda g: g['date'])

def histories(games):
    """Partite di ogni giocatore in ordine cronologico, con casa/trasferta."""
    h = {}
    for g in games:
        teams = list(g['teams'])
        for p in g['players']:
            row = dict(p)
            row['date'] = g['date']
            # in archivio non c'è casa/trasferta: non serve per questo test (venue = tutte)
            h.setdefault(p['id'], []).append(row)
    return h

def median_line(vals):
    med = statistics.median(vals)
    return max(0.5, math.floor(med) + 0.5) if med - math.floor(med) >= 0.5 else max(0.5, math.floor(med) - 0.5 + 1 - 1 + 0.5)

def nearest_half_to_median(vals):
    med = statistics.median(vals)
    # mezzo punto più vicino alla mediana (le linee dei bookmaker stanno lì)
    cand = [math.floor(med) - 0.5, math.floor(med) + 0.5]
    return max(0.5, min(cand, key=lambda c: abs(c - med)))

def run(folder, min_hist=10):
    games = load(folder)
    hist = histories(games)
    variants = {
        'specifica (normale sulla media)': lambda past, line, pr: M.p_over_model(past, line, pr['projection'], pr['base'], pr['sd']),
        'normale sulla mediana': lambda past, line, pr: M.p_over_model(past, line, pr['projection'] * _med_ratio(past), pr['base'] * _med_ratio(past), pr['sd']),
        'solo conteggio ultime 20': lambda past, line, pr: M.hit_rate(past, line, 20),
    }
    res = {v: [] for v in variants}
    for pid, rows in hist.items():
        for i in range(min_hist, len(rows)):
            past_rows = list(reversed(rows[:i]))  # dalla più recente
            today = rows[i]
            for mk in MARKETS:
                past = M.series(past_rows, mk)
                if len(past) < min_hist:
                    continue
                actual = M.market_value(M.add_derived(today), mk)
                if actual is None:
                    continue
                line = nearest_half_to_median(past[:20])
                pr = M.project(past_rows, mk)
                for v, fn in variants.items():
                    p = fn(past, line, pr)
                    if p is not None:
                        res[v].append((mk, p, 1.0 if actual > line else 0.0))
    for v, rs in res.items():
        if not rs:
            continue
        mp = statistics.mean(p for _, p, _ in rs); fr = statistics.mean(o for _, _, o in rs)
        brier = statistics.mean((p - o) ** 2 for _, p, o in rs)
        print(f'\n== {v}: {len(rs)} casi | previsto {mp:.3f} | reale {fr:.3f} | Brier {brier:.4f}')
        for lo in (0.3, 0.4, 0.5, 0.6, 0.7):
            b = [(p, o) for _, p, o in rs if lo <= p < lo + 0.1]
            if len(b) > 50:
                print(f'   fascia {lo:.1f}-{lo + 0.1:.1f}: {len(b):5d} casi, previsto {statistics.mean(p for p, _ in b):.3f}, reale {statistics.mean(o for _, o in b):.3f}')
        for mk in MARKETS:
            b = [(p, o) for m, p, o in rs if m == mk]
            if b:
                print(f'   {mk:6s}: previsto {statistics.mean(p for p, _ in b):.3f} reale {statistics.mean(o for _, o in b):.3f}')

def _med_ratio(past):
    m = statistics.mean(past[:20]); md = statistics.median(past[:20])
    return md / m if m else 1.0

if __name__ == '__main__':
    run(sys.argv[1])
