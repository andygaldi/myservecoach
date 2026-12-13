import AVFoundation
import SwiftUI

/// The side-by-side replay: the player's clip with their skeleton beside the pro's moving skeleton
/// (points only, never pro video), one timeline with each one's events, slow motion and scrubbing.
struct ReplayView: View {
    let content: ReplayContent
    @State private var model: ReplayModel
    @Environment(\.dismiss) private var dismiss

    init(content: ReplayContent) {
        self.content = content
        _model = State(initialValue: ReplayModel(content: content))
    }

    var body: some View {
        NavigationStack {
            VStack(spacing: 14) {
                panels
                ReplayTimelineView(model: model)
                controls
            }
            .padding()
            .themedScreen()
            .navigationTitle(content.title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
        }
        .onDisappear { model.stop() }
    }

    private var panels: some View {
        HStack(spacing: 8) {
            ReplayPanel(title: "You") {
                ZStack {
                    PlayerLayerView(player: model.player)
                    SkeletonCanvas(
                        joints: model.timeline.userJoints(atTimeline: model.time), color: .white,
                        aspect: model.timeline.replay.frames.first?.aspectRatio
                            ?? ProSkeletonGeometry.defaultAspectRatio
                    )
                }
            }
            if let proName = model.proName {
                ReplayPanel(title: proName) {
                    ProSkeletonCanvas(joints: model.timeline.proJoints(atTimeline: model.time, lineUp: model.lineUp))
                        .background(Theme.scoreboardPlate)
                }
            }
        }
        .frame(maxHeight: .infinity)
    }

    private var controls: some View {
        VStack(spacing: 10) {
            HStack(spacing: 20) {
                Button { model.restart() } label: { Image(systemName: "backward.end.fill") }
                    .accessibilityLabel("Back to toss release")
                Button { model.togglePlay() } label: {
                    Image(systemName: model.isPlaying ? "pause.fill" : "play.fill").font(.title)
                }
                .accessibilityLabel(model.isPlaying ? "Pause" : "Play")
                Toggle("0.25×", isOn: $model.slowMotion)
                    .toggleStyle(.button)
                    .accessibilityLabel("Slow motion, quarter speed")
            }
            .foregroundStyle(Theme.primary)
            if model.proName != nil {
                Toggle("Line up phases", isOn: $model.lineUp)
                    .disabled(!model.timeline.canLineUp)
                    .tint(Theme.primary)
            }
        }
    }
}

/// A titled 9:16 window; both sides of the replay share one aspect so the skeletons compare at one
/// size.
private struct ReplayPanel<Content: View>: View {
    let title: String
    @ViewBuilder var content: Content

    var body: some View {
        VStack(spacing: 4) {
            Text(title)
                .font(.caption.weight(.semibold))
                .foregroundStyle(Theme.secondaryText)
                .lineLimit(1)
            content
                .aspectRatio(9.0 / 16.0, contentMode: .fit)
                .background(.black)
                .clipShape(RoundedRectangle(cornerRadius: 8))
        }
    }
}

private struct PlayerLayerView: UIViewRepresentable {
    let player: AVPlayer

    final class LayerView: UIView {
        override static var layerClass: AnyClass { AVPlayerLayer.self }
        var playerLayer: AVPlayerLayer { layer as! AVPlayerLayer }  // swiftlint:disable:this force_cast
    }

    func makeUIView(context: Context) -> LayerView {
        let view = LayerView()
        view.playerLayer.player = player
        view.playerLayer.videoGravity = .resizeAspect
        return view
    }

    func updateUIView(_ uiView: LayerView, context: Context) {}
}

/// The player's joints over the clip, normalized with y up as the backend sends them. The clip is
/// shown aspect-fit in the panel, so the joints are drawn into the same fitted rect.
private struct SkeletonCanvas: View {
    let joints: [String: CGPoint]?
    let color: Color
    /// Width over height of the frames the joints were read from, which is the clip's own shape.
    let aspect: Double

    var body: some View {
        Canvas { context, size in
            guard let joints else { return }
            let rect = PoseSkeletonGeometry.fittedRect(
                imageSize: CGSize(width: aspect, height: 1), in: CGRect(origin: .zero, size: size)
            )
            let points = joints.mapValues { PoseSkeletonGeometry.point($0, in: rect) }
            ReplayDrawing.draw(points, in: &context, color: color, lineWidth: 3)
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

/// The pro's skeleton, in torso lengths from the mid-hip, drawn at one fixed scale and place so its
/// motion reads on its own.
private struct ProSkeletonCanvas: View {
    let joints: [String: CGPoint]?

    var body: some View {
        Canvas { context, size in
            guard let joints else { return }
            let scale = size.height / ReplayDrawing.torsoLengthsTall
            let hip = CGPoint(x: size.width / 2, y: size.height * 0.62)
            let points = joints.mapValues { CGPoint(x: hip.x + $0.x * scale, y: hip.y - $0.y * scale) }
            ReplayDrawing.draw(points, in: &context, color: Theme.ball, lineWidth: 3)
        }
        .accessibilityLabel("Pro skeleton")
    }
}

enum ReplayDrawing {
    /// How many torso lengths the pro's panel is tall: enough for the arms raised at contact.
    static let torsoLengthsTall = 4.2

    static func draw(_ points: [String: CGPoint], in context: inout GraphicsContext, color: Color, lineWidth: CGFloat) {
        var bones = Path()
        for (a, b) in PoseSkeletonGeometry.bones {
            guard let pa = points[a], let pb = points[b] else { continue }
            bones.move(to: pa)
            bones.addLine(to: pb)
        }
        context.stroke(bones, with: .color(.black.opacity(0.5)), 
                       style: StrokeStyle(lineWidth: lineWidth + 2, lineCap: .round))
        context.stroke(bones, with: .color(color), style: StrokeStyle(lineWidth: lineWidth, lineCap: .round))
        for name in PoseSkeletonGeometry.jointNames + ["nose"] {
            guard let p = points[name] else { continue }
            context.fill(Path(ellipseIn: CGRect(x: p.x - 3.5, y: p.y - 3.5, width: 7, height: 7)), with: .color(color))
        }
    }
}

/// Two lanes of events, the player's above the pro's, with a playhead the finger can drag.
struct ReplayTimelineView: View {
    let model: ReplayModel

    private let laneHeight: CGFloat = 46
    private let sideInset: CGFloat = 12

    var body: some View {
        let timeline = model.timeline
        let proTicks = timeline.proTicks(lineUp: model.lineUp)
        let laneCount: CGFloat = model.proName == nil ? 1 : 2
        GeometryReader { proxy in
            let width = proxy.size.width
            ZStack(alignment: .topLeading) {
                Rectangle()
                    .fill(Theme.text)
                    .frame(width: 2, height: proxy.size.height)
                    .offset(x: x(forTime: model.time, width: width) - 1)
                    .allowsHitTesting(false)
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 2) {
                    lane(title: "You", ticks: timeline.userTicks, color: Theme.primary, width: width)
                    if model.proName != nil {
                        lane(title: model.proName ?? "", ticks: proTicks, color: Theme.minor, width: width)
                    }
                }
            }
            .contentShape(Rectangle())
            .gesture(
                DragGesture(minimumDistance: 0, coordinateSpace: .local)
                    .onChanged { value in model.scrub(to: time(atX: value.location.x, width: width)) }
                    .onEnded { _ in model.endScrub() }
            )
        }
        .frame(height: laneCount * (laneHeight + 2))
        .accessibilityElement()
        .accessibilityLabel("Replay timeline")
        .accessibilityValue(String(format: "%.2f seconds from toss release", model.time))
        .accessibilityAdjustableAction { direction in
            let step = 0.1
            model.scrub(to: model.time + (direction == .increment ? step : -step))
        }
    }

    private func x(forTime time: Double, width: CGFloat) -> CGFloat {
        let span = model.timeline.span
        let fraction = (time - span.lowerBound) / max(span.upperBound - span.lowerBound, 0.001)
        return sideInset + CGFloat(fraction) * max(width - 2 * sideInset, 1)
    }

    private func time(atX x: CGFloat, width: CGFloat) -> Double {
        let span = model.timeline.span
        let fraction = Double((x - sideInset) / max(width - 2 * sideInset, 1))
        return span.lowerBound + min(max(fraction, 0), 1) * (span.upperBound - span.lowerBound)
    }

    private func lane(title: String, ticks: [ReplayTick], color: Color, width: CGFloat) -> some View {
        Canvas { context, size in
            let baseline = size.height - 8
            var line = Path()
            line.move(to: CGPoint(x: sideInset, y: baseline))
            line.addLine(to: CGPoint(x: size.width - sideInset, y: baseline))
            context.stroke(line, with: .color(Theme.courtLine), lineWidth: 2)
            var rowEnds: [CGFloat] = [-.infinity, -.infinity]
            for tick in ticks {
                let tx = x(forTime: tick.time, width: width)
                var mark = Path()
                mark.move(to: CGPoint(x: tx, y: baseline - 8))
                mark.addLine(to: CGPoint(x: tx, y: baseline + 5))
                context.stroke(mark, with: .color(color), lineWidth: 3)
                let labelWidth = CGFloat(tick.label.count) * 6.2 + 8
                // Events that fall close together stack their labels in a second row.
                guard let row = rowEnds.firstIndex(where: { tx - labelWidth / 2 >= $0 }) else { continue }
                rowEnds[row] = tx + labelWidth / 2
                let labelY = baseline - 16 - CGFloat(row) * 12
                // The playhead runs behind the labels; a backing keeps it from striking through a word.
                context.fill(
                    Path(CGRect(x: tx - labelWidth / 2, y: labelY - 7, width: labelWidth, height: 14)),
                    with: .color(Theme.background)
                )
                context.draw(
                    Text(tick.label).font(.system(size: 10, weight: .semibold)).foregroundStyle(color),
                    at: CGPoint(x: tx, y: labelY)
                )
            }
        }
        .frame(height: laneHeight)
        .accessibilityHidden(true)
        .overlay(alignment: .topLeading) {
            Text(title).font(.caption2).foregroundStyle(Theme.secondaryText).padding(.leading, sideInset)
        }
    }
}

/// Opens the replay full screen from a results row.
struct ReplayButton: View {
    let content: ReplayContent
    @State private var presented = false

    var body: some View {
        Button { presented = true } label: {
            Label(content.pro.map { "Replay beside \($0.name)" } ?? "Replay", systemImage: "play.rectangle")
                .font(.subheadline.weight(.semibold))
        }
        .buttonStyle(.bordered)
        .tint(Theme.primary)
        .fullScreenCover(isPresented: $presented) { ReplayView(content: content) }
    }
}
