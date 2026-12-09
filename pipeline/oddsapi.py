"""Quote reali gratuite da The Odds API (piano Starter: 500 crediti al mese, chiave nel segreto ODDS_API_KEY).

Un credito = un mercato × una zona per tutte le partite di un torneo/campionato. Si usano solo i bookmaker europei
(zona 'eu': Pinnacle, Unibet, William Hill, Betfair, 1xBet…). Senza chiave non succede nulla.

Budget: ogni giorno si può spendere (crediti rimasti) / (giorni che mancano a fine mese), metà al calcio e il resto
al tennis; ogni torneo/campionato si chiede una sola volta al giorno (le risposte restano in data/odds/).
Priorità: tennis (oggi senza nessuna quota), poi i campionati di calcio con partite senza quote ESPN.
"""
from __future__ import annotations
import calendar, datetime as dt, json, math, os, re, unicodedata, urllib.parse, urllib.request

API = 'https://api.the-odds-api.com/v4'
REGION = 'eu'
SHARP = ('pinnacle', 'betfair_ex_eu', 'matchbook')    # i prezzi più "giusti": da questi la probabilità
# campionati ESPN → chiave The Odds API
SOCCER_KEYS = {
    'ita.1': 'soccer_italy_serie_a', 'ita.2': 'soccer_italy_serie_b', 'eng.1': 'soccer_epl', 'eng.2': 'soccer_efl_champ',
    'eng.3': 'soccer_england_league1', 'eng.4': 'soccer_england_league2', 'esp.1': 'soccer_spain_la_liga', 'esp.2': 'soccer_spain_segunda_division',
    'ger.1': 'soccer_germany_bundesliga', 'ger.2': 'soccer_germany_bundesliga2', 'fra.1': 'soccer_france_ligue_one', 'fra.2': 'soccer_france_ligue_two',
    'ned.1': 'soccer_netherlands_eredivisie', 'por.1': 'soccer_portugal_primeira_liga', 'bel.1': 'soccer_belgium_first_div',
    'tur.1': 'soccer_turkey_super_league', 'gre.1': 'soccer_greece_super_league', 'sco.1': 'soccer_spl', 'aut.1': 'soccer_austria_bundesliga',
    'sui.1': 'soccer_switzerland_superleague', 'den.1': 'soccer_denmark_superliga', 'nor.1': 'soccer_norway_eliteserien',
    'swe.1': 'soccer_sweden_allsvenskan', 'uefa.champions': 'soccer_uefa_champs_league', 'uefa.europa': 'soccer_uefa_europa_league',
    'uefa.europa.conf': 'soccer_uefa_europa_conference_league', 'bra.1': 'soccer_brazil_campeonato', 'arg.1': 'soccer_argentina_primera_division',
    'mex.1': 'soccer_mexico_ligamx', 'usa.1': 'soccer_usa_mls', 'jpn.1': 'soccer_japan_j_league', 'aus.1': 'soccer_australia_aleague',
    'chn.1': 'soccer_china_superleague', 'ksa.1': 'soccer_saudi_arabia_pro_league', 'conmebol.libertadores': 'soccer_conmebol_copa_libertadores',
    'conmebol.sudamericana': 'soccer_conmebol_copa_sudamericana', 'eng.fa': 'soccer_fa_cup',
}
TENNIS_RESERVE = 4      # crediti del giorno lasciati al tennis quando si prendono quelle del calcio
STOP = {'fc', 'cf', 'ac', 'sc', 'afc', 'calcio', 'club', 'de', 'cd', 'sd', 'ud', 'us', 'as', 'ss', 'rc', 'fk', 'sk', 'bk', 'if', 'the', 'and', 'cp', 'sv', 'vfb', 'vfl', '1.', 'real'}


def fold(s):
    return unicodedata.normalize('NFD', str(s or '')).encode('ascii', 'ignore').decode().lower()


def tokens(name):
    return [w for w in re.split(r'[^a-z0-9]+', fold(name)) if len(w) >= 3 and w not in STOP]


def name_score(a, b):
    """Quante parole di due nomi coincidono (anche come inizio: "inter" → "internazionale")."""
    ta, tb = tokens(a), tokens(b)
    return sum(1 for x in ta if any(y == x or (len(x) >= 4 and y.startswith(x)) or (len(y) >= 4 and x.startswith(y)) for y in tb))


def when(iso):
    return dt.datetime.fromisoformat(str(iso).replace('Z', '+00:00'))


# ── Budget ──────────────────────────────────────────────────
def allowance(state, today: dt.date):
    """Crediti spendibili oggi: rimasti / giorni a fine mese (compreso oggi), meno quelli già spesi oggi."""
    month = today.strftime('%Y-%m')
    remaining = state.get('remaining') if state.get('month') == month else None
    if remaining is None:
        remaining = 500 - (state.get('used', 0) if state.get('month') == month else 0)
    days_left = calendar.monthrange(today.year, today.month)[1] - today.day + 1
    spent_today = state.get('spent', {}).get(today.isoformat(), 0)
    per_day = math.floor((remaining + spent_today) / days_left)
    return max(0, min(remaining, per_day - spent_today))


class Client:
    def __init__(self, key, store, today, opener=None):
        self.key, self.store, self.today = key, store, today
        self.state = store.read('odds', 'state.json', default={}) or {}
        self.opener = opener or (lambda url: urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'SportPlus/1.0'}), timeout=30))

    def left_today(self):
        return allowance(self.state, self.today)

    def _get(self, path, **params):
        url = f'{API}{path}?' + urllib.parse.urlencode({**params, 'apiKey': self.key})
        r = self.opener(url)
        body = json.loads(r.read().decode())
        h = {k.lower(): v for k, v in dict(r.headers).items()}
        if 'x-requests-remaining' in h:
            m = self.today.strftime('%Y-%m')
            cost = int(float(h.get('x-requests-last') or 0))
            spent = self.state.get('spent', {}) if self.state.get('month') == m else {}
            spent[self.today.isoformat()] = spent.get(self.today.isoformat(), 0) + cost
            self.state.update(month=m, remaining=int(float(h['x-requests-remaining'])), used=int(float(h.get('x-requests-used') or 0)),
                              spent={k: v for k, v in spent.items() if k >= (self.today - dt.timedelta(days=40)).isoformat()})
            self.store.write(self.state, 'odds', 'state.json')
        return body

    def sports(self):
        """Elenco dei tornei/campionati attivi (gratis)."""
        c = self.store.read('odds', f'sports_{self.today.isoformat()}.json')
        if c is None:
            c = self._get('/sports')
            self.store.write(c, 'odds', f'sports_{self.today.isoformat()}.json')
        return c

    def odds(self, sport_key, markets):
        """Quote di un torneo/campionato, una volta al giorno; None se il budget di oggi non basta."""
        fn = f'{self.today.isoformat()}_{sport_key}.json'
        c = self.store.read('odds', fn)
        if c is not None:
            return c
        cost = len(markets.split(','))
        if self.left_today() < cost:
            return None
        c = self._get(f'/sports/{sport_key}/odds', regions=REGION, markets=markets, oddsFormat='decimal')
        self.store.write(c, 'odds', fn)
        return c


def client_from_env(store, today):
    key = os.environ.get('ODDS_API_KEY', '').strip()
    return Client(key, store, today) if key else None


# ── Dalle quote alle probabilità ────────────────────────────
def market_prices(event, market, names):
    """{bookmaker: {nome esito: prezzo}} per un mercato; per i totali anche la linea."""
    out = {}
    for bk in event.get('bookmakers') or []:
        for m in bk.get('markets') or []:
            if m.get('key') != market:
                continue
            pr = {o['name']: (o.get('price'), o.get('point')) for o in m.get('outcomes') or [] if o.get('price')}
            if all(n in pr for n in names):
                out[bk['key']] = {'title': bk.get('title', bk['key']), 'prices': pr}
    return out


def fair(prices_by_book, names):
    """Probabilità senza margine: dal bookmaker più "giusto" disponibile, altrimenti dalla media dei prezzi."""
    for b in SHARP:
        if b in prices_by_book:
            inv = [1 / prices_by_book[b]['prices'][n][0] for n in names]
            return [x / sum(inv) for x in inv], prices_by_book[b]['title']
    if not prices_by_book:
        return None, None
    inv = [sum(1 / v['prices'][n][0] for v in prices_by_book.values()) / len(prices_by_book) for n in names]
    return [x / sum(inv) for x in inv], 'media dei bookmaker'


def best_price(prices_by_book, name):
    best = None
    for v in prices_by_book.values():
        p = v['prices'][name][0]
        if best is None or p > best[0]:
            best = (p, v['title'])
    return best


def tennis_match(fx, events, max_h=36):
    """Evento delle quote per una partita di tennis: stessi due cognomi, orario vicino."""
    best = None
    for e in events or []:
        dt_h = abs((when(e['commence_time']) - when(fx['d'])).total_seconds()) / 3600
        if dt_h > max_h:
            continue
        for a_name, b_name, flip in ((e['home_team'], e['away_team'], False), (e['away_team'], e['home_team'], True)):
            s = min(name_score(fx['a']['n'], a_name), name_score(fx['b']['n'], b_name))
            if s >= 1 and (best is None or (s, -dt_h) > best[0]):
                best = ((s, -dt_h), e, flip)
    return (best[1], best[2]) if best else (None, None)


def tennis_odds(fx, events):
    """{'pA': probabilità senza margine che vinca a, 'src', 'a': (miglior prezzo, sito), 'b': (...)} oppure None."""
    e, flip = tennis_match(fx, events)
    if not e:
        return None
    na, nb = (e['away_team'], e['home_team']) if flip else (e['home_team'], e['away_team'])
    pr = market_prices(e, 'h2h', [na, nb])
    pf, src = fair(pr, [na, nb])
    if not pf:
        return None
    return {'pA': round(pf[0], 4), 'src': src, 'a': best_price(pr, na), 'b': best_price(pr, nb)}


def soccer_match(fx, events, max_h=3):
    best = None
    for e in events or []:
        dt_h = abs((when(e['commence_time']) - when(fx['date'])).total_seconds()) / 3600
        if dt_h > max_h:
            continue
        s = min(name_score(fx['home']['name'], e['home_team']) + name_score(fx['home'].get('short', ''), e['home_team']),
                name_score(fx['away']['name'], e['away_team']) + name_score(fx['away'].get('short', ''), e['away_team']))
        if s >= 1 and (best is None or (s, -dt_h) > best[0]):
            best = ((s, -dt_h), e)
    return best[1] if best else None


def soccer_odds(fx, events):
    """Quote nel formato di ESPN (home, draw, away, totalLine, over, under) dal bookmaker più giusto disponibile."""
    e = soccer_match(fx, events)
    if not e:
        return None
    names = [e['home_team'], 'Draw', e['away_team']]
    pr = market_prices(e, 'h2h', names)
    if not pr:
        return None
    book = next((b for b in SHARP if b in pr), next(iter(pr)))
    out = {'home': pr[book]['prices'][names[0]][0], 'draw': pr[book]['prices']['Draw'][0], 'away': pr[book]['prices'][names[2]][0],
           'book': pr[book]['title']}
    tot = market_prices(e, 'totals', ['Over', 'Under'])
    tb = next((b for b in SHARP if b in tot), next(iter(tot), None))
    if tb:
        (po, line), (pu, _) = tot[tb]['prices']['Over'], tot[tb]['prices']['Under']
        out.update(totalLine=line, over=po, under=pu)
    return out


# ── Uso nei lavori giornalieri ──────────────────────────────
def fill_soccer(client, fixtures, days):
    """Aggiunge le quote alle partite di calcio dei prossimi giorni che ESPN non quota. Restituisce quante ne ha completate."""
    if not client:
        return 0
    lacking = {}
    for f in fixtures:
        if f.get('state') == 'pre' and not (f.get('odds') or {}).get('home') and SOCCER_KEYS.get(f['league']) and f.get('date', '')[:10] in days:
            lacking.setdefault(f['league'], []).append(f)
    active = {s['key'] for s in client.sports() if s.get('active')}
    n = 0
    for lg, fs in sorted(lacking.items(), key=lambda x: -len(x[1])):
        key = SOCCER_KEYS[lg]
        if key not in active:
            continue
        if client.store.read('odds', f'{client.today.isoformat()}_{key}.json') is None and client.left_today() < 2 + TENNIS_RESERVE:
            break
        events = client.odds(key, 'h2h,totals')
        for f in fs:
            o = soccer_odds(f, events or [])
            if o:
                f['odds'] = o; n += 1
    return n


def tennis_events(client):
    """Quote di vincente di tutti i tornei di tennis in corso (ATP e WTA prima), una richiesta per torneo al giorno."""
    if not client:
        return []
    keys = sorted([s['key'] for s in client.sports() if s.get('active') and s['key'].startswith('tennis_')],
                  key=lambda k: (not ('_atp_' in k or '_wta_' in k), k))
    out = []
    for k in keys:
        ev = client.odds(k, 'h2h')
        if ev is None:
            break
        out += ev
    return out


def usage(client):
    if not client:
        return None
    st = client.state
    return {'remaining': st.get('remaining'), 'used': st.get('used'), 'month': st.get('month'), 'today': client.left_today(),
            'spentToday': (st.get('spent') or {}).get(client.today.isoformat(), 0)}
