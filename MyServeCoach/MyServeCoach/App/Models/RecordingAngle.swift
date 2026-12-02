import Foundation

/// Where the camera stood relative to the server. A separate axis from `SessionMode` so a later
/// angle (the roadmap's closed side) adds one case here rather than multiplying mode cases.
enum RecordingAngle: String, CaseIterable, Identifiable, Sendable {
    case openSide = "open_side"
    case behindServer = "behind_server"

    var id: String { rawValue }

    /// The wire value of the backend's `view` parameter. Kept equal to `rawValue` and persisted as
    /// it, so a saved session names its angle in the same words the backend uses.
    var apiValue: String { rawValue }

    var title: String {
        switch self {
        case .openSide: "Open side"
        case .behindServer: "Behind server"
        }
    }

    /// Reads a persisted value; sessions saved before the field existed carry the default
    /// `open_side`, and an unrecognized value falls back to it rather than hiding the session.
    init(persisted rawValue: String) {
        self = RecordingAngle(rawValue: rawValue) ?? .openSide
    }
}
