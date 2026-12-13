import Foundation
import SwiftData

@Model
final class GoalAttemptRecord {
    var id: UUID = UUID()
    var segmentIndex: Int = 0
    var passed: Bool = false
    var spokenCue: String = ""
    /// False when the goal could not be read on that attempt (MYS-80). Defaulted so attempts saved
    /// before it existed read as measured.
    var measured: Bool = true
    var timestamp: Date = Date.now
    /// The kept replay clip's file name in `ReplayClipStore` and the JSON-encoded `ServeReplay`;
    /// `nil` for an attempt saved before the replay, or whose clip could not be cut.
    var replayClipName: String?
    var replayJSON: Data?
    /// The JSON-encoded `ProComparison` the serve was read against, which the replay needs for the
    /// pro's moving skeleton; `nil` for Standard and for attempts saved before it was kept.
    var proComparisonJSON: Data?
    var session: GoalSession?
    @Relationship(deleteRule: .cascade) var phaseFrame: GoalPhaseFrameRecord?

    init(segmentIndex: Int, passed: Bool, spokenCue: String, measured: Bool = true) {
        self.segmentIndex = segmentIndex
        self.passed = passed
        self.spokenCue = spokenCue
        self.measured = measured
    }
}
