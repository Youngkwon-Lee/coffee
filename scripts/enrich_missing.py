"""Extra pass on incomplete listings before validation and reviewed Firestore writes."""
import json
import logging
from pathlib import Path
import sys
import time
from urllib.parse import urlparse

import requests
import yaml
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from coffee_crawler.utils.cup_note_images import CupNoteImages
from coffee_crawler.utils.missing_details import recover


def main(path):
    logger = logging.getLogger('catalog-enrichment')
    cafes = yaml.safe_load((ROOT / 'config/crawler_config.yaml').read_text(encoding='utf-8'))['cafes']
    rows = json.loads(path.read_text(encoding='utf-8'))
    encodings = {urlparse(cafe['url']).netloc: cafe['encoding']
                 for cafe in cafes.values() if cafe.get('encoding')}
    readers = {}
    deadline = time.monotonic() + 480

    def reader_for(shop):
        if shop not in readers:
            readers[shop] = CupNoteImages(None, logger, tesseract_mode=shop)
        return readers[shop]

    def fetch(link):
        if time.monotonic() >= deadline:
            return None
        if link.startswith('https://centercoffee.co.kr/67/'):
            link = link.replace('https://centercoffee.co.kr/', 'https://www.centercoffee.co.kr/', 1)
        time.sleep(0.5)
        with requests.get(link, headers={'User-Agent': 'Mozilla/5.0'}, timeout=(4, 7),
                          allow_redirects=False, stream=True) as response:
            if response.status_code != 200 or 'text/html' not in response.headers.get('Content-Type', ''):
                return None
            body = bytearray()
            for chunk in response.iter_content(65536):
                body.extend(chunk)
                if len(body) > 3_000_000 or time.monotonic() >= deadline:
                    return None
        return BeautifulSoup(bytes(body), 'html.parser', from_encoding=encodings.get(urlparse(link).netloc, 'utf-8'))

    keys = ('weight_g', 'weight_options_g', 'variety', 'process', 'flavor_notes')
    before = [tuple(row.get(key) for key in keys) for row in rows]
    report = []
    recover(rows, cafes, fetch, reader_for, logger, report=report,
            expired=lambda: time.monotonic() >= deadline)
    if report:
        reports = ROOT / 'reports'
        reports.mkdir(exist_ok=True)
        (reports / 'spec-images.json').write_text(json.dumps(report, ensure_ascii=False), encoding='utf-8')
    changed = sum(old != tuple(row.get(key) for key in keys) for old, row in zip(before, rows))
    print(f'Automatic detail recovery added fields to {changed} of {len(rows)} listings')
    temp = path.with_suffix('.enriched.tmp')
    temp.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
