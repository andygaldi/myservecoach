import Testing
import CoreGraphics
@testable import MyServeCoach

@Suite("CueOverlayGeometry Tests")
struct CueOverlayGeometryTests {

    /// `aspectRatio` 1 is the square-normalized space most fixtures below were written in, where
    /// normalized offsets equal on-image offsets; the true-degree tests pass the 9:16 capture ratio.
    private func frame(_ keypoints: [String: (Float, Float)], aspectRatio: Double = 1) -> BackendFrame {
        BackendFrame(timestamp: 0, keypoints: keypoints.mapValues {
            BackendKeypoint(x: $0.0, y: $0.1, confidence: 0.9)
        }, aspectRatio: aspectRatio)
    }

    private func cue(
        metric: String, joints: [String], comparison: String,
        threshold: Double? = nil, min: Double? = nil, max: Double? = nil,
        measured: Double? = 0
    ) -> Cue {
        Cue(
            ruleId: "r", phase: "trophy_pose", message: "m", severity: "major",
            metric: metric, joints: joints, measuredValue: measured, comparison: comparison,
            threshold: threshold, thresholdMin: min, thresholdMax: max
        )
    }

    /// Keypoints are `Float` on the wire and `CGFloat` (Double) in geometry, so values like 0.6
    /// don't survive the widening exactly — every point comparison here is tolerance-based.
    private func isClose(_ a: CGPoint, _ b: CGPoint, tolerance: CGFloat = 0.0001) -> Bool {
        abs(a.x - b.x) < tolerance && abs(a.y - b.y) < tolerance
    }

    private func ball(x: Float, y: Float) -> BackendDetection {
        BackendDetection(label: "ball", confidence: 0.9, bbox: BackendBoundingBox(
            xMin: x - 0.02, yMin: y - 0.02, xMax: x + 0.02, yMax: y + 0.02
        ))
    }

    // MARK: - Highlighted segment

    @Test("the highlighted polyline is the rule's joints in order")
    func highlightsRuleJointsInOrder() {
        let f = frame(["left_shoulder": (0.4, 0.6), "left_wrist": (0.8, 0.9)])
        let points = CueOverlayGeometry.highlightedPolyline(
            for: cue(metric: "angle_from_vertical", joints: ["left_shoulder", "left_wrist"], comparison: "lte", threshold: 45),
            in: f
        )

        #expect(points.count == 2)
        #expect(isClose(points[0], CGPoint(x: 0.4, y: 0.6)))
        #expect(isClose(points[1], CGPoint(x: 0.8, y: 0.9)))
    }

    @Test("a highlight with any unresolvable joint is dropped entirely, not shortened")
    func partialJointsYieldNoHighlight() {
        // Shortening would redraw the limb as something it isn't: drop the elbow from a
        // three-joint arm rule and shoulder→wrist reads as a perfectly straight arm, directly
        // under a cue saying the arm is bent.
        let f = BackendFrame(timestamp: 0, keypoints: [
            "left_shoulder": BackendKeypoint(x: 0.4, y: 0.6, confidence: 0.9),
            "left_elbow": BackendKeypoint(x: 0.5, y: 0.75, confidence: 0.1),  // below floor
            "left_wrist": BackendKeypoint(x: 0.4, y: 0.9, confidence: 0.9),
        ])
        let points = CueOverlayGeometry.highlightedPolyline(
            for: cue(metric: "angle", joints: ["left_shoulder", "left_elbow", "left_wrist"],
                     comparison: "gte", threshold: 155),
            in: f
        )

        #expect(points.isEmpty)
    }

    @Test("a highlight resolves fully when every joint is confident")
    func allConfidentJointsYieldFullPolyline() {
        let f = frame(["left_shoulder": (0.4, 0.6), "left_elbow": (0.5, 0.75), "left_wrist": (0.4, 0.9)])
        let points = CueOverlayGeometry.highlightedPolyline(
            for: cue(metric: "angle", joints: ["left_shoulder", "left_elbow", "left_wrist"],
                     comparison: "gte", threshold: 155),
            in: f
        )

        #expect(points.count == 3)
    }

    // MARK: - angle_from_vertical

    @Test("an angle_from_vertical ideal ray sits at the threshold angle off vertical, on the arm's side")
    func angleFromVerticalRayIsOnTheArmsSide() throws {
        // Shoulder at (0.4,0.6), wrist up-and-right at 45° → arm is on the +x side of vertical.
        let f = frame(["left_shoulder": (0.4, 0.6), "left_wrist": (0.7, 0.9)])
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "angle_from_vertical", joints: ["left_shoulder", "left_wrist"],
                     comparison: "lte", threshold: 30, measured: 45),
            in: f, detections: []
        )

        guard case let .rays(origin, endpoints, _) = try #require(indicator) else {
            Issue.record("expected .rays"); return
        }
        #expect(isClose(origin, CGPoint(x: 0.4, y: 0.6)))
        // First endpoint is the vertical datum, second the 30° ideal.
        #expect(endpoints.count == 2)
        #expect(abs(endpoints[0].x - origin.x) < 0.0001)   // straight up: same x
        #expect(endpoints[0].y > origin.y)            // and above the shoulder
        #expect(endpoints[1].x > origin.x)            // ideal leans to the arm's side, not mirrored
        #expect(endpoints[1].y > origin.y)

        // 30° off vertical at the arm's length: verify the angle actually is 30°.
        let armLength = hypot(0.3, 0.3)
        let dx = endpoints[1].x - origin.x
        let dy = endpoints[1].y - origin.y
        #expect(abs(hypot(dx, dy) - armLength) < 0.0001)
        #expect(abs(atan2(dx, dy) * 180 / .pi - 30) < 0.0001)
    }

    @Test("an arm on the left of vertical gets its ideal ray mirrored to the left")
    func angleFromVerticalMirrorsForLeftLeaningArm() throws {
        let f = frame(["left_shoulder": (0.4, 0.6), "left_wrist": (0.1, 0.9)])
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "angle_from_vertical", joints: ["left_shoulder", "left_wrist"],
                     comparison: "lte", threshold: 30, measured: 45),
            in: f, detections: []
        )

        guard case let .rays(origin, endpoints, _) = try #require(indicator) else {
            Issue.record("expected .rays"); return
        }
        #expect(endpoints[1].x < origin.x)
    }

    // MARK: - True degrees (aspect-corrected)
    // The backend reports angles in true degrees, so on a 720x1280 frame the drawn ray must sit
    // at the threshold angle in pixel space, not in the squashed normalized square.

    private let captureAspect = 720.0 / 1280.0

    /// Angle off straight-up of `point` from `origin`, measured in pixels of a 720x1280 frame.
    private func pixelDegreesFromVertical(_ point: CGPoint, origin: CGPoint) -> Double {
        let dx = (point.x - origin.x) * 720
        let dy = (point.y - origin.y) * 1280
        return atan2(dx, dy) * 180 / .pi
    }

    @Test("an angle_from_vertical ray sits at the threshold in pixel space on a portrait frame")
    func angleFromVerticalRayIsTrueDegreesOnPortraitFrame() throws {
        // Wrist 100 px right of and 173.2 px above the shoulder: truly 30° off vertical.
        let f = frame(
            ["left_shoulder": (0.4, 0.6), "left_wrist": (0.4 + 100.0 / 720, 0.6 + 173.2 / 1280)],
            aspectRatio: captureAspect
        )
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "angle_from_vertical", joints: ["left_shoulder", "left_wrist"],
                     comparison: "lte", threshold: 20, measured: 30),
            in: f, detections: []
        )

        guard case let .rays(origin, endpoints, _) = try #require(indicator) else {
            Issue.record("expected .rays"); return
        }
        #expect(abs(pixelDegreesFromVertical(endpoints[1], origin: origin) - 20) < 0.01)
        #expect(abs(pixelDegreesFromVertical(endpoints[0], origin: origin)) < 0.01)  // vertical datum
    }

    @Test("an angle ray keeps the limb's pixel length and bound angle on a portrait frame")
    func angleRayIsTrueDegreesOnPortraitFrame() throws {
        // Elbow vertex; shoulder straight above it, wrist 45° off that line (pixel space).
        let f = frame([
            "left_shoulder": (0.4, 0.6 + 200.0 / 1280), "left_elbow": (0.4, 0.6),
            "left_wrist": (0.4 + 200.0 / 720, 0.6 + 200.0 / 1280),
        ], aspectRatio: captureAspect)
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "angle", joints: ["left_shoulder", "left_elbow", "left_wrist"],
                     comparison: "gte", threshold: 155, measured: 45),
            in: f, detections: []
        )

        guard case let .rays(origin, endpoints, _) = try #require(indicator) else {
            Issue.record("expected .rays"); return
        }
        // Reference arm points straight up from the vertex; the 155° ray leans 155° from it on the
        // wrist's side, i.e. 25° off straight down.
        let end = endpoints[0]
        let dx = (end.x - origin.x) * 720, dy = (end.y - origin.y) * 1280
        #expect(abs(hypot(dx, dy) - hypot(200, 200)) < 0.01)
        #expect(abs(atan2(dx, -dy) * 180 / .pi - 25) < 0.01)
    }

    @Test("a result saved before true degrees keeps its ray in the squashed space its numbers are in")
    func legacyFrameWithoutAspectRatioIsDrawnSquashed() throws {
        // A saved trophy_toss_arm_vertical cue: measured 50° against a 45° limit, both squashed
        // numbers. Normalized offsets (0.3, 0.2517) are 50° off vertical in that space.
        let f = BackendFrame(timestamp: 0, keypoints: [
            "left_shoulder": BackendKeypoint(x: 0.4, y: 0.6, confidence: 0.9),
            "left_wrist": BackendKeypoint(x: 0.7, y: Float(0.6 + 0.3 / tan(50 * Double.pi / 180)), confidence: 0.9),
        ])
        #expect(f.aspectRatio == nil)
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "angle_from_vertical", joints: ["left_shoulder", "left_wrist"],
                     comparison: "lte", threshold: 45, measured: 50),
            in: f, detections: []
        )

        guard case let .rays(origin, endpoints, _) = try #require(indicator) else {
            Issue.record("expected .rays"); return
        }
        let ray = endpoints[1]
        #expect(abs(atan2(ray.x - origin.x, ray.y - origin.y) * 180 / .pi - 45) < 0.01)
        #expect(f.effectiveAspectRatio == 1)
    }

    // MARK: - angle

    @Test("an angle range rule produces one ideal ray per bound")
    func angleRangeProducesTwoRays() throws {
        let f = frame([
            "left_shoulder": (0.2, 0.6), "right_shoulder": (0.5, 0.6), "right_elbow": (0.8, 0.5),
        ])
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "angle", joints: ["left_shoulder", "right_shoulder", "right_elbow"],
                     comparison: "range", min: 155, max: 180, measured: 135),
            in: f, detections: []
        )

        guard case let .rays(origin, endpoints, _) = try #require(indicator) else {
            Issue.record("expected .rays"); return
        }
        #expect(isClose(origin, CGPoint(x: 0.5, y: 0.6)))  // vertex is joints[1]
        #expect(endpoints.count == 2)
    }

    @Test("an ideal ray keeps the measured segment's length so it reads as the same limb")
    func idealRayMatchesLimbLength() throws {
        let f = frame([
            "left_shoulder": (0.2, 0.6), "right_shoulder": (0.5, 0.6), "right_elbow": (0.8, 0.6),
        ])
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "angle", joints: ["left_shoulder", "right_shoulder", "right_elbow"],
                     comparison: "gte", threshold: 155, measured: 180),
            in: f, detections: []
        )

        guard case let .rays(origin, endpoints, _) = try #require(indicator) else {
            Issue.record("expected .rays"); return
        }
        let length = hypot(endpoints[0].x - origin.x, endpoints[0].y - origin.y)
        #expect(abs(length - 0.3) < 0.0001)  // |right_shoulder → right_elbow| == 0.3
    }

    @Test("a degenerate zero-length segment yields no indicator rather than dividing by zero")
    func degenerateSegmentYieldsNoIndicator() {
        let f = frame(["left_shoulder": (0.4, 0.6), "left_wrist": (0.4, 0.6)])
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "angle_from_vertical", joints: ["left_shoulder", "left_wrist"], comparison: "lte", threshold: 45),
            in: f, detections: []
        )

        #expect(indicator == nil)
    }

    // MARK: - Bands

    @Test("a y_diff range band is offset from the reference joint on the y axis")
    func yDiffBandOffsetFromReference() throws {
        // y_diff = y(joints[0]) - y(joints[1]); reference joint is joints[1].
        let f = frame(["left_wrist": (0.4, 0.95), "nose": (0.4, 0.9)])
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "y_diff", joints: ["left_wrist", "nose"],
                     comparison: "range", min: -0.04, max: 0.10, measured: 0.05),
            in: f, detections: []
        )

        guard case let .horizontalBand(minY, maxY) = try #require(indicator) else {
            Issue.record("expected .horizontalBand"); return
        }
        #expect(abs(try #require(minY) - (0.9 - 0.04)) < 0.0001)
        #expect(abs(try #require(maxY) - (0.9 + 0.10)) < 0.0001)
    }

    @Test("an lte band is open at the lower edge and a gte band open at the upper")
    func openEndedBands() throws {
        let f = frame(["left_wrist": (0.4, 0.95), "nose": (0.4, 0.9)])

        let lte = CueOverlayGeometry.indicator(
            for: cue(metric: "y_diff", joints: ["left_wrist", "nose"], comparison: "lte", threshold: 0.1),
            in: f, detections: []
        )
        guard case let .horizontalBand(lteMin, lteMax) = try #require(lte) else {
            Issue.record("expected .horizontalBand"); return
        }
        #expect(lteMin == nil)
        #expect(abs(try #require(lteMax) - 1.0) < 0.0001)

        let gte = CueOverlayGeometry.indicator(
            for: cue(metric: "y_diff", joints: ["left_wrist", "nose"], comparison: "gte", threshold: 0.1),
            in: f, detections: []
        )
        guard case let .horizontalBand(gteMin, gteMax) = try #require(gte) else {
            Issue.record("expected .horizontalBand"); return
        }
        #expect(abs(try #require(gteMin) - 1.0) < 0.0001)
        #expect(gteMax == nil)
    }

    @Test("an x_diff rule produces a vertical band")
    func xDiffProducesVerticalBand() throws {
        let f = frame(["right_shoulder": (0.41, 0.62), "left_shoulder": (0.4, 0.6)])
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "x_diff", joints: ["right_shoulder", "left_shoulder"],
                     comparison: "range", min: -0.09, max: 0.04, measured: 0.01),
            in: f, detections: []
        )

        guard case let .verticalBand(minX, maxX) = try #require(indicator) else {
            Issue.record("expected .verticalBand"); return
        }
        #expect(abs(try #require(minX) - (0.4 - 0.09)) < 0.0001)
        #expect(abs(try #require(maxX) - (0.4 + 0.04)) < 0.0001)
    }

    // MARK: - Ball offsets

    @Test("a ball_offset_y box spans the threshold range above the reference joint")
    func ballOffsetYBoxSpansRange() throws {
        let f = frame(["left_shoulder": (0.4, 0.6)])
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "ball_offset_y", joints: ["left_shoulder"],
                     comparison: "range", min: 0.28, max: 0.40, measured: 0.6),
            in: f, detections: [ball(x: 0.45, y: 1.2)]
        )

        guard case let .box(rect, ballCentre) = try #require(indicator) else {
            Issue.record("expected .box"); return
        }
        #expect(abs(rect.minY - (0.6 + 0.28)) < 0.0001)
        #expect(abs(rect.maxY - (0.6 + 0.40)) < 0.0001)
        #expect(abs(try #require(ballCentre).y - 1.2) < 0.0001)
        #expect(abs(try #require(ballCentre).x - 0.45) < 0.0001)
    }

    @Test("a ball_offset_x box spans the threshold range beside the reference joint")
    func ballOffsetXBoxSpansRange() throws {
        let f = frame(["left_shoulder": (0.4, 0.6)])
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "ball_offset_x", joints: ["left_shoulder"],
                     comparison: "range", min: -0.01, max: 0.12, measured: 0.3),
            in: f, detections: [ball(x: 0.7, y: 0.9)]
        )

        guard case let .box(rect, _) = try #require(indicator) else {
            Issue.record("expected .box"); return
        }
        #expect(abs(rect.minX - (0.4 - 0.01)) < 0.0001)
        #expect(abs(rect.maxX - (0.4 + 0.12)) < 0.0001)
    }

    @Test("an open-ended ball-offset rule runs its box to the frame edge, not an arbitrary width")
    func openEndedBallOffsetBoxIsNotClosed() throws {
        // A `gte 0.30` rule accepts 0.50; closing the box at a fixed width would draw a target
        // zone implying otherwise. Latent today (both ball rules are `range`) but wrong if a
        // future rules.json adds an open-ended one.
        let f = frame(["left_shoulder": (0.4, 0.6)])
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "ball_offset_y", joints: ["left_shoulder"],
                     comparison: "gte", threshold: 0.30, measured: 0.15),
            in: f, detections: []
        )

        guard case let .box(rect, _) = try #require(indicator) else {
            Issue.record("expected .box"); return
        }
        #expect(abs(rect.minY - (0.6 + 0.30)) < 0.0001)
        #expect(rect.maxY >= 1.0)  // open upward, past the top of the frame
    }

    @Test("a ball offset with no ball detected still draws the target box")
    func ballOffsetWithoutDetectionStillDrawsBox() throws {
        let f = frame(["left_shoulder": (0.4, 0.6)])
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "ball_offset_y", joints: ["left_shoulder"],
                     comparison: "range", min: 0.28, max: 0.40, measured: 0.6),
            in: f, detections: [BackendDetection(
                label: "racket", confidence: 0.9,
                bbox: BackendBoundingBox(xMin: 0, yMin: 0, xMax: 0.1, yMax: 0.1)
            )]
        )

        guard case let .box(_, ballCentre) = try #require(indicator) else {
            Issue.record("expected .box"); return
        }
        #expect(ballCentre == nil)
    }

    // MARK: - Degradation

    @Test("an unrecognized metric yields no indicator rather than crashing")
    func unknownMetricYieldsNoIndicator() {
        let f = frame(["left_shoulder": (0.4, 0.6)])
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "future_metric_from_p15", joints: ["left_shoulder"], comparison: "gte", threshold: 1),
            in: f, detections: []
        )

        #expect(indicator == nil)
    }

    @Test("a cue with no deviation detail yields no indicator")
    func cueWithoutMetricYieldsNoIndicator() {
        let bare = Cue(ruleId: "r", phase: "contact", message: "m", severity: "major")

        #expect(CueOverlayGeometry.indicator(for: bare, in: frame(["left_shoulder": (0.4, 0.6)]), detections: []) == nil)
    }

    @Test("a cue whose joints are missing from the frame yields no indicator")
    func missingJointsYieldNoIndicator() {
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "angle_from_vertical", joints: ["left_shoulder", "left_wrist"], comparison: "lte", threshold: 45),
            in: frame([:]), detections: []
        )

        #expect(indicator == nil)
    }

    @Test("every metric in the backend rule set produces an indicator")
    func allBackendMetricsAreHandled() {
        // Mirrors the `metric` Literal set in backend/app/engine/rules.py.
        let f = frame([
            "left_shoulder": (0.4, 0.6), "left_elbow": (0.5, 0.7), "left_wrist": (0.7, 0.9),
            "right_shoulder": (0.6, 0.6), "nose": (0.4, 0.9),
        ])
        let specs: [(String, [String])] = [
            ("angle", ["left_shoulder", "left_elbow", "left_wrist"]),
            ("angle_from_vertical", ["left_shoulder", "left_wrist"]),
            ("y_diff", ["left_wrist", "nose"]),
            ("x_diff", ["right_shoulder", "left_shoulder"]),
            ("ball_offset_x", ["left_shoulder"]),
            ("ball_offset_y", ["left_shoulder"]),
        ]

        for (metric, joints) in specs {
            let indicator = CueOverlayGeometry.indicator(
                for: cue(metric: metric, joints: joints, comparison: "range", min: 0.1, max: 0.2, measured: 0.5),
                in: f, detections: [ball(x: 0.5, y: 1.0)]
            )
            #expect(indicator != nil, "metric \(metric) produced no indicator")
        }
    }
}
