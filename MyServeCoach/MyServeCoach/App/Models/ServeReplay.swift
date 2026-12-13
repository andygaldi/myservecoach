import Foundation

/// What a serve's replay needs besides the clip file: where the body placed the serve's events and
/// the poses inside the clip, all in the seconds of the session video the clip was cut from.
nonisolated struct ServeReplay: Codable, Sendable {
    /// Where the kept clip begins and ends in the session video.
    var clipStart: Double
    var clipEnd: Double
    /// `start`, `release`, `trophy_pose`, `racket_drop` and `contact`; one the body gave no time
    /// for is left out.
    var events: [String: Double]
    /// The serve's poses between `clipStart` and `clipEnd`.
    var frames: [BackendFrame]
}

/// The stretch of a serve the replay keeps: from a second before the toss is released to 0.3 s
/// after contact, about 1.5 MB at 720p.
nonisolated enum ReplayWindow {
    static let leadSeconds = 1.0
    static let tailSeconds = 0.3

    /// The seconds to keep, inside the serve's own frames. A serve whose release or contact was not
    /// placed keeps that end of the whole segment instead. `nil` when there are no frames.
    static func range(events: [String: Double], frames: [BackendFrame]) -> ClosedRange<Double>? {
        guard let first = frames.map(\.timestamp).min(), let last = frames.map(\.timestamp).max() else { return nil }
        let lower = events["release"].map { max(first, $0 - leadSeconds) } ?? first
        let upper = events["contact"].map { min(last, $0 + tailSeconds) } ?? last
        return lower < upper ? lower...upper : nil
    }
}

nonisolated enum ReplayEvents {
    /// The events a replay ticks, in the order of the motion.
    static let phaseKeys = ["release", "trophy_pose", "racket_drop", "contact"]

    /// The player's events for one serve: the body-placed ones the pro comparison used, or, with no
    /// pro picked, the phases the detector found (which have no `start`).
    static func events(from coaching: CoachingResult) -> [String: Double] {
        if let movement = coaching.proComparison?.movement, movement.events["release"] != nil {
            return movement.events
        }
        var events: [String: Double] = [:]
        for phase in coaching.phases where phaseKeys.contains(phase.phase) {
            events[phase.phase] = phase.timestamp
        }
        return events
    }
}

/// A serve's kept clip, ready to open in the replay screen.
struct ReplayContent: Identifiable, Sendable {
    let id = UUID()
    let title: String
    let clipName: String
    let replay: ServeReplay
    /// The pro to play beside the clip; `nil` shows the player's clip and skeleton alone.
    let pro: ReplayPro?
}

nonisolated struct ReplayPro: Sendable {
    let name: String
    let movement: ProMovement

    init?(comparison: ProComparison?) {
        guard let comparison, let movement = comparison.movement, !movement.stretches.isEmpty else { return nil }
        name = comparison.name
        self.movement = movement
    }
}
