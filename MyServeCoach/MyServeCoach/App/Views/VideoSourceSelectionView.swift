import SwiftUI
import PhotosUI

struct VideoSourceSelectionView: View {
    @Bindable var viewModel: VideoSourceSelectionViewModel
    @State private var pickerItem: PhotosPickerItem?
    @Environment(\.openURL) private var openURL

    var body: some View {
        NavigationStack {
            VStack(spacing: 32) {
                Spacer()

                VStack(spacing: 8) {
                    BallEmblem()
                    Text("Add a Serve")
                        .font(.displayLargeTitle)
                        .foregroundStyle(Theme.text)
                    Text("Record a new serve or pick a clip from your library.")
                        .font(.subheadline)
                        .foregroundStyle(Theme.secondaryText)
                        .multilineTextAlignment(.center)
                        .padding(.horizontal)
                    StripeDivider()
                        .padding(.top, 8)
                }

                Picker("Mode", selection: $viewModel.selectedMode) {
                    ForEach(SessionMode.allCases) { mode in
                        Text(mode.rawValue).tag(mode)
                    }
                }
                .pickerStyle(.segmented)
                .padding(.horizontal)

                if viewModel.selectedMode == .pro2D {
                    Picker("Workflow", selection: $viewModel.selectedWorkflow) {
                        ForEach(ProWorkflow.allCases) { workflow in
                            Text(workflow.rawValue).tag(workflow)
                        }
                    }
                    .pickerStyle(.segmented)
                    .padding(.horizontal)

                    Picker("Camera angle", selection: $viewModel.selectedAngle) {
                        ForEach(RecordingAngle.allCases) { angle in
                            Text(angle.title).tag(angle)
                        }
                    }
                    .pickerStyle(.segmented)
                    .padding(.horizontal)

                    HStack {
                        Text("Mimic")
                            .font(.subheadline)
                            .foregroundStyle(Theme.secondaryText)
                        Spacer()
                        Picker("Mimic", selection: $viewModel.mimicSelection) {
                            Text("Standard").tag(String?.none)
                            ForEach(viewModel.availablePros) { pro in
                                Text(pro.name).tag(String?.some(pro.id))
                            }
                        }
                        .pickerStyle(.menu)
                        .tint(Theme.primary)
                    }
                    .padding(.horizontal)

                    if let credit = viewModel.mimicCredit {
                        Text(credit)
                            .font(.caption)
                            .foregroundStyle(Theme.secondaryText)
                            .padding(.horizontal)
                    }

                    VStack(spacing: 6) {
                        Picker("Swing", selection: $viewModel.selectedSwing) {
                            ForEach(SwingKind.allCases) { swing in
                                Text(swing.title).tag(swing)
                            }
                        }
                        .pickerStyle(.segmented)

                        if viewModel.selectedSwing == .shadow {
                            // The open-side trophy pose finder reads the tossing arm, so a mimed
                            // toss is what lets it find the pose.
                            Text("No ball needed. Mime the toss with your other arm.")
                                .font(.caption)
                                .foregroundStyle(Theme.secondaryText)
                        }
                    }
                    .padding(.horizontal)

                    if viewModel.asksAboutRacket {
                        Toggle("Racket in hand", isOn: $viewModel.swingWithRacket)
                            .font(.subheadline)
                            .tint(Theme.primary)
                            .padding(.horizontal)
                    }
                }

                VStack(spacing: 16) {
                    sourceButton(
                        title: "Record New",
                        subtitle: "Use the camera",
                        icon: "video.circle.fill",
                        action: {
                            if viewModel.selectedMode == .pro2D, viewModel.selectedWorkflow == .setGoal {
                                viewModel.navigateToGoalSelection = true
                            } else {
                                viewModel.navigateToRecord = true
                            }
                        }
                    )

                    if !(viewModel.selectedMode == .pro2D && viewModel.selectedWorkflow == .setGoal) {
                        sourceButton(
                            title: "Choose from Library",
                            subtitle: "Pick an existing clip",
                            icon: "photo.on.rectangle.angled",
                            action: { Task { await viewModel.handleLibraryButtonTap() } }
                        )
                    }

                    if viewModel.photoPermissionDenied {
                        photoPermissionDeniedBanner
                    }

                    if let message = viewModel.errorMessage {
                        errorBanner(message: message)
                    }
                }
                .padding(.horizontal)
                .disabled(viewModel.isProcessing)


                Spacer()
            }
            .background(Theme.background.ignoresSafeArea())
            .navigationTitle("New Serve")
            .navigationBarTitleDisplayMode(.inline)
            .navigationDestination(isPresented: $viewModel.navigateToRecord) {
                RecordServeView(
                    onClipSelected: { url in
                        viewModel.navigateToRecord = false
                        viewModel.isProcessing = true
                        Task { await viewModel.runPipeline(on: url, inputType: "recorded") }
                    },
                    sessionMode: viewModel.selectedMode
                )
            }
            .navigationDestination(isPresented: $viewModel.navigateToPhaseReview) {
                if let phaseVM = viewModel.phaseReviewViewModel {
                    PhaseReviewView(
                        viewModel: phaseVM,
                        onCancel: { viewModel.dismissPhaseReview() }
                    )
                }
            }
            .navigationDestination(isPresented: $viewModel.navigateToAssessmentResults) {
                if let results = viewModel.assessmentResults {
                    AssessmentResultView(
                        viewModel: AssessmentResultViewModel(
                            results: results,
                            inputType: viewModel.pendingInputType,
                            videoURL: viewModel.pendingVideoURL,
                            recordingAngle: viewModel.pendingAngle,
                            swingKind: viewModel.pendingSwing,
                            proId: viewModel.pendingProId
                        ),
                        onDone: { viewModel.dismissAssessmentResults() }
                    )
                }
            }
            .navigationDestination(isPresented: $viewModel.navigateToGoalSelection) {
                GoalSelectionView(
                    angle: viewModel.selectedAngle, swing: viewModel.selectedSwing,
                    pro: viewModel.proCatalog.pro(id: viewModel.activeProId), proCatalog: viewModel.proCatalog,
                    movementGoals: viewModel.movementGoals,
                    onGoalSelected: viewModel.selectGoal
                )
            }
            .navigationDestination(isPresented: $viewModel.navigateToSetGoalSession) {
                if let goal = viewModel.selectedGoal {
                    SetGoalRecordingView(
                        goal: goal, swing: viewModel.selectedSwing, proId: viewModel.selectedGoalProId,
                        racket: viewModel.swingWithRacket,
                        onDone: viewModel.dismissSetGoalSession
                    )
                }
            }
            .photosPicker(
                isPresented: $viewModel.showPhotoPicker,
                selection: $pickerItem,
                matching: .videos
            )
            .onChange(of: pickerItem) { _, newItem in
                viewModel.handlePickerSelection(newItem)
                pickerItem = nil  // allow re-selecting the same clip
            }
        }
    }

    private var photoPermissionDeniedBanner: some View {
        HStack(spacing: 12) {
            Image(systemName: "photo.fill")
            Text("Photos access denied.")
                .font(.subheadline)
            Spacer()
            Button("Settings") {
                if let url = URL(string: UIApplication.openSettingsURLString) {
                    openURL(url)
                }
            }
            .font(.subheadline.weight(.semibold))
        }
        .foregroundStyle(Theme.onPrimary)
        .padding()
        .background(Theme.major, in: RoundedRectangle(cornerRadius: 12))
    }

    private func errorBanner(message: String) -> some View {
        HStack(spacing: 12) {
            Image(systemName: "exclamationmark.triangle.fill")
            Text(message)
                .font(.subheadline)
            Spacer()
        }
        .foregroundStyle(Theme.onPrimary)
        .padding()
        .background(Theme.minor, in: RoundedRectangle(cornerRadius: 12))
    }

    private func sourceButton(
        title: String,
        subtitle: String,
        icon: String,
        action: @escaping () -> Void
    ) -> some View {
        Button(action: action) {
            HStack(spacing: 16) {
                Image(systemName: icon)
                    .font(.body)
                    .foregroundStyle(Theme.onPrimary)
                    .frame(width: 40, height: 40)
                    .background(Theme.primary, in: Circle())
                VStack(alignment: .leading, spacing: 2) {
                    Text(title)
                        .font(.displayHeadline)
                        .foregroundStyle(Theme.text)
                    Text(subtitle)
                        .font(.caption)
                        .foregroundStyle(Theme.secondaryText)
                }
                Spacer()
                Image(systemName: "chevron.right")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(Theme.secondaryText)
            }
            .padding()
            .courtCard()
        }
        .buttonStyle(.plain)
    }
}
