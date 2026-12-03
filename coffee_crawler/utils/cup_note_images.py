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


def extract_cup_note_captions(detections, image_height, caption_band):
    """Read the caption row below an explicit flavor heading on an illustrated card."""
    start, end = (image_height * fraction for fraction in caption_band)
    found_heading = False
    captions = []
    for corners, text, confidence in detections:
        text = ' '.join(text.split())
        if not text or confidence < .55:
            continue
        xs, ys = zip(*corners)
        center = (min(ys) + max(ys)) / 2
        if center < start and re.fullmatch(r'(?:' + LABEL + r'|플\s*레\s*이\s*버)\s*[:：]?', text, re.I):
            found_heading = True
        elif start <= center <= end and re.fullmatch(r'[가-힣][가-힣\s,·/\-]*[가-힣]', text):
            if not FIELD.match(text) and not re.fullmatch(LABEL, text, re.I):
                captions.append((min(xs), text))
    if not found_heading:
        return ''
    return _clean_note_values(', '.join(text for _, text in sorted(captions)))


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
    def __init__(self, recognize, logger, crop=None, caption_band=None):
        self.recognize = recognize
        self.logger = logger
        self.crop = tuple(crop or ())
        self.caption_band = tuple(caption_band or ())
        default_root = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache')
        self.cache = Path(os.environ.get('COFFEE_CUP_NOTE_CACHE') or default_root / 'coffee-crawler') / CACHE_VERSION
        self.remaining = MAX_FRESH_OCR

    def read(self, image_url, product_url):
        """Return verified notes, an empty string for no notes, or None on a transient failure."""
        try:
            with requests.get(image_url, headers={'Referer': product_url, 'User-Agent': 'Mozilla/5.0'},
                              timeout=(4, 8), stream=True, allow_redirects=False) as response:
                if response.status_code != 200 or response.headers.get('Content-Type', '').split(';')[0] not in {
                    'image/jpeg', 'image/png', 'image/webp'
                }:
                    return None
                image = bytearray()
                for part in response.iter_content(chunk_size=64 * 1024):
                    image.extend(part)
                    if len(image) > MAX_BYTES:
                        return ''

            layout = self.crop if not self.caption_band else (self.crop, self.caption_band)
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
            payload = bytes(image)
            with Image.open(BytesIO(payload)) as source:
                if source.width * source.height > MAX_PIXELS:
                    return ''
                height = source.height
                if self.crop:
                    width, height = source.size
                    left, top, right, bottom = self.crop
                    region = (round(left * width), round(top * height), round(right * width), round(bottom * height))
                    height = region[3] - region[1]
                    buffer = BytesIO()
                    source.crop(region).convert('RGB').save(buffer, format='PNG')
                    payload = buffer.getvalue()
            self.remaining -= 1
            detections = self.recognize(payload)
            if detections is None:
                return None
            notes = (extract_cup_note_captions(detections, height, self.caption_band)
                     if self.caption_band else extract_cup_notes(detections))
            self._save(key, notes)
            return notes
        except (OSError, ValueError, requests.RequestException) as exc:
            self.logger.info("컵노트 이미지 처리 보류: %s", exc)
            return None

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
