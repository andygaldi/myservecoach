import SwiftData
import SwiftUI

struct SetGoalRecordingView: View {
    let goal: GoalDefinition
    let swing: SwingKind
    let proId: String?
    var racket: Bool = false
    var onDone: () -> Void

    @Environment(\.modelContext) private var modelContext
    @State private var viewModel: SetGoalSessionViewModel
    /// The replay a "Move like" session ends on; set once, when the summary first appears.
    @State private var closingReplay: ReplayContent?
    @State private var closingReplayShown = false

    init(goal: GoalDefinition, swing: SwingKind = .court, proId: String? = nil, racket: Bool = false, onDone: @escaping () -> Void) {
        self.goal = goal
        self.swing = swing
        self.proId = proId
        self.racket = racket
        self.onDone = onDone
        _viewModel = State(initialValue: SetGoalSessionViewModel(goal: goal, swing: swing, proId: proId, racket: racket))
    }

    var body: some View {
        #if targetEnvironment(simulator)
        SimulatorPlaceholderView()
        #else
        ZStack {
            CameraPreviewView(session: viewModel.cameraViewModel.session)
                .ignoresSafeArea()

            VStack {
                HStack {
                    Spacer()
                    Button(action: { viewModel.cameraViewModel.toggleCamera() }) {
                        Image(systemName: "camera.rotate")
                            .font(.title2)
                            .foregroundStyle(.white)
                            .padding(10)
                            .background(.ultraThinMaterial, in: Circle())
                    }
                    .disabled(viewModel.isRecording)
                }
                .padding()

                if viewModel.isRecording {
                    tallyHeader
                }

                if let error = viewModel.errorMessage {
                    Text(error)
                        .foregroundStyle(.white)
                        .font(.caption)
                        .padding(8)
                        .background(Theme.major, in: RoundedRectangle(cornerRadius: 8))
                }

                Spacer()

                recordingControls
            }
            .padding()
        }
        .task {
            await viewModel.cameraViewModel.startSession()
        }
        .onDisappear {
            viewModel.cameraViewModel.stopSession()
        }
        .sheet(isPresented: summaryPresented) {
            summarySheet
        }
        .toolbar(.hidden, for: .tabBar)
        #endif
    }

    private var tallyHeader: some View {
        Text("\(viewModel.passCount)/\(viewModel.attemptCount) passed")
            .font(.displayTitle3)
            .scoreboard()
    }

    private var recordingControls: some View {
        Button(action: {
            if viewModel.isRecording {
                viewModel.stopSession()
            } else {
                viewModel.startSession()
            }
        }) {
            Label(
                viewModel.isRecording ? "Stop" : "Start Session",
                systemImage: viewModel.isRecording ? "stop.circle.fill" : "video.circle.fill"
            )
            .font(.displayTitle3)
            .foregroundStyle(Theme.onPrimary)
            .padding()
            .frame(maxWidth: .infinity)
            .background(viewModel.isRecording ? Theme.major : Theme.primary)
            .clipShape(RoundedRectangle(cornerRadius: 12))
        }
        .disabled(viewModel.isFinalizing)
    }

    private var summaryPresented: Binding<Bool> {
        Binding(
            get: { !viewModel.isFinalizing && !viewModel.isRecording && !viewModel.attempts.isEmpty },
            set: { _ in }
        )
    }

    private var summarySheet: some View {
        NavigationStack {
            List(viewModel.attempts) { attempt in
                GoalAttemptRowView(
                    segmentIndex: attempt.segmentIndex,
                    passed: attempt.passed,
                    spokenCue: attempt.spokenCue,
                    measured: attempt.measured,
                    swingKind: swing,
                    stillImage: attempt.stillImage,
                    poseFrame: attempt.phaseFrame?.frame,
                    detections: attempt.phaseFrame?.detections ?? [],
                    highlightedCue: attempt.cue,
                    replay: viewModel.replay(for: attempt)
                )
                .themedRow()
            }
            .themedScreen()
            .goalScreenTitle("Session Summary · \(goal.angle.title)", swing: swing)
            .navigationBarTitleDisplayMode(.inline)
            .fullScreenCover(item: $closingReplay) { ReplayView(content: $0) }
            .onAppear {
                if !closingReplayShown {
                    closingReplayShown = true
                    closingReplay = viewModel.closingReplay()
                }
            }
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        viewModel.persist(to: modelContext)
                        onDone()
                    }
                }
                ToolbarItem(placement: .cancellationAction) {
                    Button("Discard") {
                        viewModel.discard()
                        onDone()
                    }
                }
            }
        }
    }
}
