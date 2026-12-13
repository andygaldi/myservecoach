import Foundation
import SwiftData

@Model
final class ServeSession {
    var id: UUID = UUID()
    var date: Date = Date.now
    var inputType: String = ""
    var videoURL: URL?
    var mode: String = "lite"
    /// `RecordingAngle` raw value. Defaulted so sessions saved before P7b read as open side.
    var recordingAngle: String = RecordingAngle.openSide.rawValue
    /// `SwingKind` raw value. Defaulted so sessions saved before P7j read as on court.
    var swingKind: String = SwingKind.court.rawValue
    @Relationship(deleteRule: .cascade) var phases: [PhaseRecord] = []
    @Relationship(deleteRule: .cascade) var results: [ServeResult] = []

    init(
        inputType: String, videoURL: URL?, mode: String = "lite", recordingAngle: RecordingAngle = .openSide,
        swingKind: SwingKind = .court
    ) {
        self.inputType = inputType
        self.videoURL = videoURL
        self.mode = mode
        self.recordingAngle = recordingAngle.rawValue
        self.swingKind = swingKind.rawValue
    }
}
