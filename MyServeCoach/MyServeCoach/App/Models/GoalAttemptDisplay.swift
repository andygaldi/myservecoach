import Foundation
import UIKit

struct GoalAttemptDisplay: Identifiable, Sendable {
    let id = UUID()
    let segmentIndex: Int
    let passed: Bool
    let spokenCue: String
    let phaseFrame: GoalPhaseFrame?
    let cue: Cue?
    let measured: Bool
    /// Extracted client-side from the assembled session video in `finalizeVideo()`, after the
    /// video exists — `nil` at construction time, populated in place once extraction finishes.
    var stillImage: UIImage?
    /// The serve's poses and events from the backend, kept until the clip is cut.
    let replayPayload: GoalReplayPayload?
    /// The pro the serve was read against, whose moving skeleton the replay plays beside the clip.
    let proComparison: ProComparison?
    /// The kept replay clip, set once it is cut from the assembled session video.
    var clip: ServeClip?

    init(
        segmentIndex: Int,
        passed: Bool,
        spokenCue: String,
        phaseFrame: GoalPhaseFrame? = nil,
        cue: Cue? = nil,
        measured: Bool = true,
        stillImage: UIImage? = nil,
        replayPayload: GoalReplayPayload? = nil,
        proComparison: ProComparison? = nil
    ) {
        self.replayPayload = replayPayload
        self.proComparison = proComparison
        self.segmentIndex = segmentIndex
        self.passed = passed
        self.spokenCue = spokenCue
        self.phaseFrame = phaseFrame
        self.cue = cue
        self.measured = measured
        self.stillImage = stillImage
    }
}
