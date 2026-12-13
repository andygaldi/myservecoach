import AVFoundation
import Foundation
import Observation
import SwiftUI   // required: PhotosPickerItem lives in _PhotosUI_SwiftUI overlay on iOS 26+
import PhotosUI

// PhotosPickerItem is kept in @State in VideoSourceSelectionView to avoid
// @Observable macro generating a synthetic file that can't resolve PhotosUI types.

@MainActor
@Observable
final class VideoSourceSelectionViewModel {
    var navigateToRecord = false
    var showPhotoPicker = false
    var photoPermissionDenied = false
    var isProcessing = false
    var errorMessage: String?
    var noPoseDetected = false
    var navigateToPhaseReview = false
    var phaseReviewViewModel: PhaseReviewViewModel?
    var navigateToAssessmentResults = false
    private(set) var assessmentResults: [AssessmentServeResult]?
    private(set) var pendingInputType: String = "imported"
    private(set) var pendingAngle: RecordingAngle = .openSide
    private(set) var pendingSwing: SwingKind = .court
    private(set) var pendingProId: String?

    // Not persisted (unlike selectedMode) — resets to Assessment each visit. Only read when
    // selectedMode == .pro2D.
    var selectedWorkflow: ProWorkflow = .assessment
    var navigateToGoalSelection = false
    private(set) var selectedGoal: GoalDefinition?
    private(set) var selectedGoalProId: String?
    var navigateToSetGoalSession = false

    // Not @AppStorage: @Observable classes don't mix cleanly with that property wrapper.
    // UserDefaults-backed directly instead; persists the last-selected mode across sessions.
    // `defaults` is injectable (default `.standard`) so tests can use an isolated suite rather
    // than racing on the shared standard domain.
    //
    // `selectedMode` must be a plain stored property (not a hand-written computed get/set) so
    // the @Observable macro instruments its reads/writes with observation tracking — a fully
    // custom computed property is left untouched by the macro and is invisible to SwiftUI's
    // view-invalidation system on both reads and writes, which was the root cause of the
    // toggle-visibility staleness bug (see phases/2026-09-11-p7a-set-goal-ux-follow-ons/
    // validation.md Run Notes). UserDefaults sync happens only on write (and once at init to
    // restore the last-persisted value), not on every read.
    private static let modeDefaultsKey = "com.myservecoach.sessionMode"
    private var _selectedMode: SessionMode
    var selectedMode: SessionMode {
        get { _selectedMode }
        set {
            _selectedMode = newValue
            defaults.set(newValue.rawValue, forKey: Self.modeDefaultsKey)
        }
    }

    // Same UserDefaults-backed stored-property pattern as selectedMode, for the same reason.
    // Read for Pro 2D Assessment and Set Goal (which lists that angle's goals); Lite never sends a view.
    private static let angleDefaultsKey = "com.myservecoach.recordingAngle"
    private var _selectedAngle: RecordingAngle
    var selectedAngle: RecordingAngle {
        get { _selectedAngle }
        set {
            _selectedAngle = newValue
            defaults.set(newValue.rawValue, forKey: Self.angleDefaultsKey)
        }
    }

    // Not saved across launches, unlike mode and angle: the app opens on On court so a player back
    // on court after home practice does not score real serves as shadow swings (no toss checks).
    // Read for Pro 2D Assessment and Set Goal; Lite has no shadow swing.
    var selectedSwing: SwingKind = .court

    // Not saved, like the swing. A shadow swing with a racket in hand is what lets Set Goal offer
    // "Move like <pro>, trophy pose to contact": racket drop is not found without one (MYS-88).
    var swingWithRacket = false

    // Not saved across launches, like the swing: Standard is the default every time, so a pro is
    // only compared against when picked for this session. Assessment and Set Goal both read it.
    var selectedProId: String?
    let proCatalog: ProCatalog

    /// The pros the Mimic picker lists beside Standard: those with a profile for the camera angle.
    var availablePros: [ProProfile] { proCatalog.pros(for: selectedAngle) }

    /// What the Mimic picker shows selected: the pick, or Standard when the angle has no profile
    /// for it. Reading this never changes the stored pick, so returning to the angle restores it.
    var mimicSelection: String? {
        get { availablePros.first { $0.id == selectedProId }?.id }
        set { selectedProId = newValue }
    }

    /// What the picker says under a pick whose profile starts at the toss release and comes from a
    /// published dataset: where the comparison starts, and who measured it. `nil` for Standard and
    /// for a pro measured from court-level footage.
    var mimicCredit: String? {
        guard let credit = availablePros.first(where: { $0.id == mimicSelection })?.credit else { return nil }
        return "Compared from the toss release on. Data: \(credit)."
    }

    /// The pro this session compares against, or `nil` for Standard. A pick that the current
    /// camera angle has no profile for counts as Standard rather than being sent and refused.
    var activeProId: String? {
        guard selectedMode == .pro2D else { return nil }
        return availablePros.first { $0.id == selectedProId }?.id
    }

    /// The picked pro when its profile has a target for `goal`; Set Goal sends the pro to the
    /// backend only then, so a goal the pro leaves out is scored and spoken as Standard.
    func goalProId(for goal: GoalDefinition) -> String? {
        // A "Move like" goal only exists for the pro it was listed under.
        if goal.isMovement { return activeProId }
        return proCatalog.goalTarget(proId: activeProId, angle: goal.angle, ruleId: goal.ruleId) == nil ? nil : activeProId
    }

    private let exporter = LibraryVideoExporter()
    private let coordinator: PipelineCoordinator
    private let proPipeline: any ProServeAnalyzing
    private let reencoder: any VideoReencoding
    private(set) var pendingVideoURL: URL?

    @ObservationIgnored
    private let permissionChecker: any PermissionChecking
    @ObservationIgnored
    private let defaults: UserDefaults
    @ObservationIgnored
    private let screenAwake: any ScreenAwakeKeeping

    init(
        coordinator: PipelineCoordinator = PipelineCoordinator(),
        proPipeline: any ProServeAnalyzing = ProServeAnalysisPipeline(),
        reencoder: any VideoReencoding = VideoReencoder(),
        permissionChecker: any PermissionChecking = PhotoLibraryPermissionChecker(),
        defaults: UserDefaults = .standard,
        proCatalog: ProCatalog = .bundled,
        screenAwake: any ScreenAwakeKeeping = IdleTimerScreenAwake()
    ) {
        self.proCatalog = proCatalog
        self.screenAwake = screenAwake
        self.coordinator = coordinator
        self.proPipeline = proPipeline
        self.reencoder = reencoder
        self.permissionChecker = permissionChecker
        self.defaults = defaults
        self._selectedMode = SessionMode(rawValue: defaults.string(forKey: Self.modeDefaultsKey) ?? "") ?? .lite
        self._selectedAngle = RecordingAngle(persisted: defaults.string(forKey: Self.angleDefaultsKey) ?? "")
    }

    func handleLibraryButtonTap() async {
        errorMessage = nil
        let granted = await permissionChecker.checkPermission()
        photoPermissionDenied = !granted
        if granted { showPhotoPicker = true }
    }

    func handlePickerSelection(_ item: PhotosPickerItem?) {
        guard let item else { return }
        errorMessage = nil
        isProcessing = true
        Task { @MainActor [weak self] in
            guard let self else { return }
            await self.handleExport { try await self.exporter.export(item) }
        }
    }

    // Internal so tests can exercise the export→pipeline path without a real PhotosPickerItem.
    @MainActor
    func handleExport(_ action: @escaping () async throws -> URL) async {
        do {
            let url = try await action()
            await runPipeline(on: url)
        } catch {
            errorMessage = "Could not analyze video. Try again."
            print("[VideoSourceSelection] Export error: \(error)")
            isProcessing = false
        }
    }

    // Internal so tests can exercise the pipeline path directly.
    @MainActor
    func runPipeline(on url: URL, inputType: String = "imported") async {
        switch selectedMode {
        case .lite:
            await runLitePipeline(on: url, inputType: inputType)
        case .pro2D:
            await runProPipeline(on: url, inputType: inputType)
        }
    }

    // Renamed verbatim from the original single-mode runPipeline(on:inputType:) body — no
    // logic changes, so the Lite path stays byte-for-byte identical once selected.
    @MainActor
    private func runLitePipeline(on url: URL, inputType: String = "imported") async {
        errorMessage = nil
        noPoseDetected = false
        // Release any temp file left over from a previous incomplete session.
        if let old = pendingVideoURL {
            try? FileManager.default.removeItem(at: old)
            pendingVideoURL = nil
        }
        do {
            let segments = try await coordinator.run(videoURL: url)
            if segments.isEmpty {
                noPoseDetected = true
                errorMessage = "No serves detected. Try a different clip."
                try? FileManager.default.removeItem(at: url)
            } else {
                let guessedFrames = PhaseGuesser().guess(frames: segments[0])
                let asset = AVURLAsset(url: url)
                pendingVideoURL = url
                phaseReviewViewModel = PhaseReviewViewModel(guessedFrames: guessedFrames, videoAsset: asset, inputType: inputType)
                navigateToPhaseReview = true
            }
        } catch {
            errorMessage = "Could not analyze video. Try again."
            try? FileManager.default.removeItem(at: url)
            print("[VideoSourceSelection] Pipeline error: \(error)")
        }
        isProcessing = false
    }

    @MainActor
    private func runProPipeline(on url: URL, inputType: String = "imported") async {
        // Auto-Lock suspends the app, which drops its open request to the server while the server
        // still works on the clip, often for minutes. The screen stays on until the analysis ends.
        screenAwake.keepAwake(true)
        defer { screenAwake.keepAwake(false) }
        errorMessage = nil
        if let old = pendingVideoURL {
            try? FileManager.default.removeItem(at: old)
            pendingVideoURL = nil
        }

        // Photos-library imports bypass CameraService's live-capture 720x1280@30fps lock (the
        // resolution/fps segment_serves is validated against) — LibraryVideoExporter.copyToTemp
        // is a byte copy, not a re-encode. Recorded clips already arrive correctly locked, so
        // they skip this step entirely.
        var analysisURL = url
        if inputType == "imported" {
            do {
                let reencoded = try await reencoder.reencode(sourceURL: url)
                try? FileManager.default.removeItem(at: url)
                analysisURL = reencoded
            } catch {
                errorMessage = "Could not process imported video. Try again."
                try? FileManager.default.removeItem(at: url)
                isProcessing = false
                print("[VideoSourceSelection] Re-encode error: \(error)")
                return
            }
        }

        do {
            let angle = selectedAngle
            let swing = selectedSwing
            let proId = activeProId
            let results = try await proPipeline.analyze(videoURL: analysisURL, angle: angle, swing: swing, proId: proId)
            pendingVideoURL = analysisURL
            pendingAngle = angle
            pendingSwing = swing
            pendingProId = proId
            pendingInputType = inputType
            assessmentResults = results
            navigateToAssessmentResults = true
        } catch ProServeAnalysisError.noSegmentsDetected {
            errorMessage = "No \(selectedSwing.noun)s detected in this clip. Try a different clip."
            try? FileManager.default.removeItem(at: analysisURL)
        } catch {
            errorMessage = BackendReachability.isUnreachable(error)
                ? BackendReachability.unreachableMessage
                : "Could not analyze video. Try again."
            try? FileManager.default.removeItem(at: analysisURL)
            print("[VideoSourceSelection] Pro pipeline error: \(error)")
        }
        isProcessing = false
    }

    func dismissPhaseReview() {
        navigateToPhaseReview = false
        phaseReviewViewModel = nil
        if let url = pendingVideoURL {
            try? FileManager.default.removeItem(at: url)
            pendingVideoURL = nil
        }
    }

    func dismissAssessmentResults() {
        navigateToAssessmentResults = false
        assessmentResults = nil
        if let url = pendingVideoURL {
            try? FileManager.default.removeItem(at: url)
            pendingVideoURL = nil
        }
    }

    /// The "Move like <pro>" goals the goal list adds under the angle's own goals: none for Standard.
    var movementGoals: [GoalDefinition] {
        proCatalog.movementGoals(proId: activeProId, angle: selectedAngle, swing: selectedSwing, racket: swingWithRacket)
    }

    /// Whether the racket choice shows: only a shadow swing's Set Goal reads it.
    var asksAboutRacket: Bool {
        selectedMode == .pro2D && selectedWorkflow == .setGoal && selectedSwing == .shadow
    }

    func selectGoal(_ goal: GoalDefinition) {
        selectedGoal = goal
        selectedGoalProId = goalProId(for: goal)
        navigateToGoalSelection = false
        navigateToSetGoalSession = true
    }

    func dismissSetGoalSession() {
        navigateToSetGoalSession = false
        selectedGoal = nil
        selectedGoalProId = nil
    }

}
