"""Regression checks for labeled notes and the content-based OCR cache."""

import logging
import tempfile
import unittest
from io import BytesIO
from unittest.mock import MagicMock, Mock, patch

from PIL import Image

from coffee_crawler.utils.cup_note_images import CupNoteImages, _read_tesseract_lines, extract_cup_notes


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
    def test_elcafe_table_labels_and_ocr_noise(self):
        reader = CupNoteImages(None, Mock())
        reader._panel = Mock(return_value=['품종 | Super Ateng, 63/01', '가 공 방식 | Super Dry Washed'])
        self.assertEqual(reader._elcafe_table(Mock(width=1000, height=3185)), {'process': 'Super Dry Washed'})
        reader._panel = Mock(return_value=['농장 | Bourbon', '가공방식 | Washed Process'])
        self.assertEqual(reader._elcafe_table(Mock(width=1000, height=3185)), {})

    def test_blend_components_and_weight_options(self):
        from bs4 import BeautifulSoup
        from coffee_crawler.utils.product_specs import product_specs
        page = BeautifulSoup('<template id="prodDetailPC">PEACH · TEA<br>03 / BLEND ID<br>'
                             'COUNTRY<br>A<br>PROCESS<br>Natural<br>COUNTRY<br>B<br>'
                             'PROCESS<br>Washed<br>04 / BLEND STORY<br>PROCESS<br>Honey</template>', 'html.parser')
        result = product_specs(page, 'gachicoffee')
        self.assertEqual(result['process'], 'Natural + Washed')
        self.assertEqual(result['flavor_notes'], 'PEACH, TEA')
        page = BeautifulSoup('<meta property="og:title" content="원두 500G/1KG">', 'html.parser')
        self.assertEqual(product_specs(page, 'hebe')['weight_options_g'], [500, 1000])


    def test_lowkey_details_require_growing_panel_and_keep_extended_process(self):
        reader = CupNoteImages(None, Mock())
        image = Image.new('RGBA', (861, 3233))
        reader._panel = Mock(return_value=['Cup note', 'Yellow Peach, Lemon Myrtle',
                                           'Growing details', 'Variety : Heirloom',
                                           'Process : Washed Dry Fermentation', 'Crop year : 2026'])
        self.assertEqual(reader._lowkey_details(image), {
            'flavor_notes': 'Yellow Peach, Lemon Myrtle', 'variety': 'Heirloom',
            'process': 'Washed Dry Fermentation'})
        reader._panel = Mock(return_value=['Variety : Heirloom', 'Process : Washed'])
        self.assertEqual(reader._lowkey_details(image), {})

    def test_lowkey_cupping_pack_requires_matching_total(self):
        reader = CupNoteImages(None, Mock())
        image = Image.new('RGB', (860, 2633))
        for grams in (60, 100):
            reader._panel = Mock(return_value=['4 curated cupping samples from Lowkey (15g each)',
                                               f'{grams}g per package'])
            self.assertEqual(reader._lowkey_details(image), {'weight_g': 60} if grams == 60 else {})

    def test_lowkey_selectable_weights(self):
        from bs4 import BeautifulSoup
        from coffee_crawler.utils.product_specs import product_specs
        html = '<select><option>100g</option><option>500g</option><option>1kg</option></select>'
        self.assertEqual(product_specs(BeautifulSoup(html, 'html.parser'), 'lowkey'),
                         {'weight_g': None, 'weight_options_g': [100, 500, 1000]})


    def test_bunker_process_requires_a_label(self):
        reader = CupNoteImages(None, Mock())
        card = Mock(width=1000, height=3777)
        reader._panel = Mock(side_effect=[['가 공'], ['Double Anaerobic (E.A Decaf)']])
        self.assertEqual(reader._bunker_process(card), {'process': 'Double Anaerobic (E.A Decaf)'})
        reader._panel = Mock(return_value=['품 종'])
        self.assertEqual(reader._bunker_process(card), {})
        card.height = 5838
        reader._panel = Mock(return_value=['가공: Co-Fermentation with Strawberry'])
        self.assertEqual(reader._bunker_process(card), {'process': 'Co-Fermentation with Strawberry'})

    def test_bunker_blend_and_barbara_decaf(self):
        from bs4 import BeautifulSoup
        from coffee_crawler.utils.product_specs import product_specs
        html = ('<div id="shopProductContentInfo"><h1 id="shopProductName">BUNKER #8</h1>'
                '<span id="shopProductCaption">Ethiopia Natural Colombia Palermo Washed. '
                'Colombia Aponte Honey.</span></div>')
        self.assertEqual(product_specs(BeautifulSoup(html, 'html.parser'), 'bunkercompany')['process'],
                         'Natural + Washed + Honey')
        for text, value in [('스위스워터 프로세스(Swiss Water Process)', '스위스워터 디카페인'),
                            ('디 카페인 원두', None)]:
            html = f'<template id="prodDetailPC">{text}</template>'
            self.assertEqual(product_specs(BeautifulSoup(html, 'html.parser'), 'barbaracoco').get('process'), value)


    def test_samchon_requires_complete_notes_and_labeled_process(self):
        reader = CupNoteImages(None, Mock())
        for first in ('금글', '금귤'):
            reader._panel = Mock(side_effect=[['세 가지 인상'], [first], ['밀크초콜릿'], ['허브'],
                                              ['프로세싱', '워시드']])
            result = reader._samchon_notes(None)
            self.assertEqual(result['process'], '워시드')
            self.assertEqual('flavor_notes' in result, first == '금귤')

    def test_waveon_blend_caption_requires_title_and_both_methods(self):
        reader = CupNoteImages(None, Mock())
        card = Mock(width=800)
        title = 'Waveon Moonlight Blend Coffee'
        caption = '에티오피아 내츄럴, 워시드 블랜딩으로 더욱 맛있는 커피'
        reader._panel = Mock(return_value=[title, caption])
        self.assertEqual(reader._waveon_process(card), {'process': '내추럴 + 워시드'})
        for lines in (['BEST REVIEW', caption], [title, '강배전 풀시티 로스팅'],
                      [title, '에티오피아 무산소 내추럴, 워시드 블랜딩'], [title, '디카페인']):
            reader._panel = Mock(return_value=lines)
            self.assertEqual(reader._waveon_process(card), {})

    def test_waveon_requires_tasting_heading(self):
        card = Image.new('L', (800, 8000), 255)
        for y, height in [(4380, 48), (4450, 34), (4520, 34)]:
            card.paste(0, (110, y, 580, y+height))
        reader = CupNoteImages(None, Mock())
        reader._panel = Mock(return_value=['Cupping Note'])
        self.assertEqual(reader._waveon_card(card), {})
        reader._panel = Mock(side_effect=[['Tasting Note'], ['플로럴'], ['복숭아'], ['베르가못'], ['실키한 바디']])
        self.assertEqual(reader._waveon_card(card)['flavor_notes'], '플로럴, 복숭아, 베르가못, 실키한바디')

    def test_seller_text(self):
        from bs4 import BeautifulSoup
        from coffee_crawler.utils.product_specs import product_specs
        html = '<template id="prodDetailPC">CUP NOTE<br>다크 초콜릿, 견과류<br>블랙슈가<br>구수함</template>'
        result = product_specs(BeautifulSoup(html, 'html.parser'), 'barbaracoco')
        self.assertEqual(result['flavor_notes'], '다크 초콜릿, 견과류 블랙슈가')
        html = ('<meta property="og:title" content="워시드 망고"><div id="prdDetail">'
                '컵노트 리치 · 애플망고 원산지: 콜롬비아 가공방식: 코 퍼멘테이션 워시드 방식 로스팅: 라이트</div>')
        result = product_specs(BeautifulSoup(html, 'html.parser'), 'thesamchon')
        self.assertEqual(result['process'], '코 퍼멘테이션 워시드')
        self.assertEqual(result['flavor_notes'], '리치, 애플망고')


    def test_wondoo_requires_heading_and_keeps_caption_groups(self):
        reader = CupNoteImages(None, logging.getLogger())
        with patch.object(reader, '_panel', side_effect=[['지도'], ['플레이 버'],
                                                        ['리치/요거트', '과육의향']]):
            self.assertEqual(reader._wondoo_card(None), {})
            self.assertEqual(reader._wondoo_card(None), {'flavor_notes': '리치/요거트, 과육의향'})

    def test_jeju_label_and_separate_processing_field(self):
        reader = CupNoteImages(None, logging.getLogger())
        card = Image.new('L', (1000, 1698))
        with patch.object(reader, '_panel', side_effect=[
                ['Cup Note.', '자몽, 감초'], ['자몽, 감초'],
                ['품종: Natural', '가 공 방 식 : Washed'], ['자몽, 감초']]):
            self.assertEqual(reader._jeju_card(card), {'flavor_notes': '자몽, 감초', 'process': 'Washed'})
            self.assertEqual(reader._jeju_card(card), {})

    def test_wondoo_omits_truncated_compound(self):
        reader = CupNoteImages(None, logging.getLogger())
        with patch.object(reader, '_panel', side_effect=[['플레이버'], ['곡물차', '땅콩/너', '비스킷', '호두']]):
            self.assertEqual(reader._wondoo_card(None), {'flavor_notes': '곡물차, 비스킷, 호두'})

    def test_304_low_confidence_codes_require_agreement(self):
        reader = CupNoteImages(None, logging.getLogger())
        card = Image.new('L', (860, 2140))
        for second, expected in [('SL28, Ruirull', 'SL28, Ruiru 11'), ('SL34, Ruirull', None)]:
            with patch('coffee_crawler.utils.cup_note_images._read_tesseract_lines', return_value=[]), \
                    patch.object(reader, '_panel', side_effect=[['Variety', 'SL28, Ruirul1'], ['Variety', second]]):
                self.assertEqual(reader._coffee304_table(card).get('variety'), expected)

    def test_jeju_sugarcane_requires_decaffeination_text(self):
        reader = CupNoteImages(None, logging.getLogger())
        card = Image.new('L', (860, 1594))
        with patch.object(reader, '_panel', side_effect=[
                ['Cup Note.'], ['사탕수수, 오렌지'], ['사탕수수의 단맛']]):
            self.assertNotIn('process', reader._jeju_card(card))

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

    def test_korean_ocr_keeps_spacing_and_rejects_unreliable_tokens(self):
        row = '5\t1\t1\t1\t1\t1\t0\t0\t20\t20\t{}\t{}'
        output = '\n'.join([row.format(96, '꽃'), row.format(91, '향'), row.format(95, '여운'), '꽃향 여운'])
        with patch('coffee_crawler.utils.cup_note_images.subprocess.run') as run:
            run.return_value.stdout = output.encode()
            self.assertEqual(_read_tesseract_lines(b'', logging.getLogger(__name__), 'kor', '7'), ['꽃향 여운'])
            run.return_value.stdout = output.replace('91', '61').encode()
            self.assertEqual(_read_tesseract_lines(b'', logging.getLogger(__name__), 'kor', '7'), [])

    def test_english_panel_requires_heading_and_composites_transparent_images(self):
        png = BytesIO()
        Image.new('RGBA', (24, 24), color=(0, 0, 0, 0)).save(png, format='PNG')
        response = MagicMock(status_code=200, headers={'Content-Type': 'image/png'})
        response.__enter__.return_value = response
        response.iter_content.side_effect = lambda **kwargs: iter([png.getvalue()])
        url = 'https://coffee.example/detail.png'
        recognize = Mock()

        def read_panel(payload, *_):
            with Image.open(BytesIO(payload)) as panel:
                self.assertEqual(panel.getpixel((0, 0)), (255, 255, 255))
            return ['Cup note', 'Peach, Lemon Myrtle,', 'Acacia Honey']

        with tempfile.TemporaryDirectory() as cache, patch.dict('os.environ', {'COFFEE_CUP_NOTE_CACHE': cache}):
            with patch('coffee_crawler.utils.cup_note_images.requests.get', return_value=response), \
                    patch('coffee_crawler.utils.cup_note_images._read_tesseract_lines', side_effect=read_panel):
                reader = CupNoteImages(recognize, logging.getLogger(__name__),
                                       crop=(0, 0, 1, 1), tesseract_mode='english_panel')
                self.assertEqual(reader.read(url, url), 'Peach, Lemon Myrtle, Acacia Honey')
        recognize.assert_not_called()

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
