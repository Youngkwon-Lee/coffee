# Kinelo Coffee iPhone 앱

iPhone 앱은 첫 탭(홈)의 커피 코치에서 대화로 원두를 추천받고 마신 커피를 기록한다. 코치는 Kinelo Coach처럼 요청을 의도별로 나눠 카드로 답하며, 서버나 AI API 없이 기기 안에서 동작한다. 추천은 기록한 점수(4~5점은 가산, 1~2점은 감점)로 원산지·가공·향미 계열·로스터리 선호를 계산하고, "2만원 이하 에티오피아 내추럴"처럼 문장 속 조건으로 거른다. 마신 커피 기록은 기기에만 저장된다. 원두 탐색은 상품 사진과 향미 계열 카테고리(과일·산미, 고소·초콜릿, 싱글 오리진, 블렌드, 디카페인, 게이샤, 가성비)를 보여 준다. 원산지·가공이 비어 있으면 상품명에서 읽는다.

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
- 심사 메모: 로그인 없이 탐색할 수 있습니다. 홈 탭의 커피 코치에서 칩을 눌러 추천을 받거나 마신 커피를 기록할 수 있습니다. 원두 상세에서 보관함에 저장하거나 비교에 추가할 수 있습니다. 공개 상품 목록을 불러오는 데 인터넷 연결이 필요합니다. 판매처 링크는 해당 판매처에서 판매하는 실물 원두의 페이지로 열립니다.

앱은 도메인의 공개 원두 카탈로그를 HTTPS로 읽는다. 즐겨찾기는 기기의 앱 저장소에 유지되며, 마지막 정상 원두 목록은 캐시에 저장된다. 앱의 데이터 보호 설명은 이 빌드의 실제 동작을 기준으로 제출 시 확인한다.

## TestFlight·App Store 배포 체크리스트 (2026-12-09 점검)

저장소 안에서 끝난 항목:

- 번들 ID `kr.co.kinelo.coffee`, 버전 `1.0.0`(빌드 `1`), iOS 17.0 이상, iPhone 전용.
- 서명: `project.yml`에 팀 `ZJZ9ZD3PCU`와 자동 서명을 지정했다. 팀이 없으면 아카이브 서명이 막힌다.
- 앱 아이콘 1024×1024(알파 없음), 자동 생성 런치 화면, `ITSAppUsesNonExemptEncryption = NO`, `PrivacyInfo.xcprivacy`(UserDefaults `CA92.1`, 수집 데이터 없음).
- 권한 문구: 앱은 카메라·사진·위치를 쓰지 않으므로 `NS…UsageDescription`이 필요 없다. 웹의 사진 OCR 기능은 이 앱에 없다.
- 개인정보처리방침·지원 링크는 보관함 탭의 정보 화면에서 연다.

로컬 아카이브:

```bash
xcodegen generate --spec ios/project.yml
xcodebuild -project ios/KineloCoffee.xcodeproj -scheme KineloCoffee -configuration Release \
  -destination 'generic/platform=iOS' -archivePath build/KineloCoffee.xcarchive \
  -allowProvisioningUpdates archive
```

사용자가 직접 할 일:

1. Xcode → Settings → Accounts에 팀 ZJZ9ZD3PCU의 Apple ID로 로그인한다.
2. developer.apple.com → Identifiers에서 App ID `kr.co.kinelo.coffee`를 등록한다(추가 Capability 없음). Xcode 자동 서명이 등록해도 된다.
3. App Store Connect → 앱 → 새로운 앱: 플랫폼 iOS, 이름 Kinelo Coffee, 기본 언어 한국어, 번들 ID `kr.co.kinelo.coffee`, SKU 임의 값.
4. Xcode에서 `ios/KineloCoffee.xcodeproj`를 열고 Product → Archive → Distribute App → App Store Connect → Upload. 처음 업로드 때 Xcode가 배포 인증서로 App Store 프로파일을 만든다.
5. App Store Connect에서 업로드한 빌드 처리가 끝나면 TestFlight 내부 테스터를 추가한다.
6. 심사 제출 전: 앱 개인정보 보호에 "데이터를 수집하지 않음", 연령 등급 설문, 카테고리 음식 및 음료, 6.9인치 iPhone 스크린샷, 개인정보처리방침·지원 URL과 위 심사 메모를 넣는다.
7. 다음 업로드마다 `CURRENT_PROJECT_VERSION`을 올린다.
