import Testing
@testable import MyServeCoach

@Suite("GoalCatalog Tests")
struct GoalCatalogTests {

    @Test("open side lists eight goals, with no hip drive at contact")
    func openSideHasEightEntries() {
        // P7n part 1: the captain has little confidence in hip drive at contact, so the goal is hidden.
        #expect(GoalCatalog.goals(for: .openSide).count == 8)
        #expect(!GoalCatalog.all.contains { $0.ruleId.contains("hip") })
        #expect(GoalCatalog.all.count == 8 + GoalCatalog.goals(for: .behindServer).count)
    }

    @Test("behind server lists the captain's goals: elbow at trophy; toss height, toss left/right and racket depth at racket drop; shoulders at contact")
    func behindServerGoals() {
        let goals = GoalCatalog.goals(for: .behindServer)
        #expect(goals.map(\.ruleId) == [
            "behind_server_trophy_hitting_elbow_torso",
            "behind_server_racket_drop_ball_height",
            "behind_server_racket_drop_racket_depth",
            "behind_server_racket_drop_ball_left_right",
            "behind_server_contact_shoulder_angle",
        ])
        #expect(goals.map(\.phase) == ["trophy_pose", "racket_drop", "racket_drop", "racket_drop", "contact"])
        // Release carries no behind-server goal.
        #expect(!goals.contains { $0.phase == "release" })
    }

    @Test("behind-server rule ids carry the backend's behind_server_ prefix and open-side ids do not")
    func ruleIdsFollowTheBackendNaming() {
        #expect(GoalCatalog.goals(for: .behindServer).allSatisfy { $0.ruleId.hasPrefix("behind_server_") })
        #expect(GoalCatalog.goals(for: .openSide).allSatisfy { !$0.ruleId.hasPrefix("behind_server_") })
    }

    @Test("every entry has a non-empty displayName")
    func everyEntryHasDisplayName() {
        for angle in RecordingAngle.allCases {
            #expect(GoalCatalog.goals(for: angle).allSatisfy { !$0.displayName.isEmpty })
        }
    }

    @Test("every ruleId is unique across both angles")
    func ruleIdsAreUnique() {
        let ruleIds = RecordingAngle.allCases.flatMap { GoalCatalog.goals(for: $0) }.map(\.ruleId)
        #expect(Set(ruleIds).count == ruleIds.count)
    }
}
