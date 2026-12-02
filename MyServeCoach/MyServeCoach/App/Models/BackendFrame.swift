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

    /// The ratio to draw angles in. A frame with no aspect ratio was saved before the backend
    /// reported true degrees, so its stored measured value and limit are squashed-square numbers;
    /// ratio 1 draws it in that same space, which is how it was always drawn.
    var effectiveAspectRatio: Double { aspectRatio ?? 1 }
}
