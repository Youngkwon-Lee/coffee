import XCTest

final class CatalogFlowTests: XCTestCase {
    override func setUp() {
        continueAfterFailure = false
    }

    func testBrowseSaveAndCompareLiveCatalog() {
        let app = XCUIApplication()
        app.launch()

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
        app.buttons["비교에 추가"].tap()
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

    private func capture(_ name: String, app: XCUIApplication) {
        let screenshot = XCTAttachment(screenshot: app.screenshot())
        screenshot.name = name
        screenshot.lifetime = .keepAlways
        add(screenshot)
    }
}
