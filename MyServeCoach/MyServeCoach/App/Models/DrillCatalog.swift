import Foundation

/// The one-line drill under a cue (P7n part 2), read from `Drills.json`, which
/// `backend/tools/export_app_drills.py` writes from the backend's drill table. The Set Goal list
/// and results saved before drills existed have no analysis response to read from, so every screen
/// looks a drill up here by rule id.
struct DrillCatalog: Sendable {
    struct Drill: Equatable, Sendable {
        let id: String
        let text: String
    }

    private let drills: [String: Drill]

    init(drills: [String: Drill]) {
        self.drills = drills
    }

    init(jsonData: Data) throws {
        struct File: Decodable {
            struct Entry: Decodable {
                let id: String
                let text: String
            }
            let drills: [String: Entry]
        }
        let file = try JSONDecoder().decode(File.self, from: jsonData)
        drills = file.drills.mapValues { Drill(id: $0.id, text: $0.text) }
    }

    /// `nil` for a rule with no drill.
    func drill(forRuleId ruleId: String) -> Drill? {
        drills[ruleId]
    }

    /// The bundled catalog. A missing or unreadable file shows no drill lines rather than stopping the app.
    static let bundled: DrillCatalog = {
        guard let url = Bundle.main.url(forResource: "Drills", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let catalog = try? DrillCatalog(jsonData: data) else {
            print("[DrillCatalog] Drills.json could not be read; no drill lines are shown")
            return DrillCatalog(drills: [:])
        }
        return catalog
    }()
}
