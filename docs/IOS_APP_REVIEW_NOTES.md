# Kinelo Coffee — App Review Notes (1.0.0 build 2)

The 2026-12-01 submission (`dca5fa9f-9be2-4634-8048-56a4d80e0be4`, build 1.0.0 (1)) came back as
**Guideline 2.1 - Information Needed - New App Submission**. Apple asked for six items in the
App Review Information › Notes field and a resubmission. The English text below answers them in
Apple's order.

## Notes field (English, paste as-is)

Thank you for reviewing Kinelo Coffee. Answers to the 2.1 information request follow in order.

1. Screen recording
A screen recording captured on a physical iPhone running the latest iOS is attached to our reply in App Review. It starts with launching the app and shows the typical flow: getting recommendations from the coach, opening a bean, saving it, adding it to compare, logging a cup, and browsing the catalog. The app has no account registration, login, account deletion, user-generated content shared with others, or paid content, so none of those flows exist.

2. Purpose and target audience
Kinelo Coffee helps home coffee drinkers in Korea choose specialty coffee beans. Beans from dozens of Korean roasters are spread across separate shops with different layouts, which makes them hard to compare. The app gathers about 700 publicly listed beans into one catalog with price, price per 100 g, weight and tasting notes, and recommends beans based on the user's taste and the cups they log. It is for people who buy whole beans for home brewing and want to find and compare them in one place.

3. Setup and access
No setup, account or sample file is needed. Launch the app and every feature is available.
- Home ("커피 코치", coffee coach): tap a chip such as "취향 추천" (taste recommendation) or "과일·산미" (fruity/acidic) to get recommended beans. Tap a bean to open its detail page.
- Bean detail: "보관함에 저장" (save), "비교에 추가" (add to compare), "마신 커피로 기록" (log a cup; pick a rating and tap "저장"), "판매처 열기" (open the roaster's product page in Safari).
- Tabs: "탐색" (Browse: search and filter the full catalog), "기록" (Log), "비교" (Compare), "보관함" (Saved). The (i) button in "보관함" shows app info, the privacy policy and support.
An internet connection is needed for the first catalog load; the catalog is then cached on the device.

4. External services
- Google Cloud Firestore (REST, read-only, no authentication): serves the public bean catalog.
- Roasters' own websites and their image CDNs: product photos are loaded from them, and "판매처 열기" opens their product page in Safari.
The app uses no authentication service, payment processor, analytics, advertising SDK or AI service. Recommendations are computed on the device. Saved beans and cup logs are stored only on the device.

5. Regional differences
None. The app works the same in every region. Its content is Korean roasters' beans with prices in Korean won, and the interface is in Korean.

6. Regulation and third-party material
The app is not in a regulated industry and handles no payments, health, financial or personal data. Bean names, prices, tasting notes and photos come from the roasters' public product pages. Each item names its roaster and links back to the roaster's own page, where purchases happen; the app does not sell anything or take commissions. A roaster can ask for its listings to be removed through the support link in the app.

Privacy policy: https://coffee.kinelo.co.kr/privacy#ios

---

## 내부 메모

- 반려 원문은 App Store Connect › App Review(제출 `dca5fa9f…`)에 있다. 상태 "해결되지 않은 문제", 첨부 빌드 1.0.0 (1).
- Apple이 요구한 녹화는 **최신 iOS 실기기** 화면 기록이다. `build/review/kinelo-coffee-demo.mov`(시뮬레이터)는 요구 조건을 충족하지 않으니 참고용으로만 쓴다.
- 녹화 순서(약 2분): 홈 화면에서 앱 실행 → 홈 칩 「취향 추천」·「과일·산미」 → 원두 카드 → 보관함 저장·비교 추가 → 마신 커피로 기록(별점, 저장) → 기록 탭 → 탐색 탭 스크롤 → 보관함 탭 → (i) 앱 정보 → 판매처 열기(Safari로 넘어가는 것까지).
- 6번은 사실대로만 쓴다. 로스터리별 사용 허락 문서는 없으므로 "허락받았다"고 쓰지 않는다. Apple이 5.2(지식재산권)로 추가 질문하면 그때 대응한다.

## 재제출 체크

- [ ] iPhone(최신 iOS)에 TestFlight로 1.0.0 (2) 설치.
- [ ] 위 순서로 화면 기록(제어 센터 › 화면 기록).
- [ ] 앱 버전의 빌드를 1.0.0 (1) → 1.0.0 (2)로 교체.
- [ ] App Review Information › Notes에 위 영문 본문 붙여넣기.
- [ ] App Review 메시지에 답장하며 화면 기록 첨부, 심사에 다시 제출.
