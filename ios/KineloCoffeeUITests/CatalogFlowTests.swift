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

    private func capture(_ name: String, app: XCUIApplication) {
        let screenshot = XCTAttachment(screenshot: app.screenshot())
        screenshot.name = name
        screenshot.lifetime = .keepAlways
        add(screenshot)
    }
}
