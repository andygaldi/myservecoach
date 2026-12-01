import Foundation

struct BackendKeypoint: Codable, Sendable {
    let x: Float
    let y: Float
    let confidence: Float
}

struct BackendFrame: Codable, Sendable {
    let timestamp: Double
    let keypoints: [String: BackendKeypoint]
    /// Width / height of the image the keypoints were normalized against. Keypoints are normalized
    /// x by width and y by height, so measuring an angle between them needs this to undo the
    /// distortion. `nil` for frames saved or produced before the field existed.
    var aspectRatio: Double? = nil

    enum CodingKeys: String, CodingKey {
        case timestamp, keypoints
        case aspectRatio = "aspect_ratio"
    }

    /// The 720x1280 portrait capture every recording path locks to; the backend assumes the same
    /// for a frame that doesn't state its own aspect ratio (`DEFAULT_ASPECT_RATIO` in angles.py).
    static let lockedCaptureAspectRatio: Double = 720.0 / 1280.0

    var effectiveAspectRatio: Double { aspectRatio ?? Self.lockedCaptureAspectRatio }
}
