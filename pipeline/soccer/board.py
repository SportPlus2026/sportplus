"""Calcio: il tabellone di una partita (tutti i mercati) e i consigliati del giorno. Funzioni pure."""
from __future__ import annotations
import math

from . import model as SM, stats_model as ST, players_model as PM
from .parse import PCOLS

I = {c: k for k, c in enumerate(PCOLS)}
r4 = lambda x: None if x is None else round(x, 4)
dk = lambda k: k.replace('.', '_')    # nel database niente punti nei nomi dei campi: o2.5 → o2_5
GOAL_KEYS = ['1', 'X', '2', '1X', 'X2', '12', 'gg', 'o0.5', 'o1.5', 'o2.5', 'o3.5', 'o4.5', 'o5.5',
             'h_o0.5', 'h_o1.5', 'h_o2.5', 'a_o0.5', 'a_o1.5', 'a_o2.5']


def goal_board(fixture, ratings: SM.GoalRatings):
    """Gol: dalle quote di riferimento (senza margine) se ci sono, altrimenti dal modello."""
    o = fixture.get('odds') or {}
    nv = SM.no_vig3(o.get('home'), o.get('draw'), o.get('away'))
    if nv:
        po = SM.no_vig2(o.get('over'), o.get('under')) if o.get('totalLine') in (0.5, 1.5, 2.5, 3.5, 4.5) else None
        lh, la = SM.implied_goals(*nv, p_over=po, line=o.get('totalLine') or 2.5)
        src = 'mercato'
    else:
        lh, la = ratings.expected(fixture['home']['id'], fixture['away']['id'], fixture.get('neutral'))
        src = 'modello'
    ft = SM.markets(SM.score_matrix(lh, la, ratings.P['rho'], 10))
    s = ratings.ht_share
    ht = SM.markets(SM.score_matrix(lh * s, la * s, ratings.P['rho'] * 0.5, 8))
    out = {'src': src, 'lh': r4(lh), 'la': r4(la), 'htShare': r4(s),
           'ft': {dk(k): r4(ft[k]) for k in GOAL_KEYS}, 'ht': {dk(k): r4(ht[k]) for k in ('1', 'X', '2', 'o0.5', 'o1.5', 'o2.5', 'gg')}}
    if nv:
        # i tre esiti come li prezza il mercato (la tabella dei risultati li riproduce quasi uguali)
        out['ft']['1'], out['ft']['X'], out['ft']['2'] = (r4(x) for x in nv)
        out['ft']['1X'], out['ft']['X2'], out['ft']['12'] = r4(nv[0] + nv[1]), r4(nv[1] + nv[2]), r4(nv[0] + nv[2])
        if po is not None:
            out['ft'][dk(f"o{o['totalLine']}")] = r4(po)
        out['odds'] = {k: o.get(k) for k in ('home', 'draw', 'away', 'totalLine', 'over', 'under', 'book')}
    return out


def stats_board(fixture, sr: ST.StatRatings):
    out = {}
    for s in ST.STATS:
        if s not in sr.lg:
            continue
        h, a = sr.expected(s, fixture['home']['id'], fixture['away']['id'])
        out[s] = {'home': r4(h), 'away': r4(a), 'k': sr.P['k_total'][s], 'kTeam': sr.P['k_team'][s]}
    return out


def probable_lineup(team_id, recent_matches, n_last=5):
    """Probabili titolari: chi è partito titolare in almeno 3 delle ultime 5 partite della squadra (ordine: più titolarità)."""
    ms = [m for m in recent_matches if team_id in (m['home']['id'], m['away']['id'])][-n_last:]
    starts, names = {}, {}
    for m in ms:
        side = 'home' if m['home']['id'] == team_id else 'away'
        for p in m.get('players') or []:
            if p[I['side']] == side:
                names[p[I['id']]] = (p[I['name']], p[I['pos']])
                if p[I['start']]:
                    starts[p[I['id']]] = starts.get(p[I['id']], 0) + 1
    need = min(3, len(ms))
    keep = sorted([pid for pid, k in starts.items() if k >= need], key=lambda pid: -starts[pid])
    return [(pid, names[pid][0], names[pid][1], starts[pid], len(ms)) for pid in keep]


def player_row(pid, name, pos, st, of, rates: PM.PlayerRates):
    """Riga di un giocatore (valori attesi e probabilità se parte titolare), None se non ha minuti in archivio."""
    x = rates.p.get(pid) or {}
    if x.get('min', 0) <= 0:
        return None
    exp = {s: r4(rates.expected(pid, s)) for s in PM.PSTATS}
    # probabilità già calibrate per le linee più giocate (le altre l'app le calcola dal valore atteso)
    pc = {k.replace('>=', '_'): r4(PM.calibrated(k, PM.p_at_least(exp[k.split('>=')[0]], int(k.split('>=')[1])))) for k in PM.CALIBRATION}
    return {'id': pid, 'name': name, 'pos': pos, 'role': x.get('role') or PM.role(pos), 'starts': f'{st}/{of}',
            'mins': round(rates.expected_minutes(pid)), 'exp': exp, 'p': pc}


def players_board(fixture, rates: PM.PlayerRates, recent_matches):
    out = {}
    for side in ('home', 'away'):
        rows = [player_row(pid, name, pos, st, of, rates) for pid, name, pos, st, of in probable_lineup(fixture[side]['id'], recent_matches)]
        out[side] = [r for r in rows if r]
    return out


def other_starters(team_id, recent_matches, lineup_ids, have_ids, rates: PM.PlayerRates, n_last=5):
    """Titolari dell'ultima formazione che non sono tra i probabili titolari (meno di 3 partenze dalle ultime 5:
    rientri, rotazioni, nuovi arrivi). Solo per le statistiche e le giocate a mano: non entrano nei consigliati."""
    ms = [m for m in recent_matches if team_id in (m['home']['id'], m['away']['id'])][-n_last:]
    starts, names = {}, {}
    for m in ms:
        side = 'home' if m['home']['id'] == team_id else 'away'
        for p in m.get('players') or []:
            if p[I['side']] == side:
                names[p[I['id']]] = (p[I['name']], p[I['pos']])
                starts[p[I['id']]] = starts.get(p[I['id']], 0) + (1 if p[I['start']] else 0)
    out = []
    for pid in lineup_ids:
        if pid in have_ids or pid not in names:
            continue
        r = player_row(pid, names[pid][0], names[pid][1], starts.get(pid, 0), len(ms), rates)
        if r and r['role'] != 'POR':
            out.append(dict(r, other=True))
    return out


# ── Consigliati del giorno ───────────────────────────────────
# Solo mercati dove il calcolo ha superato la verifica e nella fascia di probabilità ben calibrata.
PICK_BAND = (0.62, 0.86)


def candidate_picks(fixture, board):
    """Selezioni candidate di una partita: (probabilità, descrizione...)."""
    c = []
    g = board['goals']
    if g['src'] == 'modello':   # con le quote il modello non aggiunge nulla: niente consigli sui gol
        for k, label in (('1X', '1X'), ('X2', 'X2'), ('o1_5', 'Over 1,5'), ('gg', 'Gol')):
            c.append((g['ft'][k], 'goals', k, 'yes', None, label))
        c.append((1 - g['ft']['o3_5'], 'goals', 'o3_5', 'no', None, 'Under 3,5'))
        c.append((1 - g['ft']['gg'], 'goals', 'gg', 'no', None, 'No Gol'))
    for s in ('yc', 'sh', 'sot', 'fo'):     # angoli esclusi: vantaggio troppo piccolo
        st = board['stats'].get(s)
        if not st:
            continue
        mu = st['home'] + st['away']
        L = math.floor(mu) + 0.5
        for line in (L - 1, L + 1):
            if line <= 0:
                continue
            p = ST.p_over(mu, line, st['k'])[0]
            c.append((p, 'stat', s, 'over', line, f'{ST.STATS[s]} partita Over {fmt(line)}'))
            c.append((1 - p, 'stat', s, 'under', line, f'{ST.STATS[s]} partita Under {fmt(line)}'))
    for side in ('home', 'away'):
        for pl in board['players'].get(side, []):
            if pl.get('role') == 'POR':
                continue
            for s, n, label in (('sot', 1, 'almeno 1 tiro in porta'), ('sh', 2, 'almeno 2 tiri'), ('fo', 1, 'almeno 1 fallo'), ('sh', 1, 'almeno 1 tiro')):
                p = PM.calibrated(f'{s}>={n}', PM.p_at_least(pl['exp'][s], n))
                c.append((p, 'player', s, 'over', n, f"{pl['name']} {label}", pl['id']))
    return c


def fmt(x):
    return ('%g' % x).replace('.', ',')


def day_picks(fixtures_boards, max_picks=12, per_match=2, per_type=4):
    """I consigliati: probabilità (calibrata) nella fascia affidabile, al massimo 2 per partita,
    1 per giocatore e 4 dello stesso tipo (così non sono tutti "almeno 1 fallo")."""
    cands = []
    for fx, b in fixtures_boards:
        for c in candidate_picks(fx, b):
            if PICK_BAND[0] <= c[0] <= PICK_BAND[1]:
                cands.append((fx, c))
    cands.sort(key=lambda t: -t[1][0])
    out, per, players, types = [], {}, set(), {}
    for fx, c in cands:
        typ = (c[1], c[2], c[4] if c[1] == 'player' else None)
        if per.get(fx['id'], 0) >= per_match or types.get(typ, 0) >= per_type:
            continue
        if c[1] == 'player' and c[6] in players:
            continue
        p = c[0]
        out.append({'matchId': fx['id'], 'league': fx['league'], 'date': fx['date'], 'home': fx['home']['name'], 'away': fx['away']['name'],
                    'kind': c[1], 'key': c[2], 'side': c[3], 'line': c[4], 'label': c[5], 'playerId': c[6] if c[1] == 'player' else None,
                    'p': r4(p), 'minOdds': math.floor(100 / p + 0.5) / 100})
        per[fx['id']] = per.get(fx['id'], 0) + 1
        types[typ] = types.get(typ, 0) + 1
        if c[1] == 'player':
            players.add(c[6])
        if len(out) >= max_picks:
            break
    return out


# ── Selezioni per le schedine ───────────────────────────────
MARKET_BAND = (0.50, 0.90)    # esito e Over/Under del mercato: probabilità del mercato senza margine
POOL_PER_MATCH = 3


def slip_pool(fx, b, league_name):
    """Selezioni di una partita utilizzabili nelle schedine: le candidate verificate (come i consigliati, angoli esclusi)
    e, dove c'è il mercato, esito e Over/Under con la quota di riferimento (DraftKings). Al massimo 3 per partita, di tipo diverso."""
    H, A = fx['home'].get('short') or fx['home']['name'], fx['away'].get('short') or fx['away']['name']
    out = []
    g = b['goals']
    o = g.get('odds') or {}
    if g['src'] == 'mercato':
        for key, odds, label in (('1', o.get('home'), f'{H} vince'), ('X', o.get('draw'), 'Pareggio'), ('2', o.get('away'), f'{A} vince')):
            out.append((g['ft'][key], 'goals', key, 'yes', None, label, None, odds))
        tl = o.get('totalLine')
        k = dk(f'o{tl}') if tl is not None else None
        if k and k in g['ft']:
            out.append((g['ft'][k], 'goals', k, 'yes', None, f'Over {fmt(tl)}', None, o.get('over')))
            out.append((1 - g['ft'][k], 'goals', k, 'no', None, f'Under {fmt(tl)}', None, o.get('under')))
    out = [c for c in out if MARKET_BAND[0] <= c[0] <= MARKET_BAND[1]]
    for c in candidate_picks(fx, b):            # modello: solo nella fascia verificata dei consigliati
        if PICK_BAND[0] <= c[0] <= PICK_BAND[1]:
            out.append((*c[:6], c[6] if len(c) > 6 else None, None))
    out.sort(key=lambda c: -c[0])
    chosen, kinds, players, n_model, n_odds = [], set(), set(), 0, 0
    for c in out:
        typ = (c[1], c[2] if c[1] != 'goals' else 'esito' if c[2] in ('1', 'X', '2', '1X', 'X2', '12') else 'gol')
        if typ in kinds or (c[6] and c[6] in players):
            continue
        # fino a 3 selezioni del modello e, in più, fino a 2 con la quota reale (per la schedina "Con quote reali")
        if c[7]:
            if n_odds >= 2:
                continue
            n_odds += 1
        else:
            if n_model >= POOL_PER_MATCH:
                continue
            n_model += 1
        kinds.add(typ)
        if c[6]:
            players.add(c[6])
        p = c[0]
        chosen.append({'sport': 'calcio', 'group': fx['league'], 'groupName': league_name, 'matchId': fx['id'], 'start': fx['date'],
                       'match': f'{H} – {A}', 'label': c[5], 'p': r4(p), 'odds': c[7], 'book': (o.get('book') or 'DraftKings') if c[7] else None,
                       'leg': {'sport': 'soccer', 'gameId': fx['id'], 'kind': c[1], 'key': c[2], 'side': c[3], 'line': c[4],
                               'scope': 'total' if c[1] == 'stat' else None, 'playerId': c[6], 'label': c[5], 'gameLabel': f'{H} – {A}'}})
    return chosen
