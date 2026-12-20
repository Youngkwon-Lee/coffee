"""Discover product-scoped spec cards. Unsupported layouts stay empty."""
import json
import re
from pathlib import Path
from urllib.parse import urljoin, urlparse

# A transcription belongs to one product and one exact version of its card.
REVIEWED_CARDS = json.loads(
    (Path(__file__).resolve().parents[2] / 'config/reviewed_spec_cards.json').read_text(encoding='utf-8')
)

IMWEB = {'latincoffee': 'S2017042458fdb771a46cd', 'outrocoffee': 'S20250911bdafa6192c305',
         'centercoffee': 'S201712265a41b45332c4f'}
SINGLE_CARD = '-'.join(word.encode().hex().upper() for word in ('상세페이지', '싱글'))
SHOPS = {*IMWEB, 'werk', 'ikongcoffee', 'lazimcoffee', 'terarosa', 'covice', 'bunkercompany', 'deepbluelake'}


def discover(soup, shop, link):
    """Find detail images, including lazy images inside inert Imweb templates."""
    selector = {
        'terarosa': '.product_view_cont_detail', 'werk': '.xans-product-additional',
        'bunkercompany': '.productDetailSection', 'lowkey': '.pcl-item-explan',
        'jejucr': '.detail_cont', 'covice': '.goods_description',
    }.get(shop, '#prdDetail, #prdDscp')
    panel = soup.select_one('template#prodDetailPC') or soup.select_one(selector)
    if not panel:
        return []
    urls = []
    for tag in panel.select('img'):
        src = tag.get('ec-data-src') or tag.get('data-original') or tag.get('data-src') or tag.get('src')
        if not src:
            continue
        url = urljoin(link, src)
        target = urlparse(url)
        if target.scheme != 'https' or not re.search(r'[.](?:jpe?g|png|webp)$', target.path, re.I):
            continue
        if url not in urls:
            urls.append(url)
    return urls


def covice_detail_url(soup, link):
    # The product page links to an enlarged description. Never follow a
    # cross-product link or an arbitrary URL supplied by page content.
    item = re.fullmatch(r'no=([0-9]+)', urlparse(link).query)
    if not item:
        return None
    expected = urljoin(link, '/goods/view_contents?no=' + item[1] + '&zoom=1')
    anchor = soup.select_one('.guide_origin_image a[href]')
    if anchor and urljoin(link, anchor['href']) == expected:
        return expected


def candidates(soup, shop, link):
    """Only verified storefronts and layouts may trigger image downloads."""
    if shop not in SHOPS:
        return []
    if shop == 'covice':
        item = re.fullmatch(r'no=([0-9]+)', urlparse(link).query)
        if not item:
            return []
        prefix = urljoin(link, '/data/editor/goods/')
    elif shop == 'bunkercompany':
        prefix = 'https://contents.sixshop.com/thumbnails/uploadedFiles/50807/product/'
    elif shop == 'terarosa':
        prefix = 'https://m.terarosa.com/AttEdit/smart_editor/'
    elif shop in IMWEB:
        prefix = 'https://cdn.imweb.me/upload/' + IMWEB[shop] + '/'
    else:
        prefix = urljoin(link, '/web/upload/NNEditor/')
    urls = []
    for url in discover(soup, shop, link):
        path = urlparse(url).path
        if '..' in path or not url.startswith(prefix):
            continue
        if shop == 'bunkercompany' and not re.fullmatch(r'image_\d+_1000[.]jpg', path.split('/')[-1]):
            continue
        if shop == 'covice' and not path.split('/')[-1].startswith('mobile_' + item[1] + '_'):
            continue
        # Cafe24 stores the Korean filename "상세페이지-싱글" as UTF-8 hex.
        if shop == 'ikongcoffee' and SINGLE_CARD not in path:
            continue
        if shop == 'lazimcoffee' and not path.endswith('_pc_v4_04.jpg'):
            continue
        if shop == 'werk' and re.search('Brewing|Under-', path, re.I):
            continue
        urls.append(url)
    return urls[:4]


def _variety(text):
    names = ('Typica', 'Caturra', 'Yellow Bourbon', 'Bourbon', 'Red Bourbon', 'SL28',
             'SL34', 'Heirloom', 'Villa Sarchi', 'Sidra', 'Mundo Novo', 'Catuai', 'Amarelo', 'Colombia', 'Castillo', 'Colombia Castillo',
             '74158', '74112', '74110', 'Batian', 'Ruiru 11', 'Geisha', 'Colombia-Castillo')
    known = {v.lower().replace(' ', ''): v for v in names}
    values = [known.get(v.lower().replace(' ', '')) for v in text.split(',')]
    if all(values):
        return ', '.join(values)


def _blend(lines, center):
    components = []
    varieties = []
    for line in lines:
        match = re.fullmatch(r'(?:.*? )?(Pulped Natural|Fully Washed|Natural|Washed|Honey|Swiss Water) (\d{1,3})%', line)
        if match:
            components.append((match[1], int(match[2])))
        elif line.startswith('Variety '):
            varieties.append(_variety(line[8:]))
    if not components or sum(p for _, p in components) != 100 or any(p == 0 for _, p in components):
        return {}
    result = {'process': ' + '.join(dict.fromkeys(m for m, _ in components))}
    if center and len(varieties) == len(components) and all(varieties):
        result['variety'] = ' + '.join(varieties)
    return result


def read_panel(shop, image, panel):
    w, h = image.size
    def read(box, lang='eng', scale=2):
        return panel(image, box, lang, scale=scale) or []

    variety = method = None
    if shop == 'bunkercompany' and w == 1000 and (3400 <= h <= 4000 or 5900 <= h <= 6000):
        box = (72, 300, 973, 700) if h < 4000 else (70, 1410, 953, 1750)
        # The row directly between altitude and processing is the cultivar.
        # Region names (notably Colombia) may also be valid cultivars.
        readings = []
        for scale in (1, 2):
            lines = read(box, 'kor+eng', scale)
            for prev, row, after in zip(lines, lines[1:], lines[2:]):
                if not re.search(r'[0-9]{3,4}m$', prev) or not re.search(r'Washed|Natural|Honey', after):
                    continue
                parts = re.split(r'[|:ㅣ]', row, maxsplit=1)
                if len(parts) == 2:
                    readings.append(_variety(parts[1]))
                break
        if len(readings) == 2 and readings[0] == readings[1]:
            variety = readings[0]
    elif shop == 'deepbluelake' and w == 800 and 4900 <= h <= 6700:
        lines = read((0, 1400, 800, 2100), 'kor+eng')
        for line in lines:
            if line.startswith('품종 '):
                variety = _variety(line[3:])
            if line.replace(' ', '').startswith('가공방식Process/') and line.endswith('Mountain Water Process'):
                method = 'Mountain Water Process'
    elif shop == 'covice' and (w, h) == (550, 877):
        labels = read((15, 587, 179, 655), scale=3)
        if [v.split(' ')[0] for v in labels] != ['Varietal', 'Process']:
            return {}
        values = read((184, 587, 546, 655), scale=3)
        if len(values) != 2 or values != read((184, 587, 546, 655), scale=4):
            return {}
        variety = _variety(values[0])
        if values[1] in ('Washed', 'Fully washed', 'Natural', 'Natural, sun dried'):
            method = values[1]
    elif shop == 'latincoffee' and w == 1920 and h in (1548, 1858):
        offset = 130 if h == 1858 else 0
        labels = ''.join(read((300, 360+offset, 610, 650+offset), 'kor', 1)).replace(' ', '')
        if '품종가공방식' not in labels:
            return {}
        variety = _variety(' '.join(read((730, 380+offset, 1830, 510+offset))))
        box = (730, 510+offset, 1820, 637+offset)
        value = ''.join(read(box, 'kor')).replace(' ', '')
        method = {'워시드': '워시드', '내추럴': '내추럴', '워시드,풀리워시드혼합': '워시드 + 풀리워시드'}.get(value)
        if not method and read(box) == ['Decaf']:
            method = 'Decaf'
    elif shop == 'ikongcoffee' and w == 1280 and h in (5100, 5260, 5700):
        dy = h - 5260
        # The thin Korean row labels split differently with the runner's language
        # pack. Anchor the fixed single-origin layout and corroborate both cells.
        if read((65, 2010+dy, 485, 2150+dy), scale=1) != ['About']:
            return {}
        box = (250, 2365+dy, 800, 2525+dy)
        values = read(box)
        if len(values) == 2 and values == read(box, scale=3):
            variety = _variety(values[0])
            if values[1] in ('Washed', 'Natural', 'Sundried', 'Honey', 'Fully Washed'):
                method = values[1]
    elif shop == 'terarosa' and w == 800 and 6900 <= h <= 7200:
        rows = read((360, 2140, 795, 2380), 'kor+eng')
        if rows[:1] != ['Details'] or 'Tasting Note' not in rows:
            return {}
        table = ''.join(rows[:rows.index('Tasting Note')]).replace(' ', '')
        english = read((370, 2215, 766, 2300), scale=3)
        if '품종토착종' in table:
            variety = '토착종'
        elif '품종' in table and english and ' Bourbon ' in english[0]:
            variety = 'Bourbon'
        if '가공Washed' in table:
            method = 'Washed'
        elif '디카페인SwissWaterProcess' in table and english and english[0].endswith(' Natural'):
            method = 'Natural + Swiss Water Process'
    elif shop == 'outrocoffee' and w == 1862 and h == 912:
        lines = read((60, 0, w-60, h), 'kor+eng', 1)
        for left, right in zip(lines, lines[1:]):
            if left.startswith('품종 ') and right.startswith('가공 '):
                variety = _variety(left[3:])
                if right[3:] in ('Washed', 'Natural', 'Honey'):
                    method = right[3:]
    elif shop == 'centercoffee' and w == 1000 and 9400 <= h <= 10700:
        return _blend(read((170, 4980, 950, 6600), scale=1), True)
    elif shop == 'werk' and w in (1300, 2000) and 2300 <= h <= 4200:
        card = image.copy()
        card.thumbnail((950, 4800))
        return _blend(panel(card, (0, 0, *card.size), 'kor+eng', scale=1) or [], False)
    elif shop == 'lazimcoffee' and w == 1720 and h in (1768, 1980, 2820, 2974, 3000):
        box = (230, 1440, 887, 1990) if h == 2974 else (230, 110, 887, 865)
        lines = read(box, scale=1)
        for i, line in enumerate(lines[:-1]):
            if not line.startswith('PROCESS'):
                continue
            matches = [re.match(r'^(Fully Washed|Washed|Natural|Honey)\s*(\d+%)?(?:\s|$)', t)
                       for t in lines[i+1:i+3]]
            if matches[0] and matches[0][1] == 'Washed' and 'Natural CO2' in lines and 'DECAF' in ' '.join(lines):
                method = 'Washed + Natural CO2'
            elif matches[0] and not matches[0][2] and not any('CO2' in t for t in lines):
                method = matches[0][1]
            elif len(matches) == 2 and all(m and m[2] for m in matches):
                return _blend([m[1] + ' ' + m[2] for m in matches], False)
            break
    return {k: v for k, v in [('variety', variety), ('process', method)] if v}
