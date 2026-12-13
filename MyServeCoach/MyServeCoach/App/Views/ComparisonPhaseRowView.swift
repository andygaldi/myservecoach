import SwiftUI

struct ComparisonPhaseRowView: View {
    let phaseLabel: String
    let userImage: UIImage?
    let referenceFrames: [ReferenceFrame]

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(phaseLabel)
                .font(.displayHeadline)
                .foregroundStyle(Theme.text)
            HStack(spacing: 12) {
                VStack(spacing: 4) {
                    Group {
                        if let image = userImage {
                            Image(uiImage: image)
                                .resizable()
                                .scaledToFit()
                        } else {
                            Rectangle()
                                .fill(Theme.courtLine)
                        }
                    }
                    .aspectRatio(3.0 / 4.0, contentMode: .fit)
                    Text("You")
                        .font(.caption)
                        .foregroundStyle(Theme.secondaryText)
                }
                VStack(spacing: 4) {
                    ReferenceCarouselView(frames: referenceFrames)
                    Text("Reference")
                        .font(.caption)
                        .foregroundStyle(Theme.secondaryText)
                }
            }
            Rectangle().fill(Theme.courtLine).frame(height: 1)
        }
    }
}
