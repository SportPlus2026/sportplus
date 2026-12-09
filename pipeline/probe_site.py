"""Prova temporanea: il sito pubblicato serve la versione nuova."""
import urllib.request
B = 'https://sportplus-20-26.web.app'
for path, must in (('/', 'Calcio: 72 campionati'), ('/sw.js', 'sp-v20'), ('/js/tennis.js', 'renderTennisMatch'), ('/js/lib/asksport.js', 'answerTennis'),
                   ('/js/admin.js', 'Stato dati e consigliati'), ('/admin/', 'Sport+ Admin')):
    try:
        t = urllib.request.urlopen(urllib.request.Request(B + path, headers={'User-Agent': 'Mozilla/5.0'}), timeout=20).read().decode()
        print('OK ' if must in t else 'NO ', path, len(t))
    except Exception as e:
        print('ERR', path, e)
