"""Calcio: volti dei giocatori da Wikimedia Commons (foto con licenza libera).

Il collegamento giocatore ESPN → foto lo dà Wikidata (codice "ESPN FC player ID", P3681, e immagine P18).
Per ogni foto usata si conservano indirizzo della miniatura, autore e licenza, da mostrare nell'app.
Chi non ha una foto libera resta con il numero di maglia.
"""
from __future__ import annotations
import datetime as dt
import html
import re
import urllib.parse

WIKIDATA = 'https://query.wikidata.org/sparql'
QUERY = 'SELECT ?e ?img WHERE { ?p wdt:P3681 ?e ; wdt:P18 ?img . }'
COMMONS = 'https://commons.wikimedia.org/w/api.php'
UA = 'SportPlus/1.0 (sportplus.appweb.2026@gmail.com)'
REFRESH_DAYS = 7
THUMB_OK = re.compile(r'^https://(upload|thumb)\.wikimedia\.org/')


def file_name(img_url: str) -> str | None:
    """http://commons.wikimedia.org/wiki/Special:FilePath/Lautaro%20Mart%C3%ADnez.jpg → 'Lautaro Martínez.jpg'"""
    if not img_url or 'Special:FilePath/' not in img_url:
        return None
    return urllib.parse.unquote(img_url.split('Special:FilePath/', 1)[1]).replace('_', ' ') or None


def parse_wikidata(data) -> dict:
    """Risposta SPARQL → {espnId: nome del file}; un giocatore con più foto tiene la prima in ordine alfabetico (stabile)."""
    out = {}
    for row in (data or {}).get('results', {}).get('bindings', []):
        e = str(row.get('e', {}).get('value', '')).strip()
        f = file_name(row.get('img', {}).get('value', ''))
        if e.isdigit() and f and (e not in out or f < out[e]):
            out[e] = f
    return out


def strip_tags(s: str | None) -> str:
    s = re.sub(r'<[^>]+>', '', s or '')
    return re.sub(r'\s+', ' ', html.unescape(s)).strip()


def parse_imageinfo(data) -> dict:
    """Risposta dell'API di Commons → {file: {'u': miniatura, 'a': autore, 'l': licenza, 'p': pagina del file}}."""
    out = {}
    norm = {n['to']: n['from'] for n in (data or {}).get('query', {}).get('normalized', [])}
    for page in ((data or {}).get('query', {}).get('pages') or {}).values():
        title = page.get('title') or ''
        ii = (page.get('imageinfo') or [{}])[0]
        thumb = (ii.get('thumburl') or '').split('?', 1)[0]     # senza i parametri di tracciamento
        if not THUMB_OK.match(thumb):
            continue
        meta = ii.get('extmetadata') or {}
        lic = strip_tags((meta.get('LicenseShortName') or {}).get('value'))
        if not lic:
            continue
        name = title.replace('File:', '', 1)
        key = norm.get(title, title).replace('File:', '', 1)
        out[key] = out[name] = {'u': thumb, 'a': strip_tags((meta.get('Artist') or {}).get('value'))[:80] or 'autore sconosciuto',
                                'l': lic[:40], 'p': ii.get('descriptionurl') or ''}
    return out


def imageinfo_all(fetch, max_pages=60) -> dict:
    """Commons risponde a pezzi (i dati di licenza sono "costosi"): si continua con 'continue' finché ha dato tutto.
    fetch(parametri in più) → risposta JSON."""
    out, extra = {}, {}
    for _ in range(max_pages):
        data = fetch(extra)
        out.update(parse_imageinfo(data))
        if not data.get('continue'):
            break
        extra = data['continue']
    return out


def needs_refresh(cached, today: dt.date) -> bool:
    if not cached or not cached.get('map'):
        return True
    try:
        return (today - dt.date.fromisoformat(cached['fetched'])).days >= REFRESH_DAYS
    except (KeyError, ValueError):
        return True


# ── Abbinamento per nome e data di nascita ───────────────────
# Per i giocatori senza codice ESPN su Wikidata: stessa data di nascita (da ESPN) e nome simile a quello di un
# calciatore di Wikidata con foto. Si accetta solo se il candidato è uno solo (niente volti sbagliati).
import difflib as _dl
import unicodedata as _ud

YEAR_QUERY = '''SELECT ?p ?img ?dob ?l WHERE {{ ?p wdt:P106 wd:Q937857 ; wdt:P18 ?img ; wdt:P569 ?dob . ?p rdfs:label ?l .
  FILTER(LANG(?l) IN ("en","it","es","pt","de","fr","nl"))
  FILTER(?dob >= "{y}-01-01T00:00:00Z"^^xsd:dateTime && ?dob < "{y1}-01-01T00:00:00Z"^^xsd:dateTime) }}'''
RETRY_DAYS = 14


def year_query(y: int) -> str:
    return YEAR_QUERY.format(y=y, y1=y + 1)


def name_norm(s: str | None) -> str:
    s = _ud.normalize('NFD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return ' '.join(re.findall(r'[a-z]+', s))


def parse_year(data) -> dict:
    """Risposta SPARQL di un anno → {data di nascita: {persona: (file, {nomi})}}."""
    out = {}
    for r in (data or {}).get('results', {}).get('bindings', []):
        f = file_name(r.get('img', {}).get('value', ''))
        d = str(r.get('dob', {}).get('value', ''))[:10]
        p = r.get('p', {}).get('value')
        if not (f and p and len(d) == 10):
            continue
        cur = out.setdefault(d, {}).setdefault(p, [f, set()])
        cur[0] = min(cur[0], f)
        cur[1].add(name_norm(r.get('l', {}).get('value')))
    return out


def match_by_dob(name: str, dob: str, index: dict) -> str | None:
    """Foto del calciatore con la stessa data di nascita e nome simile, se è uno solo."""
    nn = name_norm(name)
    if not nn or not dob:
        return None
    sur = nn.split()[-1]
    found = []
    for f, labels in (index.get(dob) or {}).values():
        labels = [l for l in labels if l]
        if not labels:
            continue
        sim = max(_dl.SequenceMatcher(None, nn, l).ratio() for l in labels)
        if sim >= 0.75 or (len(sur) >= 3 and any(sur in l.split() for l in labels)):
            found.append(f)
    return found[0] if len(set(found)) == 1 else None
