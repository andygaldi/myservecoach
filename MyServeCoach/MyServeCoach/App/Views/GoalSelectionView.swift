import SwiftUI

struct GoalSelectionView: View {
    let angle: RecordingAngle
    var onGoalSelected: (GoalDefinition) -> Void

    var body: some View {
        List(GoalCatalog.goals(for: angle)) { goal in
            Button(action: { onGoalSelected(goal) }) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(goal.displayName)
                        .font(.body)
                        .foregroundStyle(.primary)
                    Text(goal.phase)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }
        }
        .navigationTitle("Choose a Goal · \(angle.title)")
        .navigationBarTitleDisplayMode(.inline)
    }
}
