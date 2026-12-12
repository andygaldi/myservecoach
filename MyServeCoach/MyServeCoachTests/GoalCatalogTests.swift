import Testing
@testable import MyServeCoach

@Suite("GoalCatalog Tests")
struct GoalCatalogTests {

    @Test("open side lists nine goals, with no hip drive at contact and chest to the sky last")
    func openSideHasNineEntries() {
        // P7n part 1: the captain has little confidence in hip drive at contact, so the goal is hidden.
        // P7n part 3 adds the optional chest to the sky goal after the eight checks.
        #expect(GoalCatalog.goals(for: .openSide).count == 9)
        #expect(!GoalCatalog.all.contains { $0.ruleId.contains("hip") })
        #expect(GoalCatalog.all.count == 9 + GoalCatalog.goals(for: .behindServer).count)
        let chest = GoalCatalog.goals(for: .openSide).last
        #expect(chest?.ruleId == "chest_to_the_sky")
        #expect(chest?.displayName == "Chest to the sky")
        #expect(chest?.phase == "contact")
        #expect(chest?.readsBall == false)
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
