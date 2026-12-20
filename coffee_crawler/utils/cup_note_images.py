"""Read explicitly labeled cup notes from official product images."""

import hashlib
import json
import logging
import os
import re
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

import requests

from .spec_images import read_panel


LABEL = r'(?:cup\s*notes?|tasting\s*notes?|flavou?r(?:\s*notes?)?|컵\s*노트|테이스팅\s*노트|향미\s*노트)'
FIELD = re.compile(
    r'^(?:region|origin|producer|farm|washing\s+station|grade|variety|varietal|'
    r'process(?:ing)?|altitude|roast|지역|원산지|생산자|품종|가공|고도)\b', re.I,
)
KOREAN_CAPTION = re.compile(r'[가-힣][가-힣 \-]*[가-힣]')
CAPTION_LABEL = re.compile(r'(?:' + LABEL + r'|플\s*레\s*이\s*버)\s*[:：]?', re.I)
SEPARATOR = re.compile(r'\s*[,·/•;]\s*')
MAX_BYTES = 6 * 1024 * 1024
MAX_PIXELS = 6_000_000
MAX_FRESH_OCR = 16
CACHE_VERSION = 'cup-notes-v2'


def extract_cup_notes(detections):
    """Find the flavor cell without reading the adjacent region or producer."""
    boxes = []
    for corners, text, confidence in detections:
        text = ' '.join(text.split())
        if not text or confidence < .50:
            continue
        xs, ys = zip(*corners)
        boxes.append((min(xs), min(ys), max(xs), max(ys), text))
    boxes.sort(key=lambda box: (box[1], box[0]))

    for x, y, right, bottom, text in boxes:
        heading = re.fullmatch(LABEL + r'\s*[:：.\-–]?\s*', text, re.I)
        inline = re.fullmatch(LABEL + r'\s*[:：]\s*(.+)', text, re.I)
        if inline:
            return _clean_note_values(inline[1])
        if not heading:
            continue

        height = max(bottom - y, 10)
        left = x - height
        column_end = min(
            (a for a, b, _, _, value in boxes if a > right and abs(b - y) <= height and FIELD.match(value)),
            default=float('inf'),
        )
        lines = sorted(
            (box for box in boxes if left <= box[0] < column_end and
             box[2] <= column_end + height / 3 and y + height / 2 < box[1] <= y + height * 5),
            key=lambda box: (box[1], box[0]),
        )
        values = []
        line_bottom = 0
        for a, b, _, d, value in lines:
            if FIELD.match(value) or re.match(LABEL, value, re.I):
                break
            if values and b - line_bottom > height:
                break
            if not values or b >= line_bottom - height / 3:
                values.append([])
            values[-1].append((a, value))
            line_bottom = max(line_bottom, d)
        text_values = [value.rstrip(',·/•; ') for line in values for _, value in sorted(line)]
        if notes := _clean_note_values(', '.join(text_values)):
            return notes
    return ''


def _has_caption_heading(detections, band_top):
    for corners, text, confidence in detections:
        # Require an exact label here. The separate captions still use a higher cutoff.
        if confidence >= .40 and CAPTION_LABEL.fullmatch(' '.join(text.split())):
            ys = [y for _, y in corners]
            if (min(ys) + max(ys)) / 2 < band_top:
                return True
    return False


def _read_caption(detections):
    words = []
    for corners, text, confidence in detections:
        text = ' '.join(text.split())
        if confidence < .55 or not KOREAN_CAPTION.fullmatch(text):
            return ''
        if FIELD.match(text) or CAPTION_LABEL.fullmatch(text):
            return ''
        words.append((min(x for x, _ in corners), text))
    return ' '.join(text for _, text in sorted(words))


def _read_tesseract_lines(payload, logger, language, page_mode, *, table=False, min_confidence=75, column_gap=None):
    """Keep Tesseract's spacing and punctuation after checking every word's confidence."""
    command = ['tesseract']
    env = {**os.environ, 'OMP_THREAD_LIMIT': '1'}
    if runtime := os.environ.get('COFFEE_TESSERACT_ROOT'):
        root = Path(runtime)
        command = [str(root / 'usr/bin/tesseract'), '--tessdata-dir',
                   str(root / 'usr/share/tesseract-ocr/5/tessdata')]
        env['LD_LIBRARY_PATH'] = str(root / 'usr/lib/x86_64-linux-gnu')
    command += ['stdin', 'stdout', '-l', language, '--psm', page_mode,
                '-c', 'preserve_interword_spaces=1', 'txt', 'tsv']
    try:
        output = subprocess.run(command, input=payload, capture_output=True, timeout=8, check=True, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        logger.info("Tesseract 컵노트 OCR 보류: %s", exc)
        return None

    # The plain result preserves word spacing. TSV supplies per-word confidence.
    rows = [line.split('\t') for line in output.stdout.decode('utf-8').splitlines() if line.strip()]
    lines = [' '.join(row[0].split()) for row in rows if len(row) == 1]
    words = [row for row in rows if len(row) == 12 and row[0] == '5']
    if column_gap:
        # Keep spaces between illustrations, not the spaces OCR inserts inside Korean words.
        groups = []
        right = None
        for word in words:
            x = int(word[6])
            if right is None or x - right > column_gap:
                groups.append('')
            groups[-1] += word[11]
            right = x + int(word[8])
        return groups
    if table:
        grouped = {}
        for word in words:
            grouped.setdefault(tuple(word[1:5]), []).append(word)
        return [' '.join(w[11] for w in line) if all(float(w[10]) >= min_confidence for w in line)
                else '?' for line in grouped.values()]
    if not words or any(float(row[10]) < 80 for row in words):
        return []
    if ''.join(part for line in lines for part in line.split()) != ''.join(
            part for row in words for part in row[11].split()):
        return []
    return lines

def _clean_note_values(value):
    # Common rn/m confusions verified against the original flavor card.
    value = re.sub(r'\bplurn\b', 'Plum', value, flags=re.I)
    value = re.sub(r'\bcararnel\b', 'Caramel', value, flags=re.I)
    notes = [piece.strip(' .:') for piece in SEPARATOR.split(value) if piece.strip(' .:')]
    next_field = next((i for i, note in enumerate(notes) if FIELD.match(note)), len(notes))
    notes = notes[:next_field]
    # A separated list of short terms is considerably safer than adjacent prose.
    if not 2 <= len(notes) <= 9:
        return ''
    if any(len(note) > 28 or not re.fullmatch(r"[\w][\w &'’\-]+", note) for note in notes):
        return ''
    return ', '.join(notes)


class CupNoteImages:
    def __init__(self, recognize, logger, crop=None, caption_band=None, caption_columns=None,
                 tesseract_mode=None):
        self.recognize = recognize
        self.logger = logger
        self.crop = tuple(crop or ())
        self.caption_band = tuple(caption_band or ())
        self.caption_columns = tuple(tuple(column) for column in (caption_columns or ()))
        self.tesseract_mode = tesseract_mode
        self.spec_shop = tesseract_mode[5:] if (tesseract_mode or '').startswith('spec:') else None
        default_root = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache')
        self.cache = Path(os.environ.get('COFFEE_CUP_NOTE_CACHE') or default_root / 'coffee-crawler') / CACHE_VERSION
        self.remaining = 48 if self.spec_shop else {'samchon_bulk': 48, 'waveon': 24, 'jejucr': 48, 'wondoohouse': 56}.get(tesseract_mode, MAX_FRESH_OCR)

    def read(self, image_url, product_url, *, review=None):
        """Return verified notes, an empty string for no notes, or None on a transient failure."""
        try:
            headers = {'Referer': requests.utils.requote_uri(product_url), 'User-Agent': 'Mozilla/5.0'}
            with requests.get(image_url, headers=headers, timeout=(4, 8), stream=True,
                              allow_redirects=False) as response:
                if response.status_code != 200 or response.headers.get('Content-Type', '').split(';')[0] not in {
                    'image/jpeg', 'image/png', 'image/webp'
                }:
                    return None
                image = bytearray()
                for part in response.iter_content(chunk_size=64 * 1024):
                    image.extend(part)
                    if len(image) > MAX_BYTES:
                        return ''

            if review is not None:
                if image_url == review['image'] and hashlib.sha256(image).hexdigest() == review['sha256']:
                    return review['fields']
                return {}

            layout = self.crop
            if self.caption_columns:
                layout = (self.crop, self.caption_band, self.caption_columns)
            if self.tesseract_mode:
                layout = (layout, self.tesseract_mode)
                if self.tesseract_mode == 'coffee304_table':
                    layout = (layout, 'spec-v3')
                if self.tesseract_mode == 'waveon':
                    layout = (layout, 'blend-header-v1')
                if self.tesseract_mode == 'samchon_bulk':
                    layout = (layout, 'notes-v2')
                if self.tesseract_mode in ('jejucr', 'wondoohouse'):
                    layout = (layout, 'card-v6')
            digest = hashlib.sha256(repr(layout).encode())
            digest.update(image)
            key = self.cache / digest.hexdigest()
            try:
                cached = key.read_text(encoding='utf-8')
                if self.spec_shop:
                    return json.loads(cached)
                if self.tesseract_mode in ('blackup', 'lazimcoffee', 'biroso', 'coffeebunker', 'hocuspocus', 'elcafe_table', 'lowkey_details', 'bunker', 'coffee304_table', 'samchon_bulk', 'waveon', 'jejucr', 'wondoohouse') and cached.startswith('{'):
                    return json.loads(cached)
                return _clean_note_values(cached)
            except OSError:
                pass

            if not self.remaining:
                return None
            from PIL import Image
            with Image.open(BytesIO(image)) as source:
                width, height = source.size
                if self.spec_shop:
                    if width * height > 11_000_000:
                        return {}
                    self.remaining -= 1
                    fields = read_panel(self.spec_shop, source, self._panel)
                    if fields:
                        self._save(key, json.dumps(fields, ensure_ascii=False))
                    return fields
                bulk = self.tesseract_mode == 'samchon_bulk'
                if bulk and source.size != (900, 7350):
                    return ''
                waveon = self.tesseract_mode == 'waveon'
                if waveon and (width not in (800, 1000) or not 7000 <= height <= 11500):
                    return ''
                if not bulk and not waveon and width * height > MAX_PIXELS:
                    return ''
                if self.tesseract_mode in ('jejucr', 'wondoohouse'):
                    if self.tesseract_mode == 'jejucr':
                        if source.size != (860, 1594) and not (760 <= width <= 1100 and 1.68 <= height / width <= 1.71):
                            return ''
                        reader = self._jeju_card
                    else:
                        if source.size != (1920, 1080):
                            return ''
                        reader = self._wondoo_card
                    self.remaining -= 1
                    fields = reader(source)
                    if fields:
                        self._save(key, json.dumps(fields, ensure_ascii=False))
                    return fields
                if self.tesseract_mode in ('blackup', 'lazimcoffee', 'biroso', 'coffeebunker', 'hocuspocus'):
                    self.remaining -= 1
                    fields = self._supplement_card(source)
                    if fields:
                        self._save(key, json.dumps(fields, ensure_ascii=False))
                    return fields
                if self.tesseract_mode == 'elcafe_table' and (width != 1000 or not 3150 <= height <= 3250):
                    return ''
                self.remaining -= 1
                if self.tesseract_mode == 'elcafe_table':
                    fields = self._elcafe_table(source)
                    if fields:
                        self._save(key, json.dumps(fields, ensure_ascii=False))
                    return fields
                if self.tesseract_mode in ('bunker', 'lowkey_details'):
                    fields = (self._lowkey_details(source) if self.tesseract_mode == 'lowkey_details'
                              else self._bunker_process(source))
                    if fields:
                        self._save(key, json.dumps(fields, ensure_ascii=False))
                    return fields
                if bulk or waveon:
                    fields = self._waveon_card(source) if waveon else self._samchon_table(source)
                    if waveon:
                        fields.update(self._waveon_process(source))
                    if bulk:
                        fields.update(self._samchon_notes(source))
                    if fields:
                        self._save(key, json.dumps(fields, ensure_ascii=False))
                    return fields
                partial = {}
                if self.tesseract_mode == 'coffee304_table':
                    fields = self._coffee304_table(source)
                    if fields and fields.get('flavor_notes'):
                        self._save(key, json.dumps(fields, ensure_ascii=False))
                        return fields
                    # The fallback previously emitted only notes. Add the new
                    # cultivar without replacing the listing's existing method.
                    if fields.get('variety'):
                        partial['variety'] = fields['variety']
                card = source
                if self.crop:
                    left, top, right, bottom = self.crop
                    card = source.crop((round(left * width), round(top * height),
                                        round(right * width), round(bottom * height)))
                    if 'A' in card.getbands() or 'transparency' in card.info:
                        layer = card.convert('RGBA')
                        card = Image.new('RGB', layer.size, 'white')
                        card.paste(layer, mask=layer.getchannel('A'))
                    else:
                        card = card.convert('RGB')
                payload = self._png(card) if self.crop else bytes(image)
                if self.tesseract_mode == 'english_panel':
                    lines = _read_tesseract_lines(payload, self.logger, 'eng', '6')
                    if lines is None:
                        return None
                    notes = (_clean_note_values(' '.join(lines[1:]))
                             if lines and CAPTION_LABEL.fullmatch(lines[0]) else '')
                else:
                    detections = self.recognize(payload)
                    if detections is None:
                        return partial or None
                    notes = (self._read_illustrated_notes(card, detections)
                             if self.caption_columns else extract_cup_notes(detections))
                    if notes is None:
                        return None
            if partial:
                if notes:
                    partial['flavor_notes'] = notes
                self._save(key, json.dumps(partial, ensure_ascii=False))
                return partial
            self._save(key, notes)
            return notes
        except (OSError, ValueError, requests.RequestException) as exc:
            self.logger.info("컵노트 이미지 처리 보류: %s", exc)
            return None

    def _panel(self, image, box, language, scale=2, mode='6', gap=None):
        crop = image.crop(box)
        payload = self._png(crop.resize((crop.width * scale, crop.height * scale)))
        return _read_tesseract_lines(payload, self.logger, language, mode,
                                     table=True, min_confidence=0, column_gap=gap)

    def _wondoo_card(self, image):
        heading = self._panel(image, (92, 449, 260, 522), 'kor', mode='7')
        if heading is None:
            return None
        if ''.join(heading).replace(' ', '') != '플레이버':
            return {}
        # Ignore the map, the recommendations below the card and all roast scale labels.
        notes = self._panel(image, (92, 682, 1030, 748), 'kor', mode='7', gap=66)
        if notes is None:
            return None
        if not 2 <= len(notes) <= 5:
            return {}
        captions = []
        for i, note in enumerate(notes):
            if not re.fullmatch(r'[가-힣]{2,14}(?:/[가-힣]{2,12})?', note):
                continue
            if '조골릿' in note:
                alternate = self._panel(image, (92, 682, 1030, 748), 'kor', scale=3, mode='7', gap=99)
                if not alternate or len(alternate) != len(notes) or alternate[i] != note.replace('조골릿', '초콜릿'):
                    return {}
                note = alternate[i]
            captions.append(note.replace('조콜릿', '초콜릿').replace('굽직한', '굵직한'))
        fields = {'flavor_notes': ', '.join(captions)} if len(captions) >= 2 else {}
        # The seller sometimes states the cultivar in the English title or Korean description.
        if image is not None:
            box = (50, 52, 1800, 438)
            lines = self._panel(image, box, 'kor+eng', scale=1) or []
            text = ''.join(lines).replace(' ', '')
            if '버번,티피카품종입니다' in text:
                fields['variety'] = '버번, 티피카'
            elif '카투라' in text or 'Caturra' in text:
                title = self._panel(image, box, 'eng', scale=1) or []
                if any(re.fullmatch(r'Costa Rica [A-Za-z ]+ Caturra', line) for line in title):
                    fields['variety'] = 'Caturra'
        return fields

    def _jeju_card(self, image):
        w, h = image.size
        if image.size == (860, 1594):
            heading = self._panel(image, (15, 670, 448, 766), 'kor+eng')
            if not heading or heading[0].replace(' ', '') != 'CupNote.':
                return {}
            row = self._panel(image, (25, 710, 435, 767), 'kor', mode='7')
            description = self._panel(image, (35, 800, 601, 878), 'kor')
            fields = {}
            if row:
                notes = _clean_note_values(row[0].replace(' ', ''))
                if notes:
                    fields['flavor_notes'] = notes
            text = ''.join(description or []).replace(' ', '')
            if '사탕수수(슈가케인)' in text and '카페인' in text and '덜어내' in text:
                fields['process'] = '슈가케인 디카페인'
            return fields
        # Older cards have a smaller canvas and sometimes a second line of notes.
        small = w < 900
        panel = self._panel(image, (0, 490, 450, 760) if small else (0, 615, 490, 765), 'kor+eng')
        if panel is None:
            return None
        lines = [line.replace(' ', '') for line in panel]
        heading = next((i for i, line in enumerate(lines) if re.fullmatch(r'CupNote[.:]?', line, re.I)), None)
        if heading is None or heading + 1 >= len(lines):
            return {}
        notes = lines[heading+1].removeprefix('향미노트:')
        if notes.endswith(',') and heading + 2 < len(lines):
            notes += lines[heading+2]
        if not small:
            korean = self._panel(image, (0, int(h*.417), w//2, int(h*.452)), 'kor', scale=3)
            if korean:
                candidate = korean[0].replace(' ', '')
                if candidate.count(',') >= notes.count(','):
                    # Keep a corroborated reading when the larger scale drops a final consonant.
                    if '곳향' in candidate:
                        alternate = self._panel(image, (0, int(h*.417), w//2, int(h*.452)), 'kor')
                        if alternate and alternate[0].replace(' ', '') == candidate.replace('곳향', '꽃향'):
                            candidate = alternate[0].replace(' ', '')
                        else:
                            candidate = ''
                    notes = candidate
        fields = {}
        # Corrections are limited to complete caption tokens, never descriptive prose.
        corrections = {'감글': '감귤', '코컷': '코코넛', '다크조콜릿': '다크초콜릿',
                       '정사과': '청사과', '헤이즐': '헤이즐넛'}
        tokens = [corrections.get(n, n) for n in notes.split(',')]
        if 2 <= len(tokens) <= 9 and all(re.fullmatch('[가-힣]{2,14}', n) for n in tokens):
            fields['flavor_notes'] = ', '.join(tokens)
        specs = self._panel(image, (100, 860, w, 1050) if small else (118, 972, w, 1140), 'kor+eng')
        if specs is None:
            return None
        if small and not any('품종' in line.replace(' ', '') for line in specs):
            upper = self._panel(image, (60, 760, w, 980), 'kor+eng') or []
            specs.extend(line for line in upper if line.replace(' ', '').startswith('품종:'))
        for line in specs:
            label, sep, value = line.replace(' ', '').partition(':')
            if sep and label == '품종':
                if 'Ruirul1' in value and not small:
                    english = self._panel(image, (100, 960, 936, 1142), 'eng') or []
                    if any(row.replace(' ', '').endswith(':' + value) for row in english):
                        value = value.replace('Ruirul1', 'Ruiru11')
                variety = self._jeju_variety(value)
                if variety:
                    fields['variety'] = variety
            if sep and label == '가공방식':
                method = re.fullmatch(
                    r'(?:워시드|내추럴|허니)?[(]?((?:Anaerobic|Fully|Pulped)?(?:Washed|Natural|Honey))[)]?',
                    value, re.I)
                if method:
                    fields['process'] = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', method[1])
        return fields

    # These layouts often produce plausible but incorrect Korean syllables.
    # Only publish complete cards with recognized vocabulary.
    @staticmethod
    def _jeju_variety(value):
        # Reject species, processing terms and partial lists if any token is uncertain.
        names = ('Caturra', 'Bourbon', 'Yellow Bourbon', 'Mundo Novo', 'Catuai', 'Pacas',
                 'Typica', 'Heirloom Ethiopia Varieties', '74110', '74112', '74158',
                 'Batian', 'Ruiru 11', 'SL28', 'SL34')
        known = {name.replace(' ', '').lower(): name for name in names}
        known['카투아이(catuai)'] = 'Catuai'
        parts = [known.get(token.lower()) for token in value.split(',')]
        if all(parts) and len(set(parts)) == len(parts):
            return ', '.join(parts)

    _card_terms = frozenset((
        '견과류 카카오닙 흑설탕 오렌지 자두 당밀 맥아 곡물 카카오 갈색설탕 볶은땅콩 사과 땅콩 원당 청포도 '
        '헤이즐넛 건포도 스모키 밤의단맛 금귤 밀크초콜릿 허브 초콜릿 말린과일 다크초콜릿 조청 '
        '아몬드 흑설탕의여운 플로럴 복숭아 베르가못 실키한바디 너티 카라멜 복숭아의산미 홍차의향미 '
        '스모키한애프터 오렌지제스트 바질 무화과 시러피 견과류의단맛 진한바디감 다크초콜릿의쓴맛 '
        '살구의산미 토마토의산미 황설탕의단맛 쥬시 얼그레이 레몬캔디 캐모마일 사과의은은한산미 '
        '다크초콜릿의후미 대추같은단맛 말린자두의향 쫀득한바디 깔끔한클린컵 은은한산미'
    ).split())

    def _samchon_notes(self, image):
        def compact(box, mode='6'):
            return ''.join(self._panel(image, box, 'kor', mode=mode) or []).replace(' ', '')

        fields = {}
        for top, start, step in [(2447, 2582, 195), (2263, 2371, 170)]:
            if '세가지인상' not in compact((50, top-10, 875, top+60), '7'):
                continue
            notes = [compact((202, y-9, 675, y+41), '7') for y in range(start, start+3*step, step)]
            if all(n in self._card_terms for n in notes) and len(set(notes)) == 3:
                fields['flavor_notes'] = ', '.join(notes)
            break
        panel = compact((465, 3460, 820, 3610))
        method = re.fullmatch('프로세싱(워시드|내추럴|허니|웻훌링|워터디카페인)', panel)
        if method:
            fields['process'] = method[1]
        return fields

    def _supplement_card(self, image):
        w, h = image.size
        fields = {}
        if self.tesseract_mode == 'blackup' and w == 1000 and 2500 <= h <= 5500:
            lines = self._panel(image, (95, 620, 908, 1580), 'kor+eng', scale=1) or []
            if 'Information' not in lines:
                return {}
            start = lines.index('Information') + 1
            for i in range(start, min(start + 5, len(lines) - 1)):
                variety = re.fullmatch(r'품\s*종 ([A-Za-z0-9, -]{3,65})', lines[i])
                method = re.fullmatch(r'가공\s*방식 (.+)', lines[i+1])
                if not variety or not method:
                    continue
                cultivars = {'74158', 'Chakira', 'Catimor', 'Caturra', 'Abyssinia', 'Pink Bourbon',
                             'Mejorado', 'Milenio', 'Castillo', 'Colombia', 'Geisha', 'Bourbon', 'Typica'}
                values = [v.strip() for v in variety[1].split(',')]
                if all(v in cultivars for v in values):
                    fields['variety'] = ', '.join(values)
                if method[1] in ('Natural', 'Washed', 'Fully Washed', 'Thermal Shock Washed',
                                 'Washed, Decaf E.A', 'Honey', 'Anaerobic Natural'):
                    fields['process'] = method[1]
                break
        elif self.tesseract_mode == 'lazimcoffee' and w == 1720 and h in (2854, 2942, 2976):
            y = 1256 if h == 2854 else 196
            labels = self._panel(image, (175, y+56, 1560, y+98), 'eng', scale=1, gap=120)
            if labels == ['TASTINGNOTE'] * 3:
                def captions(scale):
                    return [' '.join(self._panel(image, (x, y-14, x+445, y+44), 'eng',
                                                 scale=scale, mode='7') or [])
                            for x in (175, 646, 1117)]
                notes = captions(1)
                if all(re.fullmatch('[A-Z ]{3,25}', n) for n in notes) and notes == captions(2):
                    fields['flavor_notes'] = ', '.join(notes)
        elif self.tesseract_mode == 'biroso' and w == 860 and h in (1567, 1608):
            lines = self._panel(image, (50, 659, 329, 770), 'eng') or []
            if lines[:1] == ['Taste Note'] and len(lines) == 3:
                notes = _clean_note_values(', '.join(line.rstrip(',') for line in lines[1:]))
                if notes and 'Chestrnut' not in notes:
                    fields['flavor_notes'] = notes
        elif self.tesseract_mode == 'coffeebunker' and (w, h) == (1000, 1082):
            method = ''.join(self._panel(image, (266, 598, 490, 650), 'eng', mode='7') or []).strip('| ')
            if method in ('Washed', 'Natural', 'Honey'):
                fields['process'] = method
            notes = self._panel(image, (521, 794, 941, 851), 'kor', gap=35) or []
            if (len(notes) == 3 and all(re.fullmatch('[가-힣]{2,8}', x) for x in notes)
                    and notes == self._panel(image, (521, 794, 941, 851), 'kor', scale=3, gap=35)):
                fields['flavor_notes'] = ', '.join(notes)
        elif self.tesseract_mode == 'hocuspocus' and 850 <= w <= 865 and 1500 <= h <= 1750:
            lines = self._panel(image, (120, int(h*.57), 745, int(h*.86)), 'eng') or []
            for i, line in enumerate(lines):
                if line.startswith('Roasting Point ') and i+1 < len(lines):
                    value = lines[i+1]
                    if value.endswith(',') and i+2 < len(lines):
                        value += ' ' + lines[i+2]
                    notes = _clean_note_values(value)
                    if notes:
                        fields['flavor_notes'] = notes
                if line.startswith('Processing ') and re.fullmatch('[A-Za-z ]{3,42}', line[11:]):
                    fields['process'] = line[11:]
                if line.startswith('Variety ') and re.fullmatch('[A-Za-z0-9, ]{3,50}', line[8:]):
                    fields['variety'] = line[8:]
        return fields

    def _elcafe_table(self, image):
        if image.width != 1000 or not 3150 <= image.height <= 3250:
            return {}
        lines = self._panel(image, (20, 1737, 990, 1905), 'kor+eng', scale=1)
        if not lines or len(lines) != 2:
            return {}
        rows = [line.partition('|') for line in lines]
        if [key.replace(' ', '') for key, _, value in rows] != ['품종', '가공방식']:
            return {}
        variety, method = [value.strip() for _, _, value in rows]
        fields = {}
        if re.fullmatch(r'(?:Fully |Super Dry |Anaerobic )?(?:Washed|Natural|Honey)'
                        r'(?: Process| & Mountain Water Decaf)?', method):
            fields['process'] = method
        if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9, -]{1,60}', variety):
            fields['variety'] = variety
        return fields

    def _lowkey_details(self, image):
        if image.width not in (860, 861) or not 2500 <= image.height <= 5000:
            return {}
        rgba = image.convert('RGBA')
        from PIL import Image
        card = Image.new('RGB', image.size, 'white')
        card.paste(rgba, mask=rgba.getchannel('A'))
        if image.height < 3000:
            lines = self._panel(card, (15, 820, 830, 985), 'eng', scale=1)
            text = ' '.join(lines or [])
            pack = re.search(r'(\d+)\s*curated cupping samples from Lowkey \((\d+)g each\)', text)
            total = re.search(r'\b(\d+)g per package\b', text)
            if pack and total and int(pack[1]) * int(pack[2]) == int(total[1]):
                return {'weight_g': int(total[1])}
            return {}
        lines = self._panel(card, (25, round(card.height*.74), 840, card.height-55), 'eng', scale=1)
        if not lines or 'Growing details' not in lines:
            return {}
        start = lines.index('Growing details')
        fields = {}
        if 'Cup note' in lines[:start]:
            notes = _clean_note_values(' '.join(lines[lines.index('Cup note')+1:start]))
            if notes:
                fields['flavor_notes'] = notes
        for line in lines[start+1:]:
            variety = re.fullmatch(r'Variety\s*:\s*([A-Za-z0-9][A-Za-z0-9, -]{1,45})', line)
            method = re.fullmatch(r'Process\s*:?\s*((?:Fully |Anaerobic )?(?:Washed|Natural|Honey)'
                                  r'(?: Dry Fermentation| Aerobic)?)', line)
            if variety:
                fields['variety'] = variety[1]
            if method:
                fields['process'] = method[1]
        return fields

    def _bunker_process(self, image):
        if image.width != 1000:
            return {}
        if 5500 <= image.height <= 6000:
            lines = self._panel(image, (120, 1634, 925, 1744), 'kor+eng') or []
            value = next((line[3:].strip() for line in lines if line.startswith('가공:')), '')
        elif 3400 <= image.height <= 4000:
            label = self._panel(image, (120, 510, 240, 570), 'kor', scale=1, mode='7')
            if ''.join(label or []).replace(' ', '') != '가공':
                return {}
            lines = self._panel(image, (275, 510, 950, 570), 'eng', scale=1, mode='7')
            value = ' '.join(lines or [])
        else:
            return {}
        if re.fullmatch(r'Co-Fermentation with [A-Za-z]+|Double Anaerobic \(E\.A Decaf\)|'
                        r'(?:Fully |Anaerobic |Pulped )?(?:Washed|Natural|Honey)', value):
            return {'process': value}
        return {}

    def _waveon_process(self, image):
        # The seller's blend description follows the English title, below reviews.
        if image.width != 800:
            return {}
        lines = self._panel(image, (25, 1380, 780, 1560), 'kor+eng', scale=1) or []
        for title, caption in zip(lines, lines[1:]):
            if not re.fullmatch(r'Waveon[A-Za-z]+BlendCoffee', title.replace(' ', ''), re.I):
                continue
            method = r'(내[추츄]럴|워시드|허니)'
            match = re.fullmatch(r'(?:에티오피아|콜롬비아|과테말라|브라질|케냐)?' + method + ',' + method +
                                 r'블[렌랜]딩(?:으로.*)?', caption.replace(' ', ''))
            if match:
                values = [v.replace('내츄럴', '내추럴') for v in match.groups()]
                if len(set(values)) == 2:
                    return {'process': ' + '.join(values)}
        return {}

    def _waveon_card(self, image):
        # Anchor to the footer. Find the heading and rows by their dark text bands.
        w, h = image.size
        scale = w / 800
        top = h - round(3710 * scale)
        card = image.crop((0, top, w, top + round(404 * scale))).resize((800, 404))
        ink = card.convert('L').point(lambda v: 255 if v < 105 else 0)
        bands = []
        for y, present in enumerate(ink.crop((90, 0, 720, 404)).getprojection()[1]):
            if present:
                if not bands or y - bands[-1][1] > 5:
                    bands.append([y, y])
                bands[-1][1] = y
        notes = []
        anchored = False
        for a, b in bands:
            if not anchored:
                if 40 <= b-a <= 65:
                    label = self._panel(card, (375, a-4, 730, b+5), 'eng', mode='7')
                    anchored = ''.join(label or []).replace(' ', '').lower() == 'tastingnote'
                continue
            if not 25 <= b-a <= 42:
                break
            # A long final note can extend across the centre gutter.
            split = ink.crop((470, a, 700, b)).getbbox() is not None
            for left, right in ([(105, 405), (432, 742)] if split else [(105, 742)]):
                for scale, margin in [(1, 8), (2, 5), (3, 10)]:
                    box = (left, a-margin, right, b+margin+1)
                    lines = self._panel(card.convert('L'), box, 'kor', scale=scale, mode='7')
                    note = ''.join(lines or []).replace(' ', '').strip(' *·ㆍ•.')
                    if note in self._card_terms:
                        break
                else:
                    return {}
                notes.append(note)
        return {'flavor_notes': ', '.join(notes)} if 3 <= len(notes) <= 6 else {}

    def _samchon_table(self, image):
        # Only the 900 x 7350 bulk template, and only if both headings are present.
        def read(box, lang, scale=2, confidence=75):
            crop = image.crop(box)
            payload = self._png(crop.resize((crop.width * scale, crop.height * scale)))
            return _read_tesseract_lines(payload, self.logger, lang, '6', table=True,
                                         min_confidence=confidence) or []

        panel = read((45, 3370, 850, 3850), 'kor+eng')
        if '산지 프로세싱' not in panel or '품종 고도' not in panel:
            return {}
        result = {}
        row = panel.index('산지 프로세싱') + 1
        if row < len(panel):
            method = re.search(r'(워시드|내추럴|허니)$', panel[row].replace(' ', ''))
            if method:
                result['process'] = method[1]
        # Hyphen-separated codes often split differently. Require agreement at two scales.
        readings = {''.join(read((75, 3730, 410, 3840), 'eng', scale, 60)).replace(' ', '')
                    for scale in (2, 3)}
        if len(readings) == 1:
            value = readings.pop()
            names = {'CATURRA': 'Caturra', 'BOURBON': 'Bourbon', 'REDCATUAI': 'Red Catuai',
                     'TYPICA': 'Typica', 'CASTILLO': 'Castillo', 'S759': 'S759', 'RASUNA': 'Rasuna'}
            parts = re.split('[&/]', value)
            if all(part in names for part in parts):
                result['variety'] = ', '.join(names[part] for part in parts)
            codes = value.split('-')
            if all(re.fullmatch(r'(?:SL\d{2}|RUIRU11|BATIAN)', code) for code in codes):
                result['variety'] = ', '.join(codes)
        return result

    def _coffee304_table(self, image):
        # The two columns share baselines. Reading them together mixes region into flavor.
        w, h = image.size
        if not (2.4 < h / w < 2.6):
            return {}
        fields = {}
        for left, right in ((0.07, 0.50), (0.50, 0.93)):
            panel = image.crop((round(w * left), round(h * .435), round(w * right), round(h * .82)))
            panel = panel.resize((740, 1648))
            lines = _read_tesseract_lines(self._png(panel), self.logger, 'eng', '6', table=True)
            if not lines:
                continue
            for i, label in enumerate(lines[:-1]):
                value = lines[i+1]
                if label == 'Flavor':
                    for end in range(i+2, min(i+5, len(lines))):
                        if lines[end] in ('Farm', 'Washing Station', 'Producer', 'Station'):
                            notes = _clean_note_values(' '.join(lines[i+1:end]))
                            if notes:
                                fields['flavor_notes'] = notes
                            break
                elif label == 'Process' and value in ('Washed', 'Natural', 'Honey', 'Anaerobic Natural'):
                    fields['process'] = value
                elif label == 'Variety' and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 ,.-]{1,55}', value):
                    if not FIELD.match(value):
                        fields['variety'] = value
        if image.size == (860, 2140) and not fields.get('variety'):
            # The small code on Kenya cards has low word confidence. Require
            # independent scales to agree on a complete, restricted code list.
            readings = []
            for scale in (1, 3):
                lines = self._panel(image, (432, 1248, 810, 1311), 'eng', scale=scale)
                if not lines or len(lines) != 2 or lines[0] != 'Variety':
                    break
                codes = re.sub(r'(?i)\bRuiru *[1lI]{2}\b', 'Ruiru 11', lines[1]).split(', ')
                if not all(code in ('SL28', 'SL34', 'Ruiru 11', 'Batian') for code in codes):
                    break
                readings.append(', '.join(codes))
            if len(readings) == 2 and readings[0] == readings[1]:
                fields['variety'] = readings[0]
        if not fields.get('variety') and image.size == (860, 2140):
            crop = image.crop((430, 1220, 830, 1310)).resize((1600, 360))
            lines = _read_tesseract_lines(self._png(crop), self.logger, 'eng', '6', table=True)
            if lines and len(lines) == 2 and lines[0] == 'Variety':
                # Only normalize the known cultivar code, never arbitrary words.
                codes = re.sub(r'(?i)\bRuiru[1lI]{2}\b', 'Ruiru 11', lines[1]).split(', ')
                if all(re.fullmatch(r'SL\d{2}|Ruiru 11|Batian', code) for code in codes):
                    fields['variety'] = ', '.join(codes)
        return fields

    @staticmethod
    def _png(image):
        buffer = BytesIO()
        image.save(buffer, format='PNG')
        return buffer.getvalue()

    def _read_illustrated_notes(self, card, detections):
        from PIL import Image

        width, height = card.size
        top, bottom = [round(height * fraction) for fraction in self.caption_band]
        if not _has_caption_heading(detections, top):
            return ''

        captions = []
        for left, right in self.caption_columns:
            cell = card.crop((round(left * width), top, round(right * width), bottom))
            cell = cell.resize((cell.width * 2, cell.height * 2), Image.Resampling.LANCZOS)
            payload = self._png(cell)
            words = self.recognize(payload)
            if words is None:
                return None
            caption = _read_caption(words)
            if not caption and self.tesseract_mode == 'korean_captions':
                lines = _read_tesseract_lines(payload, self.logger, 'kor', '7')
                if lines is None:
                    return None
                if len(lines) == 1 and KOREAN_CAPTION.fullmatch(lines[0]) and not (
                        FIELD.match(lines[0]) or CAPTION_LABEL.fullmatch(lines[0])):
                    caption = lines[0]
            if caption:
                captions.append(caption)
        return _clean_note_values(', '.join(captions))

    def _save(self, key, notes):
        temporary = None
        try:
            self.cache.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.cache, delete=False) as f:
                temporary = Path(f.name)
                f.write(notes)
            temporary.replace(key)
            keys = [path for path in self.cache.iterdir() if re.fullmatch(r'[0-9a-f]{64}', path.name)]
            for stale in sorted(keys, key=lambda path: path.stat().st_mtime)[:-256]:
                stale.unlink(missing_ok=True)
        except OSError as exc:
            self.logger.debug("컵노트 OCR 캐시를 기록하지 못했습니다: %s", exc)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
