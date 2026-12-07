import CoreGraphics
import Foundation

/// What a cue's ideal looks like, expressed entirely in normalized (backend) coordinates so the
/// view layer only has to map points through `PoseSkeletonGeometry.point(_:in:)`.
///
/// Points are stored in normalized space, but directions are derived in true-proportion space:
/// the backend reports angles in true degrees (it scales x by the frame's width/height before
/// measuring, `backend/app/engine/angles.py`), so a ray at "30°" must be 30° as drawn. Each
/// vector is therefore built with x scaled by the frame's aspect ratio and mapped back to
/// normalized offsets before it becomes a point.
enum IdealIndicator: Equatable {
    /// Dashed rays from `origin` to each ideal endpoint, plus an arc polyline sweeping from the
    /// measured direction to the nearest ideal one.
    case rays(origin: CGPoint, endpoints: [CGPoint], arc: [CGPoint])
    /// A band of acceptable positions. `nil` bounds are open to that edge of the frame.
    case horizontalBand(minY: CGFloat?, maxY: CGFloat?)
    case verticalBand(minX: CGFloat?, maxX: CGFloat?)
    /// A target region for a ball offset, plus the ball's actual centre when detected.
    case box(CGRect, ball: CGPoint?)
}

enum CueOverlayGeometry {
    /// The joints the rule measured, as a normalized polyline — the segment the overlay
    /// highlights.
    ///
    /// All-or-nothing: if any joint is missing or below confidence, this returns `[]` rather than
    /// a shortened polyline. Skipping a joint would redraw the limb as something it isn't — drop
    /// a low-confidence elbow from `release_toss_arm_straight` and shoulder→wrist renders as a
    /// perfectly *straight* arm directly beneath the cue "Straighten your tossing arm."
    static func highlightedPolyline(for cue: Cue, in frame: BackendFrame) -> [CGPoint] {
        var points: [CGPoint] = []
        points.reserveCapacity(cue.joints.count)
        for name in cue.joints {
            guard let joint = PoseSkeletonGeometry.joint(name, in: frame) else { return [] }
            points.append(joint)
        }
        return points
    }

    /// The drawn representation of the cue's ideal, or `nil` when the metric is unrecognized or
    /// its joints aren't available. An unknown metric degrades to skeleton + highlight only.
    static func indicator(
        for cue: Cue, in frame: BackendFrame, detections: [BackendDetection]
    ) -> IdealIndicator? {
        guard let metric = cue.metric else { return nil }

        // A `_torso` metric measures the same distance in torso lengths (the backend's P7h move),
        // so each bound is scaled by the torso drawn in this frame: `yScale` converts torso
        // lengths to a normalized y offset, `xScale` to a normalized x offset. The older
        // frame-fraction metrics (results saved before P7h) need no scaling.
        let isTorso = metric.hasSuffix(torsoSuffix)
        let base = isTorso ? String(metric.dropLast(torsoSuffix.count)) : metric
        var yScale: CGFloat = 1
        var xScale: CGFloat = 1
        if isTorso {
            guard let torso = torsoLength(in: frame) else { return nil }
            yScale = torso
            xScale = torso / CGFloat(frame.effectiveAspectRatio)
        }

        switch base {
        case "angle":
            return angleIndicator(for: cue, in: frame)
        case "angle_from_vertical":
            return angleFromVerticalIndicator(for: cue, in: frame)
        case "y_diff":
            guard let reference = joint(cue, 1, frame) else { return nil }
            return .horizontalBand(
                minY: cue.lowerBound.map { reference.y + $0 * yScale },
                maxY: cue.upperBound.map { reference.y + $0 * yScale }
            )
        case "x_diff":
            guard let reference = joint(cue, 1, frame) else { return nil }
            return .verticalBand(
                minX: cue.lowerBound.map { reference.x + $0 * xScale },
                maxX: cue.upperBound.map { reference.x + $0 * xScale }
            )
        case "ball_outside_span_x":
            // The ideal is the stretch between the two joints (nose to hitting shoulder), widened
            // by the rule's margin on each side.
            guard let first = joint(cue, 0, frame), let second = joint(cue, 1, frame) else { return nil }
            return .verticalBand(
                minX: cue.lowerBound.map { min(first.x, second.x) + $0 * xScale },
                maxX: cue.upperBound.map { max(first.x, second.x) + $0 * xScale }
            )
        case "racket_low_offset_y":
            guard let reference = joint(cue, 0, frame) else { return nil }
            return .horizontalBand(
                minY: cue.lowerBound.map { reference.y + $0 * yScale },
                maxY: cue.upperBound.map { reference.y + $0 * yScale }
            )
        case "ball_offset_x", "ball_offset_y":
            return ballOffsetIndicator(
                for: cue, metric: base, in: frame, detections: detections, xScale: xScale, yScale: yScale
            )
        default:
            return nil
        }
    }

    private static let torsoSuffix = "_torso"

    /// Shoulder midpoint to hip midpoint, in units of the image height — the backend's
    /// `torso_length` (`backend/app/engine/angles.py`). `nil` when any of the four joints is
    /// missing or low-confidence.
    static func torsoLength(in frame: BackendFrame) -> CGFloat? {
        let names = ["left_shoulder", "right_shoulder", "left_hip", "right_hip"]
        let points = names.compactMap { PoseSkeletonGeometry.joint($0, in: frame) }
        guard points.count == names.count else { return nil }
        let aspect = CGFloat(frame.effectiveAspectRatio)
        let shoulders = CGPoint(x: (points[0].x + points[1].x) / 2, y: (points[0].y + points[1].y) / 2)
        let hips = CGPoint(x: (points[2].x + points[3].x) / 2, y: (points[2].y + points[3].y) / 2)
        let length = hypot((shoulders.x - hips.x) * aspect, shoulders.y - hips.y)
        return length > 0 ? length : nil
    }

    // MARK: - Per-metric construction

    private static func angleIndicator(for cue: Cue, in frame: BackendFrame) -> IdealIndicator? {
        // joints = [a, b, c]; the angle is measured at vertex b, between b→a and b→c.
        guard cue.joints.count >= 3,
              let a = joint(cue, 0, frame),
              let b = joint(cue, 1, frame),
              let c = joint(cue, 2, frame) else { return nil }

        let aspect = CGFloat(frame.effectiveAspectRatio)
        let reference = vector(from: b, to: a, aspect: aspect)
        let measured = vector(from: b, to: c, aspect: aspect)
        let length = magnitude(measured)
        guard length > 0, magnitude(reference) > 0 else { return nil }

        // Rotate away from the reference arm on whichever side `c` actually lies, so the ideal
        // ray reads as "your arm should be here", not mirrored across the body.
        let side: CGFloat = cross(reference, measured) < 0 ? -1 : 1
        let endpoints = cue.bounds.map { bound in
            offset(b, by: scale(rotate(normalize(reference), degrees: side * bound), length), aspect: aspect)
        }
        guard !endpoints.isEmpty else { return nil }

        let nearestBound = cue.bounds.min { abs($0 - (cue.measuredValue ?? 0)) < abs($1 - (cue.measuredValue ?? 0)) }
        let arcPoints = arc(
            origin: b,
            from: measured,
            toDegreesFromReference: nearestBound,
            reference: reference,
            side: side,
            radius: length * 0.45,
            aspect: aspect
        )
        return .rays(origin: b, endpoints: endpoints, arc: arcPoints)
    }

    private static func angleFromVerticalIndicator(for cue: Cue, in frame: BackendFrame) -> IdealIndicator? {
        // joints = [a, b]; the angle is measured between straight-up vertical at `a` and a→b.
        guard cue.joints.count >= 2,
              let a = joint(cue, 0, frame),
              let b = joint(cue, 1, frame) else { return nil }

        let aspect = CGFloat(frame.effectiveAspectRatio)
        let up = CGVector(dx: 0, dy: 1)
        let measured = vector(from: a, to: b, aspect: aspect)
        let length = magnitude(measured)
        guard length > 0 else { return nil }

        let side: CGFloat = cross(up, measured) < 0 ? -1 : 1
        var endpoints = cue.bounds.map { bound in
            offset(a, by: scale(rotate(up, degrees: side * bound), length), aspect: aspect)
        }
        // Vertical itself is the thing the rule is asking for, so show it as the datum.
        endpoints.insert(offset(a, by: scale(up, length), aspect: aspect), at: 0)

        let nearestBound = cue.bounds.min { abs($0 - (cue.measuredValue ?? 0)) < abs($1 - (cue.measuredValue ?? 0)) }
        let arcPoints = arc(
            origin: a,
            from: measured,
            toDegreesFromReference: nearestBound,
            reference: up,
            side: side,
            radius: length * 0.45,
            aspect: aspect
        )
        return .rays(origin: a, endpoints: endpoints, arc: arcPoints)
    }

    private static func ballOffsetIndicator(
        for cue: Cue, metric: String, in frame: BackendFrame, detections: [BackendDetection],
        xScale: CGFloat, yScale: CGFloat
    ) -> IdealIndicator? {
        guard let reference = joint(cue, 0, frame) else { return nil }

        // The rule constrains one axis; the box spans a fixed, readable extent on the other.
        let crossExtent: CGFloat = 0.12
        // An open-ended comparison (gte/lte) has no far edge. Run the box out to the frame
        // boundary rather than closing it at an arbitrary width — a `gte 0.30` rule drawn as
        // 0.30–0.42 would imply 0.50 is out of range when the rule accepts it.
        // Bounds are in the rule's units; the scales turn torso lengths into normalized offsets.
        let scale = metric == "ball_offset_y" ? yScale : xScale
        let lower = cue.lowerBound.map { $0 * scale } ?? -1
        let upper = cue.upperBound.map { $0 * scale } ?? 1

        let rect: CGRect
        if metric == "ball_offset_y" {
            rect = CGRect(
                x: reference.x - crossExtent, y: reference.y + lower,
                width: crossExtent * 2, height: upper - lower
            )
        } else {
            rect = CGRect(
                x: reference.x + lower, y: reference.y - crossExtent,
                width: upper - lower, height: crossExtent * 2
            )
        }

        // The backend measures the ball nearest the toss hand among those above the toss shoulder
        // (a box of confidence 0.5 or more outranks a fainter one), which need not be the first box
        // in the list. Mark the ball whose offset on the rule's axis reproduces the cue's number,
        // falling back to the first ball when the cue carries no measured value.
        let centres = detections.filter { $0.label == "ball" }.map {
            CGPoint(
                x: CGFloat($0.bbox.xMin + $0.bbox.xMax) / 2,
                y: CGFloat($0.bbox.yMin + $0.bbox.yMax) / 2
            )
        }
        let offset: (CGPoint) -> CGFloat = { metric == "ball_offset_y" ? $0.y - reference.y : $0.x - reference.x }
        let ball: CGPoint?
        if let measured = cue.measuredValue {
            let measuredOffset = CGFloat(measured) * scale
            ball = centres.min { abs(offset($0) - measuredOffset) < abs(offset($1) - measuredOffset) }
        } else {
            ball = centres.first
        }
        return .box(rect.standardized, ball: ball)
    }

    // MARK: - Vector helpers (true-proportion space, y up)

    // Vectors are in units of the image height: the normalized x offset times `aspect` (width /
    // height), the normalized y offset unchanged. `offset` is the inverse mapping back to a
    // normalized point.

    private static func joint(_ cue: Cue, _ index: Int, _ frame: BackendFrame) -> CGPoint? {
        guard cue.joints.indices.contains(index) else { return nil }
        return PoseSkeletonGeometry.joint(cue.joints[index], in: frame)
    }

    private static func vector(from a: CGPoint, to b: CGPoint, aspect: CGFloat) -> CGVector {
        CGVector(dx: (b.x - a.x) * aspect, dy: b.y - a.y)
    }

    private static func magnitude(_ v: CGVector) -> CGFloat { hypot(v.dx, v.dy) }

    private static func normalize(_ v: CGVector) -> CGVector {
        let m = magnitude(v)
        guard m > 0 else { return v }
        return CGVector(dx: v.dx / m, dy: v.dy / m)
    }

    private static func scale(_ v: CGVector, _ factor: CGFloat) -> CGVector {
        CGVector(dx: v.dx * factor, dy: v.dy * factor)
    }

    private static func offset(_ p: CGPoint, by v: CGVector, aspect: CGFloat) -> CGPoint {
        CGPoint(x: p.x + v.dx / aspect, y: p.y + v.dy)
    }

    private static func cross(_ a: CGVector, _ b: CGVector) -> CGFloat {
        a.dx * b.dy - a.dy * b.dx
    }

    /// Rotates counter-clockwise in true-proportion space (y up).
    static func rotate(_ v: CGVector, degrees: CGFloat) -> CGVector {
        let r = degrees * .pi / 180
        return CGVector(
            dx: v.dx * cos(r) - v.dy * sin(r),
            dy: v.dx * sin(r) + v.dy * cos(r)
        )
    }

    /// Samples the sweep between the measured direction and the nearest ideal bound as a
    /// polyline. Sampled in true-proportion space, so on a screen drawn at the image's own aspect
    /// ratio the arc is a true circle sector and the angle it sweeps is the angle reported.
    private static func arc(
        origin: CGPoint,
        from measured: CGVector,
        toDegreesFromReference bound: CGFloat?,
        reference: CGVector,
        side: CGFloat,
        radius: CGFloat,
        aspect: CGFloat
    ) -> [CGPoint] {
        guard let bound, radius > 0, magnitude(measured) > 0 else { return [] }

        let idealDirection = rotate(normalize(reference), degrees: side * bound)
        let measuredDirection = normalize(measured)
        let sweep = signedAngle(from: measuredDirection, to: idealDirection)
        guard abs(sweep) > 0.001 else { return [] }

        let steps = 16
        return (0...steps).map { step in
            let t = CGFloat(step) / CGFloat(steps)
            let direction = rotate(measuredDirection, degrees: sweep * t)
            return offset(origin, by: scale(direction, radius), aspect: aspect)
        }
    }

    /// Signed angle in degrees from `a` to `b`, in (-180, 180].
    private static func signedAngle(from a: CGVector, to b: CGVector) -> CGFloat {
        atan2(cross(a, b), a.dx * b.dx + a.dy * b.dy) * 180 / .pi
    }
}

extension Cue {
    /// The rule's threshold bound(s), whichever form the comparison uses.
    var bounds: [CGFloat] {
        switch comparison {
        case "range":
            return [thresholdMin, thresholdMax].compactMap { $0.map { CGFloat($0) } }
        case "gte", "lte":
            return threshold.map { [CGFloat($0)] } ?? []
        default:
            return []
        }
    }

    /// Lower/upper bound in the metric's own units — `nil` where the comparison is open-ended.
    var lowerBound: CGFloat? {
        switch comparison {
        case "range": return thresholdMin.map { CGFloat($0) }
        case "gte": return threshold.map { CGFloat($0) }
        default: return nil
        }
    }

    var upperBound: CGFloat? {
        switch comparison {
        case "range": return thresholdMax.map { CGFloat($0) }
        case "lte": return threshold.map { CGFloat($0) }
        default: return nil
        }
    }
}
