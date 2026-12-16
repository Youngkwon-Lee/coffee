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

    def test_blackup_requires_labeled_card_and_known_values(self):
        reader = CupNoteImages(None, logging.getLogger(), tesseract_mode='blackup')
        image = Mock()
        image.size = (1000, 3340)
        reader._panel = Mock(return_value=['Information', '품종 Pink Bourbon', '가공 방식 Thermal Shock Washed'])
        self.assertEqual(reader._supplement_card(image),
                         {'variety': 'Pink Bourbon', 'process': 'Thermal Shock Washed'})
        reader._panel.return_value = ['Information', '품종 Huila', '가공 방식 Nataurl']
        self.assertEqual(reader._supplement_card(image), {})
        reader._panel.return_value = ['품종 Bourbon', '가공 방식 Washed']
        self.assertEqual(reader._supplement_card(image), {})

    def test_hytte_requires_all_components_to_have_a_method(self):
        html = '<template id="prodDetailPC">블렌드 구성:<br>Brazil A Pulped Natural<br>Peru B Washed<br>커피 설명</template>'
        for name, expected in [('Washed', {'process': 'Pulped Natural + Washed'}), ('Unknown', {})]:
            panel = BeautifulSoup(html.replace('Washed', name), 'html.parser')
            self.assertEqual(labeled_details(panel, 'hytte', 'blend'), expected)

    def test_origin_specs_require_product_panels(self):
        cases = [
            ('beanbrothers', '<div class="detail_view"><div class="txt">FACT SHEET'
             '<p><span>가공:</span>워시드</p><p>\u202d품종: 74158</p></div></div>',
             dict(process='워시드', variety='74158')),
            ('ulurucoffee', '<div class="product_detail_contents"><section>'
             '<div class="in_cont_box_tit">INFO</div>품종 : Typica<br>가공방법 : Washed</section></div>',
             dict(process='Washed', variety='Typica')),
            ('sparrowcoffee', '<div id="prdDetail"><div id="detailArea"><p><strong>Variety</strong>'
             'Mixed Heirloom</p></div></div>', dict(variety='Mixed Heirloom')),
            ('coffeemontage', '<div class="detail_explain_box">품종<br>Variety<br>- 74110,<br>74112</div>',
             dict(variety='74110, 74112')),
            ('fritz', '<div id="prdDscp">품종 Variety<br>: 에티오피아 자생종 Heirloom</div>',
             dict(variety='에티오피아 자생종 Heirloom')),
            ('beanbrothers', '<p>품종: Bourbon</p><div class="txt">FACT SHEET</div>', {}),
        ]
        for shop, html, expected in cases:
            with self.subTest(shop=shop):
                self.assertEqual(labeled_details(BeautifulSoup(html, 'html.parser'), shop, ''), expected)

    def test_cultivar_ocr_drops_uncertain_lists(self):
        self.assertEqual(CupNoteImages._jeju_variety('Caturra,YellowBourbon'), 'Caturra, Yellow Bourbon')
        self.assertIsNone(CupNoteImages._jeju_variety('Ruirul1,SL28'))
        self.assertIsNone(CupNoteImages._jeju_variety('Natural'))

    def test_explicit_seller_labels(self):
        cases = [
            ('anthracite', '<div class="goods_summary">품종 : Bourbon<br>가공방식 : Washed<br>중량 : 200g</div>',
             dict(variety='Bourbon', process='Washed', weight_g=200)),
            ('hytte', '<template id="prodDetailPC"><b>노트:</b>체리, 레몬<br>구성: Mixed</template>',
             dict(flavor_notes='체리, 레몬')),
            ('beanbrothers', '<dl class="item_detail_list"><dt>용량</dt><dd>200g/1kg</dd></dl>',
             dict(weight_options_g=[200, 1000])),
            ('suan', '<div id="sel_opt1_layer_99"><div onclick="">500g</div></div>'
                     '<div id="sel_opt1_layer_12"><div onclick="">200g</div></div>', dict(weight_g=200)),
            ('blackup', '<meta property="og:description" content="플로럴, 베리, 시트러스    평일 오전9시">',
             dict(flavor_notes='플로럴, 베리, 시트러스')),
            ('blackup', '<meta property="og:description" content="Roasting Level : Dark">', {}),
        ]
        for shop, html, expected in cases:
            with self.subTest(shop=shop):
                self.assertEqual(labeled_details(BeautifulSoup(html, 'html.parser'), shop, '', '#sellprice_12'),
                                 expected)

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
