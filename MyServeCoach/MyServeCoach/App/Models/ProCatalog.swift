import Foundation

/// What a pro reads at one goal's checkpoint: the target (the pro's median) and the match band a
/// pass must fall inside. Angles are degrees; the other metrics are torso lengths.
struct ProGoalTarget: Equatable, Sendable {
    let metric: String
    let target: Double
    let matchBand: [Double]

    var isAngle: Bool { metric.hasPrefix("angle") }

    /// The target as the goal list shows it, for example "106° (82°–129°)".
    var summary: String {
        guard matchBand.count == 2 else { return Self.format(target, isAngle: isAngle) }
        let low = Self.format(matchBand[0], isAngle: isAngle)
        let high = Self.format(matchBand[1], isAngle: isAngle)
        return "\(Self.format(target, isAngle: isAngle)) (\(low) to \(high))"
    }

    private static func format(_ value: Double, isAngle: Bool) -> String {
        isAngle ? "\(Int(value.rounded()))°" : String(format: "%.1f", value)
    }
}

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
    /// The attribution a profile built on a published dataset must carry (CC BY 4.0); `nil` for a
    /// pro measured from our own court-level footage. A pro with a credit is compared from the toss
    /// release on, not from before it.
    var credit: String?

    /// Per camera angle, then goal rule id: the pro's target for each checkpoint a goal can use.
    var goals: [String: [String: ProGoalTarget]] = [:]

    /// Per camera angle: the stretches of the serve the profile holds, which "Move like" goals can
    /// name, in the order of the serve (`MovementStretch.rawValue`).
    var movementStretches: [String: [String]] = [:]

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

    /// The pro's target for a goal, or `nil` for Standard or a goal the pro's profile leaves out.
    /// Set Goal compares against the pro only when this is non-nil.
    func goalTarget(proId: String?, angle: RecordingAngle, ruleId: String) -> ProGoalTarget? {
        pro(id: proId)?.goals[angle.apiValue]?[ruleId]
    }

    /// The "Move like" goals the picked pro offers for an angle: one per stretch the profile holds.
    /// Trophy pose to contact is offered in a shadow swing only with a racket in hand, because a
    /// swing without one does not show where the racket drops (Linear MYS-88). Empty for Standard.
    func movementGoals(proId: String?, angle: RecordingAngle, swing: SwingKind, racket: Bool) -> [GoalDefinition] {
        guard let pro = pro(id: proId) else { return [] }
        return (pro.movementStretches[angle.apiValue] ?? [])
            .compactMap { MovementStretch(rawValue: $0) }
            .filter { swing == .court || racket || $0 != .trophyPoseToContact }
            .map { GoalDefinition.moveLike(proName: pro.name, stretch: $0, angle: angle) }
    }

    func pro(id: String?) -> ProProfile? {
        guard let id else { return nil }
        return pros.first { $0.id == id }
    }

    private struct File: Decodable {
        struct Pro: Decodable {
            struct View: Decodable {
                struct Goal: Decodable {
                    let metric: String
                    let target: Double
                    let matchBand: [Double]
                    enum CodingKeys: String, CodingKey {
                        case metric, target
                        case matchBand = "match_band"
                    }
                }
                let skeleton: [String: [String: [Double]]]
                let goals: [String: Goal]
                let movementStretches: [String]?
                enum CodingKeys: String, CodingKey {
                    case skeleton, goals
                    case movementStretches = "movement_stretches"
                }
            }
            let id: String
            let name: String
            let credit: String?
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
            ProProfile(
                id: pro.id, name: pro.name, skeletons: pro.views.mapValues(\.skeleton), credit: pro.credit,
                goals: pro.views.mapValues { view in
                    view.goals.mapValues { ProGoalTarget(metric: $0.metric, target: $0.target, matchBand: $0.matchBand) }
                },
                movementStretches: pro.views.mapValues { $0.movementStretches ?? [] }
            )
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
