import hashlib
import logging
import unittest
from unittest.mock import MagicMock, Mock, patch

from bs4 import BeautifulSoup

from coffee_crawler.utils.spec_images import candidates, covice_detail_url, read_panel
from coffee_crawler.utils.missing_details import recover


class SpecImagesTest(unittest.TestCase):
    def setUp(self):
        self.link = 'https://latincoffee.kr/shop_view/?idx=1'
        self.prefix = 'https://cdn.imweb.me/upload/S2017042458fdb771a46cd/'
        self.page = BeautifulSoup(f"""
            <img src="{self.prefix}related.jpg">
            <template id="prodDetailPC">
              <img src="https://cdn.imweb.me/upload/other/card.png">
              <img src="{self.prefix}notice.png">
              <img data-src="{self.prefix}info.jpg">
              <img src="{self.prefix}info.jpg">
            </template>""", 'html.parser')

    def test_review_requires_exact_source_bytes_and_url(self):
        from coffee_crawler.utils.cup_note_images import CupNoteImages
        reader = CupNoteImages(None, logging.getLogger())
        review = {'image': self.prefix+'card.png', 'sha256': hashlib.sha256(b'card').hexdigest(),
                  'fields': {'variety': 'Bourbon'}}
        response = MagicMock(status_code=200, headers={'Content-Type': 'image/png'})
        response.__enter__.return_value = response
        with patch('coffee_crawler.utils.cup_note_images.requests.get', return_value=response):
            response.iter_content.return_value = [b'card']
            self.assertEqual(reader.read(review['image'], self.link, review=review), review['fields'])
            self.assertEqual(reader.read(self.prefix+'other.png', self.link, review=review), {})
            response.iter_content.return_value = [b'changed']
            self.assertEqual(reader.read(review['image'], self.link, review=review), {})

    def test_review_only_fills_empty_fields_on_matching_product(self):
        reader = Mock()
        reader.read.return_value = {'process': 'Natural', 'variety': 'Bourbon'}
        shops = {'latincoffee': dict(type='html', active=True, url=self.link, selectors={'product_specs': True})}
        row = dict(cafe_id='latincoffee', name='coffee', link=self.link, processing='Washed')
        other = dict(row, link=self.link+'0')
        with patch.dict('coffee_crawler.utils.missing_details.REVIEWED_CARDS',
                        {self.link: {'image': self.prefix+'info.jpg'}}):
            recover([row, other], shops, lambda _: self.page, lambda _: reader, logging.getLogger())
        reader.read.assert_called_once()
        self.assertEqual(row['variety'], 'Bourbon')
        self.assertEqual(row['processing'], 'Washed')
        self.assertNotIn('variety', other)

    def test_template_deduplication_and_host(self):
        self.assertEqual(candidates(self.page, 'latincoffee', self.link),
                         [self.prefix+'notice.png', self.prefix+'info.jpg'])
        self.assertEqual(candidates(self.page, 'other', self.link), [])

    def test_continue_after_notice_and_preserve_method(self):
        row = dict(cafe_id='latincoffee', name='example', link=self.link, processing='워시드')
        reader = Mock()
        reader.read.side_effect = [{}, {'process': 'Washed', 'variety': 'Typica'}]
        shops = {'latincoffee': dict(type='html', active=True, url=self.link)}
        report = []
        recover([row], shops, lambda _: self.page, lambda _: reader, logging.getLogger(), report=report)
        self.assertEqual(row['variety'], 'Typica')
        self.assertEqual(row['processing'], '워시드')
        self.assertNotIn('process', row)
        self.assertEqual(report[-1]['image'], self.prefix+'info.jpg')

    def test_unknown_values_do_not_pollute_fields(self):
        image = Mock(size=(1280, 5260))
        reader = Mock(side_effect=[['About'], ['Cattura', 'Washed'], ['Cattura', 'Washed']])
        self.assertEqual(read_panel('ikongcoffee', image, reader), {'process': 'Washed'})

    def test_ikong_requires_two_matching_cells(self):
        image = Mock(size=(1280, 5100))
        header = ['About']
        values = ['SL28, SL34, Ruiru 11', 'Washed']
        for reads in [[['Recipe']], [header, values, ['SL28', 'Washed']]]:
            self.assertEqual(read_panel('ikongcoffee', image, Mock(side_effect=reads)), {})
        self.assertEqual(read_panel('ikongcoffee', image, Mock(side_effect=[header, values, values])),
                         dict(variety=values[0], process='Washed'))

    def test_table_requires_heading(self):
        self.assertEqual(read_panel('latincoffee', Mock(size=(1920, 1548)), Mock(return_value=['배송'])), {})

    def test_enlarged_page_must_match_current_product(self):
        link = 'https://www.covice.co.kr/goods/view?no=193'
        zoom = '/goods/view_contents?no=193&zoom=1'
        for href in [zoom, zoom.replace('193', '194'), 'https://other.example' + zoom]:
            soup = BeautifulSoup(f'<div class="guide_origin_image"><a href="{href}"></a></div>', 'html.parser')
            expected = 'https://www.covice.co.kr' + zoom if href == zoom else None
            self.assertEqual(covice_detail_url(soup, link), expected)

    def test_require_two_readings_for_small_cells(self):
        mock = Mock(side_effect=[['Varietal (품종)', 'Process (가공)'],
                                 ['Caturra', 'Washed'], ['Bourbon', 'Washed']])
        self.assertEqual(read_panel('covice', Mock(size=(550, 877)), mock), {})

    def test_region_cannot_be_used_as_a_cultivar(self):
        image = Mock(size=(1000, 3661))
        rows = ['지역 | Colombia', '고도 | 1600-1700m', '품종 | Castillo', '가공 | Natural']
        self.assertEqual(read_panel('bunkercompany', image, Mock(return_value=rows)), {'variety': 'Castillo'})
        self.assertEqual(read_panel('bunkercompany', image, Mock(return_value=rows[:2])), {})
        other = [*rows[:2], '품종 | Colombia', rows[-1]]
        self.assertEqual(read_panel('bunkercompany', image, Mock(side_effect=[rows, other])), {})

    def test_deepblue_labeled_process_only(self):
        image = Mock(size=(800, 6535))
        panel = Mock(return_value=['가공방식 Process / 마운틴 워터 Mountain Water Process'])
        self.assertEqual(read_panel('deepbluelake', image, panel), {'process': 'Mountain Water Process'})
        self.assertEqual(read_panel('deepbluelake', image, Mock(return_value=['Mountain Water Process'])), {})

    def test_all_components_required(self):
        image = Mock(size=(1000, 10140))
        lines = ['Brazil A Pulped Natural 60%', 'Variety Bourbon']
        self.assertEqual(read_panel('centercoffee', image, Mock(return_value=lines)), {})
        lines += ['Peru B Washed 40%', 'Variety Typica']
        self.assertEqual(read_panel('centercoffee', image, Mock(return_value=lines)),
                         dict(process='Pulped Natural + Washed', variety='Bourbon + Typica'))


if __name__ == '__main__':
    unittest.main()
