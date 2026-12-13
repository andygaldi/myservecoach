import Foundation
import Observation
import SwiftData
import UIKit

struct AssessmentServeDisplay: Identifiable {
    let id = UUID()
    let serveIndex: Int
    let summary: String?
    let cues: [Cue]  // pre-sorted: major before minor, then Kovacs phase order
    /// Retained phase frames, in `AssessmentPhaseConstants.displayedPhases` order.
    let phaseFrames: [AssessmentPhaseFrame]
    /// The serve's kept replay clip, `nil` when none could be cut.
    let clip: ServeClip?
}

@MainActor
@Observable
final class AssessmentResultViewModel {
    let serves: [AssessmentServeDisplay]
    let inputType: String
    let recordingAngle: RecordingAngle
    let swingKind: SwingKind
    /// The pro picked for the session, `nil` for Standard.
    let proId: String?
    /// The session's checkpoint medians against the pro; `nil` for Standard.
    let proSummary: ProSessionSummary?
    private let videoURL: URL?
    private let comparisons: [ProComparison?]

    /// Cues grouped by rule across every serve — the screen's top-level "this keeps happening"
    /// read, above the per-serve detail.
    let aggregatedCues: [AssessmentAggregateRow]
    /// Per-serve sections, each pairing retained phase frames with the cues they produced.
    let sections: [AssessmentServeSectionDisplay]

    var totalMajorCount: Int { serves.flatMap(\.cues).filter { $0.severity == "major" }.count }
    var totalMinorCount: Int { serves.flatMap(\.cues).filter { $0.severity == "minor" }.count }

    init(
        results: [AssessmentServeResult], inputType: String, videoURL: URL?, recordingAngle: RecordingAngle = .openSide,
        swingKind: SwingKind = .court, proId: String? = nil, proCatalog: ProCatalog = .bundled
    ) {
        self.proId = proId
        self.comparisons = results.map(\.coaching.proComparison)
        self.proSummary = ProSessionSummary(comparisons: results.map(\.coaching.proComparison))
        let proSkeletons = proCatalog.skeletons(proId: proId, angle: recordingAngle)
        self.inputType = inputType
        self.recordingAngle = recordingAngle
        self.swingKind = swingKind
        self.videoURL = videoURL
        self.serves = results.map { result in
            AssessmentServeDisplay(
                serveIndex: result.serveIndex,
                summary: result.coaching.summary,
                cues: result.coaching.cues.withoutHiddenCues().sortedByCoachingPriority(),
                phaseFrames: result.phaseFrames,
                clip: result.clip
            )
        }

        let cueDisplaysPerServe = serves.map { serve in
            serve.cues.enumerated().map { index, cue in
                AssessmentCueDisplay(
                    // A rule can fire more than once within a serve, so the serve index and the
                    // cue's position both go into the id to keep `ForEach` rows distinct.
                    id: "\(serve.serveIndex)-\(index)-\(cue.ruleId)",
                    message: cue.message,
                    severity: cue.severity,
                    phase: cue.phase,
                    deviationCaption: CueDeviationFormatter.caption(for: cue),
                    cue: cue
                )
            }
        }

        self.aggregatedCues = AssessmentDisplayBuilder.aggregate(cuesPerServe: cueDisplaysPerServe, swingKind: swingKind)
        self.sections = zip(zip(serves, cueDisplaysPerServe), results.map(\.coaching.proComparison)).map { pair, comparison in
            let (serve, cueDisplays) = pair
            return AssessmentDisplayBuilder.section(
                serveIndex: serve.serveIndex,
                summary: serve.summary,
                cueDisplays: cueDisplays,
                decodedFrames: serve.phaseFrames.compactMap { phaseFrame in
                    guard let image = UIImage(data: phaseFrame.imageData) else { return nil }
                    return DecodedPhaseFrame(
                        phaseKey: phaseFrame.phase,
                        image: image,
                        frame: phaseFrame.frame,
                        detections: phaseFrame.detections
                    )
                },
                swingKind: swingKind,
                proSkeletons: proSkeletons,
                replay: serve.clip.map {
                    ReplayContent(
                        title: "\(swingKind.capitalizedNoun) \(serve.serveIndex + 1)", clipName: $0.clipName,
                        replay: $0.replay, pro: ReplayPro(comparison: comparison)
                    )
                }
            )
        }
    }

    func persist(to context: ModelContext) {
        let encoder = JSONEncoder()
        let session = ServeSession(
            inputType: inputType, videoURL: videoURL, mode: "pro2d", recordingAngle: recordingAngle, swingKind: swingKind,
            proId: proId
        )
        for (serve, comparison) in zip(serves, comparisons) {
            let result = ServeResult(serveIndex: serve.serveIndex, summary: serve.summary)
            result.proComparisonJSON = comparison.flatMap { try? encoder.encode($0) }
            result.cues = serve.cues.map {
                CueRecord(
                    ruleId: $0.ruleId,
                    phase: $0.phase,
                    message: $0.message,
                    severity: $0.severity,
                    metric: $0.metric,
                    joints: $0.joints,
                    measuredValue: $0.measuredValue,
                    comparison: $0.comparison,
                    threshold: $0.threshold,
                    thresholdMin: $0.thresholdMin,
                    thresholdMax: $0.thresholdMax
                )
            }
            result.phaseFrames = serve.phaseFrames.compactMap { phaseFrame in
                // An unencodable frame costs its overlay, not the whole session — persist the
                // cues and the remaining frames regardless.
                guard let keypointsJSON = try? encoder.encode(phaseFrame.frame),
                      let detectionsJSON = try? encoder.encode(phaseFrame.detections) else {
                    print("[AssessmentResult] could not encode phase frame \(phaseFrame.phase)")
                    return nil
                }
                return PhaseFrameRecord(
                    phaseKey: phaseFrame.phase,
                    frameTimestamp: phaseFrame.timestamp,
                    frameImageData: phaseFrame.imageData,
                    keypointsJSON: keypointsJSON,
                    detectionsJSON: detectionsJSON
                )
            }
            if let clip = serve.clip {
                result.replayClipName = clip.clipName
                result.replayJSON = try? encoder.encode(clip.replay)
            }
            session.results.append(result)
        }
        context.insert(session)
    }
}
