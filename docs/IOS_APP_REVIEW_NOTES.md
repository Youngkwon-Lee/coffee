# Kinelo Coffee — App Review Notes (1.0.0 build 3)

The 2026-12-01 submission (`dca5fa9f-9be2-4634-8048-56a4d80e0be4`, build 1.0.0 (1)) came back as
**Guideline 2.1 - Information Needed - New App Submission**. Apple asked for six items in the
App Review Information › Notes field and a resubmission. The English text below answers them in
Apple's order.

On 2026-12-12 build 1.0.0 (2) was resubmitted with a physical-iPhone recording. Apple accepted the
2.1 answers and rejected it the same day under **Guideline 4.2 - Design - Minimum Functionality**
("does not provide sufficient content and features to be useful, unique, and app-like"). The
submission was cancelled. Build 1.0.0 (3) adds on-device saved-bean alerts, which a website cannot do.

## Notes field (English, paste as-is)

Thank you for reviewing Kinelo Coffee.

What changed for Guideline 4.2
Build 1.0.0 (3) adds saved-bean alerts. Turn on "관심 원두 알림" (saved-bean alerts) at the top of the "보관함" (Saved) tab and allow notifications. When a saved bean's price drops or a sold-out bean is listed again, the app sends a local notification on the iPhone. It checks the public catalog with Background App Refresh, so it works without opening the app, and it needs no account or server push. Roaster data is collected once a day, and iOS decides when the background check runs, so an alert can arrive a few hours after a change. To see an alert right away, save any bean, turn the alerts on, then tap "알림 예시 보내기" (send a sample alert): a sample notification appears after about three seconds.

Answers to the earlier 2.1 information request follow in order.

1. Screen recording
A screen recording captured on a physical iPhone running the latest iOS is attached to our reply in App Review. It starts with launching the app and shows the typical flow: getting recommendations from the coach, opening a bean, saving it, adding it to compare, logging a cup, and browsing the catalog. The app has no account registration, login, account deletion, user-generated content shared with others, or paid content, so none of those flows exist.

2. Purpose and target audience
Kinelo Coffee helps home coffee drinkers in Korea choose specialty coffee beans. Beans from dozens of Korean roasters are spread across separate shops with different layouts, which makes them hard to compare. The app gathers about 700 publicly listed beans into one catalog with price, price per 100 g, weight and tasting notes, and recommends beans based on the user's taste and the cups they log. It is for people who buy whole beans for home brewing and want to find and compare them in one place.

3. Setup and access
No setup, account or sample file is needed. Launch the app and every feature is available.
- Home ("커피 코치", coffee coach): tap a chip such as "취향 추천" (taste recommendation) or "과일·산미" (fruity/acidic) to get recommended beans. Tap a bean to open its detail page.
- Bean detail: "보관함에 저장" (save), "비교에 추가" (add to compare), "마신 커피로 기록" (log a cup; pick a rating and tap "저장"), "판매처 열기" (open the roaster's product page in Safari).
- Saved-bean alerts: "보관함" › "관심 원두 알림" toggle, then "알림 예시 보내기" for a sample.
- Tabs: "탐색" (Browse: search and filter the full catalog), "기록" (Log), "비교" (Compare), "보관함" (Saved). The (i) button in "보관함" shows app info, the privacy policy and support.
An internet connection is needed for the first catalog load; the catalog is then cached on the device.

4. External services
- Google Cloud Firestore (REST, read-only, no authentication): serves the public bean catalog.
- Roasters' own websites and their image CDNs: product photos are loaded from them, and "판매처 열기" opens their product page in Safari.
Alerts are local notifications scheduled on the device; there is no push server.
The app uses no authentication service, payment processor, analytics, advertising SDK or AI service. Recommendations are computed on the device. Saved beans and cup logs are stored only on the device.

5. Regional differences
None. The app works the same in every region. Its content is Korean roasters' beans with prices in Korean won, and the interface is in Korean.

6. Regulation and third-party material
The app is not in a regulated industry and handles no payments, health, financial or personal data. Bean names, prices, tasting notes and photos come from the roasters' public product pages. Each item names its roaster and links back to the roaster's own page, where purchases happen; the app does not sell anything or take commissions. A roaster can ask for its listings to be removed through the support link in the app.

Privacy policy: https://coffee.kinelo.co.kr/privacy#ios

---

## 내부 메모

- 1차(12/2) 2.1 정보 요청 → 12/12 22:38 실기기 녹화 첨부 답장 → 22:40 4.2(최소 기능) 반려 → 22:41 재제출을 눌렀다가 제출 취소. 버전 1.0.0은 "개발자가 취소함", 빌드 (2)와 노트는 남아 있다. 취소된 제출 페이지에서는 메시지 스레드가 보이지 않는다.
- 4.2 대응: 보관함 원두 가격 인하·재판매 로컬 알림(BGAppRefresh, 서버·계정 없음). 웹으로는 못 하는 기능이라 4.2 사유에 대한 답이다. 홈 화면 위젯은 다음 후보.
- Apple이 요구한 녹화는 **최신 iOS 실기기** 화면 기록이다. `build/review/kinelo-coffee-demo.mov`(시뮬레이터)는 요구 조건을 충족하지 않으니 참고용으로만 쓴다.
- 녹화 순서(약 2분): 홈 화면에서 앱 실행 → 홈 칩 「취향 추천」·「과일·산미」 → 원두 카드 → 보관함 저장·비교 추가 → 마신 커피로 기록(별점, 저장) → 기록 탭 → 탐색 탭 스크롤 → 보관함 탭 → **관심 원두 알림 켜기(권한 허용) → 알림 예시 보내기 → 배너 확인** → (i) 앱 정보 → 판매처 열기(Safari로 넘어가는 것까지).
- 재제출 버튼은 새 메시지가 오면 다시 활성화된다. 누르기 전에 메시지 목록을 다시 읽는다.
- 6번은 사실대로만 쓴다. 로스터리별 사용 허락 문서는 없으므로 "허락받았다"고 쓰지 않는다. Apple이 5.2(지식재산권)로 추가 질문하면 그때 대응한다.

## 재제출 체크 (build 3)

- [x] 1.0.0 (3) 아카이브·업로드(12/12 23:25), TestFlight 내부 그룹 "Kinelo Coffee Review QA"에 추가, iPhone 12 Pro(iOS 27.2.1)에 설치.
- [x] 위 순서로 화면 기록(알림 단계 포함, 2분 32초). 파일 `kinelo-coffee-1.0.0-3-iphone.mp4`.
- [x] 앱 버전의 빌드를 1.0.0 (2) → 1.0.0 (3)으로 교체.
- [x] App Review Information › Notes를 위 영문 본문으로 교체(3,866자, 한도 4,000자).
- [ ] 스크린샷에 보관함 알림 화면 추가 검토. 이번 제출에는 넣지 않았다.
- [x] Attachment에 화면 기록 첨부 후 심사에 제출: 2026-12-12 23:38 KST, 제출 `955463d7-0302-4706-bc7e-0c76ad62e822`, 상태 "심사 대기 중".

참고: 버전 페이지에서 첨부 업로드 중 빌드·Notes 변경이 저장 전 상태로 되돌아간 적이 있다. 빌드·Notes를 먼저 저장하고 첨부는 따로 올린 뒤 다시 불러와 확인한다.
