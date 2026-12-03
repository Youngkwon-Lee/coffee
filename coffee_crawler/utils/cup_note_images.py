"""Read explicitly labeled cup notes from official product images."""

import hashlib
import logging
import os
import re
import tempfile
from io import BytesIO
from pathlib import Path

import requests


LABEL = r'(?:cup\s*notes?|tasting\s*notes?|flavou?r(?:\s*notes?)?|컵\s*노트|테이스팅\s*노트|향미\s*노트)'
FIELD = re.compile(
    r'^(?:region|origin|producer|farm|washing\s+station|grade|variety|varietal|'
    r'process(?:ing)?|altitude|roast|지역|원산지|생산자|품종|가공|고도)\b', re.I,
)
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
        if confidence < .55 or not re.fullmatch(r'[가-힣][가-힣 \-]*[가-힣]', text):
            return ''
        if FIELD.match(text) or CAPTION_LABEL.fullmatch(text):
            return ''
        words.append((min(x for x, _ in corners), text))
    return ' '.join(text for _, text in sorted(words))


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
    def __init__(self, recognize, logger, crop=None, caption_band=None, caption_columns=None):
        self.recognize = recognize
        self.logger = logger
        self.crop = tuple(crop or ())
        self.caption_band = tuple(caption_band or ())
        self.caption_columns = tuple(tuple(column) for column in (caption_columns or ()))
        default_root = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache')
        self.cache = Path(os.environ.get('COFFEE_CUP_NOTE_CACHE') or default_root / 'coffee-crawler') / CACHE_VERSION
        self.remaining = MAX_FRESH_OCR

    def read(self, image_url, product_url):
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

            layout = self.crop
            if self.caption_columns:
                layout = (self.crop, self.caption_band, self.caption_columns)
            digest = hashlib.sha256(repr(layout).encode())
            digest.update(image)
            key = self.cache / digest.hexdigest()
            try:
                return _clean_note_values(key.read_text(encoding='utf-8'))
            except OSError:
                pass

            if not self.remaining:
                return None
            from PIL import Image
            with Image.open(BytesIO(image)) as source:
                width, height = source.size
                if width * height > MAX_PIXELS:
                    return ''
                self.remaining -= 1
                card = source
                if self.crop:
                    left, top, right, bottom = self.crop
                    card = source.crop((round(left * width), round(top * height),
                                        round(right * width), round(bottom * height))).convert('RGB')
                payload = self._png(card) if self.crop else bytes(image)
                detections = self.recognize(payload)
                if detections is None:
                    return None
                notes = (self._read_illustrated_notes(card, detections)
                         if self.caption_columns else extract_cup_notes(detections))
                if notes is None:
                    return None
            self._save(key, notes)
            return notes
        except (OSError, ValueError, requests.RequestException) as exc:
            self.logger.info("컵노트 이미지 처리 보류: %s", exc)
            return None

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
            words = self.recognize(self._png(cell))
            if words is None:
                return None
            if caption := _read_caption(words):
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
