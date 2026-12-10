"""Prova temporanea: risposta di Commons per alcune foto."""
import argparse, json, os, sys, urllib.parse
sys.path.insert(0, os.path.dirname(__file__))
import run_soccer as RS
from soccer import photos as PH
ap = argparse.ArgumentParser(); ap.add_argument('--data'); a = ap.parse_args()
files = ['1 Eddie Nketiah 2018.jpg', 'Toulalan3.jpg']
q = urllib.parse.urlencode({'action': 'query', 'format': 'json', 'prop': 'imageinfo', 'iiprop': 'url|extmetadata', 'iiurlwidth': 120,
                            'iiextmetadatafilter': 'Artist|LicenseShortName', 'titles': '|'.join('File:' + f for f in files)})
try:
    d = RS.http_json(f'{PH.COMMONS}?{q}')
    print(json.dumps(d)[:3000])
    print(PH.parse_imageinfo(d))
except Exception as e:
    import traceback; traceback.print_exc()
    try: print(e.read()[:500])
    except Exception: pass
