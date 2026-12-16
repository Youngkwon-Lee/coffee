"""Extract only product-scoped, explicitly identified fields."""
import re
from decimal import Decimal


def grams(text):
    match = re.fullmatch(r'(\d{1,5}(?:\.\d{1,3})?)\s*(kg|g|그램|킬로그램)', text.strip(), re.I)
    if match:
        value = Decimal(match[1]) * (1000 if match[2].lower() in ('kg', '킬로그램') else 1)
        if 0 < value <= 20000 and value == int(value):
            return int(value)


def product_specs(soup, shop):
    if shop not in ('coffee304', 'gachicoffee', 'thesamchon', 'wondoohouse', 'samtreecoffee'):
        return additional_specs(soup, shop)
    fields = {}
    weights = set()
    if shop == 'gachicoffee':
        panel = soup.select_one('template#prodDetailPC')
        if panel:
            parts = [t.strip() for t in panel.find_all(string=True) if t.strip()]
            if '03 / BLEND ID' in parts and '04 / BLEND STORY' in parts:
                section = parts[parts.index('03 / BLEND ID'):parts.index('04 / BLEND STORY')]
                methods = [section[i+1] for i, label in enumerate(section[:-1]) if label == 'PROCESS']
                if methods and len(methods) == section.count('COUNTRY'):
                    fields['process'] = ' + '.join(dict.fromkeys(methods))
                if re.fullmatch('[A-Z -]+(?: · [A-Z -]+)+', parts[0]):
                    fields['flavor_notes'] = parts[0].replace(' · ', ', ')
        for row in soup.select('.goods_form .goods_summary p'):
            label, sep, value = re.sub(r'\s+', ' ', row.get_text(' ', strip=True)).replace('：', ':').partition(':')
            key = {'품종': 'variety', '가공방식': 'process', '가공': 'process',
                   '노트': 'flavor_notes', '컵노트': 'flavor_notes'}.get(label.strip().replace(' ', ''))
            if key and sep and 0 < len(value.strip()) <= 160:
                fields[key] = value.strip()
        for row in soup.select('.prod-detail-section--product .prod-detail-section__item'):
            text = row.get_text(' ', strip=True)
            if text.startswith('무게'):
                weights.add(grams(text[2:]))
    else:
        for item in soup.select('.xans-product-option th, .xans-product-option option'):
            text = item.get_text(' ', strip=True)
            if re.search(r'\d\s*(?:kg|g|그램)\b', text, re.I):
                values = re.findall(r'\d+(?:\.\d+)?\s*(?:kg|g|그램)\b', text, re.I)
                weights.update(grams(v) for v in values)
                if len(values) == 1 and grams(text.split('/')[0]) is None:
                    weights.add(None)
        if shop == 'samtreecoffee':
            name = soup.select_one('.xans-product-detaildesign tr td')
            title = name.get_text(' ', strip=True) if name else ''
            if '엘로우버번' in title:
                fields['variety'] = '엘로우버번'
            if '펄프드 내추럴' in title:
                fields['process'] = '펄프드 내추럴'
        if shop == 'thesamchon':
            for row in soup.select('.xans-product-detaildesign tr'):
                text = row.get_text(' ', strip=True)
                if text.startswith('상품간략설명'):
                    notes = re.search(r'\[([^\[\]]{2,100})\]$', text)
                    if notes and re.search('향|산미|달콤|초콜릿|과일|오렌지|카카오|고소', notes[1]):
                        fields['flavor_notes'] = notes[1].strip()
            detail = soup.select_one('#prdDetail')
            if detail:
                text = detail.get_text(' ', strip=True)
                notes = re.search(r'컵노트\s+([가-힣 ·]{2,100}?)\s+원산지', text)
                if notes:
                    fields['flavor_notes'] = notes[1].replace(' · ', ', ')
                method = re.search(r'가공방식:\s*([가-힣 ]{2,35}?)\s+로스팅:', text)
                if method:
                    fields['process'] = method[1].removesuffix(' 방식')
        title = soup.select_one('meta[property="og:title"]')
        name = title.get('content', '') if title else ''
        if '게이샤' in name:
            fields['variety'] = '게이샤'
        method = re.search(r'(무산소|언에어로빅|애너로빅)\s*(워시드|내추럴|내츄럴|허니)', name)
        if method:
            fields['process'] = '무산소 ' + method[2]
        elif shop == 'thesamchon' and '워시드' in name:
            fields.setdefault('process', '워시드')
        elif shop == 'wondoohouse':
            labeled = re.search(r'(?:^|\s)(워시드|내추럴|내츄럴|레드허니|옐로우허니|허니|무산소)(?:\s|$)', name)
            if labeled:
                fields['process'] = labeled[1]
    if len(weights) == 1 and None not in weights:
        fields['weight_g'] = weights.pop()
    elif weights:
        # Discard any first-match guess made from the listing title.
        fields['weight_g'] = None
        options = sorted(weights - {None})
        if len(options) > 1:
            fields['weight_options_g'] = options
    return fields


def title_weight(title):
    """Only a single package with an explicit unit, never a range or multipack."""
    if re.search(r'(?:[x×*]\s*\d|\d\s*[x×*]|\d+\s*(?:개입|팩|봉)|\d\s*[-~/]\s*\d)', title, re.I):
        return None
    matches = re.findall(r'(?<![\d.,])\d+(?:\.\d+)?\s*(?:kg|g|그램)(?![a-z\d])', title, re.I)
    return grams(matches[0]) if len(matches) == 1 else None


def additional_specs(soup, shop):
    fields = {}
    if shop == 'hebe':
        title = soup.select_one('meta[property="og:title"]')
        name = title.get('content', '') if title else ''
        options = re.search(r'(\d+\s*[gG]\s*/\s*\d+\s*[kK]?[gG])$', name)
        if options:
            weights = sorted({grams(v.strip()) for v in options[1].split('/')})
            fields.update(weight_g=None, weight_options_g=weights)
        summary = soup.select_one('.goods_form .goods_summary')
        note = summary.get_text(' ', strip=True) if summary else ''
        if 2 <= note.count(',') <= 9 and len(note) <= 120:
            fields['flavor_notes'] = note
    if shop == 'coffeemyungga':
        lines = [td.get_text(' ', strip=True) for td in soup.select('.xans-product-detaildesign tr td')]
        for i, text in enumerate(lines):
            if not re.match(r'^용량\s*\|', text):
                continue
            sizes = {grams(v.strip()) for v in text.split('|', 1)[1].split(',')}
            if None not in sizes:
                if len(sizes) == 1:
                    fields['weight_g'] = sizes.pop()
                else:
                    fields.update(weight_g=None, weight_options_g=sorted(sizes))
            if i and re.search('향미|단맛|단 맛|초콜|산미|아몬드|바디감|카카오|달고나', lines[i-1]):
                fields['flavor_notes'] = lines[i-1]
    if shop == 'lowkey':
        sizes = {grams(item.get_text(' ', strip=True)) for item in soup.select('select option')}
        sizes.discard(None)
        if len(sizes) == 1:
            fields['weight_g'] = sizes.pop()
        elif sizes:
            fields.update(weight_g=None, weight_options_g=sorted(sizes))
    if shop in ('coffeeplace', 'coffeelibre', 'elcafe'):
        # Cafe24 renders pack sizes either as option tags or as buttons.
        sizes = set()
        for item in soup.select('.xans-product-option option, .xans-product-option li'):
            value = item.get_text(' ', strip=True).split('(')[0].strip()
            if weight := grams(value):
                sizes.add(weight)
        if len(sizes) == 1:
            fields['weight_g'] = sizes.pop()
        elif sizes:
            fields.update(weight_g=None, weight_options_g=sorted(sizes))
    if shop == 'barbaracoco':
        # The shipping weight may say 1kg even on a 200g pack.
        template = soup.select_one('template#prodDetailPC')
        if template:
            lines = [t.strip() for t in template.find_all(string=True) if t.strip()]
            if any('Swiss Water Process' in line and '스위스워터' in line for line in lines):
                fields['process'] = '스위스워터 디카페인'
            for i, text in enumerate(lines):
                if text == 'CUP NOTE' and lines[i+3:i+4] == ['구수함']:
                    fields['flavor_notes'] = ' '.join(lines[i+1:i+3])
                spec = re.fullmatch(r'(가공방식|품종)\s*·?\s+([가-힣A-Za-z0-9 ·-]{2,70})', text.strip())
                if spec:
                    fields[{'가공방식': 'process', '품종': 'variety'}[spec[1]]] = spec[2].strip()
        summary = soup.select_one('.goods_form .goods_summary')
        if summary:
            tags = summary.get_text(' ', strip=True).split('#')
            notes = [tag.strip() for tag in tags if re.search(
                '산미|달콤|바디감|고소|초콜릿|초콜렛|카라멜|쓴맛|쌉쌀|과일향|꽃향|단맛|흑설탕|견과류', tag)]
            if len(tags) > 1 and notes and 'flavor_notes' not in fields:
                fields['flavor_notes'] = ', '.join(notes)
    elif shop == 'coffeelibre':
        panel = soup.select_one('.edibot-product-detail')
        parts = list(panel.stripped_strings) if panel else []
        for i, text in enumerate(parts):
            if text in ('품종', '가공방식') and i + 1 < len(parts):
                value = parts[i+1]
                if value.startswith((':', '：')) and 2 < len(value) < 100:
                    fields.setdefault('variety' if text == '품종' else 'process', value[1:].strip())
            if text == '단맛' and i + 1 < len(parts) and re.fullmatch('[●○]{5}', parts[i+1]):
                for caption in parts[i+2:i+5]:
                    if len(caption) <= 55 and re.search('초콜릿|과일|와이니|너트|깊은 단맛', caption):
                        fields.setdefault('flavor_notes', caption)
                        break
            if text == '｜ 마운틴 워터 디카페인':
                fields.setdefault('process', '마운틴 워터 디카페인')
            if text == '산미 Acidity' and i and ',' in parts[i-1] and len(parts[i-1]) <= 100:
                fields.setdefault('flavor_notes', parts[i-1])
    elif shop in ('coffeeplace', 'elcafe', 'waveon', 'namusairo', 'tide'):
        for row in soup.select('.xans-product-detaildesign tr'):
            heading, cell = row.select_one('th'), row.select_one('td')
            if not heading or not cell:
                continue
            label = ''.join(heading.stripped_strings).replace(' ', '').lstrip('∙')
            value = cell.get_text(' ', strip=True)
            if not value:
                continue
            if label == '용량' and grams(value):
                fields['weight_g'] = grams(value)
            elif label == '품종' and value.lower() not in ('blend', '블렌드') and '/' not in value:
                fields['variety'] = value
            elif label in ('가공법', '가공방법'):
                fields['process'] = value
            elif label in ('컵노트', '향미'):
                fields['flavor_notes'] = re.sub(r'^\[[^\]]+\]\s*', '', value)
            elif shop == 'waveon' and label == '상품간략설명' and re.search(
                    '초콜|향미|견과|산미|단맛|과일|달콤|오렌지|캐러멜|설탕|베리|고소|바디감', value):
                fields['flavor_notes'] = value
    elif shop == 'bunkercompany':
        panel = soup.select_one('#shopProductContentInfo')
        if panel:
            for item in panel.select('#shopProductCaption'):
                match = re.fullmatch(r'Cup\s*:\s*(.{2,150})', item.get_text(' ', strip=True), re.I)
                if match:
                    fields['flavor_notes'] = match[1]
                    break
            title = panel.select_one('h1#shopProductName')
            name = title.get_text(' ', strip=True) if title else ''
            if name.startswith('BUNKER #'):
                caption = panel.select_one('#shopProductCaption')
                text = caption.get_text(' ', strip=True) if caption else ''
                methods = re.findall(
                    r'\b(?:Co-Fermentation with [A-Za-z]+|(?:Fully |Anaerobic |Pulped )?(?:Natural|Washed|Honey))'
                    r'(?=\.|$| (?:Colombia|Ethiopia|India)\b)', text)
                if len(methods) >= 2:
                    fields['process'] = ' + '.join(dict.fromkeys(methods))
            for key, pattern in [('process', r'Ethyl Acetate|(?:(?:Rum Barrel Aged|Anaerobic|Pulped|Red|Black|Yellow) )?(?:Washed|Natural|Honey)'),
                                 ('variety', r'(?:Red |Yellow |Pink )?(?:Geisha|Gesha|Caturra|Typica|Bourbon|Pacamara|Catuai|SL28)')]:
                match = re.search(r'\b(?:' + pattern + r')\b', name, re.I)
                if match:
                    fields[key] = match[0]
    return fields
