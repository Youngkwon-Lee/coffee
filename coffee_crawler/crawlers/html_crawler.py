"""
HTML 파싱 크롤러

이 모듈은 HTML 웹페이지를 크롤링하여 원두 정보를 수집하는 크롤러를 구현합니다.
주로 프릳츠와 같은 커피 브랜드의 웹사이트를 대상으로 합니다.
"""

import json
import re
import logging
import time
import requests
from typing import Dict, List, Any, Optional, Tuple
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
# Load EasyOCR only when a permitted image actually requires OCR.

from coffee_crawler.crawlers.base_crawler import BaseCrawler
from coffee_crawler.models.bean import Bean, parse_price_krw
from coffee_crawler.utils.bonanza import product_number
from coffee_crawler.utils.missing_details import fill_missing, labeled_details, missing
from coffee_crawler.utils.product_specs import product_specs, title_weight
from coffee_crawler.utils.cup_note_images import CupNoteImages

PRICE_AMOUNT = r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.0+)?'
CURRENCY_PRICE = re.compile(
    rf'[₩￦]\s*({PRICE_AMOUNT})(?![0-9,.])'
    rf'|(?<![0-9,.-])({PRICE_AMOUNT})\s*원(?![0-9가-힣])'
)

# 로거 설정
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)

# 콘솔 핸들러 추가
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.DEBUG)
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
console_handler.setFormatter(formatter)
logger.addHandler(console_handler)

class HtmlCrawler(BaseCrawler):
    """HTML 파싱 크롤러 클래스"""
    
    def __init__(self, cafe_id: str, config: Dict[str, Any]):
        """
        HTML 크롤러 초기화
        
        Args:
            cafe_id: 카페 ID
            config: 카페 설정
        """
        super().__init__(cafe_id, config)
        
        # 기본 설정
        self.product_list_url = config.get('url', '')
        self.additional_list_urls = config.get('additional_list_urls', [])
        self.page_delay = config.get('page_delay', 1.0)
        self.selectors = config.get('selectors', {})
        self.encoding = config.get('encoding', 'utf-8')  # 인코딩 설정 추가
        
        # HTML-only cafes must not load Torch/EasyOCR or spawn their worker threads.
        self.ocr_reader = None
        self._ocr_initialization_attempted = False
        self.cup_note_images = None

        # 설정 검증
        self._validate_selectors()
        
        # 테스트 모드 제한 수
        self.test_limit = 3
        
        logger.debug(f"크롤러 초기화 완료: {cafe_id}")
        logger.debug(f"상품 목록 URL: {self.product_list_url}")
        logger.debug(f"선택자: {self.selectors}")
        
    def _ensure_ocr_reader(self) -> bool:
        """Initialize the optional CPU reader once, on the first eligible image."""
        if self.ocr_reader is not None:
            return True
        if self._ocr_initialization_attempted:
            return False
        self._ocr_initialization_attempted = True
        try:
            import easyocr
            self.ocr_reader = easyocr.Reader(['ko', 'en'], gpu=False)
            self.logger.info("OCR initialized on demand (CPU)")
        except Exception as exc:
            self.logger.warning("Optional OCR initialization failed: %s", exc)
            self.ocr_reader = None
        return self.ocr_reader is not None

    def _validate_selectors(self):
        """필수 CSS 선택자 검증"""
        required_selectors = [
            'product_list_container',
            'product_item',
            'product_link',
            'product_title',
            'product_price'
        ]
        
        for selector in required_selectors:
            if selector not in self.selectors:
                self.logger.warning(f"필수 CSS 선택자가 없습니다: {selector}")
                # 기본값 설정
                if selector == 'product_list_container':
                    self.selectors[selector] = '.collection-products'
                elif selector == 'product_item':
                    self.selectors[selector] = '.product-item'
                elif selector == 'product_link':
                    self.selectors[selector] = 'a.product-item__link'
                elif selector == 'product_title':
                    self.selectors[selector] = '.product-item__title'
                elif selector == 'product_price':
                    self.selectors[selector] = '.product-item__price'
    
    def _crawl_impl(self, test_mode: bool = False) -> List[Dict[str, Any]]:
        """
        HTML 페이지 크롤링 구현
        
        Args:
            test_mode: 테스트 모드 여부
            
        Returns:
            수집된 원두 정보 목록
        """
        if not self.additional_list_urls and not self.selectors.get('canonical_product_path'):
            return self._crawl_list(self.product_list_url, test_mode) or []

        products_by_url = {}
        for list_url in [self.product_list_url, *self.additional_list_urls]:
            products = self._crawl_list(list_url, test_mode)
            if products is None:
                # A missing category must not silently remove its existing products.
                return []
            for product in products:
                products_by_url.setdefault(product['link'], product)

        if not self.config.get('deduplicate_same_name_and_price'):
            return list(products_by_url.values())

        products_by_offer = {}
        for product in products_by_url.values():
            name = ' '.join(product['name'].split()).casefold()
            products_by_offer.setdefault((name, product['price_krw']), product)
        return list(products_by_offer.values())

    def _crawl_list(self, list_url: str, test_mode: bool) -> Optional[List[Dict[str, Any]]]:
        max_pages = 1 if test_mode else self.config.get('pagination_max_pages', 1)
        list_origin = urlparse(list_url).netloc
        seen_pages = set()
        products = []

        for _ in range(max_pages):
            seen_pages.add(list_url)
            rows, next_href = self._crawl_list_page(list_url, test_mode)
            if rows is None:
                return None
            products.extend(rows)
            if not next_href:
                return products

            next_url = urljoin(list_url, next_href)
            parsed = urlparse(next_url)
            if parsed.scheme != 'https' or parsed.netloc != list_origin or parsed.fragment or next_url in seen_pages:
                self.logger.error("유효하지 않은 다음 목록 페이지: %s", next_url)
                return None
            if len(seen_pages) < max_pages:
                time.sleep(self.page_delay)
            list_url = next_url

        self.logger.error("상품 목록 페이지 한도 초과: %s", max_pages)
        return None

    def _unwrap_templates(self, html: str) -> str:
        """
        selectors.unwrap_templates가 켜진 카페는 <template>을 <div>로 바꿔 파싱한다.

        상품 목록 전체를 <template> 안에 넣고 JS로 꺼내 그리는 스킨이 있다.
        BeautifulSoup은 <template> 안의 글자를 get_text()에서 빼거나(4.12),
        안쪽 태그를 아예 요소로 만들지 않아(4.13+) 상품명·가격이 전부 비게 된다.
        """
        if not self.selectors.get('unwrap_templates'):
            return html
        return re.sub(r'<(/?)template\b', r'<\1div', html, flags=re.IGNORECASE)

    def _crawl_list_page(
        self, list_url: str, test_mode: bool
    ) -> Tuple[Optional[List[Dict[str, Any]]], str]:
        self.logger.info(f"HTML 크롤링 시작: {list_url}")
        
        # 상품 목록 페이지 요청 (인코딩 설정 추가)
        headers = {'Accept-Charset': self.encoding, **self.config.get('list_request_headers', {})}
        response, success = self._safe_request(list_url, headers=headers)
        
        if not success:
            self.logger.error("상품 목록 페이지 요청 실패")
            return None, ''
        
        # HTML 파싱 (인코딩 명시)
        try:
            # 명시적으로 인코딩 설정
            response.encoding = self.encoding
            html = response.text
            if field := self.selectors.get('list_html_json_field'):
                fragment = response.json().get(field)
                if not isinstance(fragment, str):
                    self.logger.error("상품 목록 응답에 HTML이 없음: %s", list_url)
                    return None, ''
                html = f'<body>{fragment}</body>'
            soup = BeautifulSoup(self._unwrap_templates(html), 'html.parser')
            
            # 상품 항목 추출
            product_container = soup.select_one(self.selectors['product_list_container'])
            if not product_container:
                self.logger.warning(f"상품 목록 컨테이너를 찾을 수 없음: {self.selectors['product_list_container']}")
                product_items = soup.select(self.selectors['product_item'])
            else:
                product_items = product_container.select(self.selectors['product_item'])
            
            if not product_items:
                empty_text = self.selectors.get('empty_list_text')
                if empty_text and empty_text in soup.get_text(' ', strip=True):
                    return [], ''
                self.logger.warning("상품 항목을 찾을 수 없음")
                return None, ''

            next_href = ''
            next_page_selector = self.selectors.get('pagination_next')
            if next_page_selector and not test_mode:
                next_link = soup.select_one(next_page_selector)
                if not next_link:
                    self.logger.error("다음 페이지 표시를 찾을 수 없음")
                    return None, ''
                next_href = next_link['href'].strip()
                if not next_href:
                    self.logger.error("다음 페이지 주소가 비어 있음")
                    return None, ''
                if next_href == '#none' or (next_href == 'javascript:;' and 'disabled' in next_link.get('class', [])):
                    next_href = ''

            skip_marker = self.selectors.get('skip_product_marker')
            if skip_marker:
                product_items = [item for item in product_items if not item.select_one(skip_marker)]
                if not product_items:
                    return [], next_href
                
            self.logger.info(f"상품 항목 수: {len(product_items)}")
            
            # 테스트 모드인 경우 제한된 수만 처리
            if test_mode and len(product_items) > self.test_limit:
                product_items = product_items[:self.test_limit]
                self.logger.info(f"테스트 모드: {self.test_limit}개 항목만 처리")
            
            # 결과 목록
            results = []
            
            # 각 상품 항목 처리
            for i, item in enumerate(product_items):
                try:
                    self.logger.debug(f"상품 항목 처리 중: {i+1}/{len(product_items)}")
                    bean_info = self._parse_product_item(item, list_url)
                    if not bean_info:
                        continue

                    product_url = None
                    read_flavors = False
                    specs = self.selectors.get('product_specs')
                    if specs or self.selectors.get('product_flavor_notes') or self.selectors.get('product_cup_note_images'):
                        if not self._should_include(bean_info):
                            continue
                        name_pattern = self.selectors.get('product_cup_note_name_pattern')
                        link = bean_info.get('link', '')
                        parsed_link = urlparse(link)
                        needs_notes = (not (bean_info.get('flavor_notes') or bean_info.get('flavor'))
                                       and (not name_pattern or re.search(name_pattern, bean_info['name'])))
                        if ((specs or needs_notes) and parsed_link.scheme == 'https'
                                and parsed_link.netloc == urlparse(list_url).netloc):
                            product_url = link
                            read_flavors = bool(needs_notes or self.cafe_id in ("thesamchon", "waveon", "elcafe"))
                    if not product_url and self.selectors.get('fetch_product_detail', False):
                        product_url = bean_info.get('url')

                    if product_url:
                        time.sleep(self.page_delay)
                        detailed_info = self._fetch_product_detail(product_url, read_flavors=read_flavors)
                        if detailed_info:
                            bean_info.update(detailed_info)
                    results.append(bean_info)
                except Exception as e:
                    self.logger.error(f"상품 항목 파싱 중 오류 발생: {e}", exc_info=True)
                    continue
            
            return results or None, next_href
            
        except Exception as e:
            self.logger.error(f"HTML 파싱 중 오류 발생: {e}", exc_info=True)
            return None, ''
    
    def _parse_product_item(self, item_soup, list_url: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        상품 항목 파싱
        
        Args:
            item_soup: BeautifulSoup 항목 객체
            
        Returns:
            원두 정보 딕셔너리
        """
        classes = item_soup.get('class', []) if hasattr(item_soup, 'get') else []
        if any(str(c).lower() == 'skeleton' for c in classes):
            self.logger.debug("스켈레톤 상품 항목 스킵")
            return None

        # 링크 추출
        # 상품 항목 자체가 <a>인 쇼핑몰이 있다(예: 로우키). 그때는 product_link를
        # 빈 값으로 두고 항목 자신을 링크로 쓴다 — select_one('')은 항상 실패하므로
        # 빈 셀렉터를 그대로 넘기면 전 상품이 조용히 버려진다.
        link_selector = (self.selectors.get('product_link') or '').strip()
        if link_selector:
            link_elem = item_soup.select_one(link_selector)
        else:
            link_elem = item_soup if item_soup.name == 'a' else item_soup.select_one('a[href]')

        if not link_elem:
            self.logger.warning("상품 링크를 찾을 수 없음")
            return None
        
        list_url = list_url or self.product_list_url
        # 상대 URL을 절대 URL로 변환
        product_url = link_elem.get('href', '')
        if product_url and not (product_url.startswith('http://') or product_url.startswith('https://')):
            product_url = urljoin(list_url, product_url)

        canonical_path = self.selectors.get('canonical_product_path')
        if canonical_path:
            number_attribute = self.selectors.get('product_number_attribute')
            if number_attribute:
                reference = link_elem.get(number_attribute, '')
            else:
                parsed = urlparse(product_url)
                if parsed.scheme != 'https' or parsed.netloc != urlparse(list_url).netloc:
                    return None
                reference = parsed.path + '?' + parsed.query
            # Use the store's own product number, independent of category or tracking context.
            match = re.search(self.selectors['product_number_pattern'], reference)
            if not match:
                return None
            product_url = urljoin(list_url, canonical_path.format(match.group(1)))
        
        # 제목 추출
        title_elem = item_soup.select_one(self.selectors['product_title'])
        if not title_elem:
            if canonical_path:
                return None
            title_elem = link_elem  # 링크 텍스트를 제목으로 사용
        # 카페24 목록은 상품명을 <img alt>에만 담는다. img의 get_text()는 빈 문자열이라
        # 그대로 두면 제목 없음으로 전부 걸러진다.
        if title_elem.name == 'img':
            title = (title_elem.get('alt') or '').strip()
        else:
            title = title_elem.get_text().strip()
        title = re.sub(r'^\s*[:\-\|]+\s*', '', title)
        title = re.sub(r'^\s*상품명\s*[:：]\s*', '', title)
        
        price = 0
        price_attribute = self.selectors.get('product_price_attribute')
        for price_elem in item_soup.select(self.selectors['product_price']):
            if price_attribute:
                price = self._read_numeric_price(price_elem.get(price_attribute, ''))
            else:
                price = self._extract_price(price_elem.get_text(' ', strip=True))
            if price:
                break

        detail_price_selector = self.selectors.get('product_detail_price_meta')
        if not price and detail_price_selector and title and product_url:
            product_location = urlparse(product_url)
            if product_location.scheme != 'https' or product_location.netloc != urlparse(list_url).netloc:
                return None
            # Some stores replace the list price with “품절” while keeping the published detail price.
            time.sleep(self.page_delay)
            response, success = self._safe_request(product_url)
            if success:
                meta = BeautifulSoup(response.text, 'html.parser').select_one(detail_price_selector)
                if meta:
                    price = self._read_numeric_price(meta.get('content', ''))

        if canonical_path and (not title or not price):
            return None

        offer_fields = {}
        if self.cafe_id == 'bonanza':
            if not product_number({'brand': self.cafe.name, 'link': product_url}):
                return None
            try:
                offer = json.loads(item_soup.get('data-product-properties') or '{}')
            except ValueError:
                offer = {}
            if not isinstance(offer, dict):
                offer = {}
            title_element = item_soup.select_one(self.selectors['product_title'])
            title = str(offer.get('name') or (title_element.get_text() if title_element else '')).strip()
            price = parse_price_krw(offer.get('price')) or price
            if not title or not price:
                return None

            regular_price = parse_price_krw(offer.get('original_price'))
            if regular_price is not None:
                offer_fields['regular_price_krw'] = regular_price
                if price < regular_price:
                    offer_fields['sale_price_krw'] = price

        # 이미지 추출
        image_urls = []
        if 'product_image' in self.selectors:
            img_elem = item_soup.select_one(self.selectors['product_image'])
            if img_elem:
                if img_elem.name == 'img':
                    img_url = img_elem.get('src', '')
                    if not img_url:
                        img_url = img_elem.get('data-src', '')
                    if not img_url:
                        img_url = img_elem.get('data-original', '')
                    if not img_url:
                        srcset = img_elem.get('srcset', '')
                        if srcset:
                            img_url = srcset.split(',')[0].strip().split(' ')[0]
                else:
                    # background-image 스타일에서 URL 추출
                    style = img_elem.get('style', '')
                    img_url_match = re.search(r'url\([\'"]?([^\'"]+)[\'"]?\)', style)
                    img_url = img_url_match.group(1) if img_url_match else ''
                
                if img_url and not (img_url.startswith('http://') or img_url.startswith('https://')):
                    img_url = urljoin(list_url, img_url)
                
                if img_url:
                    image_urls.append(img_url)
        
        # 제목에서 정보 추출
        bean_info = self._extract_bean_info(title)
        
        # 스켈레톤/플레이스홀더 카드 제외
        if title in {'제목', '상품명', 'Product Title'}:
            self.logger.debug("플레이스홀더 상품 항목 스킵")
            return None
        if (not product_url or product_url in {'#', '/'}) and price == 0 and not image_urls:
            self.logger.debug("유효 정보 없는 상품 항목 스킵")
            return None

        # Bean 객체 생성을 위한 데이터
        bean_data = {
            'name': title,
            'brand': self.cafe.name,
            'price': price,
            'url': product_url,
            'images': image_urls,
            'cafe_id': self.cafe_id,
            **bean_info  # 제목에서 추출한 정보 추가
        }

        if selector := self.selectors.get('product_list_flavor_notes'):
            notes_element = item_soup.select_one(selector)
            if notes_element:
                notes = notes_element.get_text(' ', strip=True)
                if self.selectors.get('product_list_flavor_notes_hashtags'):
                    # Some listings publish the cup notes as tags before the summary.
                    leading_tags = re.match(r'(?:#[\w-]+[\s,·]*)+', notes)
                    notes = ', '.join(re.findall(r'#([\w-]+)', leading_tags.group())) if leading_tags else ''
                if notes:
                    bean_data['flavor_notes'] = notes
        
        # 원두 무게 추출 시도
        weight = title_weight(title)
        if weight:
            bean_data['weight_g'] = weight
        
        # Bean 객체 생성
        bean = Bean(**bean_data)
        
        return {**bean.to_dict(), **offer_fields}
    
    def _fetch_product_detail(self, product_url: str, *, read_flavors: bool = True) -> Optional[Dict[str, Any]]:
        """
        상품 상세 정보 가져오기
        
        Args:
            product_url: 상품 상세 페이지 URL
            read_flavors: 컵노트 텍스트 및 이미지 확인 여부
            
        Returns:
            상세 정보 딕셔너리
        """
        self.logger.debug(f"상품 상세 정보 가져오기: {product_url}")
        
        # 상품 상세 페이지 요청 (인코딩 설정 추가)
        headers = {'Accept-Charset': self.encoding}
        response, success = self._safe_request(product_url, headers=headers)
        
        if not success:
            self.logger.warning(f"상품 상세 페이지 요청 실패: {product_url}")
            return None
        
        # HTML 파싱 (인코딩 명시)
        try:
            # 명시적으로 인코딩 설정
            response.encoding = self.encoding
            soup = BeautifulSoup(self._unwrap_templates(response.text), 'html.parser')

            specs = self.selectors.get('product_specs')
            details = product_specs(soup, self.cafe_id) if specs else {}
            text_selector = self.selectors.get('product_flavor_notes')
            image_selector = self.selectors.get('product_cup_note_images')
            if read_flavors and (text_selector or image_selector):
                flavor_element = soup.select_one(text_selector) if text_selector else None
                notes = self._read_labeled_flavor_notes(flavor_element) if flavor_element else ''
                if notes:
                    details['flavor_notes'] = notes
                elif image_selector:
                    image_fields = self._read_image_flavor_notes(soup, product_url, image_selector)
                    details = {**image_fields, **details}
            if specs and missing(details):
                fill_missing(details, labeled_details(soup, self.cafe_id, ''))
            if specs and details.get('process'):
                details['processing'] = details['process']
            if (specs or (read_flavors and (text_selector or image_selector))) and not self.selectors.get('fetch_product_detail'):
                return details
            
            # 설명 추출
            if 'product_description' in self.selectors:
                desc_elem = soup.select_one(self.selectors['product_description'])
                if desc_elem:
                    details['description'] = desc_elem.get_text().strip()
                    self.logger.debug(f"설명 추출 성공: {details['description'][:100]}...")
                else:
                    self.logger.debug(f"설명 요소를 찾을 수 없음: {self.selectors['product_description']}")
            
            # El Cafe includes other products in the document. Keep its labeled fields.
            if self.cafe_id == 'elcafe':
                return details

            # 원산지/가공방식 추출 (같은 div에서)
            origin, process = None, None
            
            # 먼저 HTML에서 시도
            # 먼저 모든 요소에서 '과테말라', '워시드' 등 실제 값으로 찾기
            page_text = soup.get_text()
            self.logger.info(f"DEBUG: 페이지에서 '과테말라' 포함 여부: {'과테말라' in page_text}")
            self.logger.info(f"DEBUG: 페이지에서 '워시드' 포함 여부: {'워시드' in page_text}")
            self.logger.info(f"DEBUG: 페이지에서 'Guatemala' 포함 여부: {'Guatemala' in page_text}")
            self.logger.info(f"DEBUG: 페이지에서 'Washed' 포함 여부: {'Washed' in page_text}")
            
            # 모든 div에서 원산지/가공방식 관련 키워드 찾기
            all_divs = soup.find_all('div')
            self.logger.info(f"DEBUG: 전체 div 개수: {len(all_divs)}")
            
            found_origin_divs = []
            found_process_divs = []
            
            for i, div in enumerate(all_divs):
                div_text = div.get_text().strip()
                
                # 원산지 관련 키워드 찾기
                if any(keyword in div_text for keyword in ['과테말라', 'Guatemala', '국가', 'Nation', '원산지']):
                    found_origin_divs.append((i, div_text[:200]))
                
                # 가공방식 관련 키워드 찾기  
                if any(keyword in div_text for keyword in ['워시드', 'Washed', '가공방식', 'Processing']):
                    found_process_divs.append((i, div_text[:200]))
            
            self.logger.info(f"DEBUG: 원산지 관련 div 개수: {len(found_origin_divs)}")
            for i, text in found_origin_divs[:3]:  # 처음 3개만 출력
                self.logger.info(f"DEBUG: 원산지 div {i}: '{text}...'")
            
            self.logger.info(f"DEBUG: 가공방식 관련 div 개수: {len(found_process_divs)}")
            for i, text in found_process_divs[:3]:  # 처음 3개만 출력
                self.logger.info(f"DEBUG: 가공방식 div {i}: '{text}...'")
            
            # 가장 많은 정보를 포함한 div 찾기
            best_div = None
            max_keywords = 0
            
            for div in all_divs:
                div_text = div.get_text().strip()
                keyword_count = 0
                
                # 키워드 개수 세기
                keywords = ['과테말라', 'Guatemala', '워시드', 'Washed', '국가', 'Nation', '가공방식', 'Processing']
                for keyword in keywords:
                    if keyword in div_text:
                        keyword_count += 1
                
                if keyword_count > max_keywords:
                    max_keywords = keyword_count
                    best_div = div
            
            if best_div and max_keywords > 0:
                text = best_div.get_text().strip()
                self.logger.info(f"DEBUG: 최고 점수 div (키워드 {max_keywords}개): '{text[:300]}...'")
                
                # 다양한 패턴으로 원산지 추출
                origin_patterns = [
                    r'과테말라\s*Guatemala',
                    r'Guatemala',
                    r'과테말라',
                    r'국가[^:]*:\s*([^\n\r]+)',
                    r'Nation[^:]*:\s*([^\n\r]+)'
                ]
                
                for pattern in origin_patterns:
                    match = re.search(pattern, text, re.IGNORECASE)
                    if match:
                        if match.groups():
                            origin = match.group(1).strip()
                        else:
                            origin = match.group(0).strip()
                        details['origin'] = origin
                        self.logger.info(f"원산지 추출 성공: '{origin}' (패턴: {pattern})")
                        break
                
                # 다양한 패턴으로 가공방식 추출
                process_patterns = [
                    r'워시드\s*Washed',
                    r'Washed',
                    r'워시드',
                    r'가공방식[^:]*:\s*([^\n\r]+)',
                    r'Processing[^:]*:\s*([^\n\r]+)'
                ]
                
                for pattern in process_patterns:
                    match = re.search(pattern, text, re.IGNORECASE)
                    if match:
                        if match.groups():
                            process = match.group(1).strip()
                        else:
                            process = match.group(0).strip()
                        details['processing'] = process
                        self.logger.info(f"가공방식 추출 성공: '{process}' (패턴: {pattern})")
                        break
            else:
                self.logger.info("DEBUG: HTML에서 원산지/가공방식 정보를 찾을 수 없음")
            
            # HTML에서 찾지 못했고 OCR이 사용 가능하다면 이미지에서 시도
            if not origin or not process:
                self.logger.info("HTML에서 정보를 찾지 못했습니다. 이미지 OCR을 시도합니다.")
                
                # 상품 이미지들에서 OCR 시도
                image_elements = soup.find_all('img')
                for img in image_elements:
                    img_url = img.get('src', '') or img.get('data-src', '')
                    if img_url and not img_url.startswith('data:'):
                        # 상대 URL을 절대 URL로 변환
                        if not img_url.startswith('http'):
                            img_url = urljoin(product_url, img_url)
                        
                        self.logger.info(f"이미지 OCR 시도: {img_url}")
                        
                        # 이미지에서 텍스트 추출
                        image_text = self._extract_text_from_image(img_url)
                        if image_text:
                            img_origin, img_process = self._extract_origin_and_process_from_text(image_text)
                            
                            if img_origin and not origin:
                                origin = img_origin
                                details['origin'] = origin
                            
                            if img_process and not process:
                                process = img_process
                                details['processing'] = process
                            
                            # 둘 다 찾았으면 중단
                            if origin and process:
                                break
            
            if details:
                self.logger.debug(f"상세 정보 추출 성공: {list(details.keys())}")
            else:
                self.logger.debug("추출된 상세 정보 없음")
                
            return details
            
        except Exception as e:
            self.logger.error(f"상세 정보 파싱 중 오류 발생: {e}", exc_info=True)
            return None

    @staticmethod
    def _read_labeled_flavor_notes(element) -> str:
        lines = element.get_text('\n', strip=True)
        label = re.search(r'^\s*\*?\s*(?:flavou?r\s*notes?|tasting\s*notes?|cup\s*notes?|테이스팅\s*노트|컵\s*노트)\s*[:：]?[ \t]*', lines, re.I | re.M)
        if not label:
            return ''
        # On product detail pages, another starred heading starts a different section.
        section = re.split(r'\n[ \t]*\*', lines[label.end():], maxsplit=1)[0]
        return ' · '.join(line.strip() for line in section.splitlines() if line.strip())

    def _read_image_flavor_notes(self, soup, product_url, selector):
        pending = {}
        jeju = self.cafe_id == 'jejucr' and urlparse(product_url).hostname == 'www.jejucr.com'
        # The first three Jeju panels are shared ads. Blends have a comparison graphic before the card.
        images = soup.select(selector, limit=5)[3:5] if jeju else soup.select(selector, limit=1 if self.cafe_id == 'waveon' else 2)
        for image in images:
            relative = image.get('ec-data-src') or image.get('data-src') or image.get('src')
            if not relative:
                continue
            image_url = urljoin(product_url, relative)
            location = urlparse(image_url)
            if jeju:
                if not re.fullmatch(
                    r'https://shop-phinf\.pstatic\.net/\d{8}_\d+/[a-zA-Z0-9]+_PNG/image\.png\?type=w860|'
                    r'https://cdn-saas-web-135-210\.cdn-nhncommerce\.com/jejucr95_godomall_com/'
                    r'data/editor/goods/[0-9]{6}/[a-f0-9]{32}_[0-9]{6}\.(?:png|jpg)', image_url
                ):
                    continue
            elif location.scheme != 'https' or location.netloc != urlparse(product_url).netloc:
                continue
            if self.cup_note_images is None:
                self.cup_note_images = CupNoteImages(
                    self._recognize_cup_note_image, self.logger, self.selectors.get('product_cup_note_crop'),
                    self.selectors.get('product_cup_note_caption_band'),
                    self.selectors.get('product_cup_note_caption_columns'),
                    tesseract_mode=self.selectors.get('product_cup_note_tesseract_mode'),
                )
            notes = self.cup_note_images.read(image_url, product_url)
            if isinstance(notes, dict):
                if not notes:
                    continue
                if notes.get('process'):
                    notes['processing'] = notes['process']
                if notes.get('flavor_notes'):
                    notes['flavor_notes_image'] = image_url
                return notes
            if notes:
                notes = re.sub(r'\bwiny\b', r'\g<0> (와이니)', notes, flags=re.I)
                return {'flavor_notes': notes, 'flavor_notes_image': image_url}
            if notes is None:
                pending.setdefault('flavor_notes_image_pending', image_url)
        return pending

    def _recognize_cup_note_image(self, payload):
        if self._ensure_ocr_reader():
            try:
                return self.ocr_reader.readtext(payload, batch_size=1, workers=0)
            except Exception as exc:
                self.logger.warning("컵노트 이미지 OCR 실패: %s", exc)
        return None
    
    @staticmethod
    def _read_numeric_price(value: str) -> int:
        if not re.fullmatch(PRICE_AMOUNT, value.strip()):
            return 0
        return int(value.replace(',', '').split('.')[0])

    def _extract_price(self, price_text: str) -> int:
        match = CURRENCY_PRICE.search(price_text)
        return self._read_numeric_price(match.group(1) or match.group(2)) if match else 0

    def _extract_text_from_image(self, image_url: str) -> str:
        """
        이미지에서 OCR을 통해 텍스트 추출
        
        Args:
            image_url: 이미지 URL
            
        Returns:
            추출된 텍스트
        """
        if not image_url:
            return ""

        # OCR 대상 제한: 상품 대표 이미지 위주로만 수행 (아이콘/GIF/트래킹 픽셀 제외)
        lower_url = image_url.lower()
        if any(x in lower_url for x in [
            'btn_', 'icon_', 'facebook.com/tr', 'google-analytics', 'echosting',
            'img.cafe24.com/images/ec_admin/icon', '/layout/', '/common/'
        ]):
            return ""
        if lower_url.endswith('.gif'):
            return ""
        if not any(ext in lower_url for ext in ['.jpg', '.jpeg', '.png', '.webp']):
            return ""

        if not self._ensure_ocr_reader():
            return ""
        
        try:
            # 브라우저 헤더로 접근 시도
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
                'Referer': self.product_list_url,
                'Accept': 'image/webp,image/apng,image/*,*/*;q=0.8',
                'Accept-Language': 'ko-KR,ko;q=0.9,en;q=0.8',
                'Accept-Encoding': 'gzip, deflate, br',
                'Cache-Control': 'no-cache',
                'Pragma': 'no-cache'
            }
            
            # 이미지 다운로드
            response = requests.get(image_url, headers=headers, timeout=10)
            response.raise_for_status()
            
            # OCR로 텍스트 추출
            results = self.ocr_reader.readtext(response.content)
            
            # 텍스트들을 합치기
            extracted_text = " ".join([result[1] for result in results])
            self.logger.info(f"이미지에서 추출된 텍스트: {extracted_text[:200]}...")
            
            return extracted_text
            
        except Exception as e:
            self.logger.debug(f"이미지 텍스트 추출 실패 ({image_url}): {e}")
            return ""
    
    def _extract_origin_and_process_from_text(self, text: str) -> Tuple[Optional[str], Optional[str]]:
        """
        텍스트에서 원산지와 가공방식 추출
        
        Args:
            text: 추출할 텍스트
            
        Returns:
            (원산지, 가공방식) 튜플
        """
        origin = None
        process = None
        
        # 원산지 패턴들 (더 다양하게 확장)
        origin_patterns = [
            # 한국어 + 영어 조합
            r'과테말라\s*Guatemala',
            r'에티오피아\s*Ethiopia', 
            r'케냐\s*Kenya',
            r'콜롬비아\s*Colombia',
            r'브라질\s*Brazil',
            r'코스타리카\s*Costa\s*Rica',
            r'온두라스\s*Honduras',
            r'파나마\s*Panama',
            r'페루\s*Peru',
            r'볼리비아\s*Bolivia',
            r'에콰도르\s*Ecuador',
            r'베네수엘라\s*Venezuela',
            r'자메이카\s*Jamaica',
            r'하와이\s*Hawaii',
            r'인도\s*India',
            r'인도네시아\s*Indonesia',
            r'베트남\s*Vietnam',
            r'미얀마\s*Myanmar',
            r'예멘\s*Yemen',
            r'르완다\s*Rwanda',
            r'부룬디\s*Burundi',
            r'탄자니아\s*Tanzania',
            r'우간다\s*Uganda',
            r'짐바브웨\s*Zimbabwe',
            r'말라위\s*Malawi',
            r'마다가스카르\s*Madagascar',
            
            # 영어만
            r'Guatemala(?!\w)',
            r'Ethiopia(?!\w)',
            r'Kenya(?!\w)', 
            r'Colombia(?!\w)',
            r'Brazil(?!\w)',
            r'Costa\s*Rica(?!\w)',
            r'Honduras(?!\w)',
            r'Panama(?!\w)',
            r'Peru(?!\w)',
            r'Bolivia(?!\w)',
            r'Ecuador(?!\w)',
            r'Venezuela(?!\w)',
            r'Jamaica(?!\w)',
            r'Hawaii(?!\w)',
            r'India(?!\w)',
            r'Indonesia(?!\w)',
            r'Vietnam(?!\w)',
            r'Myanmar(?!\w)',
            r'Yemen(?!\w)',
            r'Rwanda(?!\w)',
            r'Burundi(?!\w)',
            r'Tanzania(?!\w)',
            r'Uganda(?!\w)',
            r'Zimbabwe(?!\w)',
            r'Malawi(?!\w)',
            r'Madagascar(?!\w)',
            
            # 한국어만
            r'과테말라(?!\w)',
            r'에티오피아(?!\w)',
            r'케냐(?!\w)',
            r'콜롬비아(?!\w)',
            r'브라질(?!\w)',
            r'코스타리카(?!\w)',
            r'온두라스(?!\w)',
            r'파나마(?!\w)',
            r'페루(?!\w)',
            r'볼리비아(?!\w)',
            r'에콰도르(?!\w)',
            r'베네수엘라(?!\w)',
            r'자메이카(?!\w)',
            r'하와이(?!\w)',
            r'인도(?!\w)',
            r'인도네시아(?!\w)',
            r'베트남(?!\w)',
            r'미얀마(?!\w)',
            r'예멘(?!\w)',
            r'르완다(?!\w)',
            r'부룬디(?!\w)',
            r'탄자니아(?!\w)',
            r'우간다(?!\w)',
            r'짐바브웨(?!\w)',
            r'말라위(?!\w)',
            r'마다가스카르(?!\w)',
            
            # 지역명 포함 패턴
            r'(?:국가|Nation|Origin|원산지)[:：\s]*([^\n\r,]+)',
            r'([가-힣A-Za-z\s]+)(?:\s+지역|\s+농장|\s+플랜테이션)'
        ]
        
        # 가공방식 패턴들 (더 다양하게 확장)
        process_patterns = [
            # 한국어 + 영어 조합
            r'워시드\s*Washed',
            r'내추럴\s*Natural',
            r'허니\s*Honey',
            r'펄프드\s*내추럴\s*Pulped\s*Natural',
            r'세미워시드\s*Semi\s*Washed',
            r'웻헐드\s*Wet\s*Hulled',
            r'아나에로빅\s*Anaerobic',
            r'카보닉\s*마세레이션\s*Carbonic\s*Maceration',
            r'더블\s*퍼멘테이션\s*Double\s*Fermentation',
            
            # 영어만
            r'Washed(?!\w)',
            r'Natural(?!\w)',
            r'Honey(?!\w)',
            r'Pulped\s*Natural(?!\w)',
            r'Semi\s*Washed(?!\w)',
            r'Wet\s*Hulled(?!\w)',
            r'Anaerobic(?!\w)',
            r'Carbonic\s*Maceration(?!\w)',
            r'Double\s*Fermentation(?!\w)',
            r'Extended\s*Fermentation(?!\w)',
            r'Thermal\s*Shock(?!\w)',
            r'Co2\s*Decaffeination(?!\w)',
            r'Swiss\s*Water(?!\w)',
            r'Black\s*Honey(?!\w)',
            r'Red\s*Honey(?!\w)',
            r'Yellow\s*Honey(?!\w)',
            r'White\s*Honey(?!\w)',
            r'Fully\s*Washed(?!\w)',
            r'Semi\s*Natural(?!\w)',
            
            # 한국어만
            r'워시드(?!\w)',
            r'내추럴(?!\w)',
            r'허니(?!\w)',
            r'펄프드\s*내추럴(?!\w)',
            r'세미\s*워시드(?!\w)',
            r'웻\s*헐드(?!\w)',
            r'아나에로빅(?!\w)',
            r'카보닉\s*마세레이션(?!\w)',
            r'더블\s*퍼멘테이션(?!\w)',
            r'블랙\s*허니(?!\w)',
            r'레드\s*허니(?!\w)',
            r'옐로우\s*허니(?!\w)',
            r'화이트\s*허니(?!\w)',
            r'워터\s*프로세스(?!\w)',
            r'건식\s*가공(?!\w)',
            r'습식\s*가공(?!\w)',
            r'반건식\s*가공(?!\w)',
            r'물\s*세척(?!\w)',
            
            # 패턴으로 찾기
            r'(?:가공방식|Processing|Process|Method)[:：\s]*([^\n\r,]+)',
            r'([가-힣A-Za-z\s]+)(?:\s+프로세스|\s+가공|\s+방식)'
        ]
        
        # 원산지 추출
        for pattern in origin_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                if match.groups():
                    origin = match.group(1).strip()
                else:
                    origin = match.group(0).strip()
                # 불필요한 단어들 제거
                origin = re.sub(r'(국가|Nation|Origin|원산지)[:：\s]*', '', origin).strip()
                if len(origin) > 1 and not origin.isdigit():
                    self.logger.info(f"원산지 추출: '{origin}' (패턴: {pattern})")
                    break
        
        # 가공방식 추출
        for pattern in process_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                if match.groups():
                    process = match.group(1).strip()
                else:
                    process = match.group(0).strip()
                # 불필요한 단어들 제거
                process = re.sub(r'(가공방식|Processing|Process|Method)[:：\s]*', '', process).strip()
                if len(process) > 1 and not process.isdigit():
                    self.logger.info(f"가공방식 추출: '{process}' (패턴: {pattern})")
                    break
        
        return origin, process

if __name__ == "__main__":
    import argparse
    import yaml
    from typing import Dict, Any, List, Optional
    from bs4 import BeautifulSoup
    from urllib.parse import urljoin, urlparse
    from coffee_crawler.crawlers.base_crawler import BaseCrawler
    from coffee_crawler.models.bean import Bean

    # 로깅 설정
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    logger = logging.getLogger(__name__)

    # 커맨드 라인 인자 파싱
    parser = argparse.ArgumentParser(description='HTML 크롤러 테스트')
    parser.add_argument('--cafe', required=True, help='카페 ID')
    parser.add_argument('--test', action='store_true', help='테스트 모드')
    args = parser.parse_args()

    try:
        # 설정 파일 로드
        with open('config/crawler_config.yaml', 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        
        # 카페 설정 가져오기
        cafe_config = config['cafes'].get(args.cafe)
        if not cafe_config:
            logger.error(f"카페 설정을 찾을 수 없음: {args.cafe}")
            exit(1)

        # 크롤러 생성 및 실행
        crawler = HtmlCrawler(args.cafe, cafe_config)
        results = crawler._crawl_impl(test_mode=args.test)
        
        # 결과 출력
        logger.info(f"크롤링 결과: {len(results)}개 항목")
        for i, bean in enumerate(results, 1):
            logger.info(f"\n[{i}] {bean['name']}")
            logger.info(f"가격: {bean['price']}원")
            logger.info(f"URL: {bean['url']}")
            if 'origin' in bean:
                logger.info(f"원산지: {bean['origin']}")
            if 'processing' in bean:
                logger.info(f"가공방식: {bean['processing']}")
            if 'flavor_note' in bean:
                logger.info(f"향미: {', '.join(bean['flavor_note'])}")
            logger.info(f"전체 데이터: {bean}")

    except Exception as e:
        logger.error(f"크롤링 중 오류 발생: {e}", exc_info=True)
