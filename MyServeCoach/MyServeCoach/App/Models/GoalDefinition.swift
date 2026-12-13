import Foundation

struct GoalDefinition: Identifiable, Hashable, Sendable {
    let ruleId: String
    let displayName: String
    let phase: String
    /// The camera angle this goal's rule is calibrated for; the backend refuses a goal sent with
    /// the other angle's view.
    let angle: RecordingAngle
    /// True when the goal's rule reads the ball or the release phase, which the ball sets. The
    /// backend skips those rules for a shadow swing (rules.py `skipped_in_shadow`), so they are not
    /// offered then.
    var readsBall: Bool = false
    /// Set for a "Move like <pro>" goal: the stretch of the serve it compares with the pro.
    var movementStretch: MovementStretch?
    var id: String { ruleId }

    var isMovement: Bool { movementStretch != nil }
}

/// A stretch of the serve a "Move like" goal compares with a pro. The raw value is the backend's
/// stretch name, and the goal's rule id is `move_like_` plus it.
enum MovementStretch: String, Sendable {
    case startToTrophyPose = "start_to_trophy_pose"
    case releaseToTrophyPose = "release_to_trophy_pose"
    case trophyPoseToContact = "trophy_pose_to_contact"

    var ruleId: String { "move_like_\(rawValue)" }

    /// How the goal list and the cue name the stretch.
    var title: String {
        switch self {
        case .startToTrophyPose: "start to trophy pose"
        case .releaseToTrophyPose: "toss release to trophy pose"
        case .trophyPoseToContact: "trophy pose to contact"
        }
    }

    /// The serve phase the goal's still is taken at: where the stretch ends.
    var endPhase: String { self == .trophyPoseToContact ? "contact" : "trophy_pose" }
}

extension GoalDefinition {
    /// "Move like Alcaraz, start to trophy pose": the pro's surname, as the spoken cues use.
    static func moveLike(proName: String, stretch: MovementStretch, angle: RecordingAngle) -> GoalDefinition {
        let surname = proName.split(separator: " ").last.map(String.init) ?? proName
        return GoalDefinition(
            ruleId: stretch.ruleId, displayName: "Move like \(surname), \(stretch.title)", phase: stretch.endPhase,
            angle: angle, movementStretch: stretch
        )
    }
}

/// Every `ruleId` here must match a `backend/rules.json` id verbatim — checked manually (Group 8's
/// cross-cutting verification), not synced automatically. The backend's `/v1/goal/session/chunk`
/// and `/v1/analyze` both 400 on an unrecognized `goal_rule_id`, so a drift here fails loudly at
/// runtime rather than silently.
enum GoalCatalog {
    /// Every goal, open side first; `goals(for:swing:)` is what the picker shows.
    static let all: [GoalDefinition] = [
        GoalDefinition(ruleId: "release_toss_arm_straight", displayName: "Toss arm straight at release", phase: "release", angle: .openSide, readsBall: true),
        GoalDefinition(ruleId: "release_toss_hand_eye_height", displayName: "Toss height at eye level", phase: "release", angle: .openSide, readsBall: true),
        GoalDefinition(ruleId: "trophy_hitting_elbow_shoulder_line", displayName: "Trophy pose elbow line", phase: "trophy_pose", angle: .openSide),
        GoalDefinition(ruleId: "trophy_toss_arm_straight", displayName: "Trophy pose toss arm straight", phase: "trophy_pose", angle: .openSide),
        GoalDefinition(ruleId: "trophy_toss_arm_vertical", displayName: "Trophy pose toss arm vertical", phase: "trophy_pose", angle: .openSide),
        GoalDefinition(ruleId: "racket_drop_ball_height", displayName: "Racket drop toss height", phase: "racket_drop", angle: .openSide, readsBall: true),
        GoalDefinition(ruleId: "racket_drop_ball_front", displayName: "Racket drop toss placement", phase: "racket_drop", angle: .openSide, readsBall: true),
        GoalDefinition(ruleId: "contact_shoulders_stacked", displayName: "Shoulders stacked at contact", phase: "contact", angle: .openSide),
        // Goal-only: the backend never reports it as a fault in Assessment. It reads the most
        // backward lean from 0.2 s before trophy pose to contact, so it needs no ball.
        GoalDefinition(ruleId: "chest_to_the_sky", displayName: "Chest to the sky", phase: "contact", angle: .openSide),

        // Behind the server. Release has none; the toss arm rules that Assessment still
        // reads from behind are not goals.
        GoalDefinition(ruleId: "behind_server_trophy_hitting_elbow_torso", displayName: "Trophy pose hitting elbow out from torso", phase: "trophy_pose", angle: .behindServer),
        GoalDefinition(ruleId: "behind_server_racket_drop_ball_height", displayName: "Racket drop toss height", phase: "racket_drop", angle: .behindServer, readsBall: true),
        GoalDefinition(ruleId: "behind_server_racket_drop_racket_depth", displayName: "Racket drop depth down the back", phase: "racket_drop", angle: .behindServer),
        GoalDefinition(ruleId: "behind_server_racket_drop_ball_left_right", displayName: "Racket drop toss left and right", phase: "racket_drop", angle: .behindServer, readsBall: true),
        GoalDefinition(ruleId: "behind_server_contact_shoulder_angle", displayName: "Shoulder angle at contact", phase: "contact", angle: .behindServer),
    ]

    static func goals(for angle: RecordingAngle, swing: SwingKind = .court) -> [GoalDefinition] {
        all.filter { $0.angle == angle && (swing == .court || !$0.readsBall) }
    }
}
