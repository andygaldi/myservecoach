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
    @Relationship(deleteRule: .cascade) var cues: [CueRecord] = []
    @Relationship(deleteRule: .cascade) var phaseFrames: [PhaseFrameRecord] = []
    var session: ServeSession?

    init(serveIndex: Int, summary: String?) {
        self.serveIndex = serveIndex
        self.summary = summary
    }
}
