import Foundation
import Testing
@testable import MyServeCoach

/// On an iPhone with the default Auto-Lock, a Pro 2D import showed "Can't reach the analysis
/// server" while the server went on to finish the clip in about two minutes; with Auto-Lock set to
/// Never the same clip completed. The locked screen had dropped the request, so the screen stays on
/// for the whole Pro wait and Auto-Lock comes back when it ends.
@Suite("Pro 2D screen kept on")
@MainActor
struct ProScreenAwakeTests {

    @Test("the screen stays on while the analysis runs, and Auto-Lock is back after the results")
    func screenStaysOnDuringAnalysis() async {
        let screen = ScreenAwakeRecorder()
        let analyzer = AwakeProbingProAnalyzer(screen: screen)
        let vm = makeProVM(analyzer: analyzer, reencoder: StubReencoder(), screen: screen)

        await vm.runPipeline(on: makeClipURL())

        #expect(await analyzer.screenWasOn == true)
        #expect(vm.navigateToAssessmentResults == true)
        #expect(screen.calls == [true, false])
    }

    @Test(
        "Auto-Lock is back after a failed analysis",
        arguments: [ProFailure.noServes, .connectionLost, .reencodeFailed]
    )
    func autoLockIsBackAfterFailure(_ failure: ProFailure) async {
        let screen = ScreenAwakeRecorder()
        let vm = makeProVM(
            analyzer: AwakeProbingProAnalyzer(screen: screen, error: failure.analysisError),
            reencoder: StubReencoder(error: failure.reencodeError),
            screen: screen
        )

        await vm.runPipeline(on: makeClipURL())

        #expect(vm.errorMessage != nil)
        #expect(screen.calls == [true, false])
    }
}

enum ProFailure: CustomTestStringConvertible, Sendable {
    case noServes, connectionLost, reencodeFailed

    var analysisError: Error? {
        switch self {
        case .noServes: ProServeAnalysisError.noSegmentsDetected
        case .connectionLost: URLError(.networkConnectionLost)
        case .reencodeFailed: nil
        }
    }

    var reencodeError: Error? { self == .reencodeFailed ? URLError(.cannotWriteToFile) : nil }

    var testDescription: String {
        switch self {
        case .noServes: "no serves found"
        case .connectionLost: "connection lost"
        case .reencodeFailed: "re-encode failed"
        }
    }
}

@MainActor
private func makeProVM(
    analyzer: any ProServeAnalyzing, reencoder: any VideoReencoding, screen: ScreenAwakeRecorder
) -> VideoSourceSelectionViewModel {
    let vm = VideoSourceSelectionViewModel(
        proPipeline: analyzer,
        reencoder: reencoder,
        defaults: UserDefaults(suiteName: "com.myservecoach.tests.\(UUID().uuidString)")!,
        screenAwake: screen
    )
    vm.selectedMode = .pro2D
    return vm
}

private func makeClipURL() -> URL {
    FileManager.default.temporaryDirectory.appendingPathComponent("awake-\(UUID().uuidString).mov")
}

@MainActor
private final class ScreenAwakeRecorder: ScreenAwakeKeeping {
    private(set) var calls: [Bool] = []
    var isAwake: Bool { calls.last ?? false }
    func keepAwake(_ awake: Bool) { calls.append(awake) }
}

/// Reads whether the screen is held on at the moment the analysis runs, which is when the request
/// to the server is open.
private actor AwakeProbingProAnalyzer: ProServeAnalyzing {
    let screen: ScreenAwakeRecorder
    let error: Error?
    private(set) var screenWasOn: Bool?

    init(screen: ScreenAwakeRecorder, error: Error? = nil) {
        self.screen = screen
        self.error = error
    }

    func analyze(
        videoURL: URL, angle: RecordingAngle, swing: SwingKind, proId: String?
    ) async throws -> [AssessmentServeResult] {
        screenWasOn = await screen.isAwake
        if let error { throw error }
        return [AssessmentServeResult(serveIndex: 0, coaching: CoachingResult(cues: [], summary: nil))]
    }
}

private struct StubReencoder: VideoReencoding {
    var error: Error?

    func reencode(sourceURL: URL) async throws -> URL {
        if let error { throw error }
        return sourceURL
    }
}
