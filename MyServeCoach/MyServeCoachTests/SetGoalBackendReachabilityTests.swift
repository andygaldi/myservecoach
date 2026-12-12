import Foundation
import Testing
@testable import MyServeCoach

@Suite("Set Goal backend reachability")
@MainActor
struct SetGoalBackendReachabilityTests {

    @Test("a chunk upload that cannot reach the backend names the cause and fix")
    func unreachableBackendNamesCauseAndFix() async {
        let mockCamera = MockCameraService()
        let goalService = MockGoalSessionService()
        goalService.handler = { _, _, _, _ in throw URLError(.timedOut) }
        let vm = SetGoalSessionViewModel(
            goal: GoalCatalog.all[0],
            cameraViewModel: CameraViewModel(cameraService: mockCamera),
            goalSessionService: goalService,
            spokenFeedback: MockSpokenFeedbackService(),
            concatenator: MockChunkVideoConcatenator()
        )

        vm.startSession()
        mockCamera.triggerChunk(url: URL(fileURLWithPath: "/tmp/chunk1.mov"), isFinal: false)
        let deadline = Date().addingTimeInterval(2)
        while vm.errorMessage == nil, Date() < deadline {
            await Task.yield()
        }

        #expect(vm.errorMessage == BackendReachability.unreachableMessage)
        #expect(vm.attempts.isEmpty)
    }
}
