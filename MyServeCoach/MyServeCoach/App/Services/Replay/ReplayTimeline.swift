import CoreGraphics
import Foundation

/// One event ticked on the replay's timeline.
struct ReplayTick: Equatable, Identifiable, Sendable {
    let event: String
    /// Seconds on the timeline (0 is the player's toss release).
    let time: Double
    var id: String { event }
    var label: String { AssessmentPhaseConstants.label(for: event) }
}

/// The replay's clock and geometry, with no view or player in it.
///
/// Timeline seconds count from the player's toss release. The pro's skeleton plays in real time from
/// the pro's own release at timeline 0, or, with `lineUp`, is stretched piece by piece so each of
/// the pro's events falls on the player's.
struct ReplayTimeline: Sendable {
    /// Events the replay can tick and line up, in the order of the motion. Lining up skips an event
    /// whose time breaks that order in either clock.
    static let tickedEvents = ReplayEvents.phaseKeys

    let replay: ServeReplay
    let pro: ReplayPro?
    /// The session video's second of the player's release, or of the clip's start when the body
    /// gave no release.
    let origin: Double

    init(replay: ServeReplay, pro: ReplayPro?) {
        self.replay = replay
        self.origin = replay.events["release"] ?? replay.clipStart
        // The pro's clock is counted from their release, so a player with no release has nothing to
        // line up against and sees their own clip alone.
        self.pro = replay.events["release"] == nil ? nil : pro
    }

    var span: ClosedRange<Double> { (replay.clipStart - origin)...(replay.clipEnd - origin) }

    /// Where playback starts: the toss release, or the clip's start when there is none.
    var startTime: Double { span.contains(0) ? 0 : span.lowerBound }

    func clipTime(forTimeline time: Double) -> Double { time + origin - replay.clipStart }
    func timeline(forClipTime clipTime: Double) -> Double { clipTime + replay.clipStart - origin }

    var userTicks: [ReplayTick] {
        Self.tickedEvents.compactMap { event in
            replay.events[event].map { ReplayTick(event: event, time: $0 - origin) }
        }.filter { span.contains($0.time) }.sorted { $0.time < $1.time }
    }

    // MARK: - Pro clock

    /// Event times that both the player and the pro have, strictly increasing in both clocks:
    /// the points the pro's clock is stretched between.
    var anchors: [(user: Double, pro: Double)] {
        guard let pro else { return [] }
        func times(_ event: String) -> (user: Double, pro: Double)? {
            guard let user = replay.events[event].map({ $0 - origin }),
                  let proTime = pro.movement.proEvents[event] else { return nil }
            return (user, proTime)
        }
        // Racket drop is the least steady event, so it anchors only when it falls between the
        // others; it never knocks out trophy pose or contact.
        var kept: [(user: Double, pro: Double)] = []
        for event in Self.tickedEvents where event != "racket_drop" {
            guard let at = times(event) else { continue }
            if let last = kept.last, at.user <= last.user || at.pro <= last.pro { continue }
            kept.append(at)
        }
        if let drop = times("racket_drop"), let trophy = times("trophy_pose"), let contact = times("contact"),
           drop.user > trophy.user, drop.pro > trophy.pro, drop.user < contact.user, drop.pro < contact.pro,
           let index = kept.firstIndex(where: { $0.user == contact.user }) {
            kept.insert(drop, at: index)
        }
        return kept
    }

    var canLineUp: Bool { anchors.count >= 2 }

    /// The pro's own time for a moment of the player's timeline.
    func proTime(atTimeline time: Double, lineUp: Bool) -> Double {
        let points = anchors
        guard lineUp, points.count >= 2 else { return time }
        return Self.map(time, through: points.map { ($0.user, $0.pro) })
    }

    /// The timeline second at which the pro's own time falls.
    func timeline(atProTime proTime: Double, lineUp: Bool) -> Double {
        let points = anchors
        guard lineUp, points.count >= 2 else { return proTime }
        return Self.map(proTime, through: points.map { ($0.pro, $0.user) })
    }

    /// The pro's events on the timeline, ready to tick. Pro events the profile cannot vouch for
    /// (racket drop for Shelton) never appear.
    func proTicks(lineUp: Bool) -> [ReplayTick] {
        guard let pro else { return [] }
        return Self.tickedEvents.compactMap { event in
            pro.movement.proEvents[event].map {
                ReplayTick(event: event, time: timeline(atProTime: $0, lineUp: lineUp))
            }
        }.sorted { $0.time < $1.time }
    }

    /// Piecewise linear through `points` (increasing in x), slope 1 beyond the first and last, so
    /// time before the first event and after the last still passes at the same speed.
    static func map(_ x: Double, through points: [(Double, Double)]) -> Double {
        guard let first = points.first, let last = points.last else { return x }
        if x <= first.0 { return first.1 + (x - first.0) }
        if x >= last.0 { return last.1 + (x - last.0) }
        for index in 1..<points.count where x <= points[index].0 {
            let (x0, y0) = points[index - 1]
            let (x1, y1) = points[index]
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        }
        return x
    }

    // MARK: - Poses

    /// The pro's joints at a moment of the timeline, in torso lengths from the mid-hip with y up,
    /// or `nil` outside the pro's start to contact.
    func proJoints(atTimeline time: Double, lineUp: Bool) -> [String: CGPoint]? {
        guard let pro else { return nil }
        let at = proTime(atTimeline: time, lineUp: lineUp)
        for stretch in pro.movement.stretches {
            guard let start = pro.movement.proEvents[stretch.startEvent],
              let end = pro.movement.proEvents[stretch.endEvent],
                  end > start, at >= start, at <= end else { continue }
            let fraction = (at - start) / (end - start)
            return Self.joints(of: stretch, atFraction: fraction)
        }
        return nil
    }

    static func joints(of stretch: ProMovementStretch, atFraction fraction: Double) -> [String: CGPoint] {
        var joints: [String: CGPoint] = [:]
        for (name, points) in stretch.skeleton where points.count >= 2 {
            let position = min(max(fraction, 0), 1) * Double(points.count - 1)
            let low = Int(position.rounded(.down))
            let high = min(low + 1, points.count - 1)
            let blend = position - Double(low)
            guard let a = Self.point(points[low]), let b = Self.point(points[high]) else { continue }
            joints[name] = CGPoint(x: a.x + (b.x - a.x) * blend, y: a.y + (b.y - a.y) * blend)
        }
        return joints
    }

    private static func point(_ xy: [Double?]) -> CGPoint? {
        guard xy.count == 2, let x = xy[0], let y = xy[1] else { return nil }
        return CGPoint(x: x, y: y)
    }

    /// The player's joints at a moment of the timeline, normalized with y up as the backend sends
    /// them, blended between the two poses either side of it.
    func userJoints(atTimeline time: Double) -> [String: CGPoint]? {
        Self.joints(in: replay.frames, at: time + origin)
    }

    /// A pose is held at most this far past its own time; the app samples about 15 poses a second.
    static let holdSeconds = 0.1

    static func joints(in frames: [BackendFrame], at time: Double) -> [String: CGPoint]? {
        guard let after = frames.firstIndex(where: { $0.timestamp >= time }) else {
            guard let last = frames.last, time - last.timestamp <= holdSeconds else { return nil }
            return joints(of: last)
        }
        guard after > 0 else {
            return frames[0].timestamp - time <= holdSeconds ? joints(of: frames[0]) : nil
        }
        let a = frames[after - 1], b = frames[after]
        let span = b.timestamp - a.timestamp
        let blend = span > 0 ? (time - a.timestamp) / span : 0
        var joints: [String: CGPoint] = [:]
        for name in PoseSkeletonGeometry.jointNames + ["nose"] {
            let pa = PoseSkeletonGeometry.joint(name, in: a), pb = PoseSkeletonGeometry.joint(name, in: b)
            switch (pa, pb) {
            case let (pa?, pb?):
                joints[name] = CGPoint(x: pa.x + (pb.x - pa.x) * blend, y: pa.y + (pb.y - pa.y) * blend)
            case let (pa?, nil) where blend < 0.5: joints[name] = pa
            case let (nil, pb?) where blend >= 0.5: joints[name] = pb
            default: break
            }
        }
        return joints
    }

    private static func joints(of frame: BackendFrame) -> [String: CGPoint] {
        var joints: [String: CGPoint] = [:]
        for name in PoseSkeletonGeometry.jointNames + ["nose"] {
            if let point = PoseSkeletonGeometry.joint(name, in: frame) { joints[name] = point }
        }
        return joints
    }
}
