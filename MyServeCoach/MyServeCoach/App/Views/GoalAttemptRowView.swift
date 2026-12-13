import SwiftUI

/// One attempt's pass/fail + spoken cue, shared by the live session summary
/// (`SetGoalRecordingView`) and the saved-session replay (`GoalSessionHistoryDetailView`).
struct GoalAttemptRowView: View {
    let segmentIndex: Int
    let passed: Bool
    let spokenCue: String
    /// False when the goal could not be read on this attempt: neither a pass nor a miss.
    var measured: Bool = true
    var swingKind: SwingKind = .court
    /// `nil` when no still was extracted/persisted for this attempt — the overlay is skipped
    /// rather than shown broken.
    var stillImage: UIImage? = nil
    var poseFrame: BackendFrame? = nil
    var detections: [BackendDetection] = []
    /// The failing-joint highlight, `nil` on a pass (skeleton draws alone).
    var highlightedCue: Cue? = nil
    /// The kept clip to replay; `nil` when none was kept.
    var replay: ReplayContent? = nil

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if let stillImage {
                PhaseFrameOverlayView(
                    image: stillImage, frame: poseFrame, detections: detections, highlightedCue: highlightedCue
                )
            }
            HStack {
                Image(systemName: statusSymbol)
                    .foregroundStyle(statusColor)
                VStack(alignment: .leading) {
                    Text("\(swingKind.capitalizedNoun) \(segmentIndex + 1)")
                        .font(.displayHeadline)
                        .foregroundStyle(Theme.text)
                    Text(spokenCue)
                        .font(.caption)
                        .foregroundStyle(Theme.secondaryText)
                }
            }
            if let replay {
                ReplayButton(content: replay)
            }
        }
    }

    private var statusSymbol: String {
        if !measured { return "questionmark.circle.fill" }
        return passed ? "checkmark.circle.fill" : "xmark.circle.fill"
    }

    private var statusColor: Color {
        if !measured { return Theme.secondaryText }
        return passed ? Theme.good : Theme.major
    }
}
