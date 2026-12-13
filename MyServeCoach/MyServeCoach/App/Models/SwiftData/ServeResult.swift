import Foundation
import SwiftData

@Model
final class ServeResult {
    var id: UUID = UUID()
    var serveIndex: Int = 0
    var summary: String?
    /// JSON-encoded `ProComparison` for this serve: opaque display payload like the keypoints on
    /// `PhaseFrameRecord`. `nil` for a Standard serve.
    var proComparisonJSON: Data?
    /// The kept replay clip's file name in `ReplayClipStore`, and the JSON-encoded `ServeReplay` (its
    /// events and poses). `nil` for a serve saved before the replay, or whose clip could not be cut.
    var replayClipName: String?
    var replayJSON: Data?
    @Relationship(deleteRule: .cascade) var cues: [CueRecord] = []
    @Relationship(deleteRule: .cascade) var phaseFrames: [PhaseFrameRecord] = []
    var session: ServeSession?

    init(serveIndex: Int, summary: String?) {
        self.serveIndex = serveIndex
        self.summary = summary
    }
}
