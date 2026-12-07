import CoreGraphics
import Testing
@testable import MyServeCoach

/// P7h: distance rules read in torso lengths, so the overlay scales each bound by the torso drawn
/// in the frame (source: the P7h plan, "the iOS overlay and caption formatter learn the new
/// readings").
@Suite("CueOverlayGeometry torso-length metrics")
struct CueOverlayTorsoGeometryTests {

    func frame(_ keypoints: [String: (Float, Float)], aspectRatio: Double = 1) -> BackendFrame {
        BackendFrame(timestamp: 0, keypoints: keypoints.mapValues {
            BackendKeypoint(x: $0.0, y: $0.1, confidence: 0.9)
        }, aspectRatio: aspectRatio)
    }

    func cue(
        metric: String, joints: [String], comparison: String,
        min: Double? = nil, max: Double? = nil, measured: Double? = 0
    ) -> Cue {
        Cue(
            ruleId: "r", phase: "trophy_pose", message: "m", severity: "major",
            metric: metric, joints: joints, measuredValue: measured, comparison: comparison,
            threshold: nil, thresholdMin: min, thresholdMax: max
        )
    }

    private func ball(x: Float, y: Float) -> BackendDetection {
        BackendDetection(label: "ball", confidence: 0.9, bbox: BackendBoundingBox(
            xMin: x - 0.02, yMin: y - 0.02, xMax: x + 0.02, yMax: y + 0.02
        ))
    }

    // Torso: shoulders at y 0.7, hips at y 0.4, so 0.3 of the image height; the frame is square
    // (aspect 1), so an x offset in torso lengths is the same 0.3 per unit as a y offset.
    private var torsoFrame: BackendFrame {
        frame([
            "left_shoulder": (0.4, 0.7), "right_shoulder": (0.6, 0.7),
            "left_hip": (0.4, 0.4), "right_hip": (0.6, 0.4), "nose": (0.5, 0.8),
        ])
    }

    @Test("a y_diff_torso band scales the rule's bounds by the torso drawn in the frame")
    func yDiffTorsoBandScalesByTorso() throws {
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "y_diff_torso", joints: ["nose", "left_hip"], comparison: "range", min: -1, max: 2),
            in: torsoFrame, detections: []
        )

        guard case let .horizontalBand(minY, maxY) = try #require(indicator) else {
            Issue.record("expected .horizontalBand"); return
        }
        #expect(abs(try #require(minY) - (0.4 - 0.3)) < 0.0001)
        #expect(abs(try #require(maxY) - (0.4 + 0.6)) < 0.0001)
    }

    @Test("an x torso band divides by the frame aspect so it spans the same distance as the backend measured")
    func xDiffTorsoBandAccountsForAspect() throws {
        // Aspect 0.5: one torso length (0.3 of the height after x*0.5 for the width) is 0.6 of the width.
        let narrow = frame([
            "left_shoulder": (0.4, 0.7), "right_shoulder": (0.4, 0.7),
            "left_hip": (0.4, 0.4), "right_hip": (0.4, 0.4),
        ], aspectRatio: 0.5)
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "x_diff_torso", joints: ["right_shoulder", "left_shoulder"], comparison: "range", min: -1, max: 1),
            in: narrow, detections: []
        )

        guard case let .verticalBand(minX, maxX) = try #require(indicator) else {
            Issue.record("expected .verticalBand"); return
        }
        #expect(abs(try #require(minX) - (0.4 - 0.6)) < 0.0001)
        #expect(abs(try #require(maxX) - (0.4 + 0.6)) < 0.0001)
    }

    @Test("a ball_offset_y_torso box scales by torso and marks the ball whose offset matches the cue")
    func ballOffsetTorsoBox() throws {
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "ball_offset_y_torso", joints: ["left_hip"], comparison: "range", min: 1, max: 2, measured: 3),
            in: torsoFrame, detections: [ball(x: 0.4, y: 0.5), ball(x: 0.4, y: 1.3)]
        )

        guard case let .box(rect, ball) = try #require(indicator) else {
            Issue.record("expected .box"); return
        }
        #expect(abs(rect.minY - (0.4 + 0.3)) < 0.0001)
        #expect(abs(rect.maxY - (0.4 + 0.6)) < 0.0001)
        #expect(abs(try #require(ball).y - 1.3) < 0.0001)  // 3 torso lengths = 0.9 above the hip
    }

    @Test("a torso-length cue yields no indicator when the frame has no torso")
    func torsoMetricWithoutTorsoYieldsNoIndicator() {
        let indicator = CueOverlayGeometry.indicator(
            for: cue(metric: "y_diff_torso", joints: ["nose", "left_hip"], comparison: "range", min: -1, max: 2),
            in: frame(["nose": (0.5, 0.8), "left_hip": (0.4, 0.4)]), detections: []
        )

        #expect(indicator == nil)
    }
}
