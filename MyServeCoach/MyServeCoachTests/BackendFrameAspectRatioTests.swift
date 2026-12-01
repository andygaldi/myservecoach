import Foundation
import Testing
@testable import MyServeCoach

@Suite("Frame aspect ratio plumbing")
struct BackendFrameAspectRatioTests {

    @Test("aspect_ratio from the backend decodes into aspectRatio")
    func decodesAspectRatio() throws {
        let json = #"{"timestamp": 0.5, "keypoints": {}, "aspect_ratio": 0.46}"#
        let frame = try JSONDecoder().decode(BackendFrame.self, from: Data(json.utf8))
        #expect(frame.aspectRatio == 0.46)
    }

    @Test("a frame saved before aspect_ratio existed still decodes, with no aspect ratio")
    func decodesLegacyFrameWithoutAspectRatio() throws {
        let json = #"{"timestamp": 0.5, "keypoints": {"nose": {"x": 0.5, "y": 0.5, "confidence": 0.9}}}"#
        let frame = try JSONDecoder().decode(BackendFrame.self, from: Data(json.utf8))
        #expect(frame.aspectRatio == nil)
        #expect(frame.keypoints["nose"] != nil)
    }

    @Test("a frame posted back to the backend carries aspect_ratio under its wire name")
    func encodesAspectRatioUnderWireName() throws {
        let frame = BackendFrame(timestamp: 1, keypoints: [:], aspectRatio: 0.5625)
        let object = try JSONSerialization.jsonObject(with: JSONEncoder().encode(frame)) as? [String: Any]
        #expect(object?["aspect_ratio"] as? Double == 0.5625)
    }

    @Test("Vision frames keep the aspect ratio of the image Vision ran on")
    func visionFrameCarriesAspectRatioToBackendFrame() throws {
        let raw: [String: (x: Float, y: Float, confidence: Float)] = (0..<PoseConstants.kMinJointCount)
            .reduce(into: [:]) { $0["joint\($1)"] = (0.5, 0.5, 0.9) }
        let pose = try #require(PoseEstimationService.assembleFrame(at: 1, from: raw, aspectRatio: 0.75))
        #expect(pose.aspectRatio == 0.75)
        #expect(VisionJointMapper.translate(pose).aspectRatio == 0.75)
    }
}
