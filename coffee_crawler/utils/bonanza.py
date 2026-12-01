"""Bonanza offer identity and compatibility with previously collected cards."""

import hashlib
import re
from urllib.parse import parse_qs, urlsplit

from coffee_crawler.models.bean import parse_price_krw


_LEGACY_SALE = re.compile(
    r'\s+(?P<regular>[0-9,]+)원\s+\d+%\s+(?P<sale>[0-9,]+)원'
    r'(?:\s+(?:종료까지|시작까지)\b.*)?\s*$',
    re.DOTALL,
)


def product_number(bean):
    if bean.get('brand') != '보난자':
        return None
    try:
        url = urlsplit(bean.get('url') or bean.get('link') or '')
    except ValueError:
        return None
    if url.hostname not in ('bonanzacoffee.kr', 'www.bonanzacoffee.kr'):
        return None
    numbers = parse_qs(url.query, keep_blank_values=True).get('idx', [])
    if len(numbers) == 1 and re.fullmatch(r'[0-9]+', numbers[0]):
        return numbers[0]
    return None


def existing_document_ids(beans):
    return {
        number: bean['id']
        for bean in beans
        if bean.get('id') and (number := product_number(bean)) is not None
    }


def new_document_id(number):
    return hashlib.md5(f'bonanza:{number}'.encode('utf-8')).hexdigest()[:16]


def previous_offer_price(bean, stored_price):
    """Recover a discount previously present in a legacy, combined card title."""
    if stored_price is None or not product_number(bean) or 'regular_price_krw' in bean:
        return stored_price
    match = _LEGACY_SALE.search(bean.get('name') or '')
    if match and parse_price_krw(match['regular']) == stored_price:
        sale = parse_price_krw(match['sale'])
        if sale is not None and sale < stored_price:
            return sale
    return stored_price
