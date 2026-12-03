"""Regression checks for labeled notes and the content-based OCR cache."""

import logging
import tempfile
import unittest
from io import BytesIO
from unittest.mock import MagicMock, Mock, patch

from PIL import Image

from coffee_crawler.utils.cup_note_images import CupNoteImages, extract_cup_notes


def box(x, y, width, text, confidence=.95):
    return ([(x, y), (x + width, y), (x + width, y + 14), (x, y + 14)], text, confidence)


FLAVOR_PANEL = [
    box(160, 1180, 63, 'Flavor'),
    box(444, 1181, 65, 'Region'),
    box(160, 1204, 239, 'Acacia, Bergamot, Peach,'),
    box(444, 1206, 180, 'Chorso, Gedeb, Gedeo'),
    box(160, 1228, 155, 'Lavender, Apricot'),
    box(160, 1267, 83, 'Producer'),
    box(160, 1290, 100, 'Berhan PLC'),
]


class CupNoteTests(unittest.TestCase):
    def test_column_and_wrapped_values_are_kept(self):
        self.assertEqual(extract_cup_notes(FLAVOR_PANEL), 'Acacia, Bergamot, Peach, Lavender, Apricot')

    def test_skips_unlabeled_or_low_confidence_text(self):
        self.assertEqual(extract_cup_notes([box(10, 10, 150, 'Red wine, cherry')]), '')
        self.assertEqual(extract_cup_notes([box(10, 10, 180, 'Cup Notes: Red wine, cherry', .29)]), '')

    def test_stops_at_washing_station_or_trade_grade(self):
        for heading in ('Washing Station', 'Grade & Trade Name'):
            cached_text = f'Cup Notes: Red wine, cherry, {heading}, Gedeb'
            self.assertEqual(extract_cup_notes([box(10, 10, 180, cached_text)]), 'Red wine, cherry')

    def test_normalizes_verified_character_confusions(self):
        text = 'Cup Notes: Red Apple, Plurn, Peach, Cararnel, Golden Syrup'
        self.assertEqual(extract_cup_notes([box(10, 10, 200, text)]), 'Red Apple, Plum, Peach, Caramel, Golden Syrup')

    def test_illustrated_notes_require_heading_and_read_only_caption_cells(self):
        card = Image.new('RGB', (360, 125), color='white')
        first = [box(20, 8, 75, '꽃향'), box(2, 8, 15, '달콤한')]
        second = [box(20, 8, 80, '살구')]
        untrusted = [box(20, 8, 70, '라번다', .30)]
        recognize = Mock(side_effect=[first, second, untrusted])
        reader = CupNoteImages(
            recognize, logging.getLogger(__name__),
            caption_band=(.52, .76), caption_columns=((0, .3), (.35, .65), (.7, 1)),
        )
        self.assertEqual(reader._read_illustrated_notes(card, [box(20, 96, 80, '테이스팅 노트')]), '')
        recognize.assert_not_called()
        self.assertEqual(reader._read_illustrated_notes(card, [box(5, 10, 150, '테이스팅 노트', .42)]),
                         '달콤한 꽃향, 살구')
        sizes = [Image.open(BytesIO(args[0])).size for args, _ in recognize.call_args_list]
        self.assertEqual(sizes, [(216, 60)] * 3)

    def test_same_image_is_recognized_once_across_crawlers(self):
        png = BytesIO()
        Image.new('RGB', (24, 24), color='white').save(png, format='PNG')
        response = MagicMock(status_code=200, headers={'Content-Type': 'image/png'})
        response.__enter__.return_value = response
        response.iter_content.side_effect = lambda **kwargs: iter([png.getvalue()])
        recognize = Mock(return_value=FLAVOR_PANEL)
        url = 'https://coffee.example/detail.png'

        with tempfile.TemporaryDirectory() as cache, patch.dict('os.environ', {'COFFEE_CUP_NOTE_CACHE': cache}):
            with patch('coffee_crawler.utils.cup_note_images.requests.get', return_value=response) as get:
                first = CupNoteImages(recognize, logging.getLogger(__name__))
                second = CupNoteImages(recognize, logging.getLogger(__name__))
                product_url = 'https://coffee.example/product/원두/1018/'
                self.assertEqual(first.read(url, product_url), second.read(url, product_url))
                self.assertEqual(get.call_args.kwargs['headers']['Referer'],
                                 'https://coffee.example/product/%EC%9B%90%EB%91%90/1018/')
        recognize.assert_called_once()


if __name__ == '__main__':
    unittest.main()
