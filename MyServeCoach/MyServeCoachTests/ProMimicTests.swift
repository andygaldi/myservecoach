import CoreGraphics
import Foundation
import SwiftData
import Testing
import UIKit
@testable import MyServeCoach

/// P7i part 4 (Mimic a Pro in the app). Intent: the task's words — a Mimic picker listing Standard
/// plus the pros with a profile for the angle; `proId` on `ServeSession` and `GoalSession`, nil by
/// default; the results header names the pro and counts matches; one row per checkpoint with the
/// session median, the pro's target, the gap with direction and the grade from the returned bands;
/// the pro's skeleton scaled to the player's torso and pinned at mid-hip; history shows the same.
///
/// Bands and targets are the shipped Alcaraz behind-server profile's (`backend/pros`); the
/// measured values stand in for three serves' readings.
@Suite("Mimic a Pro")
@MainActor
struct ProMimicTests {

    // MARK: - Fixtures

    private func checkpointJSON(
        _ rule: String, phase: String, metric: String, measured: Double, target: Double,
        match: [Double], close: [Double]
    ) -> String {
        """
        {"rule_id": "\(rule)", "phase": "\(phase)", "metric": "\(metric)", "measured_value": \(measured),
         "target": \(target), "match_band": \(match), "close_band": \(close),
         "grade": "match", "gap": 0, "direction": "within"}
        """
    }

    /// One serve's `pro_comparison` as the backend sends it, with `elbow` left out when nil.
    private func comparison(vertical: Double, hand: Double, elbow: Double?) throws -> ProComparison {
        var rows = [
            checkpointJSON(
                "behind_server_trophy_toss_arm_vertical", phase: "trophy_pose", metric: "angle_from_vertical",
                measured: vertical, target: 4.2364, match: [0.0, 12.5464], close: [0.0, 20.8564]
            ),
            checkpointJSON(
                "behind_server_release_toss_hand_eye_height", phase: "release", metric: "y_diff_torso",
                measured: hand, target: -0.1282, match: [-0.6017, 0.3453], close: [-1.0752, 0.8188]
            ),
        ]
        if let elbow {
            rows.append(checkpointJSON(
                "behind_server_trophy_hitting_elbow_torso", phase: "trophy_pose", metric: "angle",
                measured: elbow, target: 32.6334, match: [1.9396, 63.3272], close: [0.0, 94.0211]
            ))
        }
        let json = """
        {"pro_id": "carlos_alcaraz", "name": "Carlos Alcaraz", "checkpoints": [\(rows.joined(separator: ","))]}
        """
        return try JSONDecoder().decode(ProComparison.self, from: Data(json.utf8))
    }

    private func threeServes() throws -> [ProComparison?] {
        [
            try comparison(vertical: 40, hand: -0.20, elbow: 70),
            try comparison(vertical: 3, hand: 0.10, elbow: 75),
            try comparison(vertical: 5, hand: -0.15, elbow: nil),
        ]
    }

    /// Shoulders 0.2 above the hips, hips and shoulders centred at x 0.5, in a 9:16 portrait frame:
    /// a torso of 0.2 image heights.
    private func playerFrame(aspect: Double? = 0.5625) -> BackendFrame {
        BackendFrame(timestamp: 0.7, keypoints: [
            "left_shoulder": BackendKeypoint(x: 0.45, y: 0.6, confidence: 0.9),
            "right_shoulder": BackendKeypoint(x: 0.55, y: 0.6, confidence: 0.9),
            "left_hip": BackendKeypoint(x: 0.46, y: 0.4, confidence: 0.9),
            "right_hip": BackendKeypoint(x: 0.54, y: 0.4, confidence: 0.9),
        ], aspectRatio: aspect)
    }

    private let catalog = ProCatalog(pros: [
        ProProfile(id: "carlos_alcaraz", name: "Carlos Alcaraz", skeletons: [
            "behind_server": ["trophy_pose": ["pelvis": [0, 0], "nose": [0, 1.4], "left_wrist": [1, 0]]],
        ]),
    ])

    private func jpeg() -> Data {
        let format = UIGraphicsImageRendererFormat.default()
        format.scale = 1
        let image = UIGraphicsImageRenderer(size: CGSize(width: 20, height: 40), format: format).image { ctx in
            UIColor.systemTeal.setFill()
            ctx.fill(CGRect(x: 0, y: 0, width: 20, height: 40))
        }
        return image.jpegData(compressionQuality: 0.7)!
    }

    private func makeContext() throws -> ModelContext {
        let schema = Schema([
            ServeSession.self, PhaseRecord.self, ServeResult.self, CueRecord.self, PhaseFrameRecord.self,
            GoalSession.self, GoalAttemptRecord.self, GoalPhaseFrameRecord.self,
        ])
        let container = try ModelContainer(
            for: schema, configurations: [ModelConfiguration(schema: schema, isStoredInMemoryOnly: true)]
        )
        return ModelContext(container)
    }

    private func results(proComparisons: [ProComparison?]) -> [AssessmentServeResult] {
        proComparisons.enumerated().map { index, proComparison in
            AssessmentServeResult(
                serveIndex: index,
                coaching: CoachingResult(cues: [], summary: nil, proComparison: proComparison),
                phaseFrames: [AssessmentPhaseFrame(
                    phase: "trophy_pose", timestamp: 0.7, imageData: jpeg(), frame: playerFrame(), detections: []
                )]
            )
        }
    }

    // MARK: - Picker's list

    @Test("the bundled catalog leads with Shelton and Alcaraz, then the US Open pros, behind the server only")
    func bundledCatalogListsProsByAngle() {
        let catalog = ProCatalog.bundled
        let behind = catalog.pros(for: .behindServer)
        #expect(behind.prefix(2).map(\.name) == ["Ben Shelton", "Carlos Alcaraz"])
        #expect(behind.prefix(2).allSatisfy { $0.credit == nil })
        #expect(behind.count > 2)
        #expect(behind.dropFirst(2).allSatisfy { $0.credit != nil })
        #expect(catalog.pros(for: .openSide).isEmpty)
    }

    @Test("a US Open pro's credit names the dataset, its authors and the licence")
    func datasetProsCarryTheirCredit() throws {
        let pro = try #require(ProCatalog.bundled.pros.first { $0.credit != nil })
        let credit = try #require(pro.credit)
        #expect(credit.contains("2024 US Open 3D serve dataset"))
        #expect(credit.contains("Wang et al., University of Virginia"))
        #expect(credit.contains("CC BY 4.0"))
    }

    @Test("the picker says where a dataset pro's comparison starts and credits its authors; Standard and court pros say nothing")
    func pickerCreditLine() throws {
        let vm = makeSelectionVM(RecordingProAnalyzer())
        #expect(vm.mimicCredit == nil)
        vm.mimicSelection = "carlos_alcaraz"
        #expect(vm.mimicCredit == nil)

        let dataset = try #require(ProCatalog.bundled.pros.first { $0.credit != nil })
        vm.mimicSelection = dataset.id
        let line = try #require(vm.mimicCredit)
        #expect(line.hasPrefix("Compared from the toss release on."))
        #expect(line.contains("Wang et al., University of Virginia"))

        vm.selectedAngle = .openSide
        #expect(vm.mimicCredit == nil)
    }

    @Test("every bundled pro carries a skeleton for each phase the results draw")
    func bundledSkeletonsCoverTheDisplayedPhases() throws {
        for pro in ProCatalog.bundled.pros(for: .behindServer) {
            for phase in AssessmentPhaseConstants.displayedPhases {
                let joints = try #require(pro.skeleton(phase: phase, angle: .behindServer), "\(pro.name) \(phase)")
                #expect(joints["left_shoulder"] != nil && joints["right_hip"] != nil)
            }
        }
    }

    // MARK: - Picker, and what reaches the pipeline

    private func makeSelectionVM(_ analyzer: RecordingProAnalyzer) -> VideoSourceSelectionViewModel {
        let vm = VideoSourceSelectionViewModel(
            proPipeline: analyzer, reencoder: NoReencoder(),
            defaults: UserDefaults(suiteName: "com.myservecoach.tests.\(UUID().uuidString)")!
        )
        vm.selectedMode = .pro2D
        vm.selectedAngle = .behindServer
        return vm
    }

    private func analyzeClip(with vm: VideoSourceSelectionViewModel) async {
        await vm.runPipeline(on: FileManager.default.temporaryDirectory.appendingPathComponent("\(UUID().uuidString).mov"))
    }

    @Test("Standard is the default: no pro is sent until one is picked")
    func standardIsTheDefaultMimic() async {
        let analyzer = RecordingProAnalyzer()
        let vm = makeSelectionVM(analyzer)
        await analyzeClip(with: vm)

        #expect(vm.selectedProId == nil)
        #expect(await analyzer.receivedProIds == [nil])
        #expect(vm.pendingProId == nil)
    }

    @Test("a picked pro reaches the Pro pipeline and is kept for the results screen")
    func pickedProReachesProPipeline() async {
        let analyzer = RecordingProAnalyzer()
        let vm = makeSelectionVM(analyzer)
        vm.mimicSelection = "carlos_alcaraz"
        await analyzeClip(with: vm)

        #expect(await analyzer.receivedProIds == ["carlos_alcaraz"])
        #expect(vm.pendingProId == "carlos_alcaraz")
    }

    @Test("the Mimic list is the pros with a profile for the angle, and a pick the angle lacks counts as Standard")
    func mimicListFollowsTheAngle() async {
        let analyzer = RecordingProAnalyzer()
        let vm = makeSelectionVM(analyzer)
        #expect(vm.availablePros.map(\.id) == ProCatalog.bundled.pros(for: .behindServer).map(\.id))
        #expect(vm.availablePros.prefix(2).map(\.id) == ["ben_shelton", "carlos_alcaraz"])
        vm.mimicSelection = "ben_shelton"

        vm.selectedAngle = .openSide
        #expect(vm.availablePros.isEmpty)
        #expect(vm.mimicSelection == nil)
        await analyzeClip(with: vm)
        #expect(await analyzer.receivedProIds == [nil])

        vm.selectedAngle = .behindServer
        #expect(vm.mimicSelection == "ben_shelton")
    }

    // MARK: - Wire format

    @Test("a response without pro_comparison decodes as Standard, and one with it keeps its checkpoints")
    func decodesWithAndWithoutProComparison() throws {
        let standard = try JSONDecoder().decode(CoachingResult.self, from: Data(#"{"cues": [], "summary": null}"#.utf8))
        #expect(standard.proComparison == nil)

        let withPro = try comparison(vertical: 18, hand: 0, elbow: 40)
        let result = try JSONDecoder().decode(
            CoachingResult.self,
            from: Data(#"{"cues": [], "summary": null, "pro_comparison": \#(String(decoding: try JSONEncoder().encode(withPro), as: UTF8.self))}"#.utf8)
        )
        #expect(result.proComparison?.name == "Carlos Alcaraz")
        #expect(result.proComparison?.checkpoints.count == 3)
    }

    // MARK: - Rows and header

    @Test("rows hold the session median, the pro's target, the gap with direction and the grade from the bands")
    func rowsGradeTheSessionMedian() throws {
        let summary = try #require(ProSessionSummary(comparisons: try threeServes()))
        let rows = Dictionary(uniqueKeysWithValues: summary.rows.map { ($0.ruleId, $0) })

        // Medians of [40, 3, 5], not the mean 16: inside the match band.
        let vertical = try #require(rows["behind_server_trophy_toss_arm_vertical"])
        #expect(vertical.median == 5)
        #expect(vertical.target == 4.2364)
        #expect(vertical.grade == .match)
        #expect(vertical.direction == .within)
        #expect(vertical.yourText == "5°" && vertical.targetText == "4°")
        #expect(vertical.gapText == "1° above")

        // Median of [-0.20, 0.10, -0.15] is -0.15, a hair under the target: still a match.
        let hand = try #require(rows["behind_server_release_toss_hand_eye_height"])
        #expect(hand.grade == .match)
        #expect(hand.gapText == "0.02 torso below")
        #expect(hand.yourText == "-0.15 torso")

        // Two serves read the elbow: the median of [70, 75] is 72.5, past the match band's 63.3
        // and inside the close band's 94.0.
        let elbow = try #require(rows["behind_server_trophy_hitting_elbow_torso"])
        #expect(elbow.servesRead == 2)
        #expect(elbow.median == 72.5)
        #expect(elbow.grade == .close)
        #expect(elbow.direction == .above)
        #expect(elbow.gapText == "40° above")
    }

    @Test("a reading beyond the close band grades off, below the band reads as below")
    func gradesOffBeyondTheCloseBand() throws {
        let summary = try #require(ProSessionSummary(comparisons: [try comparison(vertical: 31, hand: -1.5, elbow: 40)]))
        let hand = try #require(summary.rows.first { $0.ruleId.hasSuffix("hand_eye_height") })
        #expect(hand.grade == .off)
        #expect(hand.direction == .below)
        let vertical = try #require(summary.rows.first { $0.ruleId.hasSuffix("arm_vertical") })
        #expect(vertical.grade == .off)
        #expect(vertical.direction == .above)
    }

    @Test("the header names the pro and counts the checkpoints that match")
    func headerNamesProAndCountsMatches() throws {
        let summary = try #require(ProSessionSummary(comparisons: try threeServes()))
        #expect(summary.headline == "Mimicking Carlos Alcaraz")
        #expect(summary.matchText == "2 of 3 checkpoints match")
    }

    @Test("Standard serves carry no comparison, so there is no summary")
    func standardHasNoSummary() {
        #expect(ProSessionSummary(comparisons: [nil, nil]) == nil)
    }

    @Test("a row labels its checkpoint and phase, and an unknown rule id still reads as words")
    func rowLabels() {
        #expect(ProCheckpointRow.label(for: "behind_server_trophy_toss_arm_vertical", phase: "trophy_pose")
            == "Toss arm from vertical · Trophy pose")
        #expect(ProCheckpointRow.label(for: "behind_server_contact_new_thing", phase: "contact")
            == "Contact new thing · Contact")
    }

    // MARK: - Dashed skeleton

    @Test("the pro's skeleton is scaled to the player's torso and pinned at the player's mid-hip")
    func skeletonScaledAndPinned() throws {
        let pro = try #require(catalog.pro(id: "carlos_alcaraz")?.skeleton(phase: "trophy_pose", angle: .behindServer))
        let placed = try #require(ProSkeletonGeometry.joints(pro, pinnedTo: playerFrame(aspect: 0.5)))

        // Mid-hip is (0.5, 0.4) and the torso is 0.2 image heights. Keypoints are Float, so the
        // positions agree to about 1e-7, not exactly.
        let tolerance = 1e-6
        let pelvis = try #require(placed["pelvis"])
        #expect(abs(pelvis.x - 0.5) < tolerance && abs(pelvis.y - 0.4) < tolerance)
        let nose = try #require(placed["nose"])
        #expect(abs(nose.x - 0.5) < tolerance && abs(nose.y - (0.4 + 1.4 * 0.2)) < tolerance)
        // One torso to the side is 0.2 image heights, which is 0.2 / aspect of the width.
        let wrist = try #require(placed["left_wrist"])
        #expect(abs(wrist.x - (0.5 + 0.2 / 0.5)) < tolerance && abs(wrist.y - 0.4) < tolerance)
    }

    @Test("a player whose shoulders or hips were not seen gets no pro skeleton")
    func skeletonNeedsThePlayersTorso() {
        let frame = BackendFrame(timestamp: 0, keypoints: [
            "left_shoulder": BackendKeypoint(x: 0.45, y: 0.6, confidence: 0.9),
        ], aspectRatio: 0.5625)
        #expect(ProSkeletonGeometry.joints(["nose": [0, 1.4]], pinnedTo: frame) == nil)
    }

    // MARK: - Live results, persistence and history

    @Test("the results model shows the pro's summary and draws its skeleton on the phase frame")
    func liveResultsCarryProSummaryAndSkeleton() throws {
        let vm = AssessmentResultViewModel(
            results: results(proComparisons: try threeServes()), inputType: "recorded", videoURL: nil,
            recordingAngle: .behindServer, proId: "carlos_alcaraz", proCatalog: catalog
        )
        #expect(vm.proSummary?.matchText == "2 of 3 checkpoints match")
        let frame = try #require(vm.sections.first?.phaseFrames.first)
        #expect(frame.proSkeleton?["nose"] != nil)
    }

    @Test("Standard results have no summary and no skeleton")
    func standardResultsHaveNeither() {
        let vm = AssessmentResultViewModel(
            results: results(proComparisons: [nil]), inputType: "recorded", videoURL: nil,
            recordingAngle: .behindServer
        )
        #expect(vm.proSummary == nil)
        #expect(vm.sections.first?.phaseFrames.first?.proSkeleton == nil)
    }

    @Test("history shows the same rows and skeleton as the live results")
    func historyReplaysTheSameComparison() throws {
        let context = try makeContext()
        let live = AssessmentResultViewModel(
            results: results(proComparisons: try threeServes()), inputType: "recorded", videoURL: nil,
            recordingAngle: .behindServer, proId: "carlos_alcaraz", proCatalog: catalog
        )
        live.persist(to: context)
        try context.save()

        let session = try #require(try context.fetch(FetchDescriptor<ServeSession>()).first)
        #expect(session.proId == "carlos_alcaraz")
        let presenter = AssessmentHistoryPresenter(session: session, proCatalog: catalog)

        #expect(presenter.proSummary == live.proSummary)
        let replayed = try #require(presenter.sections.first?.phaseFrames.first?.proSkeleton)
        let original = try #require(live.sections.first?.phaseFrames.first?.proSkeleton)
        #expect(replayed == original)
    }

    @Test("a Standard session saves no pro and its history shows none")
    func standardSessionSavesNoPro() throws {
        let context = try makeContext()
        let live = AssessmentResultViewModel(
            results: results(proComparisons: [nil]), inputType: "recorded", videoURL: nil,
            recordingAngle: .behindServer
        )
        live.persist(to: context)
        try context.save()

        let session = try #require(try context.fetch(FetchDescriptor<ServeSession>()).first)
        #expect(session.proId == nil)
        #expect(session.results.allSatisfy { $0.proComparisonJSON == nil })
        #expect(AssessmentHistoryPresenter(session: session, proCatalog: catalog).proSummary == nil)
    }

    @Test("sessions are Standard by default: no pro on a serve session or a goal session")
    func proIdDefaultsToNil() {
        #expect(ServeSession(inputType: "recorded", videoURL: nil).proId == nil)
        #expect(GoalSession(goalRuleId: "r", goalDisplayName: "g", videoURL: nil).proId == nil)
    }

    @Test("a goal session keeps the pro it was given")
    func goalSessionKeepsProId() {
        #expect(GoalSession(goalRuleId: "r", goalDisplayName: "g", videoURL: nil, proId: "ben_shelton").proId == "ben_shelton")
    }
}

private actor RecordingProAnalyzer: ProServeAnalyzing {
    private(set) var receivedProIds: [String?] = []

    func analyze(
        videoURL: URL, angle: RecordingAngle, swing: SwingKind, proId: String?
    ) async throws -> [AssessmentServeResult] {
        receivedProIds.append(proId)
        return [AssessmentServeResult(serveIndex: 0, coaching: CoachingResult(cues: [], summary: nil))]
    }
}

private struct NoReencoder: VideoReencoding {
    func reencode(sourceURL: URL) async throws -> URL { sourceURL }
}
