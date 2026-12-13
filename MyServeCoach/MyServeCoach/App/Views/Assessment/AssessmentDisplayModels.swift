import Foundation
import UIKit

/// Plain display values shared by the live results screen and history replay.
///
/// Both screens build these — one from a fresh `[AssessmentServeResult]`, the other from
/// SwiftData records — so the section views below can render either without knowing which.

struct AssessmentCueDisplay: Identifiable {
    let id: String
    let message: String
    let severity: String
    let phase: String
    /// "measured 62° · target ≤45°", or `nil` for a cue with no deviation detail.
    let deviationCaption: String?
    /// Carried so the overlay can draw the segment this cue measured.
    let cue: Cue

    /// The one-line drill for this cue's rule, `nil` when the rule has none.
    var drill: String? { DrillCatalog.bundled.drill(forRuleId: cue.ruleId)?.text }
}

struct AssessmentPhaseFrameDisplay: Identifiable {
    let id: String
    let phaseKey: String
    let image: UIImage
    /// `nil` when the persisted keypoints could not be decoded — the frame renders without a
    /// skeleton rather than vanishing.
    let frame: BackendFrame?
    let detections: [BackendDetection]
    /// Cues this phase produced, in priority order.
    let cues: [AssessmentCueDisplay]
    /// The picked pro's skeleton for this phase, placed over this frame; `nil` for Standard or
    /// when the frame's own shoulders and hips were not seen.
    var proSkeleton: [String: CGPoint]?

    var label: String { AssessmentPhaseConstants.label(for: phaseKey) }

    /// The most severe cue on this phase drives the highlight; `nil` leaves the skeleton alone.
    var highlightedCue: Cue? { cues.first?.cue }
}

struct AssessmentServeSectionDisplay: Identifiable {
    let id: Int
    let serveIndex: Int
    let summary: String?
    let phaseFrames: [AssessmentPhaseFrameDisplay]
    /// Cues whose phase has no retained frame — a phase outside the displayed four, or one whose
    /// image extraction failed. Shown as plain rows so no cue is ever silently dropped.
    let unpairedCues: [AssessmentCueDisplay]
    var swingKind: SwingKind = .court
    /// The kept clip to replay beside the pro; `nil` when the serve has none.
    var replay: ReplayContent?

    var title: String { "\(swingKind.capitalizedNoun) \(serveIndex + 1)" }
    var hasNoCues: Bool { phaseFrames.allSatisfy { $0.cues.isEmpty } && unpairedCues.isEmpty }
}

struct AssessmentAggregateRow: Identifiable {
    let id: String  // ruleId
    let message: String
    let severity: String
    let phase: String
    let flaggedServeCount: Int
    let totalServeCount: Int
    var swingKind: SwingKind = .court

    var isMajor: Bool { severity == "major" }
    var drill: String? { DrillCatalog.bundled.drill(forRuleId: id)?.text }
    var subtitle: String {
        "\(flaggedServeCount) of \(swingKind.counted(totalServeCount)) · \(AssessmentPhaseConstants.label(for: phase).lowercased())"
    }
}

/// A phase frame already decoded to an image, before its cues are attached.
struct DecodedPhaseFrame {
    let phaseKey: String
    let image: UIImage
    let frame: BackendFrame?
    let detections: [BackendDetection]
}

enum AssessmentDisplayBuilder {

    /// Builds one serve's section from its decoded frames, in the order given.
    ///
    /// Each cue joins the frame for its phase. A cue whose phase has no frame here goes to
    /// `unpairedCues` rather than being dropped, so losing an image never loses coaching.
    static func section(
        serveIndex: Int,
        summary: String?,
        cueDisplays: [AssessmentCueDisplay],
        decodedFrames: [DecodedPhaseFrame],
        swingKind: SwingKind = .court,
        proSkeletons: [String: [String: [Double]]]? = nil,
        replay: ReplayContent? = nil
    ) -> AssessmentServeSectionDisplay {
        let cuesByPhase = Dictionary(grouping: cueDisplays, by: \.phase)

        let frames = decodedFrames.map { decoded in
            AssessmentPhaseFrameDisplay(
                id: "\(serveIndex)-\(decoded.phaseKey)",
                phaseKey: decoded.phaseKey,
                image: decoded.image,
                frame: decoded.frame,
                detections: decoded.detections,
                cues: cuesByPhase[decoded.phaseKey] ?? [],
                proSkeleton: proSkeleton(for: decoded, in: proSkeletons)
            )
        }

        let shownPhases = Set(frames.map(\.phaseKey))
        return AssessmentServeSectionDisplay(
            id: serveIndex,
            serveIndex: serveIndex,
            summary: summary,
            phaseFrames: frames,
            unpairedCues: cueDisplays.filter { !shownPhases.contains($0.phase) },
            swingKind: swingKind,
            replay: replay
        )
    }

    private static func proSkeleton(
        for decoded: DecodedPhaseFrame, in proSkeletons: [String: [String: [Double]]]?
    ) -> [String: CGPoint]? {
        guard let joints = proSkeletons?[decoded.phaseKey], let frame = decoded.frame else { return nil }
        return ProSkeletonGeometry.joints(joints, pinnedTo: frame)
    }

    /// Groups cues by `ruleId` across serves.
    ///
    /// The count is of *serves flagged*, not cue occurrences — a rule that fires twice within one
    /// serve still counts that serve once, so "3 of 4 serves" always reads against the same
    /// denominator.
    static func aggregate(
        cuesPerServe: [[AssessmentCueDisplay]], swingKind: SwingKind = .court
    ) -> [AssessmentAggregateRow] {
        let totalServeCount = cuesPerServe.count
        var order: [String] = []
        var flaggedServes: [String: Int] = [:]
        var representative: [String: AssessmentCueDisplay] = [:]

        for serveCues in cuesPerServe {
            var seenThisServe: Set<String> = []
            for cue in serveCues {
                let ruleId = cue.cue.ruleId
                if representative[ruleId] == nil {
                    representative[ruleId] = cue
                    order.append(ruleId)
                }
                guard seenThisServe.insert(ruleId).inserted else { continue }
                flaggedServes[ruleId, default: 0] += 1
            }
        }

        let rows = order.compactMap { ruleId -> AssessmentAggregateRow? in
            guard let cue = representative[ruleId] else { return nil }
            return AssessmentAggregateRow(
                id: ruleId,
                message: cue.message,
                severity: cue.severity,
                phase: cue.phase,
                flaggedServeCount: flaggedServes[ruleId] ?? 0,
                totalServeCount: totalServeCount,
                swingKind: swingKind
            )
        }

        return rows.sorted { a, b in
            if a.isMajor != b.isMajor { return a.isMajor }
            if a.flaggedServeCount != b.flaggedServeCount { return a.flaggedServeCount > b.flaggedServeCount }
            return phaseRank(a.phase) < phaseRank(b.phase)
        }
    }

    private static func phaseRank(_ phase: String) -> Int {
        CueOrderingConstants.kovacsPhaseOrder.firstIndex(of: phase)
            ?? CueOrderingConstants.kovacsPhaseOrder.count
    }
}
