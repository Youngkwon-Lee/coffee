import XCTest

final class CatalogFlowTests: XCTestCase {
    override func setUp() {
        continueAfterFailure = false
    }

    func testBrowseSaveAndCompareLiveCatalog() {
        let app = XCUIApplication()
        app.launch()
        app.tabBars.buttons["탐색"].tap()

        let search = app.searchFields.firstMatch
        XCTAssertTrue(search.waitForExistence(timeout: 15))
        XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label ENDSWITH %@", "개 원두")).firstMatch.waitForExistence(timeout: 25))
        capture("01-catalog", app: app)

        search.tap()
        search.typeText("OATSCOFFEE")
        let beanName = "OATSCOFFEE WHOLE BEAN 250G"
        let result = app.staticTexts[beanName]
        XCTAssertTrue(result.waitForExistence(timeout: 8))
        result.tap()

        XCTAssertTrue(app.navigationBars["원두 상세"].waitForExistence(timeout: 8))
        let save = app.buttons["보관함에 저장"]
        if save.exists { save.tap() }
        XCTAssertTrue(app.buttons["보관함에서 제거"].exists)
        let compare = app.buttons["비교에 추가"]
        // The product photo can push the actions below the fold.
        for _ in 0..<3 where !compare.isHittable { app.swipeUp() }
        compare.tap()
        XCTAssertTrue(app.buttons["비교에서 제거"].exists)
        capture("02-detail", app: app)

        app.tabBars.buttons["비교"].tap()
        XCTAssertTrue(app.staticTexts[beanName].waitForExistence(timeout: 8))
        XCTAssertTrue(app.staticTexts["100g당"].exists)
        capture("03-compare", app: app)

        app.terminate()
        app.launch()
        app.tabBars.buttons["보관함"].tap()
        XCTAssertTrue(app.staticTexts[beanName].waitForExistence(timeout: 8))
        capture("04-saved", app: app)
    }

    func testCoachRecommendsAndLogsCoffee() {
        let app = XCUIApplication()
        app.launch()
        app.tabBars.buttons["홈"].tap()

        let decaf = app.buttons["디카페인"]
        XCTAssertTrue(decaf.waitForExistence(timeout: 10))
        // The catalog loads in the background; ask once it is there.
        let deadline = Date().addingTimeInterval(25)
        repeat {
            decaf.tap()
            if app.staticTexts["디카페인 원두를 골랐어요"].waitForExistence(timeout: 2) { break }
        } while Date() < deadline
        XCTAssertTrue(app.staticTexts["디카페인 원두를 골랐어요"].exists)
        capture("05-coach-decaf", app: app)

        app.buttons["마신 커피 기록"].firstMatch.tap()
        XCTAssertTrue(app.navigationBars["마신 커피 기록"].waitForExistence(timeout: 5))
        let name = app.textFields["직접 입력: 원두 또는 메뉴 이름"]
        name.tap()
        name.typeText("Kenya AA hand drip")
        app.buttons["저장"].tap()
        XCTAssertTrue(app.staticTexts["기록했어요"].waitForExistence(timeout: 5))

        app.tabBars.buttons["기록"].tap()
        XCTAssertTrue(app.staticTexts["Kenya AA hand drip"].waitForExistence(timeout: 5))
        capture("06-log", app: app)
    }

    func testCoachSavesWatchesAndTracksBag() {
        let app = XCUIApplication()
        app.launch()
        app.tabBars.buttons["홈"].tap()
        XCTAssertTrue(app.staticTexts["오늘의 커피 브리핑"].waitForExistence(timeout: 10))
        // The briefing shows this line once the live catalog is loaded.
        XCTAssertTrue(app.staticTexts["목록 확인"].waitForExistence(timeout: 30))
        capture("07-briefing", app: app)

        ask("원두 추천해줘", app: app)
        ask("그중 3만원 이하로", app: app)
        XCTAssertTrue(app.staticTexts.matching(NSPredicate(
            format: "label CONTAINS %@ AND label ENDSWITH %@", "이하", "원두를 골랐어요")).firstMatch.waitForExistence(timeout: 5))
        ask("두 번째 저장해줘", app: app)
        let saveAlert = app.alerts["보관함에 담을까요?"]
        XCTAssertTrue(saveAlert.waitForExistence(timeout: 5))
        saveAlert.buttons["저장"].tap()
        XCTAssertTrue(app.staticTexts["보관함에 담았어요"].waitForExistence(timeout: 5)
            || app.staticTexts["이미 보관함에 있어요"].exists)
        capture("08-coach-save", app: app)

        ask("에티오피아 게이샤 3만원 이하 나오면 알려줘", app: app)
        let watchAlert = app.alerts["원두를 추적할까요?"]
        XCTAssertTrue(watchAlert.waitForExistence(timeout: 5))
        watchAlert.buttons["확인"].tap()
        XCTAssertTrue(app.staticTexts["원두 추적을 시작했어요"].waitForExistence(timeout: 5))
        capture("09-watch", app: app)
        ask("1번 추적 종료", app: app)
        let stopAlert = app.alerts["추적을 종료할까요?"]
        XCTAssertTrue(stopAlert.waitForExistence(timeout: 5))
        stopAlert.buttons["종료"].tap()
        XCTAssertTrue(app.staticTexts["추적을 종료했어요"].waitForExistence(timeout: 5))

        app.tabBars.buttons["기록"].tap()
        app.buttons["추가"].tap()
        capture("10-add-menu", app: app)
        app.buttons["원두 봉투 등록"].tap()
        let name = app.textFields["원두 이름"]
        XCTAssertTrue(name.waitForExistence(timeout: 5))
        name.tap()
        name.typeText("Kenya test bag")
        let grams = app.textFields["예: 200"]
        grams.tap()
        grams.typeText("28")
        capture("11-bag-form", app: app)
        app.buttons["등록"].tap()
        XCTAssertTrue(app.buttons["추가"].waitForExistence(timeout: 5))
        capture("12-log-tab", app: app)
        app.tabBars.buttons["홈"].tap()
        ask("남은 원두 보여줘", app: app)
        app.buttons["보유 원두 관리"].firstMatch.tap()
        XCTAssertTrue(app.staticTexts["28g 남음 / 28g"].waitForExistence(timeout: 5))
        app.buttons["이 원두로 마신 커피 기록"].tap()
        XCTAssertTrue(app.navigationBars["마신 커피 기록"].waitForExistence(timeout: 5))
        app.buttons["저장"].tap()
        XCTAssertTrue(app.staticTexts["10g 남음 / 28g"].waitForExistence(timeout: 5))
        capture("13-pantry", app: app)
        app.buttons["보유 목록에서 삭제"].tap()
        app.alerts.buttons["삭제"].tap()
        XCTAssertTrue(app.staticTexts["10g 남음 / 28g"].waitForNonExistence(timeout: 5))
    }

    private func ask(_ text: String, app: XCUIApplication) {
        // A growing TextField is a text view or a text field depending on the iOS version.
        let field = app.descendants(matching: .any).matching(NSPredicate(
            format: "label == %@ AND elementType IN %@", "코치에게 보낼 내용",
            [XCUIElement.ElementType.textField.rawValue, XCUIElement.ElementType.textView.rawValue])).firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 5))
        field.tap()
        field.typeText(text)
        app.buttons["보내기"].tap()
    }

    private func capture(_ name: String, app: XCUIApplication) {
        let screenshot = XCTAttachment(screenshot: app.screenshot())
        screenshot.name = name
        screenshot.lifetime = .keepAlways
        add(screenshot)
    }
}
