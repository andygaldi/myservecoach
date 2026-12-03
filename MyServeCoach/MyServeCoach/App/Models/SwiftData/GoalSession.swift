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
    @Relationship(deleteRule: .cascade) var attempts: [GoalAttemptRecord] = []

    init(goalRuleId: String, goalDisplayName: String, videoURL: URL?, recordingAngle: RecordingAngle = .openSide) {
        self.goalRuleId = goalRuleId
        self.goalDisplayName = goalDisplayName
        self.videoURL = videoURL
        self.recordingAngle = recordingAngle.rawValue
    }
}
