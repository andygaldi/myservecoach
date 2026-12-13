import AVFoundation
import AVKit
import CoreMedia
import SwiftUI

struct PhaseReviewView: View {
    let viewModel: PhaseReviewViewModel
    let onCancel: () -> Void

    @State private var currentTime: CMTime = .zero
    @State private var player: AVPlayer?
    @State private var referenceFrameViewModel: ReferenceFrameViewModel?
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(spacing: 0) {
            header
            thumbnailArea
            playerArea
            Spacer(minLength: 0)
            bottomToolbar
        }
        .background(Theme.background.ignoresSafeArea())
        .navigationBarBackButtonHidden()
        .navigationBarTitleDisplayMode(.inline)
        .toolbar(.hidden, for: .tabBar)
        .toolbar {
            ToolbarItem(placement: .cancellationAction) {
                Button("Cancel") {
                    onCancel()
                    dismiss()
                }
            }
        }
        .navigationDestination(item: $referenceFrameViewModel) { vm in
            ReferenceFrameFetchView(viewModel: vm, onFinish: onCancel)
        }
        .task(id: viewModel.currentStepIndex) {
            await setupOrSeek()
        }
    }

    // MARK: - Subviews

    private var header: some View {
        VStack(spacing: 4) {
            Text(viewModel.currentPhase.rawValue)
                .font(.displayTitle)
                .foregroundStyle(Theme.text)
            Text("Step \(viewModel.currentStepIndex + 1) of \(ServePhase.allCases.count)")
                .font(.subheadline)
                .foregroundStyle(Theme.secondaryText)
            if viewModel.allPhasesAreFallback {
                Text("No pose detected — pick manually")
                    .font(.caption)
                    .foregroundStyle(Theme.minor)
            }
        }
        .padding(.vertical, 12)
    }

    private var thumbnailArea: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 12)
                .fill(Theme.courtLine)
                .frame(height: 100)
            if let thumb = viewModel.confirmedThumbnails[viewModel.currentPhase] {
                Image(uiImage: thumb)
                    .resizable()
                    .scaledToFill()
                    .frame(height: 100)
                    .clipped()
                    .clipShape(RoundedRectangle(cornerRadius: 12))
            } else {
                Image(systemName: "photo")
                    .font(.largeTitle)
                    .foregroundStyle(Theme.secondaryText)
            }
        }
        .padding(.horizontal)
        .padding(.bottom, 8)
    }

    @ViewBuilder
    private var playerArea: some View {
        if let player {
            VideoPlayerView(player: player, currentTime: $currentTime)
                .frame(maxHeight: 300)
        }
    }

    private var bottomToolbar: some View {
        let isLastStep = viewModel.currentStepIndex == ServePhase.allCases.count - 1
        let noPhasesConfirmed = viewModel.confirmedTimestamps.isEmpty

        return VStack(spacing: 4) {
            HStack {
                Button {
                    if viewModel.currentStepIndex == 0 {
                        onCancel()
                        dismiss()
                    } else {
                        viewModel.retreat()
                    }
                } label: {
                    Label("Back", systemImage: "chevron.left")
                }

                Spacer()

                Button("Use This Frame") {
                    if !isLastStep {
                        viewModel.setFrame(at: currentTime)
                        viewModel.advance()
                    } else {
                        Task { @MainActor in
                            await viewModel.setFrameAndAwaitThumbnail(at: currentTime)
                            let frames = viewModel.confirmedPhaseFrames()
                            referenceFrameViewModel = ReferenceFrameViewModel(
                                confirmedFrames: frames,
                                inputType: viewModel.inputType,
                                videoURL: (viewModel.videoAsset as? AVURLAsset)?.url
                            )
                        }
                    }
                }
                .buttonStyle(.borderedProminent)
                .disabled(isLastStep && noPhasesConfirmed)
            }
            if isLastStep && noPhasesConfirmed {
                Text("Confirm at least one phase to continue.")
                    .font(.caption)
                    .foregroundStyle(Theme.secondaryText)
            }
        }
        .padding()
    }

    // MARK: - Player

    private func setupOrSeek() async {
        if player == nil {
            player = AVPlayer(playerItem: AVPlayerItem(asset: viewModel.videoAsset))
        }
        let seekTime = viewModel.initialSeekTime(for: viewModel.currentPhase)
        let tolerance = CMTime(value: 1, timescale: 10)
        await player?.seek(to: seekTime, toleranceBefore: .zero, toleranceAfter: tolerance)
        guard !Task.isCancelled else { return }
    }
}
