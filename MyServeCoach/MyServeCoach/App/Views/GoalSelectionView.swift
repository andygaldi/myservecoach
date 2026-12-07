import SwiftUI

struct GoalSelectionView: View {
    let angle: RecordingAngle
    var swing: SwingKind = .court
    var onGoalSelected: (GoalDefinition) -> Void

    var body: some View {
        List(GoalCatalog.goals(for: angle, swing: swing)) { goal in
            Button(action: { onGoalSelected(goal) }) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(goal.displayName)
                        .font(.displayHeadline)
                        .foregroundStyle(Theme.text)
                    Text(goal.phase)
                        .font(.caption)
                        .foregroundStyle(Theme.secondaryText)
                }
            }
            .themedRow()
        }
        .themedScreen()
        .navigationTitle("Choose a Goal · \(swing.describing(angle.title))")
        .navigationBarTitleDisplayMode(.inline)
    }
}
