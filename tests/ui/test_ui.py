"""Test dell'interfaccia con un browser vero (Chromium) e Firebase finto.
Avvio:  python3 tests/ui/test_ui.py   (dalla cartella principale del progetto)
"""
import json, threading, http.server, functools, sys, os, time
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright

ROOT = os.path.join(os.path.dirname(__file__), '..', '..', 'app')
MOCK = os.path.join(os.path.dirname(__file__), 'mock-firebase.js')
PORT = 8765
results = []

def check(name, cond, extra=''):
    results.append((name, bool(cond)))
    print(('OK   ' if cond else 'FAIL ') + name + (f'  [{extra}]' if extra and not cond else ''))

def ts(dt): return {'__ts': int(dt.timestamp() * 1000)}

def serve():
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    h.log_message = lambda *a: None
    s = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), h)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s

def page_with(browser, mock, mobile=True):
    ctx = browser.new_context(viewport={'width': 390, 'height': 844} if mobile else {'width': 1280, 'height': 900},
                              has_touch=mobile, is_mobile=mobile, service_workers='block')
    # niente internet nei test: ogni richiesta esterna non simulata riceve un 404 (come una foto mancante)
    ctx.route(lambda url: not url.startswith(BASE), lambda r: r.fulfill(status=404, body=''))
    ctx.route('**/vendor/firebase.js', lambda r: r.fulfill(path=MOCK, content_type='text/javascript'))
    ctx.add_init_script('window.__MOCK = ' + json.dumps(mock) + ';'
                        'if (window.__MOCK.user) Object.assign(window.__MOCK.user, {reload: async()=>{}, getIdToken: async()=>""});')
    p = ctx.new_page()
    p.errors = []
    p.on('pageerror', lambda e: p.errors.append(str(e)))
    p.on('console', lambda m: p.errors.append(m.text) if m.type == 'error' else None)
    return p

now = datetime.now(timezone.utc)
FUT = ts(now + timedelta(days=30)); PAST = ts(now - timedelta(days=2)); START = ts(now - timedelta(days=10))
U = {'uid': 'u1', 'email': 'mario@gmail.com', 'emailVerified': True}
BASE = f'http://127.0.0.1:{PORT}'

srv = serve()
with sync_playwright() as pw:
    b = pw.chromium.launch()

    # 1. Sito pubblico
    p = page_with(b, {}, mobile=False)
    p.goto(BASE + '/')
    p.wait_for_function("document.getElementById('cta').href.startsWith('mailto:')")
    href = p.get_attribute('#cta', 'href')
    check('sito: tasto Richiedi accesso apre la mail giusta', 'sportplus.appweb.2026%40gmail.com' in href or 'sportplus.appweb.2026@gmail.com' in href, href)
    check('sito: presenta NBA, calcio e tennis', all(p.is_visible(f'h3:has-text("{x}")') for x in ('NBA: player props', 'Calcio: 72 campionati e coppe', 'Tennis: ATP e WTA', 'Consigliati per ogni sport', 'Chiedi'))
          and p.is_visible('.mini >> text=Calcio') and p.is_visible('.mini >> text=Tennis'))
    p.screenshot(path='/tmp/ui-site.png', full_page=True)
    check('sito: nessun errore in pagina', not [e for e in p.errors if 'favicon' not in e], p.errors)
    p.screenshot(path='/tmp/ui-landing.png', full_page=True)

    # 2. Login (telefono)
    p = page_with(b, {})
    p.goto(BASE + '/app/')
    p.wait_for_selector('text=Accedi a Sport+')
    check('login: compare con Google ed email', p.is_visible('text=Accedi con Google') and p.is_visible('input[type=email]'))
    p.tap('button[type=submit]')
    check('login: email vuota → messaggio chiaro', p.is_visible('text=Scrivi un indirizzo email valido.'))
    p.fill('input[type=email]', 'Mario@Gmail.com'); p.fill('input[type=password]', 'sbagliata1')
    p.tap('button[type=submit]')
    p.wait_for_selector('text=Email o password non corrette.')
    check('login: password errata → messaggio in italiano', True)
    p.tap('text=Password dimenticata?')
    p.wait_for_selector('text=ti abbiamo mandato il link')
    check('login: password dimenticata invia il link (email normalizzata)', 'reset:mario@gmail.com' in p.evaluate('window.__MOCK.calls'))
    p.tap('text=Primo accesso? Crea la password')
    check('login: modalità crea password mostra "Ripeti la password"', p.is_visible('text=Ripeti la password'))
    p.screenshot(path='/tmp/ui-login.png')
    check('login: nessun errore in pagina', not p.errors, p.errors)

    # 3. Registrazione → verifica email
    p.fill('input[type=email]', 'nuovo@gmail.com'); p.fill('input[autocomplete=new-password] >> nth=0', 'password-lunga'); p.fill('input[autocomplete=new-password] >> nth=1', 'password-lunga')
    p.tap('button[type=submit]')
    p.wait_for_selector('text=Conferma la tua email')
    check('registrazione: chiede di confermare l\'email', 'verify-mail' in p.evaluate('window.__MOCK.calls'))

    # 4. Abbonato attivo → app
    p = page_with(b, {'user': U, 'docs': {'subscriptions/mario@gmail.com': {'email': 'mario@gmail.com', 'plan': 'mensile', 'status': 'active', 'startAt': START, 'expiresAt': FUT}}})
    p.goto(BASE + '/app/')
    p.wait_for_selector('nav.ap-tabs')
    check('abbonato attivo: entra nell\'app con 5 schede', p.locator('nav.ap-tabs button').count() == 5)
    p.tap('nav.ap-tabs >> text=Props')
    check('app: cambio scheda funziona al tocco', p.inner_text('header h1') == 'Props')
    p.tap('text=Calcio')
    check('app: cambio sport funziona al tocco', p.get_attribute('.ap-seg >> text=Calcio', 'aria-pressed') == 'true'
          and p.locator('.ap-seg button').count() == 4 and p.is_visible('.ap-seg >> text=Eurolega'))
    time.sleep(0.2)
    check('app: sessione unica registrata sul profilo', 'sessionId' in (p.evaluate("window.__MOCK.docs['users/u1']") or {}))
    p.screenshot(path='/tmp/ui-app.png')
    p.tap('button[aria-label=Account]')
    check('app: menu account mostra la scadenza', p.is_visible('text=Abbonamento valido fino al'))
    check('app: utente normale NON vede la dashboard admin', not p.is_visible('text=Apri la dashboard admin'))
    # Notifiche: il browser di prova finge permesso e service worker
    p.evaluate("""() => { Object.defineProperty(navigator, 'serviceWorker', { value: { ready: Promise.resolve({}) }, configurable: true });
      window.Notification = { permission: 'default', requestPermission: async () => (window.Notification.permission = 'granted') }; }""")
    p.tap('text=Chiudi'); p.tap('button[aria-label=Account]')
    p.wait_for_selector('.nt-box >> text=Spente')
    p.tap('text=Attiva le notifiche')
    p.wait_for_selector('.nt-box >> text=Attive')
    tok = p.evaluate("window.__MOCK.docs['users/u1/pushTokens/tok-test-1']")
    check('notifiche: attivate, token salvato sul conto', bool(tok) and tok.get('token') == 'tok-test-1' and tok.get('platform') in ('android', 'web', 'ios'))
    check('notifiche: cinque tipi (consigliati NBA, calcio, tennis), tutti attivi', p.locator('.nt-row input:checked').count() == 5 and p.is_visible('text=Consigliati tennis'))
    p.locator('.nt-row input').nth(2).uncheck()
    p.wait_for_function("(window.__MOCK.docs['users/u1'] || {}).notify && window.__MOCK.docs['users/u1'].notify.picksTennis === false")
    check('notifiche: tennis spento, calcio acceso', p.evaluate("window.__MOCK.docs['users/u1'].notify.picksSoccer") is True)
    p.locator('.nt-row input').nth(0).uncheck()
    p.wait_for_function("(window.__MOCK.docs['users/u1'] || {}).notify && window.__MOCK.docs['users/u1'].notify.picks === false")
    check('notifiche: preferenza salvata (niente consigliati)', p.evaluate("window.__MOCK.docs['users/u1'].notify.bets") is True)
    p.tap('text=Disattiva le notifiche su questo telefono')
    p.wait_for_selector('.nt-box >> text=Spente')
    check('notifiche: disattivate, token tolto', p.evaluate("window.__MOCK.docs['users/u1/pushTokens/tok-test-1']") is None)
    # altro dispositivo prende la sessione → questo viene scollegato
    p.evaluate("(async () => { const m = await import('/vendor/firebase.js'); await m.setDoc(m.doc({}, 'users/u1'), { sessionId: 'altro' }, { merge: true }); })()")
    p.wait_for_selector('text=accesso da un altro dispositivo')
    check('sessione unica: accesso da altro dispositivo scollega questo', True)
    check('app: nessun errore in pagina', not p.errors, p.errors)

    # 4b. Dati NBA reali (partite dell'8 dicembre 2026)
    FX = os.path.join(os.path.dirname(__file__), '..', 'fixtures', 'nba')
    day = json.load(open(os.path.join(FX, 'board_day.json')))
    nba_docs = {'subscriptions/mario@gmail.com': {'email': 'mario@gmail.com', 'plan': 'mensile', 'status': 'active', 'startAt': START, 'expiresAt': FUT},
                'sports/nba/days/2026-12-08': day,
                'sports/nba/meta/players': {'players': [{'id': '3112335', 'name': 'Nikola Jokić', 'team': 'DEN', 'nbaId': None, 'gp': 20, 'min': 35.2,
                    'pts': 29.1, 'reb': 12.4, 'ast': 10.2, 'tpm': 1.8, 'last': [['2026-12-07', 'GS', 31, 14, 11, 2]], 'next': None}]},
                # dati live: una partita in corso
                'sports/nba/days/2026-12-08/live/scores': {'games': {'401937079': {'state': 'in', 'statusName': 'STATUS_IN_PROGRESS', 'detail': 'Q3 5:12', 'completed': False, 'home': 70, 'away': 66}}}}
    for fn in ('board_game.json', 'board_game2.json'):
        g = json.load(open(os.path.join(FX, fn)))
        gid = g['game']['id']
        # quintetti probabili (come li calcola il server): i 5 con più minuti di ogni squadra
        for dg in day['games']:
            if dg['id'] == gid:
                for side in ('home', 'away'):
                    tid = g['game'][side]['id']
                    top = sorted([x for x in g['players'] if x['teamId'] == tid], key=lambda x: -(x['min'] or 0))[:5]
                    dg[side]['five'] = {'n': 5, 'five': [{'id': x['id'], 'name': x['name'], 'pos': x.get('pos'), 'no': str(10 + i), 'nbaId': x.get('nbaId'),
                                                          'status': 'Questionable' if (side == 'home' and i == 4) else 'Active', 'starts': 5, 'min': x['min']}
                                                         for i, x in enumerate(top)]}
                    g['game'][side]['five'] = dg[side]['five']      # sul server è lo stesso oggetto partita
        nba_docs[f'sports/nba/days/2026-12-08/games/{gid}'] = {'game': g['game'], 'pace': g['pace']}
        for side in ('home', 'away'):
            tid = g['game'][side]['id']
            pls = [x for x in g['players'] if x['teamId'] == tid]
            doc_t = {'players': pls}
            cas = next((x for x in pls if x['name'] == 'Stephon Castle'), None)
            if cas:   # con / senza: 10 partite della stagione, un compagno "Fuori stasera" presente solo nelle prime 5
                cas['ev'] = [f'e{i}' if i < 10 else None for i in range(len(cas['log']))]
                doc_t['presence'] = {'games': [f'e{i}' for i in range(10)],
                                     'mates': [{'id': 'm1', 'name': 'Compagno Prova', 'min': 30, 'games': 5, 'status': 'Out', 'ev': [f'e{i}' for i in range(5)]}]}
            # stesso ruolo contro l'avversario: due con linea (un Over, un Under) e uno senza linea, per ogni ruolo
            rr = lambda d, pts: [d, 'OPP', 0, 32, pts, 6, 3, 1, 0, 14, 6, 5, 2, 3, 2, 5, 1, 1, 1]
            doc_t['vsRole'] = {r: [{'n': 'Giannis Antetokounmpo', 'id': 'x1', 't': 'MIL', 'r': rr('2026-12-01', 35), 'l': {'pts': 27.5, 'pra': 37.5}},
                                   {'n': 'Naz Reid', 'id': 'x2', 't': 'MIN', 'r': rr('2026-11-25', 12), 'l': {'pts': 15.5, 'pra': 25.5}},
                                   {'n': 'Senza Linea', 'id': 'x3', 't': 'BOS', 'r': rr('2026-11-20', 20), 'l': {}}] for r in ('G', 'F', 'C')}
            nba_docs[f'sports/nba/days/2026-12-08/games/{gid}/teams/{tid}'] = doc_t
    # mercati di squadra: prezzi reali del tabellone dell'8 dicembre (stesso calcolo del server)
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'pipeline'))
    from sportplus import parse as PP, team as TT
    sbt = {g['id']: g for g in PP.parse_scoreboard(json.load(open(os.path.join(FX, '..', 'live', 'scoreboard_today.json'))))}
    for g in day['games']:
        g['team'] = TT.team_board(TT.Ratings(), g['home']['id'], g['away']['id'], sbt[g['id']]['odds'])
    TM = {g['id']: g['team'] for g in day['games']}
    # foto: Champagnie con codice NBA (foto servita qui), Harper con codice senza foto (→ iniziali)
    day['picks'] = [dict(x, nbaId='1630577' if x['name'] == 'Julian Champagnie' else '999999' if x['name'] == 'Dylan Harper' else None) for x in day['picks']]
    sys.path.insert(0, os.path.dirname(__file__))
    import soccer_data
    sdocs, sfx, spicks, slive = soccer_data.build('2026-12-08')
    # Eurolega: tabellone vero calcolato dal server sui tabellini salvati (stesse schermate dell'NBA)
    import datetime as _dt, tempfile as _tf
    import run_euroleague as _RE, euroleague_board as _EB
    _s = json.load(open(os.path.join(FX, '..', 'euroleague', 'sample.json')))
    _t = lambda x: {'id': x, 'name': x, 'short': {'PAR': 'Partizan', 'BAR': 'Barca'}[x], 'abbr': x, 'crest': 'https://media-cdn.incrowdsports.com/crest.png', 'score': None}
    _sched = [{'id': 'E2026_900', 'season': 'E2026', 'code': 900, 'utc': '2026-12-08T19:45:00Z', 'date': '2026-12-08', 'round': 14,
               'phase': 'RS', 'played': False, 'home': _t('PAR'), 'away': _t('BAR')}]
    _st = _RE.Store(_tf.mkdtemp())
    _EB.publish(_st, _dt.date(2026, 12, 8), [g for g in _s['archive'] if g['date'] < '2026-12-08'], _sched, _s['people'], dry=True, days_ahead=0)
    el_day = _st.read('out', 'el_day_2026-12-08.json'); el_game = _st.read('out', 'el_game_E2026_900.json')
    nba_docs['sports/euroleague/days/2026-12-08'] = el_day
    nba_docs['sports/euroleague/days/2026-12-08/games/E2026_900'] = {'game': el_game['game'], 'pace': el_game['pace']}
    for _tid in ('PAR', 'BAR'):
        nba_docs[f'sports/euroleague/days/2026-12-08/games/E2026_900/teams/{_tid}'] = {
            'players': [x for x in el_game['players'] if x['teamId'] == _tid], 'presence': el_game['presence'][_tid], 'vsRole': el_game['vsRole'][_tid]}
    nba_docs.update(sdocs)
    import tennis_data
    tdocs, tsched, tpicks, tlive = tennis_data.build('2026-12-08')
    nba_docs.update(tdocs)
    tp = tdocs['sports/tennis/days/2026-12-08']['pool']
    dl = lambda x, r=None: {k: x[k] for k in ('sport', 'group', 'groupName', 'matchId', 'start', 'match', 'label', 'p', 'odds', 'book', 'leg')} | ({'result': r} if r else {})
    later = [x for x in tp if x['start'] > '2026-12-08T22:20Z']
    nba_docs['sports/slips/days/2026-12-08'] = {'date': '2026-12-08', 'slips': [
        {'style': 'real', 'name': 'Con quote reali', 'p': 0.52, 'minOdds': 1.92, 'bookOdds': 2.21, 'legs': [dict(dl(later[1]), odds=1.30, book='Pinnacle'), dict(dl(later[3]), odds=1.70, book='Unibet')]},
        {'style': 't23', 'name': 'Quota 2–3', 'p': 0.41, 'minOdds': 2.44, 'bookOdds': None, 'legs': [dl(later[0]), dl(later[2])]},
        {'style': 'safe', 'name': 'Più sicura', 'p': 0.5, 'minOdds': 2.0, 'bookOdds': None, 'result': 'won', 'legs': [dl(tp[0], 'won'), dl(tp[2], 'won')]}]}
    nba_docs['sports/slips/meta/verification'] = {'30': {'total': {'n': 9, 'won': 4, 'rate': 0.4444, 'expected': 0.45}}}
    p = page_with(b, {'user': U, 'docs': nba_docs})
    PNG = open(os.path.join(os.path.dirname(__file__), '..', '..', 'app', 'icons', 'icon-192.png'), 'rb').read()
    SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle cx="5" cy="5" r="5" fill="red"/></svg>'
    p.route('https://cdn.nba.com/logos/**', lambda r: r.fulfill(status=200, content_type='image/svg+xml', body=SVG) if '1610612763' in r.request.url else r.fulfill(status=404, body=''))
    p.route('https://cdn.nba.com/headshots/**', lambda r: r.fulfill(status=200, content_type='image/png', body=PNG) if '1630577' in r.request.url else r.fulfill(status=404, body=''))
    p.clock.set_fixed_time('2026-12-08T22:00:00Z')  # sera dell'8 dicembre a New York
    p.goto(BASE + '/app/')
    p.wait_for_selector('text=Julian Champagnie')
    p.wait_for_selector('.vw-pick .vw-av.ph img')
    av = p.locator('.vw-pick:not(.vw-safe) .vw-av')
    names = [p.locator('.vw-pick:not(.vw-safe) .nm').nth(i).inner_text() for i in range(av.count())]
    ci = next(i for i, n in enumerate(names) if 'Champagnie' in n); hi = next(i for i, n in enumerate(names) if 'Harper' in n)
    check('foto: giocatore con codice NBA mostra la foto', av.nth(ci).locator('img').count() == 1)
    pw = p.evaluate("(() => { const b = document.querySelector('.vw-pick .vw-av.ph'), i = b.querySelector('img'); return i.getBoundingClientRect().width / b.getBoundingClientRect().width; })()")
    check('foto: la foto riempie il cerchio', pw >= 0.9, pw)
    check('foto: foto non trovata → restano le iniziali', av.nth(hi).inner_text() == 'DH' and av.nth(hi).locator('img').count() == 0)
    check('foto: senza codice → iniziali', all(av.nth(i).locator('img').count() == 0 for i in range(av.count()) if i not in (ci,)))
    check('home: matchup migliori della serata', p.is_visible('text=Matchup migliori') and p.locator('.mt-home .mt-row').count() == 3)
    check('home: Over consigliati reali (4)', p.locator('.vw-pick:not(.vw-safe)').count() == 4, p.locator('.vw-pick:not(.vw-safe)').count())
    sf = p.locator('.vw-safe')
    check('home: NBA sicure (10) con quota minima', sf.count() == len(day['safe']) == 10 and p.is_visible('text=NBA sicure')
          and 'Over 20,5 Punti + Rimbalzi + Assist' in sf.nth(0).inner_text() and 'quota min 1,11' in sf.nth(0).inner_text() and '90%' in sf.nth(0).inner_text(), sf.count() and sf.nth(0).inner_text())
    check('home: le sicure stanno dopo i consigliati', p.evaluate("document.querySelector('.vw-pick:not(.vw-safe)').compareDocumentPosition(document.querySelector('.vw-safe')) & 4") == 4)
    check('home: giornata con la data italiana della notte', p.is_visible('text=mer 9 dic · Stanotte'))
    # lo stile delle schermate deve esserci davvero (bug del telefono con pagina in cache)
    check('home: stile delle schede applicato', p.evaluate("getComputedStyle(document.querySelector('.vw-pick')).display") == 'flex'
          and p.evaluate("getComputedStyle(document.querySelector('.vw-date button')).backgroundColor") in ('rgba(0, 0, 0, 0)', 'transparent'))
    check('home: assenze importanti', p.locator('.vw-abs').count() >= 1)
    p.screenshot(path='/tmp/ui-home-real.png', full_page=True)
    # scheda giocatore dalla Home: stessa probabilità del server
    pick = day['picks'][0]
    p.tap('.vw-pick >> nth=0')
    p.wait_for_selector('text=La giocata')
    server_p = round(pick['p'] * 100)
    check('scheda: probabilità Over = server', p.is_visible(f'.pl-ou.best >> text={server_p}%'), server_p)
    check('scheda: fonte linea DraftKings', p.is_visible('text=Fonte: DraftKings'))
    before = p.inner_text('.pl-ou >> nth=0')
    p.tap('button[aria-label="Più mezzo punto"]')
    after = p.inner_text('.pl-ou >> nth=0')
    check('scheda: cambiare la linea ricalcola subito', before != after and p.is_visible('text=Fonte: mia'))
    vs = p.inner_text('.vs-sec')
    check('scheda: contro l’avversario (medie, linea, ultimi incontri)', vs.startswith('Contro ') and p.locator('.vs-tile').count() == 6
          and 'partite in carriera' in vs and ' su ' in vs and p.locator('.vs-row').count() >= 1 and 'rispetto alla' in vs, vs[:300])
    big = p.inner_text('.rv-big')
    check('scheda stesso ruolo: quanti hanno fatto Over sulla mia linea, in questa stagione', ' su 3' in big and 'hanno fatto Over' in big
          and 'partite di ' in big and 'questa stagione' in p.inner_text('.rv-sec h2'), big)
    check('scheda stesso ruolo: elenco chiuso, si vede il riepilogo', p.is_visible('.rv-toggle') and not p.is_visible('.rv-list')
          and 'Over sulla loro linea' in p.inner_text('.rv-sec') and '(3)' in p.inner_text('.rv-toggle'))
    p.tap('.rv-toggle')
    check('scheda stesso ruolo: il pulsante apre l’elenco', p.is_visible('.rv-list') and p.get_attribute('.rv-toggle', 'aria-expanded') == 'true')
    rv = p.inner_text('.rv-sec') if p.locator('.rv-sec').count() else ''
    check('scheda: stesso ruolo contro l’avversario (linea, fatto, Over/Under)', 'Giannis Antetokounmpo' in rv and 'linea 37,5 · fatto 44' in rv
          and 'OVER' in rv and 'UNDER' in rv and 'linea non disponibile' in rv and 'Over sulla loro linea\n1 su 2' in rv and 'MIL' in rv, rv[:400])
    check('scheda: nomi delle squadre non tradotti', 'Milwaukee' not in rv and p.locator('.rv-row').count() == 3)
    check('scheda stesso ruolo: ✓/✗ sulla mia linea per ogni giocatore', p.locator('.rv-row .rv-mine').count() == 3
          and p.locator('.rv-row .rv-mine.over').count() == int(big.split(' su ')[0]))
    p.tap('.rv-toggle')
    check('scheda stesso ruolo: si richiude', not p.is_visible('.rv-list') and 'Vedi giocatore per giocatore' in p.inner_text('.rv-toggle'))
    p.tap('.vw-chip.sq >> text=Casa')
    check('scheda: filtro casa/trasferta', p.get_attribute('.vw-chip.sq >> text=Casa', 'aria-pressed') == 'true')
    p.tap('text=Ripristina')
    check('scheda: ripristina la linea DraftKings', p.is_visible('text=Fonte: DraftKings'))
    p.screenshot(path='/tmp/ui-player-real.png', full_page=True)
    # Registro delle giocate: salvataggio rapido
    p.on('dialog', lambda d: d.accept('Sito 1') if d.type == 'prompt' else d.accept())
    p.tap('text=Gioca Over')
    p.wait_for_selector('.bt-sheet')
    check('giocata: quota proposta = DraftKings', p.input_value('.bt-sheet .bt-odds') != '')
    p.tap('.bt-sheet >> text=+ Sito')
    p.wait_for_selector('.bt-sheet >> text=Sito 1')
    p.tap('.bt-sheet >> text=10 €')
    check('giocata: vincita possibile calcolata', '€' in p.inner_text('.bt-info'))
    p.tap('.bt-sheet >> text=Salva giocata')
    p.wait_for_selector('.bt-sheet', state='detached')
    bets = p.evaluate("Object.keys(window.__MOCK.docs).filter(k => k.startsWith('users/u1/bets/'))")
    check('giocata: salvata sul conto dell\'utente', len(bets) == 1)
    b0 = p.evaluate(f"window.__MOCK.docs['{bets[0]}']") if bets else {}
    check('giocata: dati corretti (singola, 10 €, sito, aperta)', b0.get('kind') == 'single' and b0.get('stake') == 10 and b0.get('site') == 'Sito 1' and b0.get('status') == 'open' and len(b0.get('legs', [])) == 1)
    # schedina: due selezioni
    p.tap('text=Gioca Under')
    p.wait_for_selector('.bt-sheet')
    p.fill('.bt-sheet .bt-odds', '1,90'); p.tap('.bt-sheet >> text=+ Schedina')
    p.tap('.vw-chip.sq >> text=P+R')
    p.tap('text=Gioca Over'); p.wait_for_selector('.bt-sheet')
    p.fill('.bt-sheet .bt-odds', '1,90'); p.tap('.bt-sheet >> text=+ Schedina')
    p.wait_for_selector('.bt-slipbar')
    check('schedina: barra con 2 selezioni e quota 3,61', '2 selezioni' in p.inner_text('.bt-slipbar') and '3,61' in p.inner_text('.bt-slipbar'))
    p.tap('.bt-slipbar'); p.wait_for_selector('.bt-sheet >> text=Salva schedina')
    p.tap('.bt-sheet >> text=10 €'); p.tap('.bt-sheet .bt-chips >> text=Altro'); p.tap('.bt-sheet >> text=Salva schedina')
    p.wait_for_selector('.bt-slipbar', state='detached')
    multi = p.evaluate("Object.values(window.__MOCK.docs).filter(d => d.kind === 'multi')")
    check('schedina: salvata come doppia con quota 3,61', len(multi) == 1 and abs(multi[0]['odds'] - 3.61) < 1e-9 and len(multi[0]['legs']) == 2)
    # pagina Giocate
    p.tap('button[aria-label=Indietro]')
    p.tap('nav.ap-tabs >> text=Giocate')
    p.wait_for_selector('.bt-card')
    check('giocate: 2 aperte', p.locator('.bt-card').count() == 2)
    # bilancio sito per sito
    rows = p.locator('.bt-st-r')
    check('giocate: bilancio per sito (Sito 1 e Altro)', rows.count() == 2 and {rows.nth(i).locator('b').inner_text() for i in range(2)} == {'Sito 1', 'Altro'})
    p.locator('.bt-st-r', has_text='Altro').click()
    check('giocate: solo il sito scelto', p.locator('.bt-card').count() == 1 and 'Altro' in p.inner_text('.bt-site-h')
          and p.get_attribute('.bt-sites >> text=Altro', 'aria-pressed') == 'true' and 'Imposta capitale su Altro' in p.inner_text('body'))
    p.tap('.bt-sites >> text=Tutti i siti')
    check('giocate: di nuovo tutti i siti', p.locator('.bt-card').count() == 2 and p.locator('.bt-sitetab').count() == 1)
    p.tap('.bt-card >> nth=0 >> text=Vinta')
    p.wait_for_selector('text=Aperte (1)')
    p.tap('text=Storico (1)')
    check('giocate: vinta nello storico con profitto', p.is_visible('.bt-card >> text=Vinta') and p.is_visible('.bt-kpi >> text=+'))
    p.screenshot(path='/tmp/ui-bets.png', full_page=True)
    # Assistente "Chiedi"
    p.tap('.ap-ask')
    p.wait_for_selector('.ak-sheet')
    check('chiedi: si apre con il messaggio di aiuto', 'Ciao' in p.inner_text('.ak-list') and 'object' not in p.inner_text('.ak-list'))
    p.tap('.ak-chips >> text=Over consigliati di oggi')
    p.wait_for_selector('.ak-msg.bot .ak-item')
    check('chiedi: Over consigliati (4)', p.locator('.ak-msg.bot >> nth=0').locator('.ak-item').count() == 4)
    p.fill('.ak-form input', 'Castle over 16,5 punti quota 1,95')
    p.keyboard.press('Enter')
    p.wait_for_selector('.ak-msg.bot >> nth=1')
    t = p.inner_text('.ak-msg.bot >> nth=1')
    check('chiedi: risposta su giocatore con quota minima e valore', 'quota minima 2,00' in t and 'valore atteso' in t)
    p.screenshot(path='/tmp/ui-ask.png')
    w = p.evaluate("Array.from(document.querySelectorAll('.ak-chips .vw-chip')).every(c => { const r = c.getBoundingClientRect(); return r.right <= window.innerWidth && r.left >= 0; })")
    check('chiedi: domande suggerite tutte visibili (vanno a capo)', w)
    p.tap('.ak-head >> text=Svuota')
    check('chiedi: Svuota cancella la conversazione', p.locator('.ak-msg.me').count() == 0 and 'Ciao' in p.inner_text('.ak-list'))
    check('chiedi: Svuota nascosto a chat vuota', not p.is_visible('.ak-head >> text=Svuota'))
    p.fill('.ak-form input', 'Castle over 16,5 punti quota 1,95'); p.keyboard.press('Enter')
    p.wait_for_selector('.ak-msg.bot .ak-item')
    p.tap('.ak-msg.bot >> nth=0 >> .ak-item')
    p.wait_for_selector('.ak-sheet', state='detached')
    p.wait_for_selector('text=Stephon Castle')
    check('chiedi: tocco sul risultato apre la scheda del giocatore', p.is_visible('text=Stephon Castle'))
    # Altro → doppia doppia / tripla doppia (dal registro del giocatore, come lo calcola l'app)
    _cas = next(x for fn in ('board_game.json', 'board_game2.json') for x in json.load(open(os.path.join(FX, fn)))['players'] if x['name'] == 'Stephon Castle')
    _pl = [r for r in _cas['log'] if (r[3] or 0) > 0][:10]
    _tens = lambda r: [v for v in (r[4], r[5], r[6], r[7], r[8]) if (v or 0) >= 10]
    _dd = sum(len(_tens(r)) >= 2 for r in _pl)
    p.tap('.vw-row >> text=Altro'); p.wait_for_selector('.dd-sec')
    big = p.inner_text('.dd-sec .rv-big')
    check('altro: doppia doppia ultime 10 (come a mano)', big.startswith(f'{_dd} su {len(_pl)}') and 'Doppia doppia' in big
          and p.locator('.dd-chip').count() == 6 and p.locator('.dd-row').count() == len(_pl), (big, _dd, len(_pl)))
    first = p.inner_text('.dd-row >> nth=0')
    _t0 = _tens(_pl[0])
    check('altro: per ogni partita sì/no e le statistiche in doppia cifra', ('DD sì' in first) == (len(_t0) >= 2) and (not _t0 or f'{int(_t0[0])} ' in first), first)
    p.tap('.dd-sec >> text=Tripla doppia (TD)'); p.tap('.dd-chip:has(small:text-is("L50"))')
    _p50 = [r for r in _cas['log'] if (r[3] or 0) > 0][:50]
    check('altro: tripla doppia ultime 50', p.inner_text('.dd-sec .rv-big').startswith(f"{sum(len(_tens(r)) >= 3 for r in _p50)} su {len(_p50)}"), p.inner_text('.dd-sec .rv-big'))
    p.locator('.dd-sec').screenshot(path='/tmp/ui-dd.png')
    p.tap('.dd-chip >> text=H2H')
    check('altro: testa a testa contro l’avversario', p.locator('.dd-row').count() == len([r for r in _cas['h2hLog'] if (r[3] or 0) > 0]))
    p.tap('.vw-row >> text=Principali'); p.wait_for_selector('.pl-ou')
    check('altro: si torna ai mercati con la linea', p.locator('.dd-sec').count() == 0 and p.is_visible('.pl-ou'))
    # senza un compagno: il grafico usa solo le partite in cui mancava
    bars0 = p.locator('.pl-chart .bar, .pl-chart rect').count()
    p.locator('.wo-pick select').scroll_into_view_if_needed()
    y0 = p.evaluate('scrollY'); top0 = p.evaluate("document.querySelector('.wo-pick select').getBoundingClientRect().top")
    p.select_option('.wo-pick select', 'm1')
    p.wait_for_selector('.wo-sum')
    top1 = p.evaluate("document.querySelector('.wo-pick select').getBoundingClientRect().top")
    check('scheda: scegliendo il compagno la pagina resta ferma sul grafico', y0 > 300 and abs(top1 - top0) < 2, (y0, top0, top1))
    p.tap('.vw-chip.sq >> text=L20')
    top2 = p.evaluate("document.querySelector('.wo-pick select').getBoundingClientRect().top")
    check('scheda: cambiando campione la pagina resta ferma', abs(top2 - top0) < 2, (top0, top2))
    p.tap('.vw-chip.sq >> text=L10')
    ws = p.inner_text('.wo-sum')
    bars1 = p.locator('.pl-chart .bar, .pl-chart rect').count()
    check('scheda: senza il compagno (5 partite, grafico ridotto)', ws.startswith('Senza Compagno Prova: 5 partite') and ' su 5' in ws and bars1 < bars0, (ws, bars0, bars1))
    p.screenshot(path='/tmp/ui-player-without.png', full_page=True)
    p.tap('.wo-mode >> text=Con il compagno')
    wc = p.inner_text('.wo-sum')
    check('scheda: con il compagno (le altre 5 partite)', wc.startswith('Con Compagno Prova: 5 partite') and ' su 5' in wc
          and p.get_attribute('.wo-pick select', 'aria-label') == 'Partite con il compagno' and p.locator('.pl-chart .bar, .pl-chart rect').count() == bars1, wc)
    p.tap('.wo-mode >> text=Senza il compagno')
    check('scheda: di nuovo senza il compagno', p.inner_text('.wo-sum').startswith('Senza Compagno Prova'))
    p.select_option('.wo-pick select', '')
    check('scheda: senza il compagno → di nuovo tutte le partite', p.locator('.wo-sum').count() == 0 and p.locator('.pl-chart .bar, .pl-chart rect').count() == bars0)
    p.wait_for_selector('text=Con e senza i compagni')
    ww = p.inner_text('.ww-row >> nth=1')
    check('con/senza: compagno fuori stasera, 5 partite con e 5 senza', 'Compagno Prova' in ww and 'Fuori stasera' in ww and ww.count('/5') == 2, ww)
    p.tap('button[aria-label=Indietro]')
    # Verifica (dati di esempio con esiti)
    p.evaluate("""window.__MOCK.docs['sports/nba/meta/verification'] = {'30': {total: {n: 4, won: 3, rate: 0.75}, byMarket: {pts: {n: 3, won: 2, rate: 0.6667}, pra: {n: 1, won: 1, rate: 1}}, bySide: {over: {n: 3, won: 2, rate: 0.6667}, under: {n: 1, won: 1, rate: 1}}, nOdds: 3, roi: 0.1233, bands: [{from: 0.55, n: 4, expected: 0.58, real: 0.75}]},
      '7': {total: {n: 0, won: 0, rate: null}, byMarket: {}}, tutto: {total: {n: 4, won: 3, rate: 0.75}, byMarket: {}},
      days: [{date: '2026-12-07', picks: [{name: 'Prova Uno', market: 'pts', line: 20.5, result: 'vinto', actual: 24}, {name: 'Prova Due', market: 'pts', line: 10.5, result: 'non giocato', actual: null}],
        safe: [{name: 'Sicura Tre', market: 'reb', line: 4.5, result: 'vinto', actual: 7}]}]}""")
    p.evaluate("window.__MOCK.docs['sports/nba/meta/verification']['30'].safe = {n: 9, won: 8, rate: 0.8889}")
    p.evaluate("""window.__MOCK.docs['sports/nba/meta/verification'].report = {'star|pts|over': {n: 42, won: 19, rate: 0.4524, promised: 0.62, status: 'sospeso'},
      'safe|reb|over': {n: 35, won: 33, rate: 0.9429, promised: 0.91, status: 'attivo'}, 'star|ast|under': {n: 6, won: 4, rate: 0.6667, promised: 0.6, status: 'in prova'}}""")
    p.tap('nav.ap-tabs >> text=Verifica')
    p.wait_for_selector('text=Per mercato')
    check('verifica: totale e percentuale', p.is_visible('text=3 su 4') and p.is_visible('text=75%'))
    check('verifica: esiti giorno per giorno', p.is_visible('text=vinto (24)') and p.is_visible('text=non giocato'))
    check('verifica: niente selettore data', p.locator('.vw-date').count() == 0)
    rc = p.inner_text('.rc-card')
    check('verifica: pagella dei mercati, prima i sospesi', p.locator('.rc-row').count() == 3 and p.locator('.rc-row.off').count() == 1
          and p.inner_text('.rc-row >> nth=0').startswith('★ Over · Punti') and 'vinte 19 su 42' in rc and 'Sicure · Rimbalzi' in rc and 'in prova' in rc.lower(), rc)
    check('verifica: NBA sicure contate a parte', p.is_visible('text=NBA sicure: 8/9') and p.is_visible('text=✓ Sicura Tre Over 4,5 Rimbalzi') and p.is_visible('text=vinto (7)'))
    vq = p.inner_text('.vq')
    check('verifica: rendimento alla quota vera, Over/Under, probabilità contro risultati', '+12,3%' in vq and 'Under: 1/1' in vq and '75% su 4' in vq, vq)
    p.tap('nav.ap-tabs >> text=Home')
    # partite
    p.tap('nav.ap-tabs >> text=Partite')
    p.wait_for_selector('.vw-game')
    check('partite: 2 partite del giorno', p.locator('.vw-game').count() == 2)
    p.wait_for_selector('.vw-av.tl.lg img')
    check('loghi: logo della squadra (Memphis) al posto della sigla', p.locator('.vw-av.tl.lg').count() == 1)
    ratio = p.evaluate("(() => { const b = document.querySelector('.vw-av.tl.lg'), i = b.querySelector('img'); return i.getBoundingClientRect().width / b.getBoundingClientRect().width; })()")
    check('loghi: il logo riempie il cerchio (bug del logo minuscolo)', ratio >= 0.8, ratio)
    check('loghi: logo non disponibile → restano sigla e colore', p.locator('.vw-av.tl:not(.lg)').count() == 3)
    check('partite: punteggio live della partita in corso', p.is_visible('text=66 – 70') and p.is_visible('text=IN CORSO · 3° quarto 5:12'))
    # mercati di squadra: solo per la partita non ancora iniziata
    p.screenshot(path='/tmp/ui-games.png', full_page=True)
    check('squadre: mercati solo prima dell\'inizio', p.locator('.vw-tm-box').count() == 1)
    g80 = TM['401937080']
    check('squadre: probabilità del vincente come il server', f"{round(g80['ml']['p'][0] * 100)}%" in p.inner_text('.vw-tm-box'))
    p.tap('.vw-tm-row >> nth=1 >> .vw-tm >> nth=1')   # handicap della squadra di casa
    p.wait_for_selector('.bt-stepper')
    h0 = p.inner_text('.bt-sheet .bt-sub')
    check('squadre: scheda con probabilità e quota minima', f"probabilità {round(g80['spread']['p'][0] * 100)}%" in h0 and 'quota minima' in h0, h0)
    check('squadre: quota proposta = prezzo di riferimento', p.input_value('.bt-sheet .bt-odds') != '')
    p.tap('button[aria-label="Meno mezzo punto"]'); p.tap('button[aria-label="Meno mezzo punto"]')
    h1 = p.inner_text('.bt-sheet .bt-sub')
    check('squadre: linea alternativa → probabilità ricalcolata, quota da scrivere', h1 != h0 and p.input_value('.bt-sheet .bt-odds') == '', h1)
    p.fill('.bt-sheet .bt-odds', '2,20'); p.tap('.bt-sheet >> text=10 €'); p.tap('.bt-sheet >> text=Salva giocata')
    p.wait_for_selector('.bt-sheet', state='detached')
    tb = p.evaluate("Object.values(window.__MOCK.docs).filter(d => d.legs && d.legs[0] && d.legs[0].team === true)")
    exp_line = g80['spread']['line'] - 1
    check('squadre: giocata salvata con selezione di squadra', len(tb) == 1 and tb[0]['legs'][0]['market'] == 'spread' and tb[0]['legs'][0]['side'] == 'home'
          and abs(tb[0]['legs'][0]['line'] - exp_line) < 1e-9 and tb[0]['odds'] == 2.2 and 'handicap' in tb[0]['desc'], tb)
    # quintetti sul campo da basket
    p.tap('.vw-game >> nth=1 >> .bk-btn'); p.wait_for_selector('.vw-game >> nth=1 >> .bk-court')
    tops = p.evaluate("[...document.querySelectorAll('.vw-game:nth-child(2) .bk-pl')].map(e => [e.classList.contains('home'), parseFloat(e.style.top)])")
    check('quintetti: campo da basket con 5 + 5 giocatori', len(tops) == 10 and sum(1 for h_, _ in tops if h_) == 5, tops)
    check('quintetti: casa nella metà in basso, trasferta in alto', all((t > 50) == h_ for h_, t in tops), tops)
    ck = p.inner_text('.vw-game >> nth=1 >> .bk-wrap')
    check('quintetti: in dubbio segnalato, nota sul quintetto ufficiale', 'In dubbio' in ck and 'palla a due' in ck and p.locator('.vw-game >> nth=1 >> .bk-face i').count() == 10, ck[:300])
    p.locator('.vw-game >> nth=1 >> .bk-wrap').screenshot(path='/tmp/ui-court.png')
    p.tap('.vw-game >> nth=1 >> .bk-btn')
    check('quintetti: si richiude', p.locator('.vw-game >> nth=1 >> .bk-court').count() == 0)
    # tocco sul giocatore: si va ai props della partita, sulla sua riga (evidenziata)
    p.tap('.vw-game >> nth=1 >> .bk-btn'); p.wait_for_selector('.vw-game >> nth=1 >> .bk-pl')
    pid0 = p.get_attribute('.vw-game >> nth=1 >> .bk-pl.home >> nth=0', 'data-pid')
    p.locator('.vw-game >> nth=1 >> .bk-pl.home >> nth=0').click()
    p.wait_for_selector('.vw-prop.hl'); p.wait_for_timeout(700)
    inview = p.evaluate("(() => { const r = document.querySelector('.vw-prop.hl').getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; })()")
    check('quintetti: tocco sul giocatore → sua riga nei props, visibile ed evidenziata', inview and p.locator('.bk-props').count() == 1
          and p.get_attribute('.vw-prop.hl', 'data-pid') == pid0, (inview, pid0))
    p.locator('.bk-props .bk-pl.away >> nth=0').click(); p.wait_for_timeout(700)
    check('props: tocco sul campo → riga del giocatore', p.locator('.vw-prop.hl').count() >= 1)
    # ritmo e matchup della partita
    p.tap('nav.ap-tabs >> text=Partite'); p.wait_for_selector('.vw-game')
    gi = [g['id'] for g in day['games']].index('401937079')
    p.tap(f'.vw-game >> nth={gi} >> .mt-btn'); p.wait_for_selector(f'.vw-game >> nth={gi} >> .mt-card')
    mt = p.inner_text(f'.vw-game >> nth={gi} >> .mt-card')
    check('partita: ritmo (possessi e posizione) e partita prevista', '104,6' in mt and '99,6' in mt and '3ª più veloce' in mt and '102,1' in mt and 'Partita prevista' in mt, mt[:300])
    check('partita: cosa concede ogni squadra ai ruoli (2 tabelle × 12)', p.locator(f'.vw-game >> nth={gi} >> .mt-cell').count() == 24
          and 'cosa concede atl ai ruoli di bos' in mt.lower() and 'Centri' in mt, mt[-500:])
    check('partita: matchup migliori, dal più favorevole', p.locator(f'.vw-game >> nth={gi} >> .mt-row').count() == 3
          and 'Neemias Queta' in p.inner_text(f'.vw-game >> nth={gi} >> .mt-row >> nth=0') and 'PRA +31%' in mt and 'Jalen Johnson' in p.inner_text(f'.vw-game >> nth={gi} >> .mt-row >> nth=1'), mt[:400])
    p.locator(f'.vw-game >> nth={gi} >> .mt-card').screenshot(path='/tmp/ui-matchup.png')
    p.tap(f'.vw-game >> nth={gi} >> .mt-row >> nth=1'); p.wait_for_selector('.pl-ou')
    check('matchup: tocco → scheda del giocatore sul mercato', p.is_visible('text=Jalen Johnson') and p.locator('.vw-chip.sq[aria-pressed=true] >> text=REB').count() + p.locator('text=Rimbalzi').count() >= 1)
    p.tap('button[aria-label=Indietro]')
    p.tap('nav.ap-tabs >> text=Partite'); p.wait_for_selector('.vw-game')
    p.tap('.vw-game >> nth=1 >> .vw-game-head')
    p.wait_for_selector('.vw-prop')
    check('partite → props filtrato sulla partita', p.locator('.vw-prop').count() >= 10)
    check('props della partita: quintetti in alto', p.locator('.bk-props .bk-pl').count() == 10)
    p.fill('input[type=search]', 'jokic')
    p.wait_for_selector('.lg-card')
    check('ricerca: giocatore di tutta la lega (anche senza accenti)', 'Nikola Jokić' in p.inner_text('.lg-card') and '29,1' in p.inner_text('.lg-card'))
    p.fill('input[type=search]', 'cast')
    p.wait_for_timeout(200)
    check('ricerca: chi gioca stanotte resta nel tabellone, non nella lega', p.locator('.lg-card').count() == 0 and p.locator('.vw-prop').count() >= 1)
    p.fill('input[type=search]', '')
    first = p.inner_text('.vw-prop >> nth=0')
    p.tap('.vw-prop >> nth=0 >> button[aria-label="Linea più mezzo punto"]')
    check('props: linea modificabile con ricalcolo', p.inner_text('.vw-prop >> nth=0') != first)
    check('props: percentuale contro l’avversario per ogni giocatore', p.locator('.vw-prop').count() == p.locator('.vw-prop .vw-rate:has-text("vs ")').count())
    p.tap('text=Combo'); p.tap('.vw-chip.sq >> text=PRA')
    p.tap('text=Solo suggeriti')
    stars = p.locator('.vw-prop').count()
    check('props: solo suggeriti su PRA mostra la stella di Champagnie', stars == 1 and p.is_visible('.vw-prop >> text=Julian Champagnie'), stars)
    p.screenshot(path='/tmp/ui-props-real.png', full_page=True)
    p.tap('text=Solo suggeriti')
    p.tap('button[aria-label="Giorno successivo"]')
    p.wait_for_selector('text=Nessuna partita NBA')
    check('giorno senza dati: messaggio chiaro', True)
    # ── Eurolega: stesse schermate dell'NBA, dati dell'Eurolega ──
    el_imgs = []
    p.route('https://media-cdn.incrowdsports.com/**', lambda r: (el_imgs.append(r.request.url), r.fulfill(status=200, content_type='image/png', body=PNG))[1])
    p.route('https://media-cdn.cortextech.io/**', lambda r: (el_imgs.append(r.request.url), r.fulfill(status=200, content_type='image/png', body=PNG))[1])
    p.tap('nav.ap-tabs >> text=Home')
    p.tap('.ap-seg >> text=Eurolega')
    p.wait_for_selector('.vw-el-note')
    hm = p.inner_text('main') if p.locator('main').count() else p.inner_text('body')
    check('eurolega home: niente ★, spiegazione, giornata giusta', 'Giocate consigliate' not in hm and 'niente ★' in p.inner_text('.vw-el-note')
          and p.locator('.vw-pick:not(.vw-safe)').count() == 0 and 'NBA sicure' not in hm, hm[:300])
    el_m = el_day['games'][0]['matchups']
    check('eurolega home: matchup migliori', (p.locator('.mt-home .mt-row').count() == len(el_m)) if el_m else not p.is_visible('text=Matchup migliori'), len(el_m))
    p.tap('nav.ap-tabs >> text=Partite'); p.wait_for_selector('.vw-game')
    eg = p.inner_text('.vw-game')
    check('eurolega partite: Barca @ Partizan, niente mercati di squadra NBA', 'Barca' in eg and 'Partizan' in eg and p.locator('.vw-game .vw-tm-box, .vw-game .vw-tm-note').count() == 0, eg[:200])
    p.wait_for_timeout(300)
    check('eurolega: stemmi ufficiali (non i loghi NBA)', any('crest.png' in u for u in el_imgs) and p.locator('.vw-game .vw-av.tl img').count() == 2, el_imgs[:3])
    p.tap('.vw-game >> .mt-btn'); p.wait_for_selector('.vw-game >> .mt-card')
    mtc = p.inner_text('.vw-game >> .mt-card')
    pi = el_day['games'][0]['paceInfo']
    check('eurolega: ritmo e cosa concede ai ruoli', str(pi['expected']).replace('.', ',') in mtc and p.locator('.vw-game .mt-cell').count() == 24, mtc[:200])
    p.tap('.vw-game >> .vw-game-head'); p.wait_for_selector('.vw-prop')
    check('eurolega props: giocatori della partita', p.locator('.vw-prop').count() >= 15)
    top = el_game['players'][0]
    p.tap(f'.vw-prop[data-pid="{top["id"]}"] >> .top'); p.wait_for_selector('.pl-ou')
    ou = p.inner_text('.pl-ou >> nth=0')
    same = any(f"OVER {str(m['line']).replace('.', ',')}" in ou and f"{round(m['p'] * 100)}%" in ou for m in top['markets'].values())
    check('eurolega scheda: giocatore, linea stimata, probabilità del server', p.is_visible(f'text={top["name"]}') and p.is_visible('text=Fonte: stimata (proiezione)') and same, ou)
    check('eurolega scheda: stesso ruolo e con/senza compagno', p.locator('.rv-sec').count() == 1 and p.locator('.wo-mode').count() == 1
          and 'l’Eurolega' in p.inner_text('.rv-sec') and 'DraftKings' not in p.inner_text('.rv-sec') and p.is_visible('text=Eurolega: niente ★')
          and 'DraftKings' not in p.inner_text('.pl-sec >> nth=0'))
    p.tap('text=Gioca Over'); p.wait_for_selector('.bt-sheet')
    p.fill('.bt-sheet .bt-odds', '1,80'); p.tap('.bt-sheet >> text=10 €'); p.tap('.bt-sheet >> text=Salva giocata')
    p.wait_for_selector('.bt-sheet', state='detached')
    elb = p.evaluate("Object.values(window.__MOCK.docs).filter(d => d.legs && d.legs[0] && d.legs[0].sport === 'euroleague')")
    check('eurolega: giocata salvata come Eurolega (si chiude con i tabellini dell’Eurolega)', len(elb) == 1 and elb[0]['legs'][0]['gameId'] == 'E2026_900'
          and elb[0]['legs'][0]['playerId'] == top['id'], elb)
    p.screenshot(path='/tmp/ui-el-player.png', full_page=True)
    p.tap('button[aria-label=Indietro]')
    p.tap('.ap-seg >> text=NBA'); p.wait_for_selector('text=Nessuna partita NBA')
    check('di nuovo NBA: torna la giornata NBA di prima', p.is_visible('text=Nessuna partita NBA'))
    # ── Calcio ──
    espn = []
    p.route('https://upload.wikimedia.org/**', lambda r: r.fulfill(status=200, content_type='image/png', body=PNG))
    p.route('https://thumb.wikimedia.org/**', lambda r: r.fulfill(status=200, content_type='image/png', body=PNG))
    espn_faces = []
    p.route('https://a.espncdn.com/i/headshots/soccer/**', lambda r: (espn_faces.append(r.request.url), r.fulfill(status=200, content_type='image/png', body=PNG) if '/257058.png' in r.request.url else r.fulfill(status=404, body=''))[1])
    p.route('https://site.api.espn.com/**', lambda r: (espn.append(r.request.url), r.fulfill(status=200, content_type='application/json',
            headers={'access-control-allow-origin': '*'}, body=json.dumps(slive))))
    p.tap('nav.ap-tabs >> text=Home')
    p.tap('.ap-seg >> text=Calcio')
    p.wait_for_selector('.sc-pick')
    check('calcio home: consigliati del giorno', p.locator('.sc-pick').count() == len(spicks), (p.locator('.sc-pick').count(), len(spicks)))
    wd = p.inner_text('.sc-withdrawn')
    check('calcio home: ritirati (non titolari) a parte, non tra i consigliati', 'Ritirati' in wd and 'Panchinaro almeno 1 tiro · Genoa – Torino' in wd
          and 'Panchinaro' not in ' '.join(p.locator('.sc-pick').all_inner_texts()), wd)
    check('calcio home: probabilità e quota minima', f"{round(spicks[0]['p'] * 100)}%" in p.inner_text('.sc-pick >> nth=0') and 'quota minima' in p.inner_text('.sc-pick >> nth=0'))
    p.screenshot(path='/tmp/sc-home.png', full_page=True)
    check('calcio: data del giorno', p.is_visible('text=mar 8 dic · Oggi'))
    p.tap('nav.ap-tabs >> text=Partite')
    p.wait_for_selector('.sc-row')
    check('calcio partite: competizione e partite', p.is_visible('.sc-league-h >> text=Serie A') and p.locator('.sc-row').count() == len(sfx))
    p.screenshot(path='/tmp/sc-day.png', full_page=True)
    live_row = p.locator('.sc-row').nth(1)
    check('calcio live: risultato e stato dal telefono (ESPN)', "63'" in live_row.inner_text() and '2' in live_row.inner_text() and '1' in live_row.inner_text(), live_row.inner_text())
    check('calcio live: letta solo la competizione in corso', espn and all(u.endswith('/soccer/ita.1/scoreboard?dates=20261208') for u in espn), espn)
    live_row.tap(); p.wait_for_selector('.sc-head')
    check('calcio live: scheda con risultato e minuto, giocate chiuse', '2 – 1' in p.inner_text('.sc-head') and "63'" in p.inner_text('.sc-head')
          and p.is_visible('text=Partita in corso'))
    p.tap('.sc-tabs [data-k=arbitro]'); p.wait_for_selector('.sc-refwrap select')
    check('calcio arbitro non comunicato: elenco degli arbitri del campionato', p.locator('.sc-refwrap option').count() == 3 and p.locator('.sc-ref').count() == 0)
    p.select_option('.sc-refwrap select', 'Marco Guida'); p.wait_for_selector('.sc-ref')
    check('calcio arbitro scelto a mano: medie', all(x in p.inner_text('.sc-ref') for x in ('Marco Guida', '11 partite', '22,8', 'scelto da te')), p.inner_text('.sc-ref'))
    check('calcio arbitro scelto a mano: falli e gialli attesi con questo arbitro', 'Con questo arbitro' in p.inner_text('.sc-ref') and 'senza contare l’arbitro' in p.inner_text('.sc-ref'))
    p.tap('.sc-tabs [data-k=esito]')
    p.tap('button[aria-label=Indietro]'); p.wait_for_selector('.sc-row')
    p.fill('input[type=search]', 'genoa'); p.wait_for_timeout(100)
    check('calcio partite: ricerca squadra', p.locator('.sc-row').count() == 1)
    p.tap('.sc-row')
    p.wait_for_selector('.sc-head')
    check('calcio partita: intestazione e fonte', 'Genoa' in p.inner_text('.sc-head') and p.is_visible('text=Quote di riferimento'))
    p.screenshot(path='/tmp/sc-match.png', full_page=True)
    sb0 = sdocs[f'sports/soccer/days/2026-12-08/matches/{sfx[0]["id"]}']
    check('calcio partita: le 3 giocate subito in alto', len(sb0['top']) >= 1 and p.locator('.sc-top-row').count() == len(sb0['top'])
          and sb0['top'][0]['label'] in p.inner_text('.sc-top') and f"{round(sb0['top'][0]['p'] * 100)}%" in p.inner_text('.sc-top'), (sb0['top'], p.inner_text('.sc-top') if p.locator('.sc-top').count() else ''))
    p.tap('.sc-top-row >> nth=0 >> text=Gioca'); p.wait_for_selector('.bt-sheet')
    check('calcio 3 giocate: apre la giocata giusta', sb0['top'][0]['label'].split(' ')[-1] in p.inner_text('.bt-sheet'), p.inner_text('.bt-sheet h2'))
    p.mouse.click(5, 5); p.wait_for_selector('.bt-sheet', state='detached')
    check('calcio partita: sette sezioni', p.locator('.sc-tabs .vw-chip').count() == 7)
    g0 = sdocs[f'sports/soccer/days/2026-12-08/matches/{sfx[0]["id"]}']['goals']['ft']
    check('calcio esito: 1X2 come il server', f"{round(g0['1'] * 100)}%" in p.inner_text('.vw-tm-box'))
    p.tap('.vw-tm-row >> nth=0 >> .vw-tm >> nth=1')    # pareggio
    p.wait_for_selector('.bt-sheet')
    check('calcio giocata: quota proposta = quota di riferimento del pareggio', p.input_value('.bt-sheet .bt-odds') != '')
    p.tap('.bt-sheet >> text=10 €'); p.tap('.bt-sheet >> text=Salva giocata')
    p.wait_for_selector('.bt-sheet', state='detached')
    sb_ = p.evaluate("Object.values(window.__MOCK.docs).filter(d => d.legs && d.legs[0] && d.legs[0].sport === 'soccer')")
    check('calcio giocata: salvata con la selezione giusta', len(sb_) == 1 and sb_[0]['legs'][0]['kind'] == 'goals' and sb_[0]['legs'][0]['key'] == 'X'
          and sb_[0]['legs'][0]['gameId'] == sfx[0]['id'] and sb_[0]['desc'] == 'Pareggio' and sb_[0]['date'] == '2026-12-08', sb_)
    p.tap('.sc-tabs [data-k=gol]'); p.wait_for_selector('text=Gol/NoGol')
    check('calcio gol: Over/Under e Gol/NoGol', p.is_visible('text=Over 2,5') and p.is_visible('text=No Gol'))
    p.tap('.sc-tabs [data-k=stat]'); p.wait_for_selector('text=Tiri in porta')
    p.screenshot(path='/tmp/sc-stat.png', full_page=True)
    secs = p.locator('.sc-body > section').all_inner_texts()
    check('calcio statistiche: partita e una sezione per squadra', len(secs) == 3 and secs[0].startswith('Partita') and 'Genoa' in secs[1][:20] and 'Torino' in secs[2][:20]
          and all(all(x in s for x in ('Angoli', 'Cartellini gialli', 'Tiri', 'Tiri in porta', 'Falli', 'Over', 'Under')) for s in secs), [s[:40] for s in secs])
    # Squadre: produce / concede, casa / trasferta
    p.tap('.sc-tabs [data-k=squadre]'); p.wait_for_selector('.sc-prof')
    t0 = sb0['teams']['home']
    sq = p.inner_text('.sc-body > section >> nth=0')
    check('calcio squadre: produce e concede (Genoa in casa)', 'produce' in sq.lower() and 'concede' in sq.lower() and p.locator('.sc-body > section').count() == 2
          and p.get_attribute('.sc-body > section >> nth=0 >> .vw-chip >> nth=1', 'aria-pressed') == 'true'
          and ('%g' % t0['home']['for']['sh']).replace('.', ',') in sq and ('%g' % t0['home']['against']['fo']).replace('.', ',') in sq and 'subiti' in sq, sq[:500])
    p.tap('.sc-body > section >> nth=1 >> .vw-chip >> nth=0')
    check('calcio squadre: tutte le partite con le ultime', 'ultime partite' in p.inner_text('.sc-body > section >> nth=1').lower() and p.locator('.sc-body > section >> nth=1 >> .vs-row').count() >= 1)
    p.screenshot(path='/tmp/sc-teams.png', full_page=True)
    # Formazioni: campetti con modulo, maglie e volti
    p.tap('.sc-tabs [data-k=form]'); p.wait_for_selector('.sc-pitch')
    check('calcio formazioni: due campetti da 11 con il modulo', p.locator('.sc-pitch').count() == 2 and p.locator('.sc-pitch >> nth=0 >> .sc-pl').count() == 11
          and '3-4-2-1' in p.inner_text('.sc-body') and '3-5-2' in p.inner_text('.sc-body'))
    p.wait_for_function("document.querySelectorAll('.sc-pitch .sc-face.ph img').length >= 3")
    check('calcio formazioni: volti (foto libere, poi ESPN) e maglie con numero', p.locator('.sc-pitch .sc-face.ph').count() == 3 and p.locator('.sc-pitch .sc-face.espn').count() == 1
          and p.locator('.sc-pitch .sc-shirt').count() == 19 and not any('/205653.png' in u for u in espn_faces)
          and p.is_visible('text=Foto: Wikimedia Commons'), p.locator('.sc-pitch .sc-face.ph').count())
    fo_txt = p.inner_text('.sc-body')
    check('calcio formazioni: formazione ufficiale quando esce', 'formazione ufficiale' in fo_txt and 'Esordiente' in fo_txt and 'Formazioni ufficiali di questa partita' in fo_txt)
    p.screenshot(path='/tmp/sc-pitch.png', full_page=True)
    # tocco sul giocatore del campetto → sezione Giocatori, sul suo riquadro
    p.locator('.sc-pitch >> nth=0 >> .sc-pl[aria-label^="Mitja Ilenič"], .sc-pitch >> nth=0 >> .sc-pl').nth(0)
    out_id = next(x['id'] for x in sb0['players']['home'] if x['role'] != 'POR')
    p.locator(f'.sc-pitch >> nth=0 >> .sc-pl[aria-label^="{next(x["name"] for x in sb0["players"]["home"] if x["id"] == out_id)}"]').click()
    p.wait_for_selector(f'.sc-player.hl[data-id="{out_id}"]'); p.wait_for_timeout(700)
    vis = p.evaluate(f"(() => {{ const r = document.querySelector('.sc-player.hl').getBoundingClientRect(); return r.top < innerHeight && r.bottom > 0; }})()")
    check('calcio campetto: tocco sul giocatore → sue statistiche in Giocatori', vis and p.get_attribute('.sc-tabs [data-k=gioc]', 'aria-pressed') == 'true')
    p.tap('.sc-tabs [data-k=form]'); p.wait_for_selector('.sc-pitch')
    gk = next(x['n'] for x in sdocs[f'sports/soccer/days/2026-12-08/matches/{sfx[0]["id"]}']['lineups']['home']['xi'] if x['pos'] == 'G')
    p.locator(f'.sc-pitch >> nth=0 >> .sc-pl[aria-label^="{gk}"]').click()
    p.wait_for_selector('text=per i portieri non ci sono statistiche')
    check('calcio campetto: portiere → avviso, si resta sul campetto', p.locator('.sc-pitch').count() == 2)
    # Arbitro
    p.tap('.sc-tabs [data-k=arbitro]'); p.wait_for_selector('.sc-ref')
    ar = p.inner_text('.sc-ref')
    check('calcio arbitro: nome e medie falli, gialli, rossi', 'Daniele Chiffi' in ar and '14 partite' in ar and '26,4' in ar and '4,9' in ar and 'campionato' in ar, ar)
    p.tap('.sc-tabs [data-k=gioc]'); p.wait_for_selector('.sc-player')
    p.screenshot(path='/tmp/sc-players.png', full_page=True)
    check('calcio giocatori: probabili titolari con mercati', p.locator('.sc-player').count() >= 10 and p.is_visible('.sc-pm >> text=In porta'))
    import soccer_data as _SD
    bch = p.locator(f'.sc-player[data-id="{_SD.BENCH["id"]}"]')
    check('calcio giocatori: con la formazione ufficiale, panchinari e titolari segnati', bch.count() == 1 and 'in panchina' in bch.inner_text()
          and p.locator('.sc-player .sc-in').count() >= 5)
    oth = p.locator(f'.sc-player[data-id="{_SD.OTHER["id"]}"]')
    check('calcio giocatori: titolare dell’ultima partita fuori dai probabili, con statistiche', p.is_visible('text=Altri titolari dell’ultima partita')
          and oth.count() == 1 and 'titolare nell’ultima partita' in oth.inner_text() and oth.locator('.sc-form').count() == 1)
    pf = p.inner_text('.sc-player >> nth=0')
    check('calcio giocatori: medie tiri, in porta, falli fatti e subiti', all(x in pf for x in ('TIRI', 'IN PORTA', 'FALLI FATTI', 'FALLI SUBITI')) or all(x in pf.upper() for x in ('TIRI', 'IN PORTA', 'FALLI FATTI', 'FALLI SUBITI')), pf[:300])
    p.tap('.sc-plast >> nth=0 >> summary')
    lt = p.inner_text('.sc-plast >> nth=0')
    p.locator('.sc-player >> nth=0').screenshot(path='/tmp/sc-plast.png')
    check('calcio giocatori: ultime partite leggibili (avversario per intero, data, minuti, tiri, falli)', 'object' not in lt and ('Torino' in lt or 'Genoa' in lt) and p.locator('.sc-plast >> nth=0 >> .sc-plast-t b').count() >= 5, lt[:200])
    y0 = p.evaluate('scrollY')
    p.tap('.sc-body > .vw-row >> text=In trasferta')
    check('calcio giocatori: filtro casa/trasferta (pagina ferma)', p.get_attribute('.sc-body > .vw-row >> text=In trasferta', 'aria-pressed') == 'true' and 'in trasferta' in p.inner_text('.sc-body .vw-tm-note >> nth=0') and abs(p.evaluate('scrollY') - y0) < 2)
    p.tap('.sc-body > .vw-row >> text=Tutte')
    p.tap('.sc-body > .vw-row >> text=Testa a testa')
    hh = p.inner_text('.sc-player >> nth=0')
    check('calcio giocatori: testa a testa contro l’avversaria (medie e partite, aperte)', 'contro Torino' in hh and 'TIRI' in hh.upper()
          and p.locator('.sc-player >> nth=0 >> details.sc-plast[open]').count() == 1 and 'Testa a testa: medie' in p.inner_text('.sc-body'), hh[:300])
    p.tap('.sc-body > .vw-row >> text=Tutte')
    p.tap('.sc-player >> nth=0 >> .vw-tm >> nth=0')
    p.wait_for_selector('.bt-sheet')
    check('calcio giocatore: scheda della giocata', 'in porta' in p.inner_text('.bt-sheet h2'))
    p.fill('.bt-sheet .bt-odds', '1,70'); p.tap('.bt-sheet >> text=+ Schedina')
    p.wait_for_selector('.bt-sheet', state='detached')
    check('calcio: selezione giocatore nella schedina', p.is_visible('text=Schedina · 1 selezione'))
    p.tap('button[aria-label=Indietro]')
    p.tap('nav.ap-tabs >> text=Props'); p.wait_for_selector('input[type=search]')
    p.fill('input[type=search]', 'traor'); p.wait_for_selector('.sc-player')
    check('calcio giocatori: ricerca tra i titolari del giorno', 'Traoré' in p.inner_text('.sc-player'))
    # Chiedi nel calcio: un giocatore (le schede si leggono solo quando servono) e una squadra
    p.tap('button:has-text("Chiedi")'); p.wait_for_selector('.ak-sheet')
    check('chiedi calcio: intestazione', 'Calcio' in p.inner_text('.ak-head'))
    p.fill('.ak-form input', 'Traoré'); p.press('.ak-form input', 'Enter')
    p.wait_for_selector('.ak-msg.bot >> nth=0')
    check('chiedi calcio: giocatore tra i titolari', 'tiro in porta' in p.inner_text('.ak-msg.bot >> nth=0'), p.inner_text('.ak-msg.bot >> nth=0'))
    p.fill('.ak-form input', 'Genoa'); p.press('.ak-form input', 'Enter')
    p.wait_for_selector('.ak-msg.bot >> nth=1')
    p.tap('.ak-msg.bot >> nth=1 >> .ak-item >> nth=0'); p.wait_for_selector('.sc-head')
    check('chiedi calcio: apre la partita', 'Genoa' in p.inner_text('.sc-head'))
    p.tap('button[aria-label=Indietro]')
    p.tap('nav.ap-tabs >> text=Verifica'); p.wait_for_selector('text=7 su 10')
    check('calcio verifica: riusciti e probabilità prevista', p.is_visible('text=7 su 10 · 70%') and p.is_visible('text=vinto (2)'))
    check('calcio verifica: ritirato (non titolare) mostrato, non conteggiato', p.is_visible('text=ritirato (non titolare)') and p.is_visible('text=7 su 10 · 70%'))
    p.tap('nav.ap-tabs >> text=Giocate'); p.wait_for_selector('.bt-card')
    p.tap('.ap-seg >> text=Aperte'); p.wait_for_timeout(300)
    cards = [p.inner_text(f'.bt-card >> nth={i}') for i in range(p.locator('.bt-card').count())]
    check('calcio: la giocata compare nel registro (data del giorno)', any('Pareggio' in c and 'mar 8 dic' in c for c in cards), cards[:3])
    p.screenshot(path='/tmp/ui-soccer.png', full_page=True)
    p.unroute('https://site.api.espn.com/**')

    # ── Tennis ──
    tespn = []
    p.route('https://site.api.espn.com/**', lambda r: (tespn.append(r.request.url), r.fulfill(status=200, content_type='application/json',
            headers={'access-control-allow-origin': '*'}, body=json.dumps(tlive))))
    p.tap('nav.ap-tabs >> text=Home')
    p.tap('.ap-seg >> text=Tennis')
    p.wait_for_selector('.sc-pick')
    check('tennis home: consigliati', p.locator('.sc-pick').count() == len(tpicks) and tpicks[0]['label'] in p.inner_text('.sc-pick >> nth=0'))
    live_pick = [i for i, x in enumerate(tpicks) if x['matchId'] == tsched[0]['id']]
    if live_pick:
        check('tennis home: partita in corso senza "Gioca"', p.locator(f'.sc-pick >> nth={live_pick[0]} >> text=Gioca').count() == 0)
    p.screenshot(path='/tmp/tn-home.png', full_page=True)
    p.tap('nav.ap-tabs >> text=Partite'); p.wait_for_selector('.tn-row')
    check('tennis partite: torneo, superficie, partite', p.is_visible('text=ATP · Bybit Stockholm Open') and p.is_visible('.sc-league-h >> text=Cemento')
          and p.locator('.tn-row').count() == len(tsched))
    r0 = p.inner_text('.tn-row >> nth=0')
    check('tennis live dal telefono: set in corso', 'LIVE' in r0 and '6 2' in r0 and '4 1' in r0, r0)
    check('tennis live: letto solo il circuito ATP del giorno', tespn and all(u.endswith('/tennis/atp/scoreboard?dates=20261208') for u in tespn), tespn)
    p.screenshot(path='/tmp/tn-day.png', full_page=True)
    p.fill('input[type=search]', 'tirante'); p.wait_for_timeout(100)
    check('tennis partite: ricerca giocatore', p.locator('.tn-row').count() == 2)
    p.tap('.tn-row >> nth=0'); p.wait_for_selector('.tn-head')
    tb1 = tdocs[f'sports/tennis/days/2026-12-08/matches/{tsched[1]["id"]}']['board']
    check('tennis partita: intestazione', 'Tabilo' in p.inner_text('.tn-head') and 'al meglio dei 3 set' in p.inner_text('.sc-head'))
    check('tennis esito: vincente come il server', f"{round(tb1['win'] * 100)}%" in p.inner_text('.vw-tm-box') and p.is_visible('text=Risultato esatto in set'))
    p.screenshot(path='/tmp/tn-match.png', full_page=True)
    p.tap('.vw-tm-row >> nth=0 >> .vw-tm >> nth=0')
    p.wait_for_selector('.bt-sheet')
    p.fill('.bt-sheet .bt-odds', '1,55'); p.tap('.bt-sheet >> text=10 €'); p.tap('.bt-sheet >> text=Salva giocata')
    p.wait_for_selector('.bt-sheet', state='detached')
    tb_ = p.evaluate("Object.values(window.__MOCK.docs).filter(d => d.legs && d.legs[0] && d.legs[0].sport === 'tennis')")
    check('tennis giocata salvata giusta', len(tb_) == 1 and tb_[0]['legs'][0]['kind'] == 'win' and tb_[0]['legs'][0]['side'] == 'a'
          and tb_[0]['legs'][0]['gameId'] == tsched[1]['id'] and tb_[0]['date'] == '2026-12-08' and tb_[0]['desc'] == 'A. Tabilo vince', tb_)
    p.tap('.ap-seg >> text=Giochi'); p.wait_for_selector('text=Giochi attesi')
    check('tennis giochi: totali e handicap', p.is_visible('text=Over 21,5') and p.is_visible('text=A. Tabilo −3,5'))
    p.screenshot(path='/tmp/tn-games.png', full_page=True)
    p.tap('.ap-seg >> text=Forma'); p.wait_for_selector('text=Precedenti')
    check('tennis forma: Elo, ultime partite, precedenti', p.locator('.pl-sec').count() == 3 and p.is_visible('text=Ultimi 12 mesi >> nth=0'))
    p.screenshot(path='/tmp/tn-form.png', full_page=True)
    p.tap('button[aria-label=Indietro]')
    p.tap('nav.ap-tabs >> text=Props'); p.wait_for_selector('input[type=search]')
    p.fill('input[type=search]', 'fritz'); p.wait_for_timeout(150)
    check('tennis giocatori: ricerca', p.locator('.tn-row').count() == 2)
    # Chiedi nel tennis
    p.tap('button:has-text("Chiedi")'); p.wait_for_selector('.ak-sheet')
    check('chiedi tennis: intestazione e esempi', 'Tennis' in p.inner_text('.ak-head') and p.is_visible('.ak-chips >> text=Favoriti di oggi'))
    p.fill('.ak-form input', 'Tabilo'); p.press('.ak-form input', 'Enter')
    p.wait_for_selector('.ak-msg.bot >> nth=0')
    check('chiedi tennis: giocatore con probabilità', 'Probabilità di vittoria' in p.inner_text('.ak-msg.bot >> nth=0'))
    p.tap('.ak-msg.bot >> nth=0 >> .ak-item >> nth=0'); p.wait_for_selector('.tn-head')
    check('chiedi tennis: apre la partita', 'Tabilo' in p.inner_text('.tn-head'))
    p.tap('button[aria-label=Indietro]')
    p.tap('nav.ap-tabs >> text=Verifica'); p.wait_for_selector('text=6 su 8')
    check('tennis verifica', p.is_visible('text=6 su 8 · 75%') and p.is_visible('text=Handicap giochi'))
    p.tap('nav.ap-tabs >> text=Giocate'); p.wait_for_selector('.bt-card')
    p.tap('.ap-seg >> text=Aperte'); p.wait_for_timeout(300)
    cards = [p.inner_text(f'.bt-card >> nth={i}') for i in range(p.locator('.bt-card').count())]
    check('tennis: giocata nel registro con la data giusta', any('A. Tabilo vince' in c and 'mar 8 dic' in c for c in cards), cards[:3])

    # ── Schedine (tutti gli sport) ──
    p.tap('nav.ap-tabs >> text=Home'); p.wait_for_selector('.sl-entry')
    p.tap('.sl-entry'); p.wait_for_selector('.sl-daily')
    dd = p.inner_text('.sl-daily')
    check('schedine del giorno: in gioco con quote, conclusa con esito, verifica', 'Più sicura' in dd and 'vinta' in dd and '✓' in dd
          and 'Ultimi 30 giorni: 4 schedine riuscite su 9 (44%)' in dd and p.locator('.sl-card.daily .sl-odds').count() == 4, dd)
    rc = '.sl-card.sl-real'
    check('schedina con quote reali: titolo luminoso e quote già scritte, verdetto subito', p.locator(f'{rc} .sl-glow').count() == 1
          and p.input_value(f'{rc} .sl-odds >> nth=0') == '1,30' and p.inner_text(f'{rc} .sl-total b') == '2,21'
          and 'Conviene' in p.inner_text(f'{rc} .sl-verdict') and 'quote reali già inserite' in p.inner_text(rc).lower(), p.inner_text(rc))
    glow = p.evaluate("getComputedStyle(document.querySelector('.sl-glow')).textShadow")
    check('schedina con quote reali: il titolo brilla', 'rgba(255, 214, 90' in glow, glow)
    p.wait_for_selector('.sl-card:not(.daily)')
    n_cards = p.locator('.sl-card:not(.daily)').count()
    legs = [[p.inner_text(f'.sl-card:not(.daily) >> nth={i} >> .sl-leg >> nth={j} >> small >> nth=0') for j in range(p.locator(f'.sl-card:not(.daily) >> nth={i} >> .sl-leg').count())] for i in range(n_cards)]
    check('schedine: 3 proposte da 3 selezioni', n_cards == 3 and all(len(x) == 3 for x in legs), legs)
    check('schedine: una selezione per partita', all(len({l.split(' · ')[0] for l in x}) == 3 for x in legs), legs)
    tags = {p.inner_text(f'.sl-card:not(.daily) .sl-tag >> nth={i}') for i in range(p.locator('.sl-card:not(.daily) .sl-tag').count())}
    cards_sports = [{p.inner_text(f'.sl-card:not(.daily) >> nth={i} >> .sl-tag >> nth={j}').upper() for j in range(p.locator(f'.sl-card:not(.daily) >> nth={i} >> .sl-tag').count())}
                    for i in range(p.locator('.sl-card:not(.daily)').count())]
    # nei dati di prova ci sono solo 2 selezioni NBA: entrano nelle prime due proposte, la terza mescola gli sport rimasti
    check('schedine: sport mescolati (ogni sport finché ce ne sono)', len(cards_sports) == 3 and cards_sports[0] == cards_sports[1] == {'CALCIO', 'TENNIS', 'NBA'} and cards_sports[2] == {'CALCIO', 'TENNIS'}, cards_sports)
    p.tap('.sl-opts >> text=Mescola gli sport'); p.wait_for_timeout(150)
    tags2 = {p.inner_text(f'.sl-card:not(.daily) .sl-tag >> nth={i}').upper() for i in range(p.locator('.sl-card:not(.daily) .sl-tag').count())}
    check('schedine: senza "Mescola" le più probabili (calcio e tennis)', tags2 == {'CALCIO', 'TENNIS'} and 'qualsiasi sport' in p.inner_text('.sl-opts'), tags2)
    p.tap('.sl-opts >> text=Mescola gli sport'); p.wait_for_timeout(150)
    check('schedine: probabilità e quota minima della schedina', 'probabilità' in p.inner_text('.sl-card:not(.daily) .sl-head >> nth=0') and 'quota minima' in p.inner_text('.sl-card:not(.daily) .sl-head >> nth=0'))
    no_started = all('Musetti – U. Humbert' not in x and 'Inter Milan – Torino' not in x for c in legs for x in c)
    check('schedine: niente partite già iniziate', no_started, legs)
    p.screenshot(path='/tmp/sl-all.png', full_page=True)
    p.tap('.sl-opts >> text=NBA'); p.tap('.sl-opts >> text=Calcio'); p.wait_for_timeout(150)
    tags = {p.inner_text(f'.sl-card:not(.daily) .sl-tag >> nth={i}') for i in range(p.locator('.sl-card:not(.daily) .sl-tag').count())}
    check('schedine: solo tennis', {t.upper() for t in tags} == {'TENNIS'} and p.locator('.sl-card:not(.daily)').count() >= 1, tags)
    # elenco delle competizioni: scorre nel suo riquadro e non copre le opzioni sotto (anche con molte competizioni)
    p.tap('.sl-opts >> text=Scegli'); p.wait_for_selector('.sl-groups')
    p.evaluate("(() => { const g = document.querySelector('.sl-groups'); for (let i = 0; i < 40; i++) g.append(g.firstElementChild.cloneNode(true)); })()")
    geo = p.evaluate("(() => { const g = document.querySelector('.sl-groups').getBoundingClientRect(); const n = document.querySelector('.sl-groups').closest('.sl-row').nextElementSibling.getBoundingClientRect(); return [g.bottom, n.top, getComputedStyle(document.querySelector('.sl-groups')).overflowY]; })()")
    check('schedine: elenco competizioni senza sovrapposizioni', geo[0] <= geo[1] + 1 and geo[2] == 'auto', geo)
    p.tap('.sl-opts >> text=Chiudi elenco')
    # solo NBA: due partite → con 3 selezioni non si può, con 2 sì
    p.tap('.sl-opts >> text=NBA'); p.tap('.sl-opts >> text=Tennis'); p.wait_for_timeout(150)
    check('schedine NBA: messaggio se mancano partite', p.is_visible('text=Servono almeno 3 partite diverse'))
    p.tap('.sl-opts >> button.vw-chip:text-is("2")'); p.wait_for_timeout(150)
    # nei dati di prova una partita NBA è già in corso e l'altra ha poche linee di riferimento: nessuna schedina solo NBA
    check('schedine NBA: partita in corso esclusa', p.locator('.sl-card:not(.daily)').count() == 0 and p.is_visible('text=Servono almeno 2 partite diverse'))
    p.tap('.sl-opts >> text=Tennis'); p.tap('.sl-opts >> text=Calcio'); p.tap('.sl-opts >> text=NBA'); p.wait_for_timeout(150)
    check('schedine: 2 selezioni', all(p.locator(f'.sl-card:not(.daily) >> nth={i} >> .sl-leg').count() == 2 for i in range(p.locator('.sl-card:not(.daily)').count())))
    p.tap('.sl-opts >> text=Quota 2–3'); p.wait_for_timeout(150)
    heads = [p.inner_text(f'.sl-card:not(.daily) .sl-head >> nth={i}') for i in range(p.locator('.sl-card:not(.daily) .sl-head').count())]
    import re as _re
    mins = [float(_re.search(r'quota minima (\d+,\d+)', x).group(1).replace(',', '.')) for x in heads]
    check('schedine: quota obiettivo 2–3 rispettata', mins and all(2 <= m <= 3.0 for m in mins), heads)
    # Quota a scelta: menu con la quota, l'algoritmo trova la schedina migliore vicina a quella; non entra nella Verifica
    p.tap('.sl-opts >> text=Quota a scelta'); p.wait_for_selector('.sl-target select')
    def custom_mins():
        hs = [p.inner_text(f'.sl-card:not(.daily) .sl-head >> nth={i}') for i in range(p.locator('.sl-card:not(.daily) .sl-head').count())]
        return [float(_re.search(r'quota minima (\d+,\d+)', x).group(1).replace(',', '.')) for x in hs]
    check('quota a scelta: parte da 4 in automatico', p.input_value('.sl-target select') == '4' and p.get_attribute('.sl-opts >> text=Automatico', 'aria-pressed') == 'true')
    p.select_option('.sl-target select', '3'); p.wait_for_timeout(150)
    m3 = custom_mins()
    check('quota a scelta 3: schedine con quota minima tra 2,76 e 3,24', m3 and all(2.76 <= m <= 3.24 for m in m3) and 'non entrano nella Verifica' in p.inner_text('body'), m3)
    p.select_option('.sl-target select', '1.5'); p.wait_for_timeout(150)
    m15 = custom_mins()
    check('quota a scelta 1,50', m15 and all(1.38 <= m <= 1.62 for m in m15), m15)
    p.select_option('.sl-target select', '20'); p.wait_for_timeout(150)
    check('quota a scelta impossibile: messaggio chiaro', p.locator('.sl-card:not(.daily)').count() > 0 or p.is_visible('text=Nessuna schedina con quota vicina a 20,00'))
    p.screenshot(path='/tmp/sl-custom.png', full_page=True)
    p.tap('.sl-opts >> text=Quota 2–3'); p.tap('.sl-opts >> button.vw-chip:text-is("2")'); p.wait_for_timeout(150)
    card = '.sl-card:not(.daily) >> nth=0'
    for j in range(p.locator(f'{card} >> .sl-odds').count()):
        p.fill(f'{card} >> .sl-odds >> nth={j}', '1,70')
    check('schedine: quota totale e verdetto', p.inner_text(f'{card} >> .sl-total b') == '2,89' and ('Conviene' in p.inner_text(f'{card} >> .sl-verdict') or 'Non conviene' in p.inner_text(f'{card} >> .sl-verdict')),
          p.inner_text(f'{card} >> .sl-verdict'))
    p.tap(f'{card} >> text=Salva nel registro'); p.wait_for_selector('.bt-sheet')
    check('schedine: apre il salvataggio con le selezioni', p.locator('.bt-sheet .bt-leg').count() == 2 and p.input_value('.bt-sheet .bt-odds') == '2,89')
    p.tap('.bt-sheet >> text=10 €'); p.tap('.bt-sheet >> text=Salva schedina'); p.wait_for_selector('.bt-sheet', state='detached')
    mb = p.evaluate("Object.values(window.__MOCK.docs).filter(d => d.kind === 'multi' && d.legs && d.legs.every(l => l.prob) && Math.abs(d.odds - 2.89) < 1e-9)")
    check('schedine: salvata come multipla con quote e probabilità', len(mb) == 1 and len(mb[0]['legs']) == 2 and all(l['odds'] == 1.7 for l in mb[0]['legs'])
          and abs(mb[0]['odds'] - 2.89) < 1e-9, mb)
    p.tap('button[aria-label=Indietro]')
    p.unroute('https://site.api.espn.com/**')
    p.tap('.ap-seg >> text=NBA')
    errs = [e for e in p.errors if 'status of 404' not in e]  # foto mancanti (previste: restano le iniziali)
    check('dati NBA: nessun errore in pagina', not errs, errs)

    # 5. Scaduto / sospeso / non abilitato
    for status, exp, label in [('active', PAST, 'Abbonamento scaduto'), ('suspended', FUT, 'Accesso sospeso')]:
        p = page_with(b, {'user': U, 'docs': {'subscriptions/mario@gmail.com': {'email': 'mario@gmail.com', 'plan': 'mensile', 'status': status, 'startAt': START, 'expiresAt': exp}}})
        p.goto(BASE + '/app/'); p.wait_for_selector('text=' + label)
        check(f'bloccato: {label}', p.is_visible('text=Rinnova via email') or p.is_visible('text=Scrivici'))
    p = page_with(b, {'user': U, 'docs': {}})
    p.goto(BASE + '/app/'); p.wait_for_selector('text=Abbonamento non attivo')
    check('bloccato: email non abilitata', p.is_visible('text=mario@gmail.com'))
    p.screenshot(path='/tmp/ui-blocked.png')

    # 6. Admin (computer)
    A = {'uid': 'a1', 'email': 'alecinefra74@gmail.com', 'emailVerified': True}
    # la dashboard usa l'ora vera: giornata NBA e giorno italiano di adesso
    from zoneinfo import ZoneInfo
    real_now = datetime.now(timezone.utc); rn = real_now.astimezone(ZoneInfo('Europe/Rome'))
    rome_ = rn.date().isoformat(); slate_ = (rn.date() if rn.hour >= 10 else rn.date() - timedelta(days=1)).isoformat()
    docs = {'admins/alecinefra74@gmail.com': {'addedBy': 'console'},
            'subscriptions/scade@gmail.com': {'email': 'scade@gmail.com', 'plan': 'mensile', 'status': 'active', 'startAt': START, 'expiresAt': ts(now + timedelta(days=3)), 'amount': 19.9, 'method': 'PayPal'},
            f'sports/nba/days/{slate_}': {'updatedAt': (real_now - timedelta(hours=2)).isoformat(), 'games': [{}, {}, {}], 'picks': [{}]},
            'sports/nba/meta/verification': {'30': {'total': {'n': 20, 'won': 12, 'rate': 0.6}}},
            f'sports/soccer/days/{rome_}': {'updatedAt': (real_now - timedelta(hours=3)).strftime('%Y-%m-%dT%H:%MZ'), 'picks': [{}] * 12, 'leagues': [{'matches': [{}] * 30}, {'matches': [{}] * 4}]},
            'sports/soccer/meta/verification': {'30': {'total': {'n': 10, 'won': 7, 'rate': 0.7, 'expected': 0.71}}},
            'sports/soccer/meta/live': {'fixtures': {'1': {}, '2': {}}},
            'config/notify': {'picks': '2026-12-08', 'picksSoccer': '2026-12-08'}}
    p = page_with(b, {'user': A, 'docs': docs}, mobile=False)
    p.goto(BASE + '/admin/')
    p.wait_for_selector('text=Utenti e abbonamenti >> nth=1')
    check('admin: dashboard si apre per un admin', p.is_visible('text=scade@gmail.com'))
    # Gli ad blocker nascondono gli elementi con classi che iniziano per "ad-": la dashboard non deve usarle.
    p.add_style_tag(content='[class^="ad-"],[class*=" ad-"],[id^="ad-"]{display:none!important}')
    check('admin: visibile anche con un ad blocker attivo', p.is_visible('text=+ Abilita email') and p.is_visible('text=scade@gmail.com'))
    check('admin: utente in scadenza segnalato', p.locator('.sp-pill.soon').count() == 1)
    p.click('text=+ Abilita email')
    p.fill('.dsh-dialog input[type=email]', 'Nuovo.Cliente@Gmail.com')
    p.select_option('.dsh-dialog select >> nth=0', 'trimestrale')
    p.fill('.dsh-dialog input[type=date] >> nth=0', '2026-12-08')
    check('admin: scadenza calcolata (trimestrale dall\'8/12 → 07/03/2027)', p.is_visible('text=Accesso fino al 07/03/2027'), p.inner_text('.dsh-calc'))
    check('admin: importo proposto dal piano', p.input_value('.dsh-dialog input[type=number]') == '54.9', p.input_value('.dsh-dialog input[type=number]'))
    p.click('text=Attiva abbonamento')
    p.wait_for_selector('text=nuovo.cliente@gmail.com')
    d = p.evaluate("window.__MOCK.docs['subscriptions/nuovo.cliente@gmail.com']")
    check('admin: abbonamento salvato con email minuscola e stato attivo', d and d['status'] == 'active' and d['plan'] == 'trimestrale')
    writes = p.evaluate('window.__MOCK.writes')
    check('admin: registrati anche pagamento e riga di registro', any(w[1].startswith('payments/') for w in writes) and any(w[1].startswith('auditLog/') for w in writes))
    check('admin: incasso 30 giorni aggiornato', p.is_visible('text=54,90'))
    # duplicato bloccato
    p.click('text=+ Abilita email'); p.fill('.dsh-dialog input[type=email]', 'scade@gmail.com'); p.click('text=Attiva abbonamento')
    check('admin: email già abilitata non si duplica', p.is_visible('text=Questa email è già abilitata'))
    p.click('.dsh-dialog >> text=Annulla')
    # rinnovo: parte dal giorno dopo la scadenza
    p.click('tr:has-text("scade@gmail.com") >> text=Rinnova')
    calc = p.inner_text('.dsh-calc >> nth=1')
    check('admin: rinnovo non perde giorni', 'non si perdono giorni' in p.inner_text('.dsh-dialog'))
    p.click('.dsh-dialog >> text=Annulla')
    # sospensione con conferma
    p.click('tr:has-text("scade@gmail.com") >> text=Sospendi')
    p.click('.dsh-dialog >> text=Conferma')
    p.wait_for_selector('tr:has-text("scade@gmail.com") >> text=Riattiva')
    check('admin: sospensione con conferma', p.evaluate("window.__MOCK.docs['subscriptions/scade@gmail.com'].status") == 'suspended')
    p.screenshot(path='/tmp/ui-admin.png', full_page=True)
    # admin: non può togliere se stesso
    p.click('text=Admin e collaboratori')
    check('admin: non può togliere se stesso', p.locator('.dsh-list .row:has-text("(tu)") button').count() == 0)
    p.click('text=Registro attività')
    check('admin: registro attività mostra le operazioni', p.locator('.dsh-log').count() >= 2)
    p.click('text=Stato dati e consigliati'); p.wait_for_selector('.dsh-sport')
    cards = {x: p.inner_text(f'.dsh-sport[data-sport={x}]') for x in ('nba', 'calcio', 'tennis')}
    check('admin stato dati: NBA aggiornato, partite e verifica', 'Aggiornato' in cards['nba'] and '\n3' in cards['nba'] and '12 su 20 (60%)' in cards['nba'], cards['nba'])
    check('admin stato dati: calcio con 34 partite, 12 consigliati, verifica e notifica', all(x in cards['calcio'] for x in ('34', '12', '7 su 10 (70%) · previsto 71%', 'inviata per 2026-12-08', 'partite seguite')), cards['calcio'])
    check('admin quote: senza chiave spiega cosa fare', 'Non collegate' in p.inner_text('.dsh-sport[data-sport=odds]') and 'ODDS_API_KEY' in p.inner_text('.dsh-sport[data-sport=odds]'))
    check('admin stato dati: tennis senza dati segnalato', 'Da controllare' in cards['tennis'] and 'nessun dato' in cards['tennis'] and 'Actions' in cards['tennis'], cards['tennis'])
    p.screenshot(path='/tmp/ui-admin-data.png', full_page=True)
    check('admin: nessun errore in pagina', not p.errors, p.errors)

    # 7. Non admin sulla dashboard
    p = page_with(b, {'user': U, 'docs': {}}, mobile=False)
    p.goto(BASE + '/admin/'); p.wait_for_selector('text=non è un amministratore')
    check('admin: utente normale respinto dalla dashboard', True)

    # 8. Admin dal telefono
    p = page_with(b, {'user': A, 'docs': docs})
    p.goto(BASE + '/admin/'); p.wait_for_selector('text=scade@gmail.com')
    p.tap('text=+ Abilita email')
    check('admin da telefono: modulo utilizzabile', p.is_visible('.dsh-dialog'))
    p.screenshot(path='/tmp/ui-admin-mobile.png')
    b.close()
srv.shutdown()

fails = [n for n, ok in results if not ok]
print(f'\n{len(results) - len(fails)}/{len(results)} superati')
sys.exit(1 if fails else 0)
