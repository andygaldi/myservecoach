import SwiftUI

struct ReferenceCarouselView: View {
    let frames: [ReferenceFrame]

    @State private var selection = 0

    var body: some View {
        if frames.isEmpty {
            Rectangle()
                .fill(Theme.courtLine)
                .aspectRatio(3.0 / 4.0, contentMode: .fit)
                .overlay {
                    VStack(spacing: 8) {
                        Image(systemName: "photo.slash")
                            .font(.title2)
                        Text("No reference available")
                            .font(.caption)
                    }
                    .foregroundStyle(Theme.secondaryText)
                }
        } else {
            TabView(selection: $selection) {
                ForEach(Array(frames.enumerated()), id: \.offset) { index, frame in
                    AsyncImage(url: frame.imageURL) { phase in
                        switch phase {
                        case .success(let image):
                            image.resizable().scaledToFill()
                        case .failure:
                            Rectangle().fill(Theme.courtLine)
                        case .empty:
                            ProgressView()
                        @unknown default:
                            Rectangle().fill(Theme.courtLine)
                        }
                    }
                    .clipped()
                    .tag(index)
                }
            }
            .tabViewStyle(.page(indexDisplayMode: frames.count == 1 ? .never : .automatic))
            .aspectRatio(3.0 / 4.0, contentMode: .fit)
            .clipped()
        }
    }
}
