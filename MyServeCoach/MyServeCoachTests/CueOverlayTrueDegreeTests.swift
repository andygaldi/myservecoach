import Testing
import CoreGraphics
@testable import MyServeCoach

// Kept in an extension so the main suite stays under the SwiftLint type-body limit.
extension CueOverlayGeometryTests {
    // MARK: - True degrees (aspect-corrected)
    // The backend reports angles in true degrees, so on a 720x1280 frame the drawn ray must sit
    // at the threshold angle in pixel space, not in the squashed normalized square.

    private var captureAspect: Double { 720.0 / 1280.0 }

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
}
