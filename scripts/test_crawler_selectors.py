#!/usr/bin/env python3
"""상품 목록 선택자와 크롤 결과를 검사하는 오프라인 회귀 테스트."""

import copy
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import yaml
from bs4 import BeautifulSoup

from check_crawler_selectors import ROOT, check_selectors

FIXTURE = Path(__file__).parent / 'fixtures/fritz_product_cards.html'


def check_fritz_fixture(config):
    result = check_selectors(FIXTURE.read_text(encoding='utf-8'), config['cafes']['fritz'])
    if not result['passed'] or result['cards'] != 2:
        return f'프릳츠 상품 링크 회귀: {result}'
    return None


class SelectorTests(unittest.TestCase):
    def setUp(self):
        self.config = yaml.safe_load((ROOT / 'config/crawler_config.yaml').read_text(encoding='utf-8'))
        self.cafe = copy.deepcopy(self.config['cafes']['fritz'])
        self.html = FIXTURE.read_text(encoding='utf-8')

    def test_product_specs_are_scoped_and_keep_compound_methods(self):
        from coffee_crawler.utils.product_specs import product_specs
        page = BeautifulSoup("""
            <div class="goods_form"><div class="goods_summary">
            <p>품종 : 74110, 74112</p><p>가공방식 : 무산소 워시드</p>
            <p>노트 : 라임, 키위</p></div></div>
            <div class="prod-detail-section--product">
            <p class="prod-detail-section__item">무게 <span>0.2kg</span></p></div>
            <p>노트 : 관련상품</p>""", 'html.parser')
        self.assertEqual(product_specs(page, 'gachicoffee'), {
            'weight_g': 200, 'variety': '74110, 74112',
            'process': '무산소 워시드', 'flavor_notes': '라임, 키위'})

    def test_multi_weight_overrides_title_guess(self):
        from coffee_crawler.utils.product_specs import product_specs
        for options, expected in [(['1kg'], 1000), (['200g / Whole bean', '200g / Espresso'], 200),
                                  (['200g', '500g'], None), (['200g / 500g'], None)]:
            html = '<select class="xans-product-option">' + ''.join(
                f'<option>{value}</option>' for value in options) + '</select>'
            fields = product_specs(BeautifulSoup(html, 'html.parser'), 'thesamchon')
            self.assertEqual(fields['weight_g'], expected)
            if expected is None:
                self.assertEqual(fields['weight_options_g'], [200, 500])

    def test_bulk_table_reads_wrapped_varieties(self):
        from coffee_crawler.utils.cup_note_images import CupNoteImages
        from PIL import Image
        reader = CupNoteImages(None, None)
        with patch('coffee_crawler.utils.cup_note_images._read_tesseract_lines',
                   side_effect=[['산지 프로세싱', '과테말라 워시드', '품종 고도'],
                                ['CATURRA &', 'BOURBON'], ['CATURRA & BOURBON']]):
            self.assertEqual(reader._samchon_table(Image.new('L', (900, 7350))),
                             {'process': '워시드', 'variety': 'Caturra, Bourbon'})

    def test_bulk_table_requires_matching_codes_and_headers(self):
        from coffee_crawler.utils.cup_note_images import CupNoteImages
        from PIL import Image
        reader = CupNoteImages(None, None)
        image = Image.new('L', (900, 7350))
        with patch('coffee_crawler.utils.cup_note_images._read_tesseract_lines',
                   side_effect=[['산지 프로세싱', '케냐 워 시 드', '품종 고도'],
                                ['SL28-SL34-', 'RUIRU11'], ['SL28-SL38-', 'RUIRU11'], ['other']]):
            self.assertEqual(reader._samchon_table(image), {'process': '워시드'})
            self.assertEqual(reader._samchon_table(image), {})

    def test_title_weight_is_unambiguous(self):
        from coffee_crawler.utils.product_specs import title_weight
        for text, expected in [('원두 0.2kg', 200), ('200g·500g', None), ('2 x 200g', None),
                               ('200g x 2', None), ('200g 2봉', None), ('200g', 200)]:
            self.assertEqual(title_weight(text), expected)

    def test_spaced_spec_labels_and_shipping_weight(self):
        from coffee_crawler.utils.product_specs import product_specs
        soup = BeautifulSoup("""<table class="xans-product-detaildesign">
            <tr><th>품 종</th><td>74110</td></tr><tr><th>용 량</th><td>100g</td></tr>
            <tr><th>향 미</th><td>홍차, 레몬</td></tr><tr><th>가공법</th><td>워시드</td></tr>
            </table>""", 'html.parser')
        self.assertEqual(product_specs(soup, 'namusairo'), dict(
            weight_g=100, variety='74110', flavor_notes='홍차, 레몬', process='워시드'))
        soup = BeautifulSoup('<template id="prodDetailPC"><div>가공방식 · 워시드</div></template>'
                             '<div class="prod-detail-section--product"><p class="prod-detail-section__item">'
                             '무게 1kg</p></div>', 'html.parser')
        self.assertEqual(product_specs(soup, 'barbaracoco'), {'process': '워시드'})

    def test_bunker_reads_only_caption_and_named_fields(self):
        from coffee_crawler.utils.product_specs import product_specs
        soup = BeautifulSoup("""<div id="shopProductContentInfo">
            <h1 id="shopProductName">Farm Geisha Anaerobic Natural</h1>
            <span id="shopProductCaption">Cup: 자스민. 청포도</span></div>""", 'html.parser')
        self.assertEqual(product_specs(soup, 'bunkercompany'), dict(
            flavor_notes='자스민. 청포도', variety='Geisha', process='Anaerobic Natural'))

    def test_pack_options_and_blend_caption(self):
        from coffee_crawler.utils.product_specs import product_specs
        html = '''<div class="xans-product-option"><li>110g</li><li>1.5kg</li></div>'''
        result = product_specs(BeautifulSoup(html, 'html.parser'), 'coffeeplace')
        self.assertEqual(result['weight_options_g'], [110, 1500])
        self.assertIsNone(result['weight_g'])
        html = '''<select class="xans-product-option"><option>200g</option>
        <option>500g (+15,000원)</option></select><div class="edibot-product-detail">
        단맛<br>●●●●○<br>인도 50%<br>다크 초콜릿과 묵직한 바디</div>'''
        result = product_specs(BeautifulSoup(html, 'html.parser'), 'coffeelibre')
        self.assertEqual(result['weight_options_g'], [200, 500])
        self.assertEqual(result['flavor_notes'], '다크 초콜릿과 묵직한 바디')

    def test_terarosa_uses_title_instead_of_expiration_date(self):
        from coffee_crawler.crawlers.terarosa_crawler import TerarosaCrawler
        crawler = TerarosaCrawler('terarosa', self.config['cafes']['terarosa'])
        rows = [{'itemname': name, 'datevalue': '2028.10.01', 'datetype': '소비기한'}
                for name in ['과테말라 부르봉 워시드', '하우스 블렌드', '에티오피아 토착종 워시드']]
        with patch.object(crawler, '_safe_request', side_effect=[
                (SimpleNamespace(text='<meta name="csrf-token" content="fixture">'), True),
                (SimpleNamespace(json=lambda: {'rows': rows}), True)]):
            beans = crawler._crawl_impl()
        self.assertEqual(beans[0]['variety'], '부르봉')
        self.assertEqual(beans[0]['process'], '워시드')
        self.assertFalse(beans[1]['process'])
        self.assertNotIn('origin', beans[1])
        self.assertEqual(beans[2]['variety'], '토착종')
        self.assertNotIn('variety', crawler._extract_bean_info('원두 74158'))
        self.assertEqual(crawler._extract_bean_info('에티오피아 두완초 74158 내추럴')['variety'], '74158')

    def test_compound_processing_is_not_reduced_to_a_generic_term(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler
        crawler = HtmlCrawler('coffeeplace', self.config['cafes']['coffeeplace'])
        for method in ('블랙 허니', '레드 허니', '블랙허니', '무산소 내추럴', '더블 무산소 워시드',
                       '펄프드 내추럴', '워시드'):
            with self.subTest(method=method):
                result = crawler._extract_bean_info(f'에티오피아 시다마 PG1 {method} 110g')
                self.assertEqual(result['processing'], method)
                self.assertNotIn('variety', result)

    def test_coffeeplace_detail_and_sidamo(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler
        crawler = HtmlCrawler('coffeeplace', self.config['cafes']['coffeeplace'])
        self.assertNotIn('variety', crawler._extract_bean_info('에티오피아 시다모 워시드'))
        page = '<table class="xans-product-detaildesign"><tr><th>컵노트</th><td>[라이트] 백도, 망고</td></tr></table>'
        with patch.object(crawler, '_safe_request', return_value=(SimpleNamespace(text=page), True)):
            self.assertEqual(crawler._fetch_product_detail('https://coffeeplace.kr/product/1'),
                             {'flavor_notes': '백도, 망고'})

    def test_jeju_skips_shared_panels_and_limits_cdn_to_shop(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler
        crawler = HtmlCrawler('jejucr', self.config['cafes']['jejucr'])
        url = 'https://www.jejucr.com/goods/goods_view.php?goodsNo=1'
        host = 'https://cdn-saas-web-135-210.cdn-nhncommerce.com/'
        card = host + 'jejucr95_godomall_com/data/editor/goods/250616/' + 'a'*32 + '_123456.png'
        sources = [card]*3 + [card.replace('jejucr95', 'other'), card]
        page = '<div class="detail_cont">' + ''.join(
            f'<img class="js-smart-img" src="{src}">' for src in sources) + '</div>'
        with patch.object(crawler, '_safe_request', return_value=(SimpleNamespace(text=page), True)), \
                patch('coffee_crawler.crawlers.html_crawler.CupNoteImages') as factory:
            factory.return_value.read.return_value = {'process': 'Washed', 'flavor_notes': '감초, 자몽'}
            result = crawler._fetch_product_detail(url)
            factory.return_value.read.assert_called_once_with(card, url)
            self.assertEqual(result['processing'], 'Washed')
            self.assertEqual(result['flavor_notes_image'], card)

    def test_wondoo_does_not_require_an_ethiopian_product(self):
        from coffee_crawler.utils.product_specs import product_specs
        selectors = self.config['cafes']['wondoohouse']['selectors']
        self.assertNotIn('product_cup_note_name_pattern', selectors)
        self.assertEqual(selectors['product_cup_note_tesseract_mode'], 'wondoohouse')
        card = BeautifulSoup('<meta property="og:title" content="케냐 AA">', 'html.parser')
        self.assertNotIn('process', product_specs(card, 'wondoohouse'))
        card.meta['content'] = '콜롬비아 핑크버번 무산소 내추럴'
        self.assertEqual(product_specs(card, 'wondoohouse')['process'], '무산소 내추럴')

    def test_current_config_matches_real_cards(self):
        self.assertIsNone(check_fritz_fixture(self.config))

    def test_real_parser_keeps_bean_and_excludes_drip_bag(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        self.cafe['selectors'].pop('product_flavor_notes')
        crawler = HtmlCrawler('fritz', self.cafe)
        with patch.object(crawler, '_safe_request', return_value=(SimpleNamespace(text=self.html), True)):
            rows = crawler.crawl()
        self.assertEqual(len(rows), 1)
        self.assertIn('올드독', rows[0]['name'])
        self.assertTrue(rows[0]['link'].startswith('https://m.fritz.co.kr/product/'))

    def test_momos_list_keeps_cup_notes_and_existing_product_link(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        crawler = HtmlCrawler('momoscoffee', self.config['cafes']['momoscoffee'])
        page = '''
            <div class="_item_wrap"><div class="shop-item">
              <a class="shop-item-thumb" href="/shop/?idx=7449"></a>
              <div class="item-pay"><h2>원두 에티오피아 부르사 워시드</h2>
                <div class="pay">20,000원</div>
              </div>
              <div class="tms-product-info"><p>살구, 케인 슈가, 홍차</p></div>
            </div></div>
            <ul class="pagination"><li class="active"><a href="?page=2">2</a></li>
              <li><a href="javascript:;" class="disabled">Next</a></li>
            </ul>
        '''
        with patch.object(crawler, '_safe_request', return_value=(SimpleNamespace(text=page), True)):
            rows = crawler.crawl()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['flavor_notes'], '살구, 케인 슈가, 홍차')
        self.assertEqual(rows[0]['link'], 'https://m.momos.co.kr/shop_view/?idx=7449')

    def test_fritz_reads_only_explicit_tasting_notes_section(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        html = '''
          <div class="description2">* 블렌딩 정보<br>Wine yeast, Ethiopia<br>
          * 테이스팅 노트<br>홍차, 살구<br>* 추천 레시피<br>건포도 디저트</div>
        '''
        crawler = HtmlCrawler('fritz', {**self.cafe, 'page_delay': 0})
        responses = [(SimpleNamespace(text=page), True) for page in (self.html, html)]
        with patch.object(crawler, '_safe_request', side_effect=responses) as request:
            rows = crawler.crawl()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['flavor_notes'], '홍차, 살구')
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args_list[1].args[0], rows[0]['link'])

    def test_elcafe_reads_only_official_detail_images_and_prefers_text(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        crawler = HtmlCrawler('elcafe', self.config['cafes']['elcafe'])
        url = 'https://elcafe.co.kr/product/detail.html?product_no=1018'
        html = '''
            <div class="sp-product-spec">상품 소개</div>
            <div id="prdDetail">
              <img src="/web/upload/NNEditor/banner.jpg">
              <div id="sp-detail-description">
                <img ec-data-src="/web/upload/NNEditor/decoration.jpg">
                <img ec-data-src="/web/upload/NNEditor/notes.jpg">
              </div>
            </div>
        '''
        response = SimpleNamespace(text=html)
        with patch.object(crawler, '_safe_request', return_value=(response, True)):
            with patch.object(crawler, '_extract_text_from_image', return_value=''), \
                    patch('coffee_crawler.crawlers.html_crawler.CupNoteImages') as reader:
                reader.return_value.read.side_effect = ['', '청포도, 살구, 라벤더']
                self.assertEqual(crawler._fetch_product_detail(url), {
                    'description': '상품 소개',
                    'flavor_notes': '청포도, 살구, 라벤더',
                    'flavor_notes_image': 'https://elcafe.co.kr/web/upload/NNEditor/notes.jpg',
                })
                self.assertEqual([args[0].rsplit('/', 1)[-1] for args, _ in
                                  reader.return_value.read.call_args_list], ['decoration.jpg', 'notes.jpg'])
                reader.reset_mock()
                response.text = html.replace('<img ec-data-src="/web/upload/NNEditor/notes.jpg">',
                                             '테이스팅 노트: 복숭아, 홍차')
                self.assertEqual(crawler._fetch_product_detail(url),
                                 {'description': '상품 소개', 'flavor_notes': '복숭아, 홍차'})
                self.assertEqual(crawler._fetch_product_detail(url, read_flavors=False),
                                 {'description': '상품 소개'})
                reader.return_value.read.assert_not_called()

    def test_ikong_crawl_extracts_tasting_tags_from_single_origin_cards(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        def card(product_id, name, summary, badge=''):
            return f'''
                <li id="anchorBoxId_{product_id}">
                    <p class="name"><a href="/product/bean/{product_id}/category/24/#start">: {name}</a></p>
                    <ul class="xans-product-listitem">
                        <li><strong class="title">상품 간략설명</strong><span>{summary}</span></li>
                        <li><strong class="title">판매가</strong><span>9,000원</span></li>
                    </ul>
                    {badge}
                </li>
            '''

        cards = [
            card(13, '에티오피아 시다모 G2 워시드 아이다 원두 커피',
                 '#레드와인 #라임 #베르가못<br>상품 소개 #이벤트'),
            card(14, '에티오피아 예가체프 원두 커피', '산뜻한 산미 #홍보'),
            card(15, '에티오피아 하라 원두 커피', '#레드와인', '<img alt="품절">'),
            card(16, '커피 드립용 세트', '#홍차'),
        ]
        page = f'''
            <div class="xans-product-listnormal"><ul class="prdList">{"".join(cards)}</ul></div>
            <div class="xans-product-normalpaging"><a class="btnNext" href="#none">다음</a></div>
        '''
        crawler = HtmlCrawler('ikongcoffee', self.config['cafes']['ikongcoffee'])
        with patch.object(crawler, '_safe_request', return_value=(SimpleNamespace(text=page), True)) as fetch:
            rows = crawler.crawl()
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['link'], 'https://m.ikongcoffee.com/product/detail.html?product_no=13')
        self.assertEqual(rows[0]['price_krw'], 9000)
        self.assertEqual(rows[0]['flavor_notes'], '레드와인, 라임, 베르가못')
        self.assertNotIn('flavor_notes', rows[1])

    def test_image_cycles_only_when_no_text_cup_notes_are_available(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        crawler = HtmlCrawler('coffee304', self.config['cafes']['coffee304'])
        product_url = 'https://www.304coffee.co.kr/product/detail.html?product_no=279'
        image_url = 'https://www.304coffee.co.kr/web/upload/NNEditor/cup.png'
        page = '<div id="prdDetail"><img ec-data-src="/web/upload/NNEditor/cup.png"></div>'
        with patch.object(crawler, '_safe_request', return_value=(SimpleNamespace(text=page), True)):
            with patch('coffee_crawler.crawlers.html_crawler.CupNoteImages') as factory:
                reader = factory.return_value
                reader.read.return_value = 'Bergamot, Winy'
                notes = crawler._fetch_product_detail(product_url)
                self.assertEqual(notes, {'flavor_notes': 'Bergamot, Winy (와이니)', 'flavor_notes_image': image_url})
                reader.read.assert_called_once_with(image_url, product_url)

        with patch.object(crawler, '_safe_request', return_value=(
            SimpleNamespace(text=page.replace('<img', 'Cup Notes: Black Tea, Jasmine<br><img')), True
        )):
            notes = crawler._fetch_product_detail(product_url)
            self.assertEqual(notes, {'flavor_notes': 'Black Tea, Jasmine'})
            self.assertEqual(reader.read.call_count, 1)

    def test_tailor_uses_the_list_price_or_official_detail_price(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        config = self.config['cafes']['tailorcoffee']
        crawler = HtmlCrawler('tailorcoffee', {**config, 'page_delay': 0})

        def card(value):
            return BeautifulSoup(
                f'<li><a href="/product/detail.html?product_no=175">Coffee</a>'
                f'<div class="prdInfo" ec-data-price="{value}">'
                '<div class="prd_name"><span>과테말라 디카페인 200g</span></div>'
                '<span>2026-11-30</span></div></li>',
                'html.parser',
            ).li

        detail = SimpleNamespace(text='<meta property="product:price:amount" content="18000">')
        with patch.object(crawler, '_safe_request', return_value=(detail, True)) as fetch:
            self.assertEqual(crawler._parse_product_item(card('16000'))['price_krw'], 16000)
            fetch.assert_not_called()
            sold_out = crawler._parse_product_item(card('품절'))
            self.assertEqual(sold_out['price_krw'], 18000)
            fetch.assert_called_once_with(sold_out['link'])
        with patch.object(crawler, '_safe_request', return_value=(None, False)):
            self.assertIsNone(crawler._parse_product_item(card('품절')).get('price_krw'))

    def test_html_price_requires_currency_in_configured_text(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        crawler = HtmlCrawler('fritz', self.cafe)
        for text, expected in (
            ('판매가: 18,000원', 18000), ('18000원', 18000), ('￦18000', 18000),
            ('₩18,000.00', 18000), ('제조 2026-11-30 1500 m', 0),
            ('200g / 품절', 0), ('2000 원두', 0), ('18,00원', 0), ('18000', 0),
        ):
            with self.subTest(text=text):
                self.assertEqual(crawler._extract_price(text), expected)
        card = BeautifulSoup(
            '<li><div class="name"><a href="/product/1">Coffee 1500 m</a></div>'
            '<span class="price">품절</span><span>배송 3,000원</span></li>',
            'html.parser',
        ).li
        self.assertIsNone(crawler._parse_product_item(card).get('price_krw'))

    def test_cafe24_legacy_shops_use_the_sale_price_row(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        card = BeautifulSoup(
            '<li><div class="prdImg"><a href="/product/1">Coffee</a></div>'
            '<span class="name">블렌드 원두 200g</span>'
            '<ul class="xans-product-listitem">'
            '<li><strong class="title">적립금</strong><span>1,000원</span></li>'
            '<li><strong class="title">판매가</strong><span>14,000원</span></li>'
            '</ul></li>',
            'html.parser',
        ).li
        crawler = HtmlCrawler('defaultvalue', self.config['cafes']['defaultvalue'])
        self.assertEqual(crawler._parse_product_item(card)['price_krw'], 14000)

    def test_deepbluelake_card_skin(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        card = BeautifulSoup(
            '<li class="prd-card xans-record-"><div class="prd-thumb">'
            '<a class="prd-link" href="/product/deep-블랜딩/612/category/24/display/1/">'
            '<img class="prd-img" src="//dblcoffee.com/web/product/medium/a.jpg"></a></div>'
            '<div class="prd-name"><a href="/product/deep-블랜딩/612/category/24/display/1/">'
            '<span class="title displaynone">상품명 :</span><span>Deep 블랜딩</span></a></div>'
            '<div class="xans-product-listitem prd-spec"><div class="xans-record-" data-title="product_price">'
            '<strong class="title displaynone"><span>판매가</span> :</strong><span>17,000원</span>'
            '</div></div></li>',
            'html.parser',
        ).li
        product = HtmlCrawler('deepbluelake', self.config['cafes']['deepbluelake'])._parse_product_item(card)
        self.assertEqual(product['price_krw'], 17000)
        self.assertEqual(product['name'], 'Deep 블랜딩')

    def test_deepbluelake_list_inside_template(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        crawler = HtmlCrawler('deepbluelake', self.config['cafes']['deepbluelake'])
        html = (
            '<template data-ps-cell="product_normalpackage:x"><ul class="prd-list grid4">'
            '<li class="prd-card xans-record-"><div class="prd-thumb">'
            '<a class="prd-link" href="/product/deep-블랜딩/612/category/24/display/1/">'
            '<img class="prd-img" src="//dblcoffee.com/web/product/medium/a.jpg"></a></div>'
            '<div class="prd-name"><a href="/product/deep-블랜딩/612/category/24/display/1/">'
            '<span class="title displaynone">상품명 :</span><span>Deep 블랜딩</span></a></div>'
            '<div class="xans-product-listitem prd-spec"><div class="xans-record-" data-title="product_price">'
            '<strong class="title displaynone"><span>판매가</span> :</strong><span>17,000원</span>'
            '</div></div></li></ul></template>'
        )
        soup = BeautifulSoup(crawler._unwrap_templates(html), 'html.parser')
        container = soup.select_one(crawler.selectors['product_list_container'])
        self.assertIsNotNone(container)
        cards = container.select(crawler.selectors['product_item'])
        self.assertEqual(len(cards), 1)
        product = crawler._parse_product_item(cards[0])
        self.assertEqual(product['name'], 'Deep 블랜딩')
        self.assertEqual(product['price_krw'], 17000)

    def test_templates_untouched_without_opt_in(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        crawler = HtmlCrawler('defaultvalue', self.config['cafes']['defaultvalue'])
        html = '<template><p>x</p></template>'
        self.assertEqual(crawler._unwrap_templates(html), html)

    def test_coffeelibre_seo_product_links(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        crawler = HtmlCrawler('coffeelibre', self.config['cafes']['coffeelibre'])
        for href in (
            '/product/roasters-pick싱글오리진-르완다-부산제/1184/category/53/display/1/',
            '/product/detail.html?product_no=1184&cate_no=53',
        ):
            with self.subTest(href=href):
                card = BeautifulSoup(
                    f'<li class="xans-record-"><div class="name"><a href="{href}">르완다 부산제</a></div>'
                    '<div class="price"><span><b>17,000</b> 원</span></div></li>',
                    'html.parser',
                ).li
                product = crawler._parse_product_item(card)
                self.assertEqual(product['link'], 'https://coffeelibre.kr/product/detail.html?product_no=1184')

    def test_cafe24_cafes_accept_both_product_link_forms(self):
        # cafe24 shops switch between SEO paths and ?product_no= links without notice.
        # Every cafe that canonicalizes to detail.html must read the number from both.
        import re

        cafe24 = {
            cafe_id: cafe for cafe_id, cafe in self.config['cafes'].items()
            if cafe.get('selectors', {}).get('canonical_product_path') == '/product/detail.html?product_no={}'
        }
        self.assertGreaterEqual(len(cafe24), 18)
        for cafe_id, cafe in cafe24.items():
            pattern = cafe['selectors']['product_number_pattern']
            for reference in (
                '/product/에티오피아-구지/1184/category/53/display/1/?',
                '/product/detail.html?product_no=1184&cate_no=53',
                '/product/detail.html?cate_no=53&product_no=1184',
            ):
                with self.subTest(cafe=cafe_id, reference=reference):
                    match = re.search(pattern, reference)
                    self.assertIsNotNone(match)
                    self.assertEqual(match.group(1), '1184')

    def test_original_selector_regression_fails(self):
        self.cafe['selectors']['product_link'] = '.box > a'
        result = check_selectors(self.html, self.cafe)
        self.assertFalse(result['passed'])
        self.assertEqual(result['cards'], 2)
        self.assertEqual(result['matched_links'], 0)

    def test_empty_page_fails(self):
        self.assertFalse(check_selectors('<ul class="column2"></ul>', self.cafe)['passed'])

    def test_missing_container_fails(self):
        with self.assertRaises(ValueError):
            check_selectors('<html>maintenance</html>', self.cafe)

    def test_invalid_hrefs_fail(self):
        for href in ['', ' ', '#', '#detail', '/', 'javascript:void(0)', 'mailto:test@example.com']:
            with self.subTest(href=href):
                html = f'<ul class="column2"><li class="item"><div class="name"><a href="{href}">Coffee</a></div></li></ul>'
                result = check_selectors(html, self.cafe)
                self.assertFalse(result['passed'])
                self.assertEqual(result['invalid_links'], 1)

    def test_mixed_missing_links_fail(self):
        html = self.html.replace('</ul>', '<li class="item">missing link</li></ul>')
        result = check_selectors(html, self.cafe)
        self.assertFalse(result['passed'])
        self.assertEqual(result['missing_links'], 1)

    def test_anchor_cards_and_skeletons(self):
        self.cafe['selectors'].update(product_item='.item', product_link='')
        html = '<ul class="column2"><a class="item" href="/product/1">Coffee</a><a class="item skeleton">Loading</a></ul>'
        result = check_selectors(html, self.cafe)
        self.assertTrue(result['passed'])
        self.assertEqual(result['cards'], 1)

    def test_bean_categories_share_the_store_product_number(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        def card(category, product_id, title, price):
            return f'''<div class="shop-item">
                <a href="/{category}/?idx={product_id}&amp;tracking=1">상품</a>
                <div class="item-pay"><h2>{title}</h2><span class="pay">{price}</span></div>
            </div>'''

        first = card(44, 52, '썸머 블렌드', '26,000원')
        second = (
            card(43, 52, '썸머 블렌드', '26,000원')
            + card(43, 54, 'Drip Bag', '8,000원')
            + card(43, 55, '추출 가이드', '무료')
        )
        crawler = HtmlCrawler('hocuspocus', self.config['cafes']['hocuspocus'])
        responses = [(SimpleNamespace(text=f'<div class="shop-content">{html}</div>'), True)
                     for html in (first, second)]
        with patch.object(crawler, '_safe_request', side_effect=responses):
            rows = crawler.crawl()
        self.assertEqual([row['link'] for row in rows], ['https://www.hocuspocus.co.kr/Shop/?idx=52'])
        self.assertEqual(rows[0]['price_krw'], 26000)

    def test_missing_category_does_not_publish_an_incomplete_catalog(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        crawler = HtmlCrawler('blackup', self.config['cafes']['blackup'])
        first = [{'link': 'https://blackupcoffee.com/product/detail.html?product_no=1'}]
        with patch.object(crawler, '_crawl_list', side_effect=[first, None]):
            self.assertEqual(crawler._crawl_impl(), [])

    def test_wondoohouse_deduplicates_matching_offers_across_product_numbers(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        config = {**self.config['cafes']['wondoohouse'], 'additional_list_urls': ['https://wondoohouse.com/category']}
        crawler = HtmlCrawler('wondoohouse', config)

        def offer(number, name, price_krw):
            return {'link': f'https://wondoohouse.com/product/detail.html?product_no={number}',
                    'name': name, 'price_krw': price_krw}

        first = offer(642, '브라질 세하도', 8400)
        duplicate = offer(662, '브라질  세하도', 8400)
        other_price = offer(682, '브라질 세하도', 9500)
        other_size = offer(702, '브라질 세하도 500g', 8400)
        with patch.object(crawler, '_crawl_list', side_effect=[[first], [duplicate, other_price, other_size]]):
            self.assertEqual(crawler._crawl_impl(), [first, other_price, other_size])

    def test_barbaracoco_reads_the_official_bean_list_html_fragment(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        crawler = HtmlCrawler('barbaracoco', {**self.config['cafes']['barbaracoco'], 'page_delay': 0})
        fragment = '''
            <div class="shop-item">
              <a href="/49/?idx=148"><div class="item-pay"><h2>세종 블렌드 200g</h2>
                <p class="pay">17,400원</p><s>19,000원</s>
              </div></a>
            </div>
            <div class="shop-item">
              <a href="/49/?idx=149"><div class="item-pay"><h2>세종 블렌드 500g</h2>
                <p class="pay">31,000원</p><img class="sold_out" alt="품절">
              </div></a>
            </div>
        '''
        response = SimpleNamespace(text='', json=lambda: {'html': fragment})
        with patch.object(crawler, '_safe_request', return_value=(response, True)) as request:
            rows = crawler.crawl()
        self.assertEqual(request.call_args_list[0].kwargs['headers']['X-Requested-With'], 'XMLHttpRequest')
        self.assertEqual([(row['link'], row['price_krw']) for row in rows], [
            ('https://barbaracoco.com/shop_view/?idx=148', 17400),
        ])

        self.assertEqual(rows[0]['weight_g'], 200)
        self.assertIn('https://barbaracoco.com/shop_view/?idx=148', [c.args[0] for c in request.call_args_list])
        invalid = SimpleNamespace(text='', json=lambda: {'msg': 'FAIL'})
        with patch.object(crawler, '_safe_request', side_effect=[(response, True), (SimpleNamespace(text=""), True), (invalid, True)]):
            self.assertEqual(crawler._crawl_impl(), [])

    def test_coffeeplace_follows_next_page_past_sold_out_products(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        def page(number, next_href, sold_out=False):
            marker = '<img alt="품절">' if sold_out else ''
            return SimpleNamespace(text=f'''
                <div class="xans-product-listnormal">
                  <ul class="prdList">
                    <li class="xans-record-">
                      <div class="description">
                        <p class="name"><a href="/product/bean/{number}/category/47/">
                          <span class="title">상품명 :</span><span>싱글오리진 {number}</span>
                        </a></p>
                        <ul class="xans-product-listitem">
                          <li><strong class="title">판매가 :</strong><span>15,000원</span></li>
                        </ul>
                        {marker}
                      </div>
                    </li>
                  </ul>
                </div>
                <div class="xans-product-normalpaging"><a href="{next_href}">다음 페이지</a></div>
            ''')

        config = {**self.config['cafes']['coffeeplace'], 'additional_list_urls': [], 'page_delay': 0}
        # Keep the pagination fixture isolated from the separately tested detail requests.
        config['selectors'].pop('product_specs')
        crawler = HtmlCrawler('coffeeplace', config)
        first = page(1, '?cate_no=47&amp;page=2')
        second = page(2, '?cate_no=47&amp;page=3', sold_out=True)
        last = page(3, '#none')
        with patch.object(crawler, '_safe_request', side_effect=[(p, True) for p in (first, second, last)]) as request:
            rows = crawler.crawl()
        self.assertEqual([call.args[0] for call in request.call_args_list], [
            config['url'], config['url'] + '&page=2', config['url'] + '&page=3',
        ])
        self.assertEqual([(row['link'], row['price_krw']) for row in rows], [
            ('https://coffeeplace.kr/product/detail.html?product_no=1', 15000),
            ('https://coffeeplace.kr/product/detail.html?product_no=3', 15000),
        ])

        with patch.object(crawler, '_safe_request', side_effect=[(first, True), (None, False)]):
            self.assertEqual(crawler._crawl_impl(), [])
        with patch.object(crawler, '_safe_request', return_value=(page(1, 'https://example.org/'), True)) as request:
            self.assertEqual(crawler._crawl_impl(), [])
        request.assert_called_once()

    def test_suan_reads_public_whole_bean_purchase_cards(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        def card(number, title, option, price):
            return f'''<div class="product">
                <input name="prdcode" value="{number}">
                <input name="optcode5" value="{option}">
                <input name="tmp_sellprice" value="{price}">
                <table><tr><td class="row_tit" colspan="4">{title}
                    <span id="sellprice_{number}"></span></td></tr></table>
            </div>'''

        html = (
            card('1234', '게이샤 블렌드', '홀빈^0^0', '33000')
            + card('1235', '분쇄 상품', '800μm^0^0', '18000')
            + card('1236', '싱글오리진', '홀빈^0^0', '$25.00')
        )
        crawler = HtmlCrawler('suan', self.config['cafes']['suan'])
        with patch.object(crawler, '_safe_request', return_value=(SimpleNamespace(text=html), True)):
            rows = crawler.crawl()
        self.assertEqual([(row['name'], row['price_krw'], row['link']) for row in rows], [
            ('게이샤 블렌드', 33000, 'https://suancoffee.com/blend.html#sellprice_1234'),
        ])

    def test_youdong_reads_multiple_groups_at_the_fullwidth_won_sale_price(self):
        from coffee_crawler.crawlers.html_crawler import HtmlCrawler

        def group(number, sale_price):
            return f'''
              <ul class="prdList"><li class="xans-record-">
                <div class="description">
                  <p class="name"><a href="/product/bean/{number}/category/85/"><span>하우스 블렌드</span></a></p>
                  <ul class="spec">
                    <li rel="소비자가"><span>￦35,000</span></li>
                    <li rel="판매가"><span>￦{sale_price}</span></li>
                  </ul>
                </div>
              </li></ul>
            '''

        html = f'''
            <div id="container">
              <div class="xans-product-listnormal">
                {group(1203, '16,000')}
                {group(1204, '30,200')}
                {group(1203, '16,000')}
              </div>
            </div>
            <div class="xans-product-normalpaging"><a href="#none"><img alt="다음 페이지"></a></div>
        '''
        crawler = HtmlCrawler('youdong', self.config['cafes']['youdong'])
        with patch.object(crawler, '_safe_request', return_value=(SimpleNamespace(text=html), True)):
            rows = crawler.crawl()
        self.assertEqual([(row['price_krw'], row['link']) for row in rows], [
            (16000, 'https://youdongcoffeeshop.com/product/detail.html?product_no=1203'),
            (30200, 'https://youdongcoffeeshop.com/product/detail.html?product_no=1204'),
        ])


if __name__ == '__main__':
    unittest.main()
