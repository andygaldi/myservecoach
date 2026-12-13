import SwiftUI

struct GoalSelectionView: View {
    let angle: RecordingAngle
    var swing: SwingKind = .court
    /// The picked pro, or `nil` for Standard. A goal the pro has a target for shows it under the name.
    var pro: ProProfile?
    var proCatalog: ProCatalog = .bundled
    /// "Move like <pro>" goals, listed above the angle's own goals; empty for Standard.
    var movementGoals: [GoalDefinition] = []
    var onGoalSelected: (GoalDefinition) -> Void

    var body: some View {
        List(movementGoals + GoalCatalog.goals(for: angle, swing: swing)) { goal in
            Button(action: { onGoalSelected(goal) }) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(goal.displayName)
                        .font(.displayHeadline)
                        .foregroundStyle(Theme.text)
                    Text(goal.isMovement ? "movement" : goal.phase)
                        .font(.caption)
                        .foregroundStyle(Theme.secondaryText)
                    if let pro, let target = proCatalog.goalTarget(proId: pro.id, angle: angle, ruleId: goal.ruleId) {
                        Text("\(pro.name): \(target.summary)")
                            .font(.caption)
                            .foregroundStyle(Theme.primary)
                    }
                    if let drill = DrillCatalog.bundled.drill(forRuleId: goal.ruleId) {
                        DrillLine(text: drill.text)
                    }
                }
            }
            .themedRow()
        }
        .themedScreen()
        .goalScreenTitle("Choose a Goal · \(angle.title)", swing: swing)
        .navigationBarTitleDisplayMode(.inline)
    }
}

extension View {
    /// A navigation title for a goal screen, with "Shadow swing" as a subtitle under it. A subtitle
    /// rather than a longer title: the inline title has room for the angle but cuts off "Shadow
    /// swing" after it. Subtitles need iOS 26; earlier systems keep it in the title.
    @ViewBuilder
    func goalScreenTitle(_ title: String, swing: SwingKind) -> some View {
        if swing == .shadow {
            if #available(iOS 26.0, *) {
                navigationTitle(title).navigationSubtitle(swing.title)
            } else {
                navigationTitle("\(title) · \(swing.title)")
            }
        } else {
            navigationTitle(title)
        }
    }
}
