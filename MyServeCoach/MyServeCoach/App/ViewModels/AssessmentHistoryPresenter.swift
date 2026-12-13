import Foundation
import UIKit

/// Rebuilds the assessment display models from a persisted `ServeSession`, so history replay
/// renders through exactly the same subviews as the live results screen.
///
/// Lives outside the view because it decodes JSON and does the cross-serve grouping — neither
/// belongs in a SwiftUI body (CLAUDE.md: views stay thin), and both are worth testing directly.
@MainActor
struct AssessmentHistoryPresenter {
    let serveCount: Int
    let majorCount: Int
    let minorCount: Int
    let angleTitle: String
    let swingKind: SwingKind
    let aggregatedCues: [AssessmentAggregateRow]
    /// The saved comparison with the pro the session was run against; `nil` for Standard.
    let proSummary: ProSessionSummary?
    let sections: [AssessmentServeSectionDisplay]

    init(session: ServeSession, proCatalog: ProCatalog = .bundled) {
        let results = session.results.sorted { $0.serveIndex < $1.serveIndex }
        let allCues = results.flatMap { $0.cues.withoutHiddenCues() }

        serveCount = results.count
        angleTitle = RecordingAngle(persisted: session.recordingAngle).title
        let swingKind = SwingKind(persisted: session.swingKind)
        self.swingKind = swingKind
        majorCount = allCues.filter { $0.severity == "major" }.count
        minorCount = allCues.filter { $0.severity == "minor" }.count

        let cueDisplaysPerServe = results.map { result in
            result.cues.withoutHiddenCues().sortedByCoachingPriority().enumerated().map { index, record in
                AssessmentCueDisplay(
                    id: "\(result.serveIndex)-\(index)-\(record.ruleId)",
                    message: record.message,
                    severity: record.severity,
                    phase: record.phase,
                    deviationCaption: CueDeviationFormatter.caption(for: record),
                    cue: Cue(record)
                )
            }
        }

        let angle = RecordingAngle(persisted: session.recordingAngle)
        let decoder = JSONDecoder()
        proSummary = ProSessionSummary(comparisons: results.map { result in
            result.proComparisonJSON.flatMap { try? decoder.decode(ProComparison.self, from: $0) }
        })
        let proSkeletons = proCatalog.skeletons(proId: session.proId, angle: angle)

        aggregatedCues = AssessmentDisplayBuilder.aggregate(cuesPerServe: cueDisplaysPerServe, swingKind: swingKind)
        let comparisons = results.map { result in
            result.proComparisonJSON.flatMap { try? decoder.decode(ProComparison.self, from: $0) }
        }
        sections = zip(zip(results, cueDisplaysPerServe), comparisons).map { pair, comparison in
            let (result, cueDisplays) = pair
            return AssessmentDisplayBuilder.section(
                serveIndex: result.serveIndex,
                summary: result.summary,
                cueDisplays: cueDisplays,
                // No image means nothing to draw on; its cues fall through to `unpairedCues`
                // rather than disappearing.
                decodedFrames: result.phaseFrames
                    .sorted { Self.phaseRank($0.phaseKey) < Self.phaseRank($1.phaseKey) }
                    .compactMap { record in
                        guard let decoded = PhaseFrameDecoding.decode(
                            frameImageData: record.frameImageData,
                            keypointsJSON: record.keypointsJSON,
                            detectionsJSON: record.detectionsJSON
                        ) else { return nil }
                        return DecodedPhaseFrame(
                            phaseKey: record.phaseKey,
                            image: decoded.image,
                            frame: decoded.frame,
                            detections: decoded.detections
                        )
                    },
                swingKind: swingKind,
                proSkeletons: proSkeletons,
                replay: Self.replay(of: result, title: "\(swingKind.capitalizedNoun) \(result.serveIndex + 1)", comparison: comparison)
            )
        }
    }

    /// The saved clip as a replay, `nil` when the serve kept none or the file is gone.
    private static func replay(of result: ServeResult, title: String, comparison: ProComparison?) -> ReplayContent? {
        guard let name = result.replayClipName, ReplayClipStore.shared.exists(name),
              let data = result.replayJSON, let replay = try? JSONDecoder().decode(ServeReplay.self, from: data)
        else { return nil }
        return ReplayContent(title: title, clipName: name, replay: replay, pro: ReplayPro(comparison: comparison))
    }

    private static func phaseRank(_ phase: String) -> Int {
        AssessmentPhaseConstants.displayedPhases.firstIndex(of: phase)
            ?? AssessmentPhaseConstants.displayedPhases.count
    }
}

extension Cue {
    /// Rehydrates the network cue shape from its persisted record, so history feeds the overlay
    /// renderer and the deviation formatter the same type the live path does.
    init(_ record: CueRecord) {
        self.init(
            ruleId: record.ruleId,
            phase: record.phase,
            message: record.message,
            severity: record.severity,
            metric: record.metric,
            joints: record.joints,
            measuredValue: record.measuredValue,
            comparison: record.comparison,
            threshold: record.threshold,
            thresholdMin: record.thresholdMin,
            thresholdMax: record.thresholdMax
        )
    }
}
