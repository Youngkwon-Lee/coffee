"""Conservative second pass over seller detail pages. Never infer process from origin."""
import re
from urllib.parse import urljoin, urlparse

from .product_specs import grams
from .spec_images import REVIEWED_CARDS, SHOPS, candidates, covice_detail_url, discover


def missing(row):
    return not ((row.get('weight_g') or row.get('weight_options_g')) and row.get('variety')
                and (row.get('process') or row.get('processing')) and row.get('flavor_notes'))


def fill_missing(row, candidates):
    for key in ('variety', 'flavor_notes', 'process'):
        if row.get(key) or not candidates.get(key):
            continue
        if key == 'process':
            if row.get('processing'):
                continue
            row['processing'] = candidates[key]
        if key == 'flavor_notes' and candidates.get('flavor_notes_image'):
            row['flavor_notes_image'] = candidates['flavor_notes_image']
        row[key] = candidates[key]
    if not (row.get('weight_g') or row.get('weight_options_g')):
        for key in ('weight_g', 'weight_options_g'):
            if candidates.get(key):
                row[key] = candidates[key]
                break


def _bonanza(soup):
    fields = {}
    lines = [p.get_text(' ', strip=True) for p in soup.select('.goods_summary p')]
    lines = [line for line in lines if line]
    for i, line in enumerate(lines):
        if not re.match(r'^Origin\s*\|', line) or 'Process' not in line:
            continue
        values = re.split(r'\b(Origin|Region|Varietal|Process|Note)\s*\|\s*', line)
        spec = dict(zip(values[1::2], values[2::2]))
        for label, field in [('Varietal', 'variety'), ('Process', 'process'), ('Note', 'flavor_notes')]:
            value = spec.get(label, '').strip()
            if 1 < len(value) <= 100:
                fields[field] = value.replace(' | ', ' + ')
        if i and 'flavor_notes' not in fields:
            note = re.sub(r'^.*?\d+\s*k?g\s+', '', lines[i-1], flags=re.I)
            note = note.removeprefix('보난자커피 스테디 셀러.').strip()
            if ',' in note and len(note) <= 100 and not re.search('배송|주문|공지|할인', note):
                fields['flavor_notes'] = note
        break
    return fields


def _origin_specs(soup, shop):
    """Read only explicit fields in the current product's spec panel."""
    fields = {}

    def put(field, value):
        value = ' '.join(value.split()).strip()
        if 1 < len(value) <= 100 and not re.search(r'[:：]|미공개|미표기|별도|참조|비공개|배송|없음', value):
            fields.setdefault(field, value)

    def labeled(line):
        label, _, value = line.replace('\u202d', '').partition(':')
        label = label.replace(' ', '')
        if label == '품종':
            put('variety', value)
        elif label in ('가공', '가공방식', '가공방법'):
            put('process', value)

    if shop == 'hytte':
        panel = soup.select_one('template#prodDetailPC')
        lines = [s.strip('\ufeff ') for s in panel.stripped_strings] if panel else []
        for i, line in enumerate(lines):
            if line.rstrip(':') not in ('블렌드 구성', '구성'):
                continue
            methods = []
            for row in lines[i+1:]:
                if row == ':':
                    continue
                if re.search('[가-힣]', row):
                    break
                match = re.search(r' (Pulped Natural|Fully Washed|Anaerobic Honey|Wet-Hulled|Natural|Washed|CM)$', row)
                if not match:
                    methods = []
                    break
                methods.append(match[1])
            if len(methods) >= 2:
                put('process', ' + '.join(dict.fromkeys(methods)))
            break
    elif shop == 'beanbrothers':
        sheets = [t for t in soup.select('.detail_view .txt') if 'FACT SHEET' in t.get_text()]
        if len(sheets) == 1:
            for row in sheets[0].select('p'):
                labeled(row.get_text(' ', strip=True))
    elif shop == 'ulurucoffee':
        for title in soup.select('.product_detail_contents .in_cont_box_tit'):
            lines = list(title.parent.stripped_strings)
            if lines[:1] == ['INFO']:
                for line in lines[1:]:
                    labeled(line)
            elif lines[:1] == ['PROCESSING'] and re.fullmatch(
                    r'(?:Washed|Natural|Honey)(?:, (?:Washed|Natural|Honey))*', lines[-1]):
                put('process', lines[-1])
    elif shop == 'sparrowcoffee':
        for label in soup.select('#prdDetail #detailArea strong'):
            parts = list(label.parent.stripped_strings)
            if len(parts) == 2 and parts[0] in ('Variety', 'Process'):
                put(parts[0].lower(), parts[1])
    elif shop in ('coffeemontage', 'fritz'):
        panel = soup.select_one('.detail_explain_box' if shop == 'coffeemontage' else '#prdDscp')
        lines = list(panel.stripped_strings) if panel else []
        for i, line in enumerate(lines[:-1]):
            value = lines[i + 1]
            if line == 'Variety' and i and lines[i-1] == '품종' and value.startswith('- '):
                if value.endswith(',') and i+2 < len(lines) and re.fullmatch('[0-9]{5}', lines[i+2]):
                    value += ' ' + lines[i+2]
                if not value.endswith(','):
                    put('variety', value[2:])
            elif line == '품종 Variety' and value.startswith(': '):
                put('variety', value[2:])
            elif line in ('Processing Method', '가공방식 Processing Method') and value.startswith(': '):
                put('process', value[2:])
    return fields


def _seller_fields(soup, shop, link, fields, sizes):
    def weights(value):
        for part in re.split(r'[,/]', value):
            weight = grams(part)
            if weight:
                sizes.add(weight)

    if shop in ('beanbrothers', 'coffeemontage'):
        for label in soup.select('.item_detail_list dt'):
            if label.get_text(strip=True) == '용량':
                value = label.find_next_sibling('dd')
                if value:
                    for option in value.select('option') or [value]:
                        weights(option.get_text(strip=True))
    elif shop == 'covice':
        for label in soup.select('li.th'):
            if label.get_text(strip=True) == '포장단위별 용량(중량),수량':
                value = label.find_next_sibling('li')
                if value:
                    weights(value.get_text(strip=True))
    elif shop == 'suan':
        # Several products share one page. Only use this listing's option layer.
        fragment = urlparse(link).fragment
        if re.fullmatch(r'sellprice_[0-9]+', fragment):
            layer = soup.find(id=fragment.replace('sellprice_', 'sel_opt1_layer_'))
            if layer:
                for option in layer.select('div[onclick]'):
                    weights(option.get_text(strip=True))
    elif shop == 'blackup':
        meta = soup.select_one('meta[property="og:description"]')
        if meta:
            note = re.match(r'^([가-힣 ]{2,16}(?:, [가-힣 ]{2,16}){2,5})\s+평일 오전', meta.get('content', ''))
            if note:
                fields['flavor_notes'] = note[1].strip()
    elif shop == 'werk':
        meta = soup.select_one('meta[property="og:description"]')
        if meta:
            note = re.fullmatch(r'블랙 *: *([가-힣, ]{3,80})', meta.get('content', '').strip())
            if note and ',' in note[1]:
                fields['flavor_notes'] = note[1]
    elif shop in ('anthracite', 'hytte', 'centercoffee', 'tailorcoffee'):
        selector = {'hytte': 'template#prodDetailPC', 'tailorcoffee': '#prdDetail'}.get(shop, '.goods_summary')
        panel = soup.select_one(selector)
        if not panel:
            return
        lines = list(panel.stripped_strings)
        labels = {'품종': 'variety', '가공방식': 'process', '프로세싱': 'process',
                  '플레이버': 'flavor_notes', '노트': 'flavor_notes'}
        for i, line in enumerate(lines):
            label, sep, value = line.partition(':')
            label, value = label.strip(), value.strip()
            if not sep and line != 'Capacity':
                continue
            if not value and i+1 < len(lines):
                value = lines[i+1]
            if label in ('중량', 'Capacity'):
                weights(value)
            elif label in labels and 1 < len(value) <= 90 and ':' not in value:
                if labels[label] == 'flavor_notes' and ',' not in value:
                    continue
                fields.setdefault(labels[label], value)


def labeled_details(soup, shop, name, link=''):
    fields = _bonanza(soup) if shop == 'bonanza' else _origin_specs(soup, shop)
    sizes = set()
    _seller_fields(soup, shop, link, fields, sizes)
    for row in soup.select('.xans-product-option tr, .xans-product-detaildesign tr'):
        th, td = row.select_one('th'), row.select_one('td')
        if not th or not td:
            continue
        label = ''.join(th.stripped_strings).replace(' ', '').strip('=：:')
        text = td.get_text(' ', strip=True)
        if label in ('용량', '용량선택', '중량', '무게', '중량선택', '원두용량', 'Size'):
            for option in td.select('option, li') or [td]:
                weight = grams(option.get_text(' ', strip=True).split('(')[0].strip())
                if weight:
                    sizes.add(weight)
        key = {'품종': 'variety', '가공법': 'process', '가공방식': 'process',
               '컵노트': 'flavor_notes', '향미': 'flavor_notes'}.get(label)
        if key and 1 < len(text) <= 120 and not re.search('상세|참조|참고|선택|미정|없음', text):
            fields.setdefault(key, text)
    if len(sizes) == 1:
        fields['weight_g'] = sizes.pop()
    elif sizes:
        fields['weight_options_g'] = sorted(sizes)
    if shop == 'biroso':
        pack = re.search(r'(\d+)kg\s*\((\d+)kg\s*[xX×]\s*(\d+)개\)', name)
        if pack and int(pack[1]) == int(pack[2]) * int(pack[3]):
            fields['weight_g'] = int(pack[1]) * 1000
    return fields


def detail_card(soup, shop, link, name):
    if shop == 'hocuspocus':
        panel = soup.select_one('template#prodDetailPC')
        images = panel.select('img[src]') if panel else []
        index = 2 if '미스토라' in name else 1
    elif shop in ('biroso', 'coffeebunker', 'lazimcoffee', 'blackup'):
        if shop == 'blackup' and ('블렌드' in name or '/' not in name and '디카페인' not in name):
            return None
        images = soup.select('#prdDetail img[ec-data-src], #prdDetail img[src]:not([src=""])')
        index = {'biroso': 0, 'coffeebunker': 1, 'lazimcoffee': 2, 'blackup': 0}[shop]
        if shop == 'coffeebunker' and '싱글오리진' in name:
            return None
    else:
        return None
    if len(images) <= index:
        return None
    image = images[index]
    url = urljoin(link, image.get('ec-data-src') or image.get('src'))
    target = urlparse(url)
    if target.scheme != 'https':
        return None
    if shop == 'lazimcoffee' and not re.fullmatch(r'/web/upload/NNEditor/[0-9]+/p[0-9]+_pc_v4_03[.]jpg', target.path):
        return None
    if shop == 'hocuspocus':
        if target.netloc == 'cdn.imweb.me' and target.path.startswith('/upload/S202009246272f6fe60568/'):
            return url
    elif target.netloc == urlparse(link).netloc:
        return url


def recover(rows, cafes, fetch, reader_for, logger, *, report=None, expired=lambda: False):
    """Use only configured storefronts. A failed extra read must not drop a listing."""
    seen = set()
    pending = []
    for row in rows:
        if not missing(row):
            continue
        shop = row.get('cafe_id')
        config = cafes.get(shop, {})
        selectors = config.get('selectors', {})
        if not config.get('active') or (config.get('type') != 'html' and shop not in ('terarosa', 'bunkercompany')):
            continue
        if shop == 'terarosa' and '디카페인' not in row['name']:
            continue
        link = row.get('link') or row.get('url', '')
        review = REVIEWED_CARDS.get(link)
        # Sites that already fetch detail HTML get this pass in HtmlCrawler.
        primary_detail = shop != 'bunkercompany' and (selectors.get('product_specs') or selectors.get('fetch_product_detail'))
        if primary_detail and not review:
            continue
        try:
            target = urlparse(link)
            if target.scheme != 'https' or target.netloc != urlparse(config['url']).netloc:
                continue
            if link in seen:
                continue
            seen.add(link)
            soup = fetch(link)
            if soup is None:
                continue
            if review and review['image'] in discover(soup, shop, link):
                verified = reader_for('reviewed_card').read(review['image'], link, review=review)
                if isinstance(verified, dict):
                    fill_missing(row, verified)
                if report is not None:
                    report.append({'shop': shop, 'link': link, 'image': review['image'],
                                   'review_match': bool(verified), 'fields': verified or {}})
            if primary_detail:
                continue
            fill_missing(row, labeled_details(soup, shop, row['name'], link))
            if not (row.get('variety') and (row.get('process') or row.get('processing'))):
                if shop in SHOPS:
                    spec_page = soup
                    if shop == 'covice':
                        zoom = covice_detail_url(soup, link)
                        if zoom:
                            spec_page = fetch(zoom) or soup
                    pending.append((row, shop, link, candidates(spec_page, shop, link)))
                elif report is not None:
                    report.append({'shop': shop, 'link': link, 'candidates': discover(soup, shop, link)[:12]})
            if shop == 'suan' and re.fullmatch('sellprice_[0-9]+', target.fragment):
                code = target.fragment.split('_')[1]
                detail = fetch(urljoin(link, '/blend_detail.html?prdcode=' + code))
                panel = detail.select_one('.product_desc') if detail else None
                if panel:
                    for line in panel.stripped_strings:
                        match = re.fullmatch(r'(품종|가공): *([A-Za-z0-9, /-]{2,60})', line)
                        if match:
                            field = 'variety' if match[1] == '품종' else 'process'
                            fill_missing(row, {field: match[2].strip()})
            if not missing(row):
                continue
            image = detail_card(soup, shop, link, row['name'])
            if image:
                result = reader_for(shop).read(image, link)
                if isinstance(result, dict):
                    fill_missing(row, {**result, 'flavor_notes_image': image})
        except Exception as exc:
            logger.warning('Supplement skipped for %s (%s)', shop, type(exc).__name__)

    # Keep the existing HTML and cup-note pass ahead of this bounded extra work.
    for row, shop, link, images in pending:
        for url in images:
            if expired():
                return
            try:
                fields = reader_for('spec:' + shop).read(url, link)
            except Exception as exc:
                logger.warning('Spec image skipped for %s (%s)', shop, type(exc).__name__)
                continue
            if report is not None:
                report.append({'shop': shop, 'link': link, 'image': url,
                               'fields': fields if isinstance(fields, dict) else {}})
            if isinstance(fields, dict) and fields:
                fill_missing(row, fields)
                break
