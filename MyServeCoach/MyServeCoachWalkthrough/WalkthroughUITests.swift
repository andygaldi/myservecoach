import XCTest

/// Taps through the app once, slowly, for scripts/walkthrough.sh to film. Not part of the
/// MyServeCoach scheme, CI or scripts/verify.sh: it needs the local backend and a clip in the
/// Simulator's Photos library, which the script sets up.
///
/// The script marks each step by watching the lines this test prints (`WALKTHROUGH-STEP <name>`
/// and `WALKTHROUGH-ANALYSIS start|end`), so it can caption each step and cut the analysis wait.
final class WalkthroughUITests: XCTestCase {
    private let app = XCUIApplication()

    override func setUpWithError() throws {
        continueAfterFailure = false
    }

    func testWalkthrough() throws {
        app.launch()

        step("home")
        pause(2)
        app.buttons["Pro 2D"].tap()
        pause(1.5)
        app.buttons["Lite"].tap()
        pause(1.5)
        app.buttons["Pro 2D"].tap()
        pause(1.5)

        step("assessment-options")
        app.buttons["Behind server"].tap()
        pause(2)

        step("assessment-analysis")
        button(containing: "Choose from Library").tap()
        try pickFirstLibraryVideo()
        marker("ANALYSIS start")
        // waitForExistence checks about once a second, which would start the results caption up to
        // a second after the results screen.
        let done = app.buttons["Done"]
        let deadline = Date().addingTimeInterval(600)
        while !done.exists {
            XCTAssertLessThan(Date(), deadline, "Assessment results never appeared")
            pause(0.2)
        }
        marker("ANALYSIS end")

        step("assessment-results")
        pause(3)
        for _ in 0..<3 {
            app.swipeUp(velocity: .slow)
            pause(1.5)
        }
        done.tap()
        pause(1)

        step("set-goal")
        app.buttons["Set Goal"].tap()
        pause(1)
        button(containing: "Record New").tap()
        pause(2)
        app.swipeUp(velocity: .slow)
        pause(2)
        app.navigationBars.buttons.element(boundBy: 0).tap()
        pause(1)

        step("history")
        app.tabBars.buttons["History"].tap()
        pause(2)
        app.cells.element(boundBy: 0).tap()
        pause(2)
        app.swipeUp(velocity: .slow)
        pause(2)

        step("end")
        pause(3)
    }

    private func pickFirstLibraryVideo() throws {
        // The system photo picker runs out of process but its grid items are reachable from the app.
        // A single-selection picker returns the clip as soon as it is tapped.
        let firstItem = app.images.matching(identifier: "PXGGridLayout-Info").firstMatch
        XCTAssertTrue(firstItem.waitForExistence(timeout: 20), "Photos picker showed no clip")
        pause(2)
        firstItem.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
    }

    /// The source buttons read as one element, "<title>, <subtitle>".
    private func button(containing text: String) -> XCUIElement {
        app.buttons.matching(NSPredicate(format: "label CONTAINS %@", text)).firstMatch
    }

    private func step(_ name: String) { marker("STEP \(name)") }

    private func marker(_ text: String) { print("WALKTHROUGH-\(text)") }

    private func pause(_ seconds: TimeInterval) { Thread.sleep(forTimeInterval: seconds) }
}
