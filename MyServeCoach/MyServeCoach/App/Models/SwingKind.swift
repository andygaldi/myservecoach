import Foundation

/// What the player hits: a real serve on court, or a shadow swing with no ball (practice at home).
/// A separate axis from `RecordingAngle`, so each angle works both ways.
enum SwingKind: String, CaseIterable, Identifiable, Sendable {
    case court
    case shadow

    var id: String { rawValue }

    /// The wire value of the backend's `swing` parameter. Kept equal to `rawValue` and persisted
    /// as it, like `RecordingAngle`.
    var apiValue: String { rawValue }

    var title: String {
        switch self {
        case .court: "On court"
        case .shadow: "Shadow swing"
        }
    }

    /// What one counted motion is called on screen: "Serve 2", "3 swings analyzed".
    var noun: String {
        switch self {
        case .court: "serve"
        case .shadow: "swing"
        }
    }

    var capitalizedNoun: String { noun.prefix(1).uppercased() + noun.dropFirst() }

    func counted(_ count: Int) -> String {
        "\(count) \(noun)\(count == 1 ? "" : "s")"
    }

    /// A session's camera angle, with "Shadow swing" beside it when it was one. Court sessions keep
    /// the angle alone, as they read before P7j.
    func describing(_ angleTitle: String) -> String {
        self == .shadow ? "\(angleTitle) · \(title)" : angleTitle
    }

    /// Reads a persisted value; sessions saved before the field existed carry the default
    /// `court`, and an unrecognized value falls back to it rather than hiding the session.
    init(persisted rawValue: String) {
        self = SwingKind(rawValue: rawValue) ?? .court
    }
}
