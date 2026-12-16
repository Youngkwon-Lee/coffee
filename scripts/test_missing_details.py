import logging
import unittest
from unittest.mock import Mock

from bs4 import BeautifulSoup

from coffee_crawler.utils.missing_details import recover, labeled_details
from coffee_crawler.utils.cup_note_images import CupNoteImages


class RecoveryTests(unittest.TestCase):
    config = {'bonanza': {'type': 'html', 'url': 'https://shop.example/list', 'active': True}}
    row = {'name': 'single', 'link': 'https://shop.example/p', 'cafe_id': 'bonanza'}
    html = '''<div class="goods_summary"><p>Plum, Cream</p><p></p>
              <p>Origin | example Varietal | Bourbon Process | Washed</p></div>'''

    def test_only_gaps_and_idempotent(self):
        fetch = Mock(return_value=BeautifulSoup(self.html, 'html.parser'))
        row = dict(self.row, weight_options_g=[100, 200], flavor_notes='verified')
        for _ in range(2):
            recover([row], self.config, fetch, Mock(), logging.getLogger())
        fetch.assert_called_once()
        self.assertEqual(row['flavor_notes'], 'verified')
        self.assertEqual(row['variety'], 'Bourbon')
        self.assertEqual(row['process'], 'Washed')
        self.assertEqual(row['processing'], 'Washed')

    def test_ineligible_host_and_failed_read_preserve_rows(self):
        rows = [dict(self.row, link='https://another.example/a'), dict(self.row)]
        original = [d.copy() for d in rows]
        fetch = Mock(side_effect=TimeoutError())
        recover(rows, self.config, fetch, Mock(), logging.getLogger())
        fetch.assert_called_once_with(self.row['link'])
        self.assertEqual(rows, original)

    def test_pack_requires_consistent_total(self):
        soup = BeautifulSoup('', 'html.parser')
        self.assertEqual(labeled_details(soup, 'biroso', '3kg(1kg X 3개)'), {'weight_g': 3000})
        self.assertEqual(labeled_details(soup, 'biroso', '2kg(1kg X 3개)'), {})

    def test_image_requires_heading(self):
        reader = CupNoteImages(None, Mock(), tesseract_mode='biroso')
        reader._panel = Mock(return_value=['Blending', 'Rose, Raspberry', 'Sweet, Clean'])
        self.assertEqual(reader._supplement_card(Mock(size=(860, 1567))), {})


if __name__ == '__main__':
    unittest.main()
