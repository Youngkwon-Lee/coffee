#!/usr/bin/env python3
"""Offline regression for offer extraction and the legacy event baseline."""

from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import Mock, patch

import yaml

from coffee_crawler.crawlers.html_crawler import HtmlCrawler
from coffee_crawler.processors.event_recorder import BeanEventRecorder, compute_bean_id
from coffee_crawler.utils.bonanza import retired_document_ids


CONFIG = Path(__file__).resolve().parents[1] / 'config' / 'crawler_config.yaml'
LEGACY_ID = '0e51455ac1234567'
LINK = 'https://bonanzacoffee.kr/53/?idx=496'
NAME = '보난자 블렌드 250g'


def card(sale=18700, timer='1일 15:17:46', price=22000, name=NAME):
    return f'''
    <div class="shop-content">
      <div class="shop-item" data-product-properties='{{"idx":496,"name":"{name}","original_price":{price},"price":{sale}}}'>
        <a class="shop-item-thumb" href="/53/?idx=496">
          <img src="https://bonanzacoffee.kr/bean.jpg">
        </a>
        <div class="item-detail">
          <h2 class="shop-title">{name}</h2>
          <p class="sale_price">{price:,}원</p>
          <p class="special-sale-wrap"><span class="sale_percentage">15%</span><span class="pay">{sale:,}원</span></p>
          <p class="_doz_timesale_wrap">종료까지 {timer}</p>
        </div>
      </div>
    </div>'''


class BonanzaQualityTests(TestCase):
    def setUp(self):
        cafe = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))['cafes']['bonanza']
        self.crawler = HtmlCrawler('bonanza', cafe)
        self.recorder = BeanEventRecorder(firebase_client=object(), detect_restored_from_history=False)

    def crawl(self, html):
        with patch.object(self.crawler, '_safe_request', return_value=(SimpleNamespace(text=html), True)):
            return self.crawler.crawl()

    def test_extracts_clean_title_and_discount(self):
        [offer] = self.crawl(card())
        self.assertEqual(
            (offer['name'], offer['price'], offer['price_krw'], offer['regular_price_krw'],
             offer['sale_price_krw'], offer['link']),
            (NAME, 18700, 18700, 22000, 18700, LINK),
        )

    def test_regular_offer_uses_regular_price_without_a_sale(self):
        [offer] = self.crawl(card(sale=22000))
        self.assertEqual(offer['price'], 22000)
        self.assertNotIn('sale_price_krw', offer)

    def test_timer_and_cutover_produce_no_events(self):
        [last] = self.crawl(card(timer='2일 03:58:52'))
        [current] = self.crawl(card())
        self.assertEqual(self.recorder.build_events([current], [dict(last, id=LEGACY_ID)]), [])
        legacy = dict(last, id=LEGACY_ID, name=f'{NAME}\t\n22,000원 \n15% \n18,700원\n종료까지 2일', price=22000)
        for key in ('price_krw', 'regular_price_krw', 'sale_price_krw'):
            legacy.pop(key)
        self.assertEqual(self.recorder.build_events([current], [legacy]), [])

    def test_real_price_change_uses_existing_document_id(self):
        [last] = self.crawl(card())
        [current] = self.crawl(card(sale=17500, timer='1일 05:00:00', name='[한정] ' + NAME))
        current['link'] = LINK + '&utm_source=campaign'
        [event] = self.recorder.build_events([current], [dict(last, id=LEGACY_ID)])
        self.assertEqual(
            (event['bean_id'], event['type'], event['old_price_krw'], event['new_price_krw']),
            (LEGACY_ID, 'price_change', 18700, 17500),
        )

    def test_new_document_id_uses_only_the_store_product_number(self):
        [offer] = self.crawl(card())
        self.assertEqual(compute_bean_id(offer), compute_bean_id(dict(offer, name='Renamed')))
        self.assertNotEqual(compute_bean_id(offer), compute_bean_id(dict(offer, link=LINK.replace('496', '538'))))

    def test_reappearance_emits_one_event_for_the_original_favorite(self):
        [product] = self.crawl(card())
        companion = dict(product, link=LINK.replace('496', '538'))
        companion['id'] = compute_bean_id(companion)
        active = dict(product, id=LEGACY_ID)
        [event] = self.recorder.build_events([companion], [active, companion])
        self.assertEqual((event['type'], event['bean_id']), ('deleted', LEGACY_ID))
        self.assertEqual(self.recorder.build_events([companion], [companion]), [])

        db = Mock()
        collection = db.collection.return_value
        collection.document.side_effect = lambda number: number
        db.get_all.return_value = [
            SimpleNamespace(id='496', exists=True, to_dict=lambda: {'bean_id': LEGACY_ID})
        ]
        retired_ids = retired_document_ids(db, [product, companion], {'538': companion['id']})
        db.get_all.assert_called_once_with(['496'])
        db.collection.assert_called_once_with('bonanza_product_ids')
        [reappearance] = self.recorder.build_events([product, companion], [companion], retired_ids)
        self.assertEqual((reappearance['type'], reappearance['bean_id']), ('restored', LEGACY_ID))
        self.assertEqual(self.recorder.build_events([product, companion], [active, companion], retired_ids), [])


if __name__ == '__main__':
    main()
