import Foundation
import SwiftData
import Testing
@testable import MyServeCoach

/// P7j shadow-swing mode. Source: the captain's ask for a shadow-swing mode for Assessment and
/// Set Goal that drops ball rules and ball-set phases (release) and keeps trophy pose, racket drop
/// and contact feedback; the post-P7h review left the open side with no racket drop check. The
/// unmeasured-goal display is MYS-80, folded into this phase by the shadow-swing plan.
@Suite("Shadow swing")
@MainActor
struct ShadowSwingTests {

    @Test("a shadow swing lists only goals that read no ball: five from the open side, three from behind")
    func shadowGoalListPerAngle() {
        #expect(GoalCatalog.goals(for: .openSide, swing: .shadow).map(\.ruleId) == [
            "trophy_hitting_elbow_shoulder_line",
            "trophy_toss_arm_straight",
            "trophy_toss_arm_vertical",
            "contact_shoulders_stacked",
            "chest_to_the_sky",
        ])
        #expect(GoalCatalog.goals(for: .behindServer, swing: .shadow).map(\.ruleId) == [
            "behind_server_trophy_hitting_elbow_torso",
            "behind_server_racket_drop_racket_depth",
            "behind_server_contact_shoulder_angle",
        ])
        #expect(GoalCatalog.goals(for: .openSide, swing: .court).count == 9)
        #expect(GoalCatalog.goals(for: .behindServer, swing: .court).count == 5)
    }

    @Test("a session's swing kind round-trips, and sessions saved without one read as on court")
    func swingKindRoundTrips() throws {
        let schema = Schema([
            ServeSession.self, PhaseRecord.self, ServeResult.self, CueRecord.self, PhaseFrameRecord.self,
            GoalSession.self, GoalAttemptRecord.self, GoalPhaseFrameRecord.self,
        ])
        let container = try ModelContainer(for: schema, configurations: [ModelConfiguration(schema: schema, isStoredInMemoryOnly: true)])
        let context = ModelContext(container)
        context.insert(ServeSession(inputType: "recorded", videoURL: nil, mode: "pro2d", swingKind: .shadow))
        context.insert(ServeSession(inputType: "recorded", videoURL: nil, mode: "pro2d"))
        context.insert(GoalSession(goalRuleId: "trophy_toss_arm_straight", goalDisplayName: "g", videoURL: nil, swingKind: .shadow))
        try context.save()

        #expect(try context.fetch(FetchDescriptor<ServeSession>()).map(\.swingKind).sorted() == ["court", "shadow"])
        #expect(try context.fetch(FetchDescriptor<GoalSession>()).map(\.swingKind) == ["shadow"])
        #expect(SwingKind(persisted: "") == .court)
        #expect(SwingKind(persisted: "shadow") == .shadow)
    }

    @Test("the chosen swing kind reaches the Pro pipeline and is kept for results; the next launch starts on On court (captain's review answer)")
    func chosenSwingReachesPipelineAndResetsAtLaunch() async {
        let defaults = UserDefaults(suiteName: "com.myservecoach.tests.\(UUID().uuidString)")!
        let proMock = ShadowMockProServeAnalyzing()
        func make() -> VideoSourceSelectionViewModel {
            VideoSourceSelectionViewModel(proPipeline: proMock, reencoder: PassthroughReencoder(), defaults: defaults)
        }
        let vm = make()
        #expect(vm.selectedSwing == .court)
        vm.selectedMode = .pro2D
        vm.selectedSwing = .shadow

        await vm.runPipeline(on: FileManager.default.temporaryDirectory.appendingPathComponent("s-\(UUID().uuidString).mov"))

        #expect(await proMock.receivedSwing == .shadow)
        #expect(vm.pendingSwing == .shadow)
        #expect(make().selectedSwing == .court)
    }

    @Test("the coaching request and every goal chunk carry the swing kind")
    func requestsCarrySwing() async throws {
        let baseURL = StubURLProtocol.uniqueBaseURL()
        StubURLProtocol.setStub(.init(statusCode: 200, data: Data(#"{ "cues": [], "summary": null }"#.utf8)), for: baseURL)
        let coaching = LiveCoachingService(baseURL: baseURL, session: StubURLProtocol.makeSession())
        _ = try await coaching.analyze(
            frames: [BackendFrame(timestamp: 0.1, keypoints: [:])], detections: nil, sessionId: nil, angle: .openSide, swing: .shadow
        )
        let body = try #require(StubURLProtocol.lastBody(for: baseURL))
        let json = try #require(try JSONSerialization.jsonObject(with: body) as? [String: Any])
        #expect(json["swing"] as? String == "shadow")

        let goalURL = StubURLProtocol.uniqueBaseURL()
        StubURLProtocol.setStub(.init(statusCode: 200, data: Data(#"{ "results": [] }"#.utf8)), for: goalURL)
        let goals = LiveGoalSessionService(baseURL: goalURL, session: StubURLProtocol.makeSession())
        let clip = FileManager.default.temporaryDirectory.appendingPathComponent("chunk-\(UUID().uuidString).mov")
        try Data("dummy video bytes".utf8).write(to: clip)
        defer { try? FileManager.default.removeItem(at: clip) }
        _ = try await goals.uploadChunk(
            fileURL: clip, sessionId: "s", goalRuleId: "behind_server_racket_drop_racket_depth",
            angle: .behindServer, swing: .shadow, proId: nil, racket: false, isFinal: true
        )
        let requestURL = try #require(StubURLProtocol.lastURL(for: goalURL))
        let items = try #require(URLComponents(url: requestURL, resolvingAgainstBaseURL: false)?.queryItems)
        #expect(items.contains(URLQueryItem(name: "swing", value: "shadow")))
    }

    @Test("a Set Goal shadow session sends the swing kind and saves it, with an unreadable attempt kept as not measured")
    func setGoalShadowSessionSendsAndSaves() async throws {
        let mockCamera = MockCameraService()
        let goalService = MockGoalSessionService()
        let goal = GoalCatalog.goals(for: .behindServer, swing: .shadow).first { $0.ruleId == "behind_server_racket_drop_racket_depth" }!
        goalService.handler = { _, _, _, _ in
            [GoalChunkResult(segmentIndex: 0, goalResult: GoalResult(
                passed: false, spokenCue: "Couldn't see your racket at racket drop — keep it in view.",
                phase: "racket_drop", measured: false
            ))]
        }
        let vm = SetGoalSessionViewModel(
            goal: goal,
            swing: .shadow,
            cameraViewModel: CameraViewModel(cameraService: mockCamera),
            goalSessionService: goalService,
            spokenFeedback: MockSpokenFeedbackService(),
            concatenator: MockChunkVideoConcatenator()
        )

        vm.startSession()
        mockCamera.triggerChunk(url: URL(fileURLWithPath: "/tmp/chunk1.mov"), isFinal: false)
        let deadline = Date().addingTimeInterval(2)
        while vm.attempts.isEmpty, Date() < deadline { await Task.yield() }
        #expect(goalService.calls.first?.swing == .shadow)
        #expect(vm.passCount == 0)

        let schema = Schema([GoalSession.self, GoalAttemptRecord.self])
        let container = try ModelContainer(for: schema, configurations: [ModelConfiguration(schema: schema, isStoredInMemoryOnly: true)])
        let context = ModelContext(container)
        vm.persist(to: context)
        let saved = try #require(try context.fetch(FetchDescriptor<GoalSession>()).first)
        #expect(saved.swingKind == "shadow")
        #expect(saved.attempts.map(\.measured) == [false])
    }

    @Test("a goal result without the measured field reads as measured; an explicit false is kept")
    func goalResultMeasuredDecoding() throws {
        let old = try JSONDecoder().decode(
            GoalResult.self, from: Data(#"{ "passed": true, "spoken_cue": "Nice serve — goal met!", "phase": "contact" }"#.utf8)
        )
        let unread = try JSONDecoder().decode(
            GoalResult.self,
            from: Data(#"{ "passed": false, "spoken_cue": "Couldn't see the ball — keep it in view.", "phase": "racket_drop", "measured": false }"#.utf8)
        )
        #expect(old.measured == true)
        #expect(unread.measured == false)
    }

    @Test("results and history say swing and name the shadow swing beside the angle")
    func shadowWording() {
        let results = (0..<3).map { AssessmentServeResult(serveIndex: $0, coaching: CoachingResult(cues: [
            Cue(ruleId: "contact_shoulders_stacked", phase: "contact", message: "Tilt your trunk", severity: "minor"),
        ], summary: nil)) }
        let vm = AssessmentResultViewModel(results: results, inputType: "imported", videoURL: nil, swingKind: .shadow)
        #expect(vm.sections.map(\.title) == ["Swing 1", "Swing 2", "Swing 3"])
        #expect(vm.aggregatedCues.first?.subtitle == "3 of 3 swings · contact")

        let session = ServeSession(inputType: "imported", videoURL: nil, mode: "pro2d", recordingAngle: .behindServer, swingKind: .shadow)
        session.results = [ServeResult(serveIndex: 0, summary: nil), ServeResult(serveIndex: 1, summary: nil)]
        #expect(SessionHistoryRowView(session: session).proSubtitle == "Behind server · Shadow swing · 2 swings · 0 cues")
        #expect(AssessmentHistoryPresenter(session: session).sections.map(\.title) == ["Swing 1", "Swing 2"])

        let goalSession = GoalSession(
            goalRuleId: "trophy_toss_arm_straight", goalDisplayName: "g", videoURL: nil, swingKind: .shadow
        )
        #expect(GoalSessionHistoryRowView(session: goalSession).subtitle == "Open side · Shadow swing · 0/0 passed")
    }
}

private actor ShadowMockProServeAnalyzing: ProServeAnalyzing {
    private(set) var receivedSwing: SwingKind?

    func analyze(
        videoURL: URL, angle: RecordingAngle, swing: SwingKind, proId: String?
    ) async throws -> [AssessmentServeResult] {
        receivedSwing = swing
        return [AssessmentServeResult(serveIndex: 0, coaching: CoachingResult(cues: [], summary: nil))]
    }
}

private struct PassthroughReencoder: VideoReencoding {
    func reencode(sourceURL: URL) async throws -> URL { sourceURL }
}
