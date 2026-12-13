import Foundation

/// A professional the player can mimic: the name shown in the picker and the median skeleton the
/// results draw over each phase frame. Targets and bands are not here; they come back in each
/// analysis response, so one source (the backend's profile) sets them.
struct ProProfile: Identifiable, Equatable, Sendable {
    let id: String
    let name: String
    /// Per camera angle (`RecordingAngle.apiValue`), then phase, then joint: [x, y] relative to
    /// the mid-hip in torso lengths, y up, a right-handed server (a left-hander's footage was
    /// mirrored before it was measured).
    let skeletons: [String: [String: [String: [Double]]]]

    func hasProfile(for angle: RecordingAngle) -> Bool {
        skeletons[angle.apiValue] != nil
    }

    func skeleton(phase: String, angle: RecordingAngle) -> [String: [Double]]? {
        skeletons[angle.apiValue]?[phase]
    }
}

/// The pros the app ships, read from `ProProfiles.json`, which `backend/tools/export_app_pros.py`
/// writes from the backend's profiles so the picker never offers a pro the engine would reject.
struct ProCatalog: Sendable {
    let pros: [ProProfile]

    /// The pros with a profile for `angle`, in the file's order.
    func pros(for angle: RecordingAngle) -> [ProProfile] {
        pros.filter { $0.hasProfile(for: angle) }
    }

    /// A pro's skeleton per phase for an angle; `nil` for Standard or a pro the catalog lacks.
    func skeletons(proId: String?, angle: RecordingAngle) -> [String: [String: [Double]]]? {
        pro(id: proId)?.skeletons[angle.apiValue]
    }

    func pro(id: String?) -> ProProfile? {
        guard let id else { return nil }
        return pros.first { $0.id == id }
    }

    private struct File: Decodable {
        struct Pro: Decodable {
            struct View: Decodable {
                let skeleton: [String: [String: [Double]]]
            }
            let id: String
            let name: String
            let views: [String: View]
        }
        let pros: [Pro]
    }

    init(pros: [ProProfile]) {
        self.pros = pros
    }

    init(jsonData: Data) throws {
        let file = try JSONDecoder().decode(File.self, from: jsonData)
        self.pros = file.pros.map { pro in
            ProProfile(id: pro.id, name: pro.name, skeletons: pro.views.mapValues(\.skeleton))
        }
    }

    /// The bundled catalog. A missing or unreadable file leaves the picker with Standard alone
    /// rather than stopping the app.
    static let bundled: ProCatalog = {
        guard let url = Bundle.main.url(forResource: "ProProfiles", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let catalog = try? ProCatalog(jsonData: data) else {
            print("[ProCatalog] ProProfiles.json could not be read; only Standard is offered")
            return ProCatalog(pros: [])
        }
        return catalog
    }()
}
