"""Notifica di prova a un utente (per email): controlla che il suo telefono la riceva."""
import sys, datetime as dt
sys.path.insert(0, __import__('os').path.dirname(__file__))
import run_nba as R

def main(email):
    db = R._db()
    email = email.strip().lower()
    aud, _ = R.push_audience(db, dt.datetime.now(dt.timezone.utc))
    hits = [(uid, u) for uid, u in aud.items() if (u.get('email') or '').lower() == email]
    if not hits:
        print(f'{email}: nessun telefono con notifiche attive (o abbonamento non attivo).'); sys.exit(1)
    for uid, u in hits:
        n = R.push_send(db, uid, u['tokens'], {'title': 'Sport+ · notifica di prova', 'body': 'Le notifiche funzionano su questo telefono.', 'url': '/app/', 'tag': 'test'})
        print(f'{email}: inviata a {n} di {len(u["tokens"])} telefoni registrati')

if __name__ == '__main__':
    main(sys.argv[1])
