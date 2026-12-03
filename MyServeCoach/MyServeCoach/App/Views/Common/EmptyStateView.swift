import SwiftUI

struct EmptyStateView: View {
    let systemImage: String
    let headline: String
    let subheadline: String

    var body: some View {
        VStack(spacing: 16) {
            Image(systemName: systemImage)
                .font(.system(size: 48))
                .foregroundStyle(Theme.secondaryText)
            VStack(spacing: 6) {
                Text(headline)
                    .font(.displayTitle3)
                    .foregroundStyle(Theme.text)
                Text(subheadline)
                    .font(.subheadline)
                    .foregroundStyle(Theme.secondaryText)
                    .multilineTextAlignment(.center)
                    .padding(.horizontal, 32)
            }
        }
    }
}
