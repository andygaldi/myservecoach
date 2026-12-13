import Foundation

struct GoalResult: Codable, Sendable {
    let passed: Bool
    let spokenCue: String
    /// The ServePhase (raw backend string) the goal's own rule targets — always populated by the
    /// backend, not always "contact". No default: this init exists only for test fixtures (the
    /// real network path decodes `GoalResult` directly), and a missing `phase` should be a
    /// compile error at the call site, not a silently-plausible fallback value.
    let phase: String
    /// The firing `Cue` on a miss (for the failing-joint highlight), `nil` on a pass.
    let cue: Cue?
    /// False when the goal could not be read on that attempt (its phase or the racket, ball or a
    /// joint was not seen). Such an attempt is not a pass; `spokenCue` says what was not seen.
    let measured: Bool

    init(passed: Bool, spokenCue: String, phase: String, cue: Cue? = nil, measured: Bool = true) {
        self.passed = passed
        self.spokenCue = spokenCue
        self.phase = phase
        self.cue = cue
        self.measured = measured
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        passed = try container.decode(Bool.self, forKey: .passed)
        spokenCue = try container.decode(String.self, forKey: .spokenCue)
        phase = try container.decode(String.self, forKey: .phase)
        cue = try container.decodeIfPresent(Cue.self, forKey: .cue)
        // A backend from before MYS-80 sends no `measured`; every result it sent was read.
        measured = try container.decodeIfPresent(Bool.self, forKey: .measured) ?? true
    }

    enum CodingKeys: String, CodingKey {
        case passed; case spokenCue = "spoken_cue"; case phase; case cue; case measured
    }
}

/// A confirmed serve's poses and body-placed events, from which the app cuts and keeps the replay
/// clip. Times are the session video's seconds.
nonisolated struct GoalReplayPayload: Decodable, Sendable {
    let events: [String: Double]
    let frames: [BackendFrame]

    init(events: [String: Double], frames: [BackendFrame]) {
        self.events = events
        self.frames = frames
    }

    enum CodingKeys: String, CodingKey { case events, frames }

    init(from decoder: any Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        events = try container.decode([String: Double?].self, forKey: .events).compactMapValues { $0 }
        frames = try container.decode([BackendFrame].self, forKey: .frames)
    }
}

struct GoalChunkResult: Decodable, Sendable {
    let segmentIndex: Int
    let goalResult: GoalResult
    let phaseFrame: GoalPhaseFrame?
    /// `nil` from a backend that predates the replay.
    let replay: GoalReplayPayload?
    /// The serve read against the picked pro, with the pro's moving skeleton for the replay;
    /// `nil` for Standard.
    let proComparison: ProComparison?

    init(
        segmentIndex: Int, goalResult: GoalResult, phaseFrame: GoalPhaseFrame? = nil, replay: GoalReplayPayload? = nil,
        proComparison: ProComparison? = nil
    ) {
        self.segmentIndex = segmentIndex
        self.goalResult = goalResult
        self.phaseFrame = phaseFrame
        self.replay = replay
        self.proComparison = proComparison
    }

    enum CodingKeys: String, CodingKey {
        case segmentIndex = "segment_index"
        case goalResult = "goal_result"
        case phaseFrame = "phase_frame"
        case replay
        case proComparison = "pro_comparison"
    }
}
