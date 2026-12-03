import SwiftUI

struct LoadingOverlayView: View {
    let message: String

    var body: some View {
        ZStack {
            Theme.text.opacity(0.4)
                .ignoresSafeArea()
            VStack(spacing: 16) {
                ProgressView()
                    .progressViewStyle(.circular)
                    .tint(Theme.onPrimary)
                    .scaleEffect(1.4)
                Text(message)
                    .font(.subheadline.weight(.medium))
                    .foregroundStyle(Theme.onPrimary)
            }
            .padding(28)
            .background(Theme.primary, in: RoundedRectangle(cornerRadius: 16))
        }
    }
}
