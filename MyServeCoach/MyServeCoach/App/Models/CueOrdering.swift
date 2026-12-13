import Foundation

enum CueOrderingConstants {
    /// Kovacs six-frame phase order — used to sort cues within a serve. Distinct from Lite's
    /// 3-case `ServePhase` enum (App/Models/ServePhase.swift); these are the raw backend phase
    /// key strings that conforming types' `phase` already carries.
    static let kovacsPhaseOrder = ["start", "release", "trophy_pose", "racket_drop", "contact", "finish"]
}

/// Common shape shared by `Cue` (network DTO, App/Services/Coaching/CoachingService.swift) and
/// `CueRecord` (SwiftData model, App/Models/SwiftData/CueRecord.swift) — lets both be sorted by
/// the same major-before-minor / Kovacs-phase-order comparator without duplicating it.
protocol CueOrdering {
    var ruleId: String { get }
    var phase: String { get }
    var severity: String { get }
}

extension CueOrderingConstants {
    /// Rules the backend has switched off (rules.json `enabled: false`) that old saved results can
    /// still carry. Hip drive at contact is hidden until a source such as Kovacs or a coaching
    /// video supports it, so no screen shows one, even from a serve scored before it was hidden.
    static let hiddenRuleIds: Set<String> = ["contact_left_hip_angle", "behind_server_contact_left_hip_angle"]
}

extension Array where Element: CueOrdering {
    /// The cues a person is shown: everything except the hidden rules.
    func withoutHiddenCues() -> [Element] {
        filter { !CueOrderingConstants.hiddenRuleIds.contains($0.ruleId) }
    }

    /// Major-before-minor, then Kovacs phase order within each severity.
    func sortedByCoachingPriority() -> [Element] {
        sorted { a, b in
            if a.severity != b.severity { return a.severity == "major" }
            let ai = CueOrderingConstants.kovacsPhaseOrder.firstIndex(of: a.phase) ?? CueOrderingConstants.kovacsPhaseOrder.count
            let bi = CueOrderingConstants.kovacsPhaseOrder.firstIndex(of: b.phase) ?? CueOrderingConstants.kovacsPhaseOrder.count
            return ai < bi
        }
    }
}

extension Cue: CueOrdering {}
extension CueRecord: CueOrdering {}
