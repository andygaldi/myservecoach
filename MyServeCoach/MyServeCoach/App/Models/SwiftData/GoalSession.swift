import Foundation
import SwiftData

@Model
final class GoalSession {
    var id: UUID = UUID()
    var date: Date = Date.now
    var goalRuleId: String = ""
    var goalDisplayName: String = ""
    var videoURL: URL?
    /// `RecordingAngle` raw value. Defaulted so sessions saved before P7e read as open side.
    var recordingAngle: String = RecordingAngle.openSide.rawValue
    /// `SwingKind` raw value. Defaulted so sessions saved before P7j read as on court.
    var swingKind: String = SwingKind.court.rawValue
    /// The pro the session was set toward, or `nil` for Standard. Nothing sets it yet: Set Goal
    /// toward a pro is P7i part 5.
    var proId: String?
    @Relationship(deleteRule: .cascade) var attempts: [GoalAttemptRecord] = []

    /// Every kept replay clip of the session, so deleting the session can delete the files too.
    var replayClipNames: [String] { attempts.compactMap(\.replayClipName) }

    init(
        goalRuleId: String, goalDisplayName: String, videoURL: URL?, recordingAngle: RecordingAngle = .openSide,
        swingKind: SwingKind = .court, proId: String? = nil
    ) {
        self.goalRuleId = goalRuleId
        self.goalDisplayName = goalDisplayName
        self.videoURL = videoURL
        self.recordingAngle = recordingAngle.rawValue
        self.swingKind = swingKind.rawValue
        self.proId = proId
    }
}
