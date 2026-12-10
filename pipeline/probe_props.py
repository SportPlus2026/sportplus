"""Prova temporanea: le linee dei giocatori restano disponibili per le partite passate?"""
import json, sys, os
sys.path.insert(0, os.path.dirname(__file__))
import run_nba as R
for eid in ('401909088', '401909300', '401937000', '401705000', '401585000'):
    items = []
    for page in range(1, 4):
        d = R.get(f'{R.CORE}/events/{eid}/competitions/{eid}/odds/100/propBets?limit=1000&page={page}')
        if not d:
            break
        items += d.get('items', [])
        if page >= (d.get('pageCount') or 1):
            break
    lines = R.P.parse_propbets(items) if items else {}
    k = next(iter(lines), None)
    print(eid, 'voci', len(items), 'giocatori', len(lines), 'esempio', k, json.dumps(lines.get(k))[:300] if k else '')
