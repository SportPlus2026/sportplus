"""Calcio: medie di squadre e giocatori, ultima formazione, le 3 giocate della partita. Funzioni pure.

Tutto viene dall'archivio delle partite finite (statistiche ESPN): nessuna stima, solo quello che è successo.
"""
from __future__ import annotations
import datetime as dt

from .parse import PCOLS

I = {c: k for k, c in enumerate(PCOLS)}
TEAM_KEYS = ('g', 'sh', 'sot', 'cor', 'fo', 'yc')      # gol, tiri, tiri in porta, angoli, falli, gialli
PLAYER_KEYS = ('sh', 'sot', 'fo', 'fs', 'yc', 'g')
r2 = lambda x: None if x is None else round(x, 2)


def _days(a_iso, b_iso):
    a = dt.datetime.fromisoformat(a_iso.replace('Z', '+00:00'))
    b = dt.datetime.fromisoformat(b_iso.replace('Z', '+00:00'))
    return (b - a).total_seconds() / 86400


def _team_line(m, side):
    """Quello che la squadra ha fatto e concesso in una partita (None se le statistiche mancano)."""
    st = m.get('stats')
    if not st:
        return None
    o = 'away' if side == 'home' else 'home'
    k = 0 if side == 'home' else 1
    mine, theirs = dict(st[side]), dict(st[o])
    mine['g'], theirs['g'] = m['score'][k], m['score'][1 - k]
    return mine, theirs


def _avg(lines, keys):
    out = {}
    for key in keys:
        vals = [x[key] for x in lines if x.get(key) is not None]
        out[key] = r2(sum(vals) / len(vals)) if vals else None
    return out


def team_profile(team_id, matches, now_iso, n=10, max_days=400):
    """Medie delle ultime n partite (tutte le competizioni): fatte ('for') e concesse ('against'),
    in totale, in casa e in trasferta. matches: archivio ordinato per data."""
    rows = {'all': [], 'home': [], 'away': []}
    for m in reversed(matches):
        if _days(m['date'], now_iso) > max_days or (m['date'] > now_iso):
            continue
        side = 'home' if m['home']['id'] == team_id else 'away' if m['away']['id'] == team_id else None
        if not side:
            continue
        ln = _team_line(m, side)
        if not ln:
            continue
        opp = m['away' if side == 'home' else 'home']
        item = (m, side, opp, ln)
        if len(rows['all']) < n:
            rows['all'].append(item)
        if not m.get('neutral') and len(rows[side]) < n:
            rows[side].append(item)
        if all(len(v) >= n for v in rows.values()):
            break
    out = {}
    for k, items in rows.items():
        out[k] = {'n': len(items), 'for': _avg([x[3][0] for x in items], TEAM_KEYS), 'against': _avg([x[3][1] for x in items], TEAM_KEYS)}
    out['last'] = [[x[0]['date'][:10], x[2].get('abbr') or (x[2].get('name') or '')[:3].upper(), 1 if x[1] == 'home' else 0,
                    x[3][0].get('g'), x[3][1].get('g'), x[3][0].get('sh'), x[3][1].get('sh'), x[3][0].get('cor'), x[3][1].get('cor'),
                    x[3][0].get('fo'), x[3][1].get('fo'), x[2].get('name') or ''] for x in rows['all'][:5]]
    return out


def league_average(matches, now_iso, max_days=365):
    """Media per squadra per partita nel campionato (per dire se una squadra fa/concede più o meno del solito)."""
    lines = []
    for m in matches:
        if _days(m['date'], now_iso) > max_days or m['date'] > now_iso:
            continue
        for side in ('home', 'away'):
            ln = _team_line(m, side)
            if ln:
                lines.append(ln[0])
    return dict(_avg(lines, TEAM_KEYS), n=len(lines) // 2)


def player_index(matches, pids):
    """{giocatore: [(partita, riga)...]} in ordine di data, solo per i giocatori che servono (una passata sola)."""
    want, out = set(pids), {}
    for m in matches:
        for p in m.get('players') or []:
            if p[I['id']] in want:
                out.setdefault(p[I['id']], []).append((m, p))
    return out


def player_form(apps, now_iso, n=10, max_days=400, opp_id=None):
    """Medie del giocatore nelle ultime n presenze (tiri, tiri in porta, falli fatti e subiti...), anche ogni 90 minuti,
    in casa e in trasferta (ultime n per parte) e le ultime 5 partite. Con opp_id anche il testa a testa ('h2h'):
    le sue partite contro quella squadra in tutte le stagioni dell'archivio (ultime n), con le righe partita per partita."""
    recent = [(m, p) for m, p in apps if _days(m['date'], now_iso) <= max_days and m['date'] <= now_iso
              and (p[I['min_out']] or 0) - (p[I['min_in']] or 0) > 0 and (p[I['sh']] is not None or p[I['fo']] is not None)]
    recent.reverse()

    def block(items):
        if not items:
            return {'n': 0}
        mins = sum((p[I['min_out']] or 0) - (p[I['min_in']] or 0) for _, p in items)
        out = {'n': len(items), 'min': r2(mins / len(items)), 'starts': sum(1 for _, p in items if p[I['start']])}
        for k in PLAYER_KEYS:
            vals = [p[I[k]] or 0 for _, p in items]
            out[k] = r2(sum(vals) / len(items))
            out[k + '90'] = r2(sum(vals) / mins * 90) if mins >= 90 else None
        return out

    side_of = lambda p: p[I['side']]
    opp_of = lambda m, p: m['away' if side_of(p) == 'home' else 'home']
    home = [x for x in recent if side_of(x[1]) == 'home' and not x[0].get('neutral')][:n]
    away = [x for x in recent if side_of(x[1]) == 'away' and not x[0].get('neutral')][:n]

    def rows(items):
        out = []
        for m, p in items:
            opp = opp_of(m, p)
            out.append([m['date'][:10], opp.get('abbr') or (opp.get('name') or '')[:3].upper(), 1 if side_of(p) == 'home' else 0,
                        (p[I['min_out']] or 0) - (p[I['min_in']] or 0), p[I['sh']] or 0, p[I['sot']] or 0, p[I['fo']] or 0, p[I['fs']] or 0, p[I['g']] or 0,
                        opp.get('name') or ''])
        return out
    out = {'all': block(recent[:n]), 'home': block(home), 'away': block(away), 'last': rows(recent[:5])}
    if opp_id:
        h2h = [(m, p) for m, p in apps if m['date'] <= now_iso and opp_of(m, p).get('id') == opp_id
               and (p[I['min_out']] or 0) - (p[I['min_in']] or 0) > 0 and (p[I['sh']] is not None or p[I['fo']] is not None)]
        h2h.reverse()
        out['h2h'] = dict(block(h2h[:n]), last=rows(h2h[:n]))
    return out


def last_lineup(team_id, matches):
    """Formazione titolare dell'ultima partita della squadra di cui ESPN ha dato lo schieramento.
    Restituisce (partita, lato) o (None, None)."""
    for m in reversed(matches):
        side = 'home' if m['home']['id'] == team_id else 'away' if m['away']['id'] == team_id else None
        if side:
            return m, side
    return None, None


def lineup_view(m, side, photos=None):
    """Schieramento pronto per il campetto: modulo, data, avversario, 11 titolari {id, n(ome), pos, no(maglia), ph(foto)}."""
    lu = (m.get('lu') or {}).get(side)
    if not lu or not lu.get('xi'):
        return None
    names = {p[I['id']]: p[I['name']] for p in m.get('players') or []}
    opp = m['away' if side == 'home' else 'home']
    xi = []
    for pid, pos, no, place in lu['xi']:
        x = {'id': pid, 'n': names.get(pid) or '', 'pos': pos, 'no': no, 'fp': place}
        if photos and pid in photos:
            x['ph'] = photos[pid]
        xi.append(x)
    return {'f': lu.get('f'), 'date': m['date'][:10], 'opp': opp.get('name'), 'home': side == 'home', 'xi': xi}


# ── Le 3 giocate della partita ───────────────────────────────
TOP_BAND = (0.58, 0.90)


def top_picks(candidates, k=3):
    """Le k selezioni più probabili della partita su tiri, falli, cartellini e giocatori (stessi calcoli verificati dei consigliati),
    di tipo diverso e al massimo una per giocatore. candidates: come board.candidate_picks."""
    cs = sorted([c for c in candidates if TOP_BAND[0] <= c[0] <= TOP_BAND[1]], key=lambda c: -c[0])
    out, kinds, players = [], set(), set()
    for c in cs:
        typ = (c[1], c[2]) if c[1] != 'goals' else ('goals', 'esito' if c[2] in ('1X', 'X2', '12') else 'gol')
        pid = c[6] if len(c) > 6 else None
        if typ in kinds or (pid and pid in players):
            continue
        kinds.add(typ)
        if pid:
            players.add(pid)
        out.append({'p': round(c[0], 4), 'kind': c[1], 'key': c[2], 'side': c[3], 'line': c[4], 'label': c[5], 'playerId': pid,
                    'minOdds': int(100 / c[0] + 0.5) / 100})
        if len(out) >= k:
            break
    return out
