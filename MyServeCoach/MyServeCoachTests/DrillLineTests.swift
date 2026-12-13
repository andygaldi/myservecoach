import Foundation
import Testing
@testable import MyServeCoach

/// P7n part 2 (drill lines). Intent: the task's words — a one-line drill under each arm and toss
/// cue in Assessment results, history and the Set Goal goal list, worded as the first serve video
/// gave it: service-line whip under shoulder up and shoulders stacked, upward throw under full
/// reach, pull the arm back under the hitting elbow and hitting hand cues, toss spots under every
/// toss cue. Chest to the sky has no drill yet.
@Suite("Drill lines")
struct DrillLineTests {
    private func cueDisplay(ruleId: String) -> AssessmentCueDisplay {
        let cue = Cue(ruleId: ruleId, phase: "contact", message: "m", severity: "major")
        return AssessmentCueDisplay(id: "0-0-\(ruleId)", message: "m", severity: "major", phase: "contact",
                                    deviationCaption: nil, cue: cue)
    }

    @Test(arguments: [
        ("behind_server_contact_shoulder_angle", "Serve from the service line until the shoulder rolls over the ball, then move back."),
        ("contact_shoulders_stacked", "Serve from the service line until the shoulder rolls over the ball, then move back."),
        ("behind_server_contact_full_reach", "Throw a ball high over the fence; the serve should feel like that throw."),
        ("behind_server_trophy_hitting_hand_low", "At the top, hold the shoulder back with your back muscles. Try it once exaggerated; keep it only if the whip comes."),
        ("trophy_hitting_elbow_shoulder_line", "At the top, hold the shoulder back with your back muscles. Try it once exaggerated; keep it only if the whip comes."),
        ("behind_server_racket_drop_ball_left_right", "Toss a few spots and leans; keep the pair that whips freest."),
        ("trophy_toss_arm_vertical", "Toss a few spots and leans; keep the pair that whips freest."),
    ])
    func resultsRowShowsTheVideosDrillForItsRule(ruleId: String, text: String) {
        #expect(cueDisplay(ruleId: ruleId).drill == text)
    }

    @Test func aCueWithoutADrillShowsNone() {
        #expect(cueDisplay(ruleId: "chest_to_the_sky").drill == nil)
        #expect(cueDisplay(ruleId: "behind_server_racket_drop_racket_depth").drill == nil)
    }

    @Test func mostFrequentRowCarriesTheSameDrill() {
        let row = AssessmentAggregateRow(
            id: "behind_server_contact_full_reach", message: "m", severity: "major", phase: "contact",
            flaggedServeCount: 1, totalServeCount: 2
        )
        #expect(row.drill == "Throw a ball high over the fence; the serve should feel like that throw.")
    }

    @Test func setGoalListShowsADrillUnderEveryGoalExceptChestAndRacketDepth() {
        let without = GoalCatalog.all.filter { DrillCatalog.bundled.drill(forRuleId: $0.ruleId) == nil }.map(\.ruleId)
        #expect(Set(without) == ["chest_to_the_sky", "behind_server_racket_drop_racket_depth"])
    }

    @Test func catalogReadsTheExportedShape() throws {
        let json = #"{"schema": 1, "drills": {"r": {"id": "d", "text": "Do it."}}}"#
        let catalog = try DrillCatalog(jsonData: Data(json.utf8))
        #expect(catalog.drill(forRuleId: "r") == DrillCatalog.Drill(id: "d", text: "Do it."))
        #expect(catalog.drill(forRuleId: "other") == nil)
    }
}
