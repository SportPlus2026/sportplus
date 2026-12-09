"""Risultati di riferimento (codice Python già verificato) per i test di parità del live."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from sportplus import parse as P, season as S, bets as BT, notify as NT
F = os.path.join(os.path.dirname(__file__), 'fixtures', 'live')
load = lambda n: json.load(open(os.path.join(F, n)))
summary = load('summary_final.json')
g = S.compact_game(summary, summary['header']['id'], '2026-12-07')
players = [{k: p[k] for k in ('id', 'team', 'min', 'q1pts', 'q1reb', 'q1ast', 'pts', 'reb', 'ast', 'stl', 'blk', 'fga', 'fgm', 'tpa', 'tpm', 'fta', 'ftm', 'oreb', 'tov')} for p in g['players']]
bets = json.load(sys.stdin)
games = {summary['header']['id']: {'players': g['players']}}
settled = []
for b in bets:
    upd = BT.settle_bet(b, games)
    settled.append({'upd': upd, 'msg': NT.bet_message({**b, '_id': b.get('_id', '')}, upd) if upd and upd.get('status') else None})
print(json.dumps({
    'props': P.parse_propbets(load('propbets.json')['items']),
    'injuries': {k: v['status'] for k, v in P.parse_injuries(load('injuries.json')).items()},
    'players': players, 'gameId': summary['header']['id'], 'settled': settled,
}))
