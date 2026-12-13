import SwiftUI

/// Shared assessment layout, used by both `AssessmentResultView` (live) and
/// `AssessmentHistoryDetailView` (replay) so the two can't drift apart.

struct AssessmentHeaderView: View {
    let serveCount: Int
    let majorCount: Int
    let minorCount: Int
    let angleTitle: String
    var swingKind: SwingKind = .court
    /// The pro the session was compared with, or `nil` for Standard.
    var proSummary: ProSessionSummary?

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text("Camera angle: \(swingKind.describing(angleTitle))")
                .font(.subheadline)
                .foregroundStyle(Theme.secondaryText)
            if let proSummary {
                Text(proSummary.headline)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(Theme.text)
                Text(proSummary.matchText)
                    .font(.subheadline)
                    .monospacedDigit()
                    .foregroundStyle(Theme.secondaryText)
            }
            Text("\(swingKind.counted(serveCount)) analyzed")
                .font(.displayTitle)
                .foregroundStyle(Theme.text)
            Text("\(majorCount) major · \(minorCount) minor")
                .font(.subheadline.weight(.semibold))
                .monospacedDigit()
                .scoreboard()
        }
    }
}

/// One row per checkpoint: the session's median, the pro's target, the gap and its grade.
struct AssessmentProSection: View {
    let summary: ProSessionSummary

    var body: some View {
        if !summary.rows.isEmpty {
            VStack(alignment: .leading, spacing: 10) {
                Text("Against \(summary.proName)")
                    .font(.displayHeadline)
                    .foregroundStyle(Theme.text)
                ForEach(summary.rows) { row in
                    VStack(alignment: .leading, spacing: 2) {
                        HStack(alignment: .firstTextBaseline) {
                            Text(row.label)
                                .font(.subheadline)
                            Spacer()
                            Text(row.grade.title)
                                .font(.subheadline.weight(.semibold))
                                .foregroundStyle(row.grade.color)
                        }
                        Text("You \(row.yourText) · \(summary.proName) \(row.targetText) · \(row.gapText)")
                            .font(.caption)
                            .monospacedDigit()
                            .foregroundStyle(Theme.secondaryText)
                    }
                    .accessibilityElement(children: .combine)
                }
                Text("Medians over the session's serves. Dashed skeleton: \(summary.proName), scaled to your torso.")
                    .font(.caption2)
                    .foregroundStyle(Theme.secondaryText)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding()
            .courtCard()
        }
    }
}

extension ProGrade {
    var color: Color {
        switch self {
        case .match: Theme.good
        case .close: Theme.minor
        case .off: Theme.major
        }
    }
}

struct AssessmentAggregateSection: View {
    let rows: [AssessmentAggregateRow]

    var body: some View {
        if !rows.isEmpty {
            VStack(alignment: .leading, spacing: 10) {
                Text("Most frequent")
                    .font(.displayHeadline)
                    .foregroundStyle(Theme.text)
                ForEach(rows) { row in
                    HStack(alignment: .top, spacing: 10) {
                        SeverityDot(severity: row.severity)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(row.message)
                                .font(.subheadline)
                            Text(row.subtitle)
                                .font(.caption)
                                .foregroundStyle(Theme.secondaryText)
                            if let drill = row.drill {
                                DrillLine(text: drill)
                            }
                        }
                    }
                    .accessibilityElement(children: .combine)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding()
            .courtCard()
        }
    }
}

struct AssessmentServeSectionView: View {
    let section: AssessmentServeSectionDisplay

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(section.title)
                .font(.displayHeadline)
                    .foregroundStyle(Theme.text)

            if section.hasNoCues, let summary = section.summary {
                Label(summary, systemImage: "checkmark.circle.fill")
                    .foregroundStyle(Theme.good)
                    .font(.subheadline)
            }

            if let replay = section.replay {
                ReplayButton(content: replay)
            }

            ForEach(section.phaseFrames) { phaseFrame in
                PhaseFrameBlockView(phaseFrame: phaseFrame)
            }

            ForEach(section.unpairedCues) { cue in
                CueRowView(cue: cue)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding()
        .courtCard()
    }
}

struct PhaseFrameBlockView: View {
    let phaseFrame: AssessmentPhaseFrameDisplay

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(phaseFrame.label)
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(Theme.secondaryText)

            PhaseFrameOverlayView(
                image: phaseFrame.image,
                frame: phaseFrame.frame,
                detections: phaseFrame.detections,
                highlightedCue: phaseFrame.highlightedCue,
                proSkeleton: phaseFrame.proSkeleton
            )
            .accessibilityLabel("\(phaseFrame.label) frame with pose overlay")

            ForEach(phaseFrame.cues) { cue in
                CueRowView(cue: cue)
            }
        }
    }
}

struct CueRowView: View {
    let cue: AssessmentCueDisplay

    var body: some View {
        HStack(alignment: .top, spacing: 10) {
            SeverityDot(severity: cue.severity)
            VStack(alignment: .leading, spacing: 2) {
                Text(cue.message)
                    .font(.subheadline)
                if let caption = cue.deviationCaption {
                    Text(caption)
                        .font(.caption)
                        .foregroundStyle(Theme.secondaryText)
                        .monospacedDigit()
                }
                if let drill = cue.drill {
                    DrillLine(text: drill)
                }
            }
        }
        .accessibilityElement(children: .combine)
    }
}

/// A drill under a cue: one line of secondary text, shared by results, history and Set Goal.
struct DrillLine: View {
    let text: String

    var body: some View {
        Label(text, systemImage: "figure.tennis")
            .font(.caption)
            .foregroundStyle(Theme.secondaryText)
            .labelStyle(.titleAndIcon)
    }
}

struct SeverityDot: View {
    let severity: String

    var body: some View {
        Circle()
            .fill(Color(severity: severity))
            .frame(width: 8, height: 8)
            .padding(.top, 6)
    }
}

extension Color {
    /// The single severity→colour mapping, shared by the cue rows and the overlay's highlight.
    /// Defined once because the two previously disagreed on the fallback for an unrecognized
    /// severity — harmless on today's data, exactly the kind of thing that drifts later.
    init(severity: String) {
        self = severity == "minor" ? Theme.minor : Theme.major
    }
}
