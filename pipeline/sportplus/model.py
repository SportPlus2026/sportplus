"""Modello di calcolo di Sport+ (NBA), dalla specifica di And-One Lab, Parte 2 §14.

Tutte le funzioni sono pure e deterministiche. La parte di probabilità, quota
minima, EV e filtro ★ esiste identica anche in app/js/lib/props.js: un test
confronta le due versioni su centinaia di casi.

Pesi e soglie sono quelli della specifica, impostati a mano e non ancora tarati
sui risultati reali (lo si farà con i dati della pagina Verifica)."""
from __future__ import annotations
import math
import statistics

# ── Mercati ──────────────────────────────────────────────────
# Componenti di ogni mercato (i combo sono la somma delle componenti).
MARKETS = {
    'pts': ['pts'], 'reb': ['reb'], 'ast': ['ast'],
    'pr': ['pts', 'reb'], 'pa': ['pts', 'ast'], 'ra': ['reb', 'ast'], 'pra': ['pts', 'reb', 'ast'],
    'q1pts': ['q1pts'], 'q1reb': ['q1reb'], 'q1ast': ['q1ast'],
    'stl': ['stl'], 'blk': ['blk'], 'sb': ['stl', 'blk'],
    'fga': ['fga'], 'fgm': ['fgm'], 'fg2a': ['fg2a'], 'fg2m': ['fg2m'],
    'tpa': ['tpa'], 'tpm': ['tpm'], 'fta': ['fta'], 'ftm': ['ftm'],
}

# Quanto del volume lasciato dai compagni assenti va al giocatore, per statistica.
ABSENCE_WEIGHT = {'pts': 1.0, 'fga': 1.0, 'fgm': 1.0, 'fg2a': 1.0, 'fg2m': 1.0, 'tpa': 1.0, 'tpm': 1.0,
                  'fta': 1.0, 'ftm': 1.0, 'q1pts': 1.0, 'ast': 0.6, 'q1ast': 0.6, 'reb': 0.5, 'q1reb': 0.5,
                  'stl': 0.3, 'blk': 0.3}

def market_value(row: dict, market: str):
    """Valore di un mercato in una partita; None se manca una componente."""
    total = 0.0
    for k in MARKETS[market]:
        v = row.get(k)
        if v is None:
            return None
        total += v
    return total

def add_derived(row: dict) -> dict:
    """Aggiunge tiri da 2 (fg2a/fg2m) ricavati da tiri totali meno triple."""
    r = dict(row)
    if r.get('fga') is not None and r.get('tpa') is not None:
        r['fg2a'] = r['fga'] - r['tpa']
    if r.get('fgm') is not None and r.get('tpm') is not None:
        r['fg2m'] = r['fgm'] - r['tpm']
    return r

def series(games: list[dict], market: str) -> list[float]:
    """Valori di un mercato partita per partita (dalla più recente), solo partite giocate."""
    out = []
    for g in games:
        if (g.get('min') or 0) <= 0:
            continue
        v = market_value(add_derived(g), market)
        if v is not None:
            out.append(v)
    return out

def mean(xs):
    return sum(xs) / len(xs) if xs else None

# ── Proiezione ───────────────────────────────────────────────

def weighted_form(vals: list[float]):
    """Forma pesata: 35% ultime 5, 35% ultime 10, 30% stagione."""
    if not vals:
        return None
    return 0.35 * mean(vals[:5]) + 0.35 * mean(vals[:10]) + 0.30 * mean(vals)

def project(games: list[dict], market: str, *, home: bool | None = None,
            pace_factor: float = 1.0, team_def_factor: float = 1.0, dvp_factor: float = 1.0,
            absence_effect: float = 0.0, back_to_back: bool = False) -> dict | None:
    """Proiezione per stasera (spec. §14, passi 1–6).

    team_def_factor / dvp_factor: quanto l'avversario concede rispetto alla media
    di lega, già depurati dal ritmo (1.08 = +8%).
    absence_effect: aumento relativo dovuto ai compagni assenti (0.05 = +5%)."""
    if market not in MARKETS:
        raise ValueError(market)
    if any(c in ('q1pts', 'q1reb', 'q1ast') for c in MARKETS[market]):
        vals = series(games, market)
        venue_vals = vals
    else:
        vals = series(games, market)
        venue_vals = series([g for g in games if home is None or g.get('home') == home], market)
    if not vals:
        return None
    form = weighted_form(vals)
    venue = mean(venue_vals) if len(venue_vals) >= 3 else mean(vals)
    base = 0.6 * form + 0.4 * venue
    defense = 1 + ((0.5 * team_def_factor + 0.5 * dvp_factor) - 1) / 2   # effetto dimezzato
    absence = 1 + max(0.0, min(absence_effect, 0.25))                      # al massimo +25%
    proj = base * pace_factor * defense * absence * (0.97 if back_to_back else 1.0)
    recent = vals[:15]
    sd = statistics.pstdev(recent) if len(recent) >= 2 else 0.0
    sd = max(sd, math.sqrt(max(proj, 0.0)), 0.5)
    return {'projection': round(proj, 3), 'base': round(base, 3), 'sd': round(sd, 3),
            'games': len(vals), 'seasonAvg': round(mean(vals), 3),
            'factors': {'pace': pace_factor, 'defense': round(defense, 4), 'absence': round(absence, 4),
                        'b2b': back_to_back}}

def absence_effect(freed_per_game: float, team_rest_per_game: float, stat: str) -> float:
    """Volume liberato dagli assenti che va al giocatore, in proporzione alla sua quota.
    freed: media a partita degli assenti; team_rest: media del resto della squadra."""
    if not freed_per_game or not team_rest_per_game or team_rest_per_game <= 0:
        return 0.0
    return ABSENCE_WEIGHT.get(stat, 0.5) * freed_per_game / team_rest_per_game

# ── Probabilità (identica in props.js) ───────────────────────

def norm_cdf(x: float) -> float:
    """Funzione di ripartizione normale (Abramowitz–Stegun 7.1.26, errore < 1.5e-7)."""
    z = abs(x) / math.sqrt(2)
    t = 1 / (1 + 0.3275911 * z)
    y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * math.exp(-z * z)
    return 0.5 * (1 + (y if x >= 0 else -y))

# Calibrazione stimata con il test sul passato (pipeline/backtest.py, 8 dic 2026):
# 25.600 casi reali, stimata sulla prima metà della stagione e verificata sulla
# seconda. Il modello grezzo era troppo sicuro sugli estremi (diceva 74%, era 67%).
# p_calibrata = 0,5 + 0,8 × (p − 0,5) − 0,01  → Brier sui dati nuovi 0,2321 → 0,2311.
CAL_K, CAL_C = 0.8, -0.01

def calibrate(p: float) -> float:
    return min(0.99, max(0.01, 0.5 + CAL_K * (p - 0.5) + CAL_C))

def p_over_model(recent: list[float], line: float, projection: float, base: float, sd: float) -> float | None:
    """Probabilità dell'Over secondo il modello: ultime 20 partite riscalate per
    stasera (× proiezione/base) contate sulla linea, fuse con la curva normale
    (media = proiezione) che pesa come 6 partite."""
    last = recent[:20]
    if projection is None or sd is None:
        return None
    scale = projection / base if base else 1.0
    over = sum(1 for v in last if v * scale > line)
    p_norm = 1 - norm_cdf((line - projection) / sd)
    return calibrate((over + 6 * p_norm) / (len(last) + 6))

def p_over_final(p_model: float | None, market: dict | None, line: float,
                 p_model_at_market_line: float | None = None) -> dict:
    """35% modello + 65% mercato DraftKings senza margine.
    Se la linea scelta è diversa da quella DraftKings, la probabilità di mercato
    si sposta di quanto si sposta il modello tra le due linee."""
    if p_model is None:
        return {'p': None, 'source': 'none'}
    if not market or market.get('pOverMarket') is None:
        return {'p': _clip(p_model), 'source': 'model'}
    pm = market['pOverMarket']
    if line != market['line'] and p_model_at_market_line is not None:
        pm = pm + (p_model - p_model_at_market_line)
    pm = _clip(pm)
    return {'p': _clip(0.35 * p_model + 0.65 * pm), 'source': 'model+market', 'pMarket': pm}

def _clip(p):
    return min(0.99, max(0.01, p))

def min_odds(p):
    # arrotondamento come Math.round di JavaScript (stesso risultato sul telefono)
    return math.floor((1 / p) * 100 + 0.5) / 100 if p else None

def ev(p, odds):
    return p * odds - 1 if p and odds else None

# ── Filtro dei suggerimenti ★ (identico in props.js) ─────────

STAR = {'p_with_dk': 0.55, 'ev_with_dk': 0.04, 'p_without_dk': 0.65, 'l10': 0.60, 'season': 0.55,
        'dvp_rank': 13, 'games': 8}
DOUBTFUL = {'questionable', 'doubtful', 'day-to-day', 'game-time decision'}

def hit_rate(vals: list[float], line: float, n: int | None = None):
    xs = vals[:n] if n else vals
    if not xs:
        return None
    return sum(1 for v in xs if v > line) / len(xs)

UNDER_STAR = {'p_with_dk': 0.55, 'ev_with_dk': 0.04, 'l10': 0.60, 'season': 0.55, 'dvp_rank': 18}


def under_star_fails(c: dict) -> list[str]:
    """Motivi per cui un Under NON è suggerito (lista vuota = ★). Stessi controlli dell'Over, al contrario:
    c: {pUnder, hasDK, odds (Under), projection, line, l10 (quota Under), season (quota Under), dvpRank, status, games}"""
    f = []
    p = c.get('pUnder')
    if p is None:
        return ['probabilità assente']
    if c.get('hasDK'):
        if p < UNDER_STAR['p_with_dk']:
            f.append('probabilità sotto 55%')
        e = ev(p, c.get('odds'))
        if e is None or e < UNDER_STAR['ev_with_dk']:
            f.append('valore atteso sotto +4%')
    else:
        # l'Under è stato verificato solo sulle linee vere: su una linea stimata (es. Under 0,5 stoppate) niente ★
        f.append('serve la linea DraftKings')
    if c.get('projection') is None or c['projection'] >= c['line']:
        f.append('proiezione non sotto la linea')
    if c.get('l10') is None or c['l10'] < UNDER_STAR['l10']:
        f.append('meno di 6 su 10 sotto la linea')
    if c.get('season') is None or c['season'] < UNDER_STAR['season']:
        f.append('stagione sotto il 55%')
    if c.get('dvpRank') is not None and c['dvpRank'] > UNDER_STAR['dvp_rank']:
        f.append('la difesa avversaria concede molto al ruolo')
    if (c.get('status') or '').strip().lower() in DOUBTFUL or (c.get('status') or '').lower() == 'out':
        f.append('giocatore in dubbio o fuori')
    if (c.get('games') or 0) < STAR['games']:
        f.append('meno di 8 partite giocate')
    return f


def star_fails(c: dict) -> list[str]:
    """Motivi per cui un Over NON è suggerito (lista vuota = ★).
    c: {p, hasDK, odds, projection, line, l10, season, dvpRank, status, games}"""
    f = []
    if c.get('p') is None:
        return ['probabilità assente']
    if c.get('hasDK'):
        if c['p'] < STAR['p_with_dk']:
            f.append('probabilità sotto 55%')
        e = ev(c['p'], c.get('odds'))
        if e is None or e < STAR['ev_with_dk']:
            f.append('valore atteso sotto +4%')
    else:
        # senza linea vera il consiglio non è mai stato provato sul passato (8–14 dic: 18 su 44 contro il 70% promesso)
        f.append('serve la linea DraftKings (mercato non ancora provato)')
    if c.get('projection') is None or c['projection'] <= c['line']:
        f.append('proiezione non sopra la linea')
    if c.get('l10') is None or c['l10'] < STAR['l10']:
        f.append('meno di 6 su 10 sopra la linea')
    if c.get('season') is None or c['season'] < STAR['season']:
        f.append('stagione sotto il 55%')
    if c.get('dvpRank') is None or c['dvpRank'] < STAR['dvp_rank']:
        f.append('la difesa avversaria limita il ruolo')
    if (c.get('status') or '').strip().lower() in DOUBTFUL or (c.get('status') or '').lower() == 'out':
        f.append('giocatore in dubbio o fuori')
    if (c.get('games') or 0) < STAR['games']:
        f.append('meno di 8 partite giocate')
    return f
