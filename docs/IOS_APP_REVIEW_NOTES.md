# Kinelo Coffee — App Review Notes (1.0.2 build 6)

1.0.0 (3) is the version on the App Store. 1.0.1 (4) only went to TestFlight, so 1.0.2 (6) is the
first update and includes the widget from 1.0.1. The notes used for 1.0.0 are in this file's git
history.

## 새로운 기능 (App Store, 한국어)

```text
• 원두 추적: "에티오피아 게이샤 3만원 이하 나오면 알려줘"라고 코치에게 말하면, 조건에 맞는 새 원두가 나왔을 때 알려 드려요. 보관함에서 관심 원두 알림을 켜 주세요.
• 오늘의 커피 브리핑: 보관한 원두의 가격 변동, 추적 결과, 취향에 맞는 원두를 홈에서 먼저 볼 수 있어요.
• 보유 원두: 원두 봉투를 촬영하거나 직접 입력해 등록하면, 마신 기록에 맞춰 남은 양과 소진 예상일을 알려 드려요.
• 이어지는 대화: "그중 2만원 이하로", "두 번째 저장해줘"처럼 코치와 이어서 이야기할 수 있어요.
• 홈 화면 위젯: 보관한 원두의 가격을 앱을 열지 않고 확인하세요.
```

## Notes field (English, paste as-is)

```text
Thank you for reviewing Kinelo Coffee. No account, setup or sample file is needed: launch the app and every feature is available. The interface is in Korean. An internet connection is needed for the first catalog load.

WHAT IS NEW IN 1.0.2

1. Camera (new permission)
The camera is used only to read the label of a coffee bag. "기록" (Log) tab > the round + button > "원두 봉투 등록" (register a bag) > "봉투 앞면 촬영" (photograph the front). iOS asks for camera access at that point. The app reads the text on the device with Apple's Vision framework and fills in the name and weight for the user to check. If the public catalog has a bean with a matching name, the app offers it under "이 원두인가요?" (is it this bean?). The photo is not saved or sent anywhere.
To test without a coffee bag, type a name (원두 이름) and a weight in grams (현재 보유량) on the same screen and tap "등록". Everything else works the same if camera access is denied.

2. Bags at home ("보유 원두")
After registering a bag, tap "이 원두로 마신 커피 기록" to log a cup. The remaining weight goes down by the amount used. Once cups are logged on two different days within a week, the app estimates when the bag will run out. When about three days or less are left, it suggests a bean to buy next.

3. Bean watches
On Home ("커피 코치"), type "에티오피아 3만원 이하 나오면 알려줘" (tell me when an Ethiopian bean under 30,000 won appears) and confirm. "추적 목록" lists the watches, and "1번 추적 종료" stops the first one. Beans that match later trigger a local notification if "관심 원두 알림" (saved-bean alerts) is on in the "보관함" (Saved) tab. The app checks the public catalog with Background App Refresh, and iOS decides when that runs. To see a notification right away, save any bean, turn the alerts on, then tap "알림 예시 보내기" (send a sample alert).

4. Home briefing and follow-up requests
Home opens with price changes of saved beans, watch matches and a suggestion. The coach keeps the context: tap "취향 추천", then type "그중 2만원 이하로" (of those, under 20,000 won) or "두 번째 저장해줘" (save the second one).

5. Home Screen widget
Add the Kinelo Coffee widget (small or medium) to see saved beans and their prices. Tapping it opens the "보관함" tab.

DATA AND SERVICES
- Google Cloud Firestore (read-only, no authentication) serves the public bean catalog.
- Product photos load from the roasters' own websites and image CDNs. "판매처 열기" opens the roaster's product page in Safari. Purchases happen there; the app sells nothing.
- Saved beans, cup logs, watches and bags stay on the device. Recommendations and text recognition also run on the device.
- There is no login, push server, analytics, advertising SDK, payment or external AI service.

Privacy policy: https://coffee.kinelo.co.kr/privacy#ios
```

## 1.0.2 제출 체크

- [x] 1.0.2 (5) 업로드(2026-12-16), TestFlight 내부 그룹에 추가, iPhone 12 Pro에 설치(2026-12-22). 기존 기록·보관함·알림 설정 유지, 추적 등록·종료 확인.
- [x] 1.0.2 (5) 봉투 촬영에서 이름이 한 줄("ETHIOPIA")만 채워지고 등록 위치를 찾기 어려웠다. (6)에서 여러 줄 이름, 판매 목록 후보, 기록 탭 + 버튼으로 고쳤다.
- [ ] 1.0.2 (6) 업로드·설치 후 실제 봉투 촬영으로 다시 확인.
- [ ] 실기기에서 추적 알림 수신 확인.
- [ ] 개인정보처리방침 개정 공개. 공고일과 시행일(7일 뒤)을 실제 공개일에 맞춘다.
- [ ] App Store Connect에 1.0.2 버전을 만들고 빌드 6, "새로운 기능", Notes를 넣는다.
- [ ] 출시 방식은 "수동으로 출시". 처리방침 시행일 전에는 출시하지 않는다.
- [ ] 앱 개인정보 라벨이 "데이터를 수집하지 않음"인지 확인. 사진과 기록이 기기 밖으로 나가지 않으므로 1.0.2 때문에 바꿀 항목은 없다.
- [ ] 스크린샷에 브리핑·보유 원두·위젯 추가 검토(선택).

---

## 내부 메모 (1.0.0 심사 기록)

- 1차(12/2) 2.1 정보 요청 → 12/12 22:38 실기기 녹화 첨부 답장 → 22:40 4.2(최소 기능) 반려 → 22:41 재제출을 눌렀다가 제출 취소. 버전 1.0.0은 "개발자가 취소함", 빌드 (2)와 노트는 남아 있다. 취소된 제출 페이지에서는 메시지 스레드가 보이지 않는다.
- 4.2 대응: 보관함 원두 가격 인하·재판매 로컬 알림(BGAppRefresh, 서버·계정 없음). 웹으로는 못 하는 기능이라 4.2 사유에 대한 답이다. 홈 화면 위젯은 다음 후보.
- Apple이 요구한 녹화는 **최신 iOS 실기기** 화면 기록이다. `build/review/kinelo-coffee-demo.mov`(시뮬레이터)는 요구 조건을 충족하지 않으니 참고용으로만 쓴다.
- 녹화 순서(약 2분): 홈 화면에서 앱 실행 → 홈 칩 「취향 추천」·「과일·산미」 → 원두 카드 → 보관함 저장·비교 추가 → 마신 커피로 기록(별점, 저장) → 기록 탭 → 탐색 탭 스크롤 → 보관함 탭 → **관심 원두 알림 켜기(권한 허용) → 알림 예시 보내기 → 배너 확인** → (i) 앱 정보 → 판매처 열기(Safari로 넘어가는 것까지).
- 재제출 버튼은 새 메시지가 오면 다시 활성화된다. 누르기 전에 메시지 목록을 다시 읽는다.
- 6번은 사실대로만 쓴다. 로스터리별 사용 허락 문서는 없으므로 "허락받았다"고 쓰지 않는다. Apple이 5.2(지식재산권)로 추가 질문하면 그때 대응한다.

## 1.0.0 재제출 체크 (build 3)

- [x] 1.0.0 (3) 아카이브·업로드(12/12 23:25), TestFlight 내부 그룹 "Kinelo Coffee Review QA"에 추가, iPhone 12 Pro(iOS 27.2.1)에 설치.
- [x] 위 순서로 화면 기록(알림 단계 포함, 2분 32초). 파일 `kinelo-coffee-1.0.0-3-iphone.mp4`.
- [x] 앱 버전의 빌드를 1.0.0 (2) → 1.0.0 (3)으로 교체.
- [x] App Review Information › Notes를 위 영문 본문으로 교체(3,866자, 한도 4,000자).
- [ ] 스크린샷에 보관함 알림 화면 추가 검토. 이번 제출에는 넣지 않았다.
- [x] Attachment에 화면 기록 첨부 후 심사에 제출: 2026-12-12 23:38 KST, 제출 `955463d7-0302-4706-bc7e-0c76ad62e822`, 상태 "심사 대기 중".

참고: 버전 페이지에서 첨부 업로드 중 빌드·Notes 변경이 저장 전 상태로 되돌아간 적이 있다. 빌드·Notes를 먼저 저장하고 첨부는 따로 올린 뒤 다시 불러와 확인한다.
