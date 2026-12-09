"""Notifiche push: testi e destinatari (funzioni pure, provate nei test).

Tipi: consigliati del giorno (NBA, calcio, tennis), giocata chiusa, abbonamento in scadenza.
Ogni utente sceglie quali ricevere (users/{uid}.notify: picks / picksSoccer / picksTennis /
bets / expiry, assente = sì). Le ricevono solo abbonati attivi e amministratori.
"""
import datetime as dt
from zoneinfo import ZoneInfo

ROME = ZoneInfo('Europe/Rome')
SHORT = {'pts': 'Punti', 'reb': 'Rimbalzi', 'ast': 'Assist', 'pr': 'P+R', 'pa': 'P+A', 'ra': 'R+A', 'pra': 'PRA',
         'q1pts': 'Punti 1Q', 'q1reb': 'Rimb. 1Q', 'q1ast': 'Assist 1Q', 'stl': 'Rubate', 'blk': 'Stoppate',
         'sb': 'Rub.+Stop.', 'fga': 'Tiri tentati', 'fgm': 'Tiri segnati', 'fg2a': 'Tiri da 2 tent.',
         'fg2m': 'Tiri da 2 segn.', 'tpa': 'Triple tent.', 'tpm': 'Triple', 'fta': 'Liberi tent.', 'ftm': 'Liberi segn.'}
EXPIRY_DAYS = (3, 1, 0)


def num_it(x, d=1):
    s = f'{x:,.{d}f}'.replace(',', '§').replace('.', ',').replace('§', '.')
    if d and s.endswith(',' + '0' * d) and d == 1:
        s = s[:-2]
    return s


def eur(x):
    return f'{x:,.2f} €'.replace(',', '§').replace('.', ',').replace('§', '.')


def wants(user, kind):
    """L'utente vuole questo tipo di notifica? (assente = sì)"""
    n = (user or {}).get('notify') or {}
    return n.get(kind, True) is not False


def can_receive(email, admins, subs, now):
    """Abbonato attivo (stato 'active' e non scaduto) o amministratore."""
    e = (email or '').strip().lower()
    if not e:
        return False
    if e in admins:
        return True
    s = subs.get(e)
    return bool(s and s.get('status') == 'active' and s.get('expiresAt') and s['expiresAt'] > now)


def picks_message(day_doc):
    picks = sorted(day_doc.get('picks') or [], key=lambda x: (x.get('ev') is None, -(x.get('ev') or 0), -x['p']))
    if not picks:
        return None
    n = len(picks)
    names = ', '.join(f"{x['name']} Over {num_it(x['line'])} {SHORT.get(x['market'], x['market'])}" for x in picks[:2])
    more = f' e altri {n - 2}' if n > 2 else ''
    return {'title': f"★ {n} Over consigliat{'o' if n == 1 else 'i'} per stasera",
            'body': f'{names}{more}. Gioca solo se la quota è almeno la quota minima.',
            'url': '/app/', 'tag': f"picks-{day_doc['date']}"}


def sport_picks_message(sport, index):
    """Consigliati del giorno di calcio o tennis (indice del giorno: date, picks[label, p, home/away o a/b])."""
    picks = sorted(index.get('picks') or [], key=lambda x: -x['p'])
    if not picks:
        return None
    n = len(picks)
    vs = (lambda x: f"{x['home']}-{x['away']}") if sport == 'soccer' else (lambda x: f"{x['a']}-{x['b']}")
    names = '; '.join(f"{x['label']} ({vs(x)})" for x in picks[:2])
    more = f' e altri {n - 2}' if n > 2 else ''
    icon, word = ('⚽', 'calcio') if sport == 'soccer' else ('🎾', 'tennis')
    return {'title': f"{icon} {n} consigliat{'o' if n == 1 else 'i'} di {word} per oggi",
            'body': f'{names}{more}. Gioca solo se la quota è almeno la quota minima.',
            'url': '/app/', 'tag': f"picks-{sport}-{index['date']}"}


PICK_KIND = {'soccer': 'picksSoccer', 'tennis': 'picksTennis'}


def bet_message(bet, upd):
    status = upd.get('status')
    if status not in ('won', 'lost', 'void'):
        return None
    stake = bet.get('stake') or 0
    payout = upd.get('payout') or 0
    desc = bet.get('desc') or 'Giocata'
    if status == 'won':
        title = f'✅ Vinta: +{eur(payout - stake)}'
    elif status == 'lost':
        title = f'❌ Persa: -{eur(stake)}'
    else:
        title = f'↩️ Rimborsata: {eur(payout)}'
    return {'title': title, 'body': desc[:120], 'url': '/app/', 'tag': f"bet-{bet.get('_id', '')}"}


def days_left(expires_at, now):
    """Giorni dall'oggi (Roma) all'ultimo giorno valido; expiresAt = mezzanotte dopo l'ultimo giorno."""
    last = (expires_at - dt.timedelta(milliseconds=1)).astimezone(ROME).date()
    today = now.astimezone(ROME).date()
    return (last - today).days, last


def expiry_message(days, last):
    if days not in EXPIRY_DAYS:
        return None
    when = 'oggi' if days == 0 else 'domani' if days == 1 else f'tra {days} giorni'
    return {'title': f'Il tuo abbonamento scade {when}',
            'body': f'Ultimo giorno valido: {last.day}/{last.month}/{last.year}. Per rinnovare scrivici.',
            'url': '/app/', 'tag': f'expiry-{last.isoformat()}-{days}'}


def expiry_targets(subs, now):
    """[(email, messaggio)] per gli abbonamenti attivi che scadono tra 3, 1 o 0 giorni."""
    out = []
    for email, s in subs.items():
        if s.get('status') != 'active' or not s.get('expiresAt') or s['expiresAt'] <= now:
            continue
        d, last = days_left(s['expiresAt'], now)
        msg = expiry_message(d, last)
        if msg:
            out.append((email, msg))
    return out
