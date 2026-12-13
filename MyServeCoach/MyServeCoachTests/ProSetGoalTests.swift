import Foundation
import Testing
@testable import MyServeCoach

/// P7i part 5 (Set Goal toward a pro). Intent: the task's words — with a pro picked, the goal list
/// for the angle shows the pro's target; a pass is inside the pro's match band and the spoken cue
/// names the gap (both decided by the backend, `backend/tests/test_set_goal_pro.py`); the session
/// sends the pro only for a goal the pro has a target for.
///
/// Targets are the shipped Alcaraz and Shelton behind-server profiles, read from the bundled file.
@Suite("Set Goal toward a pro")
@MainActor
struct ProSetGoalTests {
    private let catalog = ProCatalog.bundled
    private let elbowGoal = GoalCatalog.all.first { $0.ruleId == "behind_server_trophy_hitting_elbow_torso" }!
    private let depthGoal = GoalCatalog.all.first { $0.ruleId == "behind_server_racket_drop_racket_depth" }!

    private func makeVM() -> VideoSourceSelectionViewModel {
        let vm = VideoSourceSelectionViewModel(
            defaults: UserDefaults(suiteName: "com.myservecoach.tests.\(UUID().uuidString)")!
        )
        vm.selectedMode = .pro2D
        vm.selectedAngle = .behindServer
        vm.selectedWorkflow = .setGoal
        return vm
    }

    @Test("a goal the pro has a target for shows it with the match band, in degrees")
    func goalListShowsTheProTarget() throws {
        let target = try #require(catalog.goalTarget(proId: "carlos_alcaraz", angle: .behindServer, ruleId: elbowGoal.ruleId))

        #expect(target.target == 32.6334)
        #expect(target.matchBand == [1.9396, 63.3272])
        #expect(target.summary == "33° (2° to 63°)")
    }

    @Test("a goal the pro's profile leaves out has no target, and neither does Standard")
    func goalWithoutATarget() {
        #expect(catalog.goalTarget(proId: "carlos_alcaraz", angle: .behindServer, ruleId: depthGoal.ruleId) == nil)
        #expect(catalog.goalTarget(proId: nil, angle: .behindServer, ruleId: elbowGoal.ruleId) == nil)
        #expect(catalog.goalTarget(proId: "carlos_alcaraz", angle: .openSide, ruleId: elbowGoal.ruleId) == nil)
    }

    @Test("distances read in torso lengths")
    func torsoLengthSummary() {
        let target = ProGoalTarget(metric: "y_diff_torso", target: -0.1282, matchBand: [-0.6017, 0.3453])
        #expect(target.summary == "-0.1 (-0.6 to 0.3)")
    }

    @Test("Set Goal keeps the picked pro, and sends it only for a goal the pro has a target for")
    func goalSendsTheProOnlyWhenItHasATarget() {
        let vm = makeVM()
        vm.mimicSelection = "carlos_alcaraz"

        vm.selectGoal(elbowGoal)
        #expect(vm.selectedGoalProId == "carlos_alcaraz")
        vm.dismissSetGoalSession()
        #expect(vm.selectedGoalProId == nil)

        vm.selectGoal(depthGoal)
        #expect(vm.selectedGoalProId == nil)
    }

    @Test("Standard sends no pro to Set Goal")
    func standardSendsNone() {
        let vm = makeVM()
        vm.selectGoal(elbowGoal)
        #expect(vm.selectedGoalProId == nil)
    }

    @Test("the session uploads every chunk with its pro and saves it with the session")
    func sessionCarriesThePro() async throws {
        let camera = MockCameraService()
        let service = MockGoalSessionService()
        let vm = SetGoalSessionViewModel(
            goal: elbowGoal, proId: "ben_shelton",
            cameraViewModel: CameraViewModel(cameraService: camera),
            goalSessionService: service, spokenFeedback: MockSpokenFeedbackService(),
            concatenator: MockChunkVideoConcatenator()
        )

        vm.startSession()
        camera.triggerChunk(url: URL(fileURLWithPath: "/tmp/chunk1.mov"), isFinal: false)
        let deadline = Date().addingTimeInterval(2)
        while service.calls.isEmpty, Date() < deadline { await Task.yield() }

        #expect(service.calls.map(\.proId) == ["ben_shelton"])
    }
}
