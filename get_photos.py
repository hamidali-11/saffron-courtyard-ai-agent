"""Wikipedia / Wikimedia Commons se dish photos download karta hai (internet chahiye).

Sab photos:         python get_photos.py
Ek photo badalni:   python get_photos.py M1 2     (2 = agla result, 3 = us se agla ...)
"""
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

FOLDER = Path(__file__).resolve().parent / 'assets' / 'images'
AGENT = {'User-Agent': 'SaffronCourtyardStudentProject/1.0 (educational use)'}
COMMONS = 'https://commons.wikimedia.org/w/api.php'
WIKI = 'https://en.wikipedia.org/w/api.php'

# code: (Wikipedia article ya None, Commons search words)
DISHES = {
    'S1': (None, 'chicken corn soup'), 'S2': ('Spring roll', 'vegetable spring rolls'),
    'S3': ('Dahi vada', 'dahi vada'), 'S4': ('Fish finger', 'fish fingers'),
    'M1': (None, 'chicken karahi'), 'M2': (None, 'mutton karahi'),
    'M3': (None, 'chicken biryani'), 'M4': ('Dal makhani', 'dal makhani'),
    'M5': (None, 'grilled chicken vegetables plate'), 'M6': (None, 'beef burger french fries'),
    'M7': (None, 'vegetable pasta white sauce'), 'B1': ('Chicken tikka', 'chicken tikka'),
    'B2': (None, 'seekh kebab'), 'B3': (None, 'malai boti'),
    'R1': (None, 'tandoori roti'), 'R2': (None, 'garlic naan'),
    'D1': ('Gulab jamun', 'gulab jamun'), 'D2': ('Kheer', 'kheer'),
    'D3': ('Chocolate brownie', 'chocolate brownie'), 'K1': (None, 'mint lemonade glass'),
    'K2': ('Lassi', 'lassi glass'), 'K3': ('Soft drink', 'soft drink glass'),
    'K4': ('Bottled water', 'mineral water bottle'), 'hero': (None, 'restaurant interior tables'),
}


def fetch(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=30) as r:
                return r.read()
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))


def api(base, **params):
    params.update(action='query', format='json')
    return json.loads(fetch(base + '?' + urllib.parse.urlencode(params))).get('query', {})


def candidates(title, words):
    """Pehle Wikipedia article ki main photo, phir Commons search results."""
    names = []
    if title:
        for page in api(WIKI, titles=title, prop='pageimages', piprop='name', redirects=1).get('pages', {}).values():
            if page.get('pageimage'):
                names.append('File:' + page['pageimage'])
    found = api(COMMONS, list='search', srsearch=f'{words} filetype:bitmap', srnamespace=6, srlimit=10)
    return names + [x['title'] for x in found.get('search', [])]


def info(name):
    pages = api(COMMONS, titles=name, prop='imageinfo', iiprop='url|mime|extmetadata', iiurlwidth=960)
    for page in pages.get('pages', {}).values():
        for i in page.get('imageinfo', []):
            if i.get('mime') in ('image/jpeg', 'image/png'):
                return i


def plain(meta, key):
    return html.unescape(re.sub('<[^>]+>', '', str(meta.get(key, {}).get('value', '')))).strip()


def download(code, pick, credits):
    usable = []
    for name in candidates(*DISHES[code]):
        i = info(name)
        if i:
            usable.append(i)
        if len(usable) == pick:
            break
    if len(usable) < pick:
        print(f'{code}: photo nahi mili')
        return
    i = usable[-1]
    data = fetch(i.get('thumburl') or i['url'])
    for old in ('jpg', 'jpeg', 'png', 'webp'):
        (FOLDER / f'{code}.{old}').unlink(missing_ok=True)
    ext = 'png' if i['mime'] == 'image/png' else 'jpg'
    (FOLDER / f'{code}.{ext}').write_bytes(data)
    meta = i.get('extmetadata', {})
    credits[code] = (f'{plain(meta, "Artist") or "Unknown"} | {plain(meta, "LicenseShortName")} | '
                     f'{i.get("descriptionurl", "")}')
    print(f'{code}: OK')


def main():
    FOLDER.mkdir(parents=True, exist_ok=True)
    path = FOLDER / 'CREDITS.txt'
    credits = {}
    if path.exists():
        credits = dict(line.split(': ', 1) for line in path.read_text(encoding='utf-8').splitlines() if ': ' in line)
    codes = [sys.argv[1]] if len(sys.argv) > 1 else list(DISHES)
    pick = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    for code in codes:
        if code not in DISHES:
            print(f'{code}: ghalat code')
            continue
        try:
            download(code, pick, credits)
        except Exception as e:
            print(f'{code}: error - {e}')
        path.write_text('\n'.join(f'{k}: {v}' for k, v in credits.items()), encoding='utf-8')
        time.sleep(1)


if __name__ == '__main__':
    main()