import Foundation
import SwiftData
import Testing
@testable import MyServeCoach

@Suite("Set Goal from behind the server")
@MainActor
struct SetGoalBehindServerTests {

    @Test("a behind-server goal uploads with the behind-server angle and saves it on the session")
    func behindServerGoalSendsAndSavesItsAngle() async throws {
        let mockCamera = MockCameraService()
        let goalService = MockGoalSessionService()
        let behindGoal = GoalCatalog.goals(for: .behindServer).first { $0.ruleId == "behind_server_racket_drop_ball_left_right" }!
        goalService.handler = { _, _, _, _ in
            [GoalChunkResult(segmentIndex: 0, goalResult: GoalResult(passed: false, spokenCue: "Toss the ball a bit more to your left.", phase: "racket_drop"))]
        }
        let vm = SetGoalSessionViewModel(
            goal: behindGoal,
            cameraViewModel: CameraViewModel(cameraService: mockCamera),
            goalSessionService: goalService,
            spokenFeedback: MockSpokenFeedbackService(),
            concatenator: MockChunkVideoConcatenator()
        )

        vm.startSession()
        mockCamera.triggerChunk(url: URL(fileURLWithPath: "/tmp/chunk1.mov"), isFinal: false)
        let deadline = Date().addingTimeInterval(2)
        while vm.attempts.isEmpty, Date() < deadline { await Task.yield() }
        #expect(goalService.calls.first?.angle == .behindServer)

        let schema = Schema([GoalSession.self, GoalAttemptRecord.self])
        let container = try ModelContainer(for: schema, configurations: [ModelConfiguration(schema: schema, isStoredInMemoryOnly: true)])
        let context = ModelContext(container)
        vm.persist(to: context)
        let saved = try context.fetch(FetchDescriptor<GoalSession>())
        #expect(saved.first?.recordingAngle == "behind_server")
    }
}
