import Foundation

/// One checkpoint of a serve read against the picked pro. Mirrors the backend's `ProCheckpoint`:
/// distances are in torso lengths and angles in degrees, as the rule scores them.
struct ProCheckpoint: Codable, Equatable, Sendable {
    let ruleId: String
    let phase: String
    let metric: String
    let measuredValue: Double
    let target: Double
    let matchBand: [Double]
    let closeBand: [Double]

    enum CodingKeys: String, CodingKey {
        case ruleId = "rule_id"
        case phase, metric, target
        case measuredValue = "measured_value"
        case matchBand = "match_band"
        case closeBand = "close_band"
    }
}

/// A serve's `pro_comparison` from `/v1/analyze`. Only the checkpoints are read here; the
/// backend's movement stretches belong to a later part.
struct ProComparison: Codable, Equatable, Sendable {
    let proId: String
    let name: String
    let checkpoints: [ProCheckpoint]

    enum CodingKeys: String, CodingKey {
        case proId = "pro_id"
        case name, checkpoints
    }
}

enum ProGrade: String, Sendable {
    case match, close, off

    var title: String { rawValue.capitalized }
}

enum ProDirection: String, Sendable {
    case below, within, above
}

/// One row of the results table: the session's median for a checkpoint against the pro.
struct ProCheckpointRow: Identifiable, Equatable, Sendable {
    let ruleId: String
    let phase: String
    let metric: String
    /// How many serves read this checkpoint.
    let servesRead: Int
    let median: Double
    let target: Double
    let matchBand: [Double]
    let closeBand: [Double]

    var id: String { ruleId }
    /// Median minus target, so a positive gap means the player's reading is higher.
    var gap: Double { median - target }

    /// Grades from the bands the backend returned, as the backend's own `grade` does: match inside
    /// the match band, close inside the close band, else off.
    var grade: ProGrade {
        if matchBand[0] <= median && median <= matchBand[1] { return .match }
        if closeBand[0] <= median && median <= closeBand[1] { return .close }
        return .off
    }

    /// Where the median sits against the match band.
    var direction: ProDirection {
        median < matchBand[0] ? .below : median > matchBand[1] ? .above : .within
    }

    var isDistance: Bool { metric.hasSuffix("_torso") }

    var label: String { Self.label(for: ruleId, phase: phase) }

    func formatted(_ value: Double) -> String {
        isDistance ? String(format: "%.2f torso", value) : String(format: "%.0f°", value)
    }

    var yourText: String { formatted(median) }
    var targetText: String { formatted(target) }

    /// The size of the gap and which way it points, for example "14° above".
    var gapText: String {
        let size = isDistance ? String(format: "%.2f torso", abs(gap)) : String(format: "%.0f°", abs(gap))
        let isZero = isDistance ? abs(gap) < 0.005 : abs(gap) < 0.5
        if isZero { return "on target" }
        return "\(size) \(gap > 0 ? "above" : "below")"
    }

    private static let labels: [String: String] = [
        "release_toss_arm_straight": "Toss arm straight",
        "release_toss_hand_eye_height": "Toss hand height",
        "trophy_toss_arm_straight": "Toss arm straight",
        "trophy_toss_arm_vertical": "Toss arm from vertical",
        "trophy_hitting_elbow_torso": "Hitting elbow from torso",
        "contact_shoulder_angle": "Shoulder tilt",
        "contact_left_hip_angle": "Hip extension",
    ]

    /// "Toss arm straight · Trophy pose". A rule id with no entry reads as its own words, so a
    /// checkpoint a later profile adds still shows rather than vanishing.
    static func label(for ruleId: String, phase: String) -> String {
        var key = ruleId
        for prefix in ["behind_server_", "open_side_"] where key.hasPrefix(prefix) {
            key.removeFirst(prefix.count)
        }
        let name = labels[key] ?? {
            let words = key.replacingOccurrences(of: "_", with: " ")
            return words.prefix(1).uppercased() + words.dropFirst()
        }()
        return "\(name) · \(AssessmentPhaseConstants.label(for: phase))"
    }
}

/// A session's comparison with its pro: one row per checkpoint, each the median over the
/// session's serves (grades read the median, never one serve).
struct ProSessionSummary: Equatable, Sendable {
    let proId: String
    let proName: String
    let rows: [ProCheckpointRow]

    var matchCount: Int { rows.filter { $0.grade == .match }.count }
    var headline: String { "Mimicking \(proName)" }
    var matchText: String {
        rows.isEmpty ? "No checkpoints could be read" : "\(matchCount) of \(rows.count) checkpoints match"
    }

    /// `nil` when no serve carries a comparison (Standard, or a backend that sent none).
    init?(comparisons: [ProComparison?]) {
        let present = comparisons.compactMap { $0 }
        guard let first = present.first else { return nil }
        proId = first.proId
        proName = first.name

        var order: [String] = []
        var values: [String: [Double]] = [:]
        var firstSeen: [String: ProCheckpoint] = [:]
        for checkpoint in present.flatMap(\.checkpoints) {
            if firstSeen[checkpoint.ruleId] == nil {
                firstSeen[checkpoint.ruleId] = checkpoint
                order.append(checkpoint.ruleId)
            }
            values[checkpoint.ruleId, default: []].append(checkpoint.measuredValue)
        }
        rows = order.compactMap { ruleId in
            guard let checkpoint = firstSeen[ruleId], let readings = values[ruleId],
                  checkpoint.matchBand.count == 2, checkpoint.closeBand.count == 2 else { return nil }
            return ProCheckpointRow(
                ruleId: ruleId, phase: checkpoint.phase, metric: checkpoint.metric,
                servesRead: readings.count, median: Self.median(readings), target: checkpoint.target,
                matchBand: checkpoint.matchBand, closeBand: checkpoint.closeBand
            )
        }
    }

    static func median(_ values: [Double]) -> Double {
        let sorted = values.sorted()
        let mid = sorted.count / 2
        return sorted.count % 2 == 1 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
    }
}
