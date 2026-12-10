"""Prova temporanea: copertura delle foto libere abbinando nome + data di nascita (ESPN → Wikidata)."""
import argparse, json, os, sys, random, urllib.parse, unicodedata, re, difflib
sys.path.insert(0, os.path.dirname(__file__))
import run_nba as R, run_soccer as RS
from soccer import photos as PH
ap = argparse.ArgumentParser(); ap.add_argument('--data'); a = ap.parse_args()
store = R.Store(a.data)
by_lg = RS.load_archive(store)
# giocatori recenti per campionato
recent = {}
for lg, ms in by_lg.items():
    for m in ms[-200:]:
        for p in m.get('players') or []:
            recent.setdefault(lg, {})[p[0]] = p[1]
sample = []
for lg in ('ita.1', 'eng.1', 'esp.1', 'ger.1', 'fra.1', 'ned.1', 'por.1', 'bra.1', 'arg.1', 'usa.1', 'ita.2', 'tur.1', 'mex.1', 'col.1'):
    ids = list(recent.get(lg, {}).items()); random.seed(1); random.shuffle(ids)
    sample += [(lg, i, n) for i, n in ids[:40]]
def dob(x):
    lg, i, n = x
    for u in (f'https://sports.core.api.espn.com/v2/sports/soccer/leagues/{lg}/athletes/{i}', f'https://sports.core.api.espn.com/v2/sports/soccer/athletes/{i}'):
        d = R.get(u)
        if d and d.get('dateOfBirth'):
            return x, d['dateOfBirth'][:10], u.count('leagues')
    return x, None, None
got = R.pmap(dob, sample, workers=8)
print('data di nascita trovata:', sum(1 for g in got if g[1]), 'su', len(got), 'via', {k: sum(1 for g in got if g[2] == k) for k in (0, 1)})
years = sorted({int(g[1][:4]) for g in got if g[1]})
wd = {}
def norm(s):
    s = unicodedata.normalize('NFD', s or '').encode('ascii', 'ignore').decode().lower()
    return ' '.join(re.findall(r'[a-z]+', s))
for y in years:
    q = f'''SELECT ?p ?img ?dob ?l WHERE {{ ?p wdt:P106 wd:Q937857 ; wdt:P18 ?img ; wdt:P569 ?dob . ?p rdfs:label ?l . FILTER(LANG(?l) IN ("en","it","es","pt","de","fr"))
      FILTER(?dob >= "{y}-01-01T00:00:00Z"^^xsd:dateTime && ?dob < "{y + 1}-01-01T00:00:00Z"^^xsd:dateTime) }}'''
    try:
        rows = RS.http_json(PH.WIKIDATA + '?format=json&query=' + urllib.parse.quote(q), {'Accept': 'application/sparql-results+json'}, 120)['results']['bindings']
    except Exception as e:
        print('anno', y, 'errore', str(e)[:80]); continue
    for r in rows:
        wd.setdefault(r['dob']['value'][:10], {}).setdefault(r['p']['value'], set()).add(norm(r['l']['value']))
    print('anno', y, 'righe', len(rows), flush=True)
hit, amb, per = 0, 0, {}
for (lg, i, n), d, _ in got:
    per.setdefault(lg, [0, 0]); per[lg][1] += 1
    if not d:
        continue
    nn = norm(n); cands = []
    for q, labels in (wd.get(d) or {}).items():
        s = max(difflib.SequenceMatcher(None, nn, l).ratio() for l in labels)
        sur = nn.split()[-1] if nn else ''
        if s >= 0.75 or any(sur and sur in l.split() for l in labels):
            cands.append(q)
    if len(cands) == 1:
        hit += 1; per[lg][0] += 1
    elif len(cands) > 1:
        amb += 1
print('abbinati', hit, 'ambigui', amb, 'su', len(got))
print({k: f'{v[0]}/{v[1]}' for k, v in per.items()})
