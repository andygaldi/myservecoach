import Foundation
import Testing
@testable import MyServeCoach

/// P7i part 6c (Set Goal: move like a pro). Intent: the approved plan — a target per stretch with a
/// pro picked ("Move like Alcaraz, start to trophy pose"); start to trophy pose runs in a shadow
/// swing, trophy pose to contact is offered in one only with a racket (Linear MYS-88); the session
/// ends on the replay beside the pro. The pass and the spoken cue are the backend's
/// (`backend/tests/test_move_like_goal.py`).
///
/// Stretches are the shipped profiles', read from the bundled file.
@Suite("Move like a pro")
@MainActor
struct MoveLikeGoalTests {
    private let catalog = ProCatalog.bundled

    private func names(_ goals: [GoalDefinition]) -> [String] { goals.map(\.displayName) }

    private func makeVM() -> VideoSourceSelectionViewModel {
        let vm = VideoSourceSelectionViewModel(
            defaults: UserDefaults(suiteName: "com.myservecoach.tests.\(UUID().uuidString)")!
        )
        vm.selectedMode = .pro2D
        vm.selectedAngle = .behindServer
        vm.selectedWorkflow = .setGoal
        return vm
    }

    private func frame(_ time: Double) -> BackendFrame {
        BackendFrame(timestamp: time, keypoints: ["nose": BackendKeypoint(x: 0.5, y: 0.8, confidence: 0.9)])
    }

    private func comparison(movement: Bool = true) -> ProComparison {
        ProComparison(
            proId: "carlos_alcaraz", name: "Carlos Alcaraz", checkpoints: [],
            movement: movement ? ProMovement(
                events: ["release": 10, "contact": 11.5],
                stretches: [ProMovementStretch(
                    stretch: "start_to_trophy_pose", startEvent: "start", endEvent: "trophy_pose",
                    skeleton: ["nose": [[0, 0], [1, 2]]]
                )],
                proEvents: ["release": 0, "trophy_pose": 0.5, "contact": 0.8]
            ) : nil
        )
    }

    // MARK: - The goal list

    @Test("a court-level pro offers a goal per stretch, named after the pro and the stretch")
    func courtLevelProOffersBothStretches() {
        let goals = catalog.movementGoals(proId: "carlos_alcaraz", angle: .behindServer, swing: .court, racket: false)

        #expect(names(goals) == ["Move like Alcaraz, start to trophy pose", "Move like Alcaraz, trophy pose to contact"])
        #expect(goals.map(\.ruleId) == ["move_like_start_to_trophy_pose", "move_like_trophy_pose_to_contact"])
        #expect(goals.allSatisfy { $0.angle == .behindServer && !$0.readsBall && $0.isMovement })
    }

    @Test("a US Open pro starts at the toss release, so it has no start stretch")
    func datasetProOffersReleaseToTrophyPose() throws {
        let dataset = try #require(catalog.pros.first { $0.credit != nil })

        let goals = catalog.movementGoals(proId: dataset.id, angle: .behindServer, swing: .court, racket: false)

        #expect(names(goals).map { $0.components(separatedBy: ", ")[1] } == ["toss release to trophy pose", "trophy pose to contact"])
        #expect(goals.map(\.ruleId).first == "move_like_release_to_trophy_pose")
    }

    @Test("a shadow swing offers trophy pose to contact only with a racket in hand")
    func shadowSwingNeedsARacketToReachContact() {
        let without = catalog.movementGoals(proId: "ben_shelton", angle: .behindServer, swing: .shadow, racket: false)
        let with = catalog.movementGoals(proId: "ben_shelton", angle: .behindServer, swing: .shadow, racket: true)

        #expect(names(without) == ["Move like Shelton, start to trophy pose"])
        #expect(names(with) == ["Move like Shelton, start to trophy pose", "Move like Shelton, trophy pose to contact"])
    }

    @Test("Standard, and an angle the pro has no profile for, offer none")
    func noMovementGoalsWithoutAProfile() {
        #expect(catalog.movementGoals(proId: nil, angle: .behindServer, swing: .court, racket: true).isEmpty)
        #expect(catalog.movementGoals(proId: "carlos_alcaraz", angle: .openSide, swing: .court, racket: true).isEmpty)
    }

    @Test("the setup lists them for the picked pro, and sends the pro with a movement goal")
    func setupListsAndSendsThePro() throws {
        let vm = makeVM()
        #expect(vm.movementGoals.isEmpty)

        vm.mimicSelection = "carlos_alcaraz"
        let goal = try #require(vm.movementGoals.first)
        vm.selectGoal(goal)

        #expect(vm.selectedGoalProId == "carlos_alcaraz")
    }

    @Test("the racket choice shows for a shadow swing's Set Goal only, and widens the list")
    func racketChoiceShowsForShadowSetGoal() {
        let vm = makeVM()
        vm.mimicSelection = "carlos_alcaraz"
        #expect(!vm.asksAboutRacket)

        vm.selectedSwing = .shadow
        #expect(vm.asksAboutRacket)
        #expect(vm.movementGoals.count == 1)
        vm.swingWithRacket = true
        #expect(vm.movementGoals.count == 2)

        vm.selectedWorkflow = .assessment
        #expect(!vm.asksAboutRacket)
    }

    // MARK: - The session

    private func session(
        goal: GoalDefinition, racket: Bool, chunks: [GoalChunkResult], service: MockGoalSessionService = MockGoalSessionService()
    ) async throws -> (SetGoalSessionViewModel, MockGoalSessionService) {
        let camera = MockCameraService()
        service.handler = { _, _, _, _ in chunks }
        let vm = SetGoalSessionViewModel(
            goal: goal, swing: .shadow, proId: "carlos_alcaraz", racket: racket,
            cameraViewModel: CameraViewModel(cameraService: camera),
            goalSessionService: service, spokenFeedback: MockSpokenFeedbackService(),
            concatenator: MockChunkVideoConcatenator(), imageProvider: MockPhaseFrameImageProvider(),
            clipExporter: MockReplayClipExporter()
        )
        vm.startSession()
        vm.stopSession()
        camera.triggerChunk(url: URL(fileURLWithPath: "/tmp/chunk1.mov"), isFinal: true)
        for _ in 0..<200 where vm.isFinalizing { try await Task.sleep(for: .milliseconds(10)) }
        return (vm, service)
    }

    private func chunk(_ index: Int, withComparison: Bool = true) -> GoalChunkResult {
        GoalChunkResult(
            segmentIndex: index,
            goalResult: GoalResult(passed: false, spokenCue: "Knees bend later than Alcaraz", phase: "trophy_pose"),
            replay: GoalReplayPayload(events: ["release": 10, "contact": 11.5], frames: stride(from: 8.5, through: 13.0, by: 0.1).map { frame($0) }),
            proComparison: withComparison ? comparison() : nil
        )
    }

    private let movementGoal = GoalDefinition.moveLike(proName: "Carlos Alcaraz", stretch: .startToTrophyPose, angle: .behindServer)

    @Test("the session tells the backend whether a racket is in hand")
    func sessionSendsTheRacket() async throws {
        let (_, withRacket) = try await session(goal: movementGoal, racket: true, chunks: [])
        let (_, withoutRacket) = try await session(goal: movementGoal, racket: false, chunks: [])

        #expect(withRacket.calls.map(\.racket) == [true])
        #expect(withoutRacket.calls.map(\.racket) == [false])
    }

    @Test("a movement session ends on the replay of its last swing, beside the pro")
    func movementSessionEndsOnTheReplay() async throws {
        let (vm, _) = try await session(goal: movementGoal, racket: false, chunks: [chunk(0), chunk(1)])

        let replay = try #require(vm.closingReplay())

        #expect(replay.title == "Swing 2")
        #expect(replay.pro?.name == "Carlos Alcaraz")
    }

    @Test("an ordinary goal does not open the replay on its own")
    func ordinaryGoalEndsOnTheSummary() async throws {
        let (vm, _) = try await session(goal: GoalCatalog.all[2], racket: false, chunks: [chunk(0)])

        #expect(vm.replay(for: vm.attempts[0]) != nil)
        #expect(vm.closingReplay() == nil)
    }

    @Test("a swing with no kept clip has no replay to end on")
    func noClipNoReplay() async throws {
        let bare = GoalChunkResult(
            segmentIndex: 0, goalResult: GoalResult(passed: true, spokenCue: "ok", phase: "trophy_pose")
        )
        let (vm, _) = try await session(goal: movementGoal, racket: false, chunks: [bare])

        #expect(vm.closingReplay() == nil)
    }

    @Test("a Set Goal chunk result decodes the pro comparison the replay plays beside")
    func chunkResultDecodesTheComparison() throws {
        let json = """
        {"segment_index": 0, "goal_result": {"passed": false, "spoken_cue": "Knees bend later than Alcaraz", "phase": "trophy_pose"},
         "pro_comparison": {"pro_id": "carlos_alcaraz", "name": "Carlos Alcaraz", "checkpoints": [],
           "movement": {"events": {"release": 10.0}, "pro_events": {"release": 0.0},
             "stretches": [{"stretch": "start_to_trophy_pose", "start_event": "start", "end_event": "trophy_pose",
                            "skeleton": {"nose": [[0.0, 1.0]]}}]}}}
        """

        let result = try JSONDecoder().decode(GoalChunkResult.self, from: Data(json.utf8))

        #expect(result.proComparison?.name == "Carlos Alcaraz")
        #expect(result.proComparison?.movement?.stretches.count == 1)
    }

    @Test("a saved attempt replays beside the pro it was read against")
    func savedAttemptKeepsThePro() throws {
        let record = GoalAttemptRecord(segmentIndex: 0, passed: false, spokenCue: "x")
        record.replayClipName = "kept.mp4"
        record.replayJSON = try JSONEncoder().encode(ServeReplay(clipStart: 9, clipEnd: 12, events: ["release": 10], frames: [frame(9)]))
        record.proComparisonJSON = try JSONEncoder().encode(comparison())
        // The clip file must exist for the replay to be offered.
        let store = ReplayClipStore.shared
        let url = store.url(for: "kept.mp4")
        try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        try Data([0]).write(to: url)
        defer { store.remove(["kept.mp4"]) }

        let display = PersistedGoalAttemptDisplay(record, swingKind: .shadow)

        #expect(display.replay?.pro?.name == "Carlos Alcaraz")
    }
}
