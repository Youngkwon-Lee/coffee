# Kinelo Coffee iPhone 앱

iPhone 앱은 공개 원두 목록을 제공한다. 원두명·로스터리·원산지를 검색하고 상품 가격과 100g당 가격을 비교한다. 상품 상세에서 최대 세 원두를 비교에 추가하고 즐겨찾기를 기기에 보관할 수 있다. 100g당 가격은 상품 중량을 확인할 수 있는 경우에 표시한다. 최신 가격·구성·재고는 연결된 판매처에서 확인한다.

## Xcode 실행

루트에서 `xcodegen generate --spec ios/project.yml`을 실행하거나 생성된 `ios/KineloCoffee.xcodeproj`를 연다. `KineloCoffee` 스킴의 UI 테스트는 공개 운영 원두 목록에서 검색·상세·가격 비교·즐겨찾기 재실행을 확인한다.

## App Store 정보

- 앱 이름: Kinelo Coffee
- 부제: 로스터리 원두 탐색과 가격 비교
- 카테고리: 음식 및 음료
- 기본 언어: 한국어
- 개인정보처리방침: https://coffee-omega-lovat.vercel.app/privacy
- 지원: https://coffee-omega-lovat.vercel.app/privacy#officer
- 심사 메모: 로그인 없이 탐색할 수 있습니다. 원두 상세에서 보관함에 저장하거나 비교에 추가할 수 있습니다. 공개 상품 목록을 불러오는 데 인터넷 연결이 필요합니다. 판매처 링크는 해당 판매처에서 판매하는 실물 원두의 페이지로 열립니다.

앱은 도메인의 공개 원두 카탈로그를 HTTPS로 읽는다. 즐겨찾기는 기기의 앱 저장소에 유지되며, 마지막 정상 원두 목록은 캐시에 저장된다. 앱의 데이터 보호 설명은 이 빌드의 실제 동작을 기준으로 제출 시 확인한다.
