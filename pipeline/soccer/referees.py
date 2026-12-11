"""Calcio: arbitro della partita e sue medie (falli, gialli, rossi).

ESPN non pubblica gli arbitri. Le designazioni vengono da football-data.org (piano gratuito, chiave personale
nel segreto FOOTBALL_DATA_KEY): per ogni partita delle 12 competizioni del piano gratuito c'è l'arbitro.
Le medie dell'arbitro si calcolano sulle partite che ha diretto, con falli e cartellini del nostro archivio ESPN.
Le partite delle due fonti si abbinano per competizione, giorno e nomi delle squadre.
"""
from __future__ import annotations
import datetime as dt
import difflib
import re
import unicodedata

API = 'https://api.football-data.org/v4'
# competizione ESPN → codice football-data (piano gratuito)
COMPS = {'ita.1': 'SA', 'eng.1': 'PL', 'esp.1': 'PD', 'ger.1': 'BL1', 'fra.1': 'FL1', 'ned.1': 'DED', 'por.1': 'PPL',
         'eng.2': 'ELC', 'uefa.champions': 'CL', 'bra.1': 'BSA', 'fifa.world': 'WC', 'uefa.euro': 'EC'}
NOISE = {'fc', 'cf', 'ac', 'as', 'ss', 'sc', 'afc', 'ssc', 'us', 'acf', 'calcio', 'club', 'de', 'cd', 'ud', 'rc', 'rcd', 'sd', 'ca',
         'sv', 'vfb', 'vfl', 'tsg', 'fsv', 'bv', '1', 'osc', 'ogc', 'losc', 'sl', 'fk', 'sk', 'bk',
         'and', 'the', 'balompie', 'futbol', 'football', 'clube', 'sad', 'ec', 'se', 'fbc'}


def norm(name: str | None) -> str:
    s = unicodedata.normalize('NFD', str(name or '')).encode('ascii', 'ignore').decode().lower()
    toks = [t for t in re.split(r'[^a-z0-9]+', s) if t and t not in NOISE]
    return ' '.join(toks)


def sim(a: dict, b: dict) -> float:
    """Somiglianza tra due squadre (nomi delle due fonti): la migliore tra nome lungo, corto e sigla."""
    if a.get('abbr') and b.get('tla') and a['abbr'].upper() == b['tla'].upper():
        return 1.0
    best = 0.0
    for x in (a.get('name'), a.get('short')):
        for y in (b.get('name'), b.get('shortName')):
            nx, ny = norm(x), norm(y)
            if not nx or not ny:
                continue
            r = difflib.SequenceMatcher(None, nx, ny).ratio()
            tx, ty = set(nx.split()), set(ny.split())
            if tx <= ty or ty <= tx:          # parole intere: "psv" in "psv eindhoven" sì, "milan" in "internazionale milano" no
                r = max(r, 0.9)
            best = max(best, r)
    return best


def _t(iso):
    return dt.datetime.fromisoformat(iso.replace('Z', '+00:00'))


def match_fd(espn: dict, fd_matches: list[dict], max_hours=3, min_sim=0.75):
    """La partita football-data che corrisponde a quella ESPN (stesso orario ±3 ore e tutte e due le squadre simili), o None."""
    t = _t(espn['date'])
    best, score = None, 0.0
    for f in fd_matches:
        if abs((_t(f['utcDate']) - t).total_seconds()) > max_hours * 3600:
            continue
        sh, sa = sim(espn['home'], f.get('homeTeam') or {}), sim(espn['away'], f.get('awayTeam') or {})
        if min(sh, sa) < min_sim:
            continue
        if sh + sa > score:
            best, score = f, sh + sa
    return best


def referee_of(fd_match: dict | None):
    for r in (fd_match or {}).get('referees') or []:
        if r.get('type') == 'REFEREE' and r.get('name'):
            return {'id': r.get('id'), 'name': r['name'], 'nat': r.get('nationality')}
    return None


def referee_stats(archive_by_lg: dict, fd_by_lg: dict) -> dict:
    """{id arbitro: {'name', 'n', 'fo', 'yc', 'rc', 'lg': {competizione: n}}} dalle partite finite abbinate all'archivio ESPN.
    fo/yc/rc: somme delle due squadre (falli, gialli, rossi a partita)."""
    acc = {}
    for lg, fds in fd_by_lg.items():
        done = [f for f in fds if f.get('status') == 'FINISHED' and referee_of(f)]
        if not done:
            continue
        by_day = {}
        for m in archive_by_lg.get(lg, []):
            by_day.setdefault(m['date'][:10], []).append(m)
        for f in done:
            d = _t(f['utcDate']).date()
            cands = [m for k in (d - dt.timedelta(days=1), d, d + dt.timedelta(days=1)) for m in by_day.get(k.isoformat(), [])]
            m = match_fd_reverse(f, cands)
            if not m or not m.get('stats'):
                continue
            st = m['stats']
            if any(st[s].get(k) is None for s in ('home', 'away') for k in ('fo', 'yc')):
                continue
            ref = referee_of(f)
            x = acc.setdefault(str(ref['id']), {'name': ref['name'], 'n': 0, 'fo': 0.0, 'yc': 0.0, 'rc': 0.0, 'lg': {}})
            x['n'] += 1
            x['fo'] += st['home']['fo'] + st['away']['fo']
            x['yc'] += st['home']['yc'] + st['away']['yc']
            x['rc'] += (st['home'].get('rc') or 0) + (st['away'].get('rc') or 0)
            x['lg'][lg] = x['lg'].get(lg, 0) + 1
    for x in acc.values():
        for k in ('fo', 'yc', 'rc'):
            x[k] = round(x[k] / x['n'], 2)
    return acc


def match_fd_reverse(f: dict, espn_matches: list[dict]):
    """Partita ESPN dell'archivio che corrisponde a una partita football-data."""
    best, score = None, 0.0
    for m in espn_matches:
        if abs((_t(f['utcDate']) - _t(m['date'])).total_seconds()) > 3 * 3600:
            continue
        sh, sa = sim(m['home'], f.get('homeTeam') or {}), sim(m['away'], f.get('awayTeam') or {})
        if min(sh, sa) >= 0.75 and sh + sa > score:
            best, score = m, sh + sa
    return best


def league_ref_average(archive: list[dict], now_iso: str, days=365):
    """Media del campionato a partita (falli, gialli, rossi), per il confronto con l'arbitro."""
    now = _t(now_iso)
    rows = [m['stats'] for m in archive if m.get('stats') and (now - _t(m['date'])).days <= days
            and all(m['stats'][s].get(k) is not None for s in ('home', 'away') for k in ('fo', 'yc'))]
    if not rows:
        return None
    n = len(rows)
    return {'n': n, 'fo': round(sum(r['home']['fo'] + r['away']['fo'] for r in rows) / n, 2),
            'yc': round(sum(r['home']['yc'] + r['away']['yc'] for r in rows) / n, 2),
            'rc': round(sum((r['home'].get('rc') or 0) + (r['away'].get('rc') or 0) for r in rows) / n, 2)}


def referee_view(fixture: dict, fd_matches: list[dict], stats: dict, league_avg: dict | None):
    """Quello che l'app mostra: arbitro designato e sue medie, oppure None se non ancora designato o competizione non coperta."""
    f = match_fd(fixture, fd_matches)
    ref = referee_of(f)
    if not ref:
        return None
    s = stats.get(str(ref['id'])) or {}
    return {'name': ref['name'], 'nat': ref.get('nat'), 'n': s.get('n', 0), 'fo': s.get('fo'), 'yc': s.get('yc'), 'rc': s.get('rc'),
            'lgAvg': league_avg}


def league_referees(stats: dict, league: str, min_n=3) -> list[dict]:
    """Arbitri che hanno diretto partite di questa competizione, con le medie (per sceglierlo a mano quando
    la designazione non è ancora arrivata dalla fonte). In ordine di nome."""
    out = [{'name': x['name'], 'n': x['n'], 'fo': x['fo'], 'yc': x['yc'], 'rc': x['rc']}
           for x in stats.values() if x.get('lg', {}).get(league) and x['n'] >= min_n]
    return sorted(out, key=lambda x: x['name'])


# Effetto dell'arbitro su falli e gialli attesi. Verificato sulla stagione scorsa (backtest_referee.py, 2.749 partite,
# 209 arbitri, taratura sulla prima metà e verifica sulla seconda): log-loss sulle linee comuni −0,8% sui gialli e
# −0,25% sui falli; positivo con tutte le impostazioni provate per i gialli. k = partite fittizie "nella media".
REF_K, REF_Q = 10.0, 0.5


def referee_factor(ref: dict | None, lg_avg: dict | None, stat: str) -> float:
    """Moltiplicatore del valore atteso (falli o gialli) per l'arbitro della partita; 1 se non si sa."""
    if not ref or not lg_avg or not ref.get('n') or ref.get(stat) is None or not lg_avg.get(stat):
        return 1.0
    n, avg, la = ref['n'], ref[stat], lg_avg[stat]
    return ((avg * n + REF_K * la) / ((n + REF_K) * la)) ** REF_Q


def adjust_stats(stats: dict, ref: dict | None) -> None:
    """Applica l'arbitro ai falli (fo) e ai gialli (yc) attesi di una scheda partita (in posto)."""
    for s in ('fo', 'yc'):
        f = referee_factor(ref, (ref or {}).get('lgAvg'), s)
        if s in stats and f != 1.0:
            stats[s]['home'] = round(stats[s]['home'] * f, 4)
            stats[s]['away'] = round(stats[s]['away'] * f, 4)
            stats[s]['ref'] = round(f, 4)
