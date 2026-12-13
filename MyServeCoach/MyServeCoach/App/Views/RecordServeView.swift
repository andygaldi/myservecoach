import SwiftUI

struct RecordServeView: View {
    var onClipSelected: (URL) -> Void
    var sessionMode: SessionMode

    @Environment(\.openURL) private var openURL
    @State private var cameraViewModel: CameraViewModel

    init(onClipSelected: @escaping (URL) -> Void = { _ in }, sessionMode: SessionMode = .lite) {
        self.onClipSelected = onClipSelected
        self.sessionMode = sessionMode
        _cameraViewModel = State(initialValue: CameraViewModel(sessionMode: sessionMode))
    }

    var body: some View {
        #if targetEnvironment(simulator)
        SimulatorPlaceholderView()
        #else
        ZStack {
            CameraPreviewView(session: cameraViewModel.session)
                .ignoresSafeArea()

            VStack {
                HStack {
                    Spacer()
                    Button(action: { cameraViewModel.toggleCamera() }) {
                        Image(systemName: "camera.rotate")
                            .font(.title2)
                            .foregroundStyle(.white)
                            .padding(10)
                            .background(.ultraThinMaterial, in: Circle())
                    }
                    .disabled(cameraViewModel.isRecording)
                }
                .padding()

                if cameraViewModel.permissionDenied {
                    permissionDeniedBanner
                }

                Spacer()

                recordingControls
            }
        }
        .task {
            await cameraViewModel.startSession()
        }
        .onDisappear {
            cameraViewModel.stopSession()
        }
        .sheet(item: Binding<PreviewItem?>(
            get: { cameraViewModel.previewItem },
            set: { newItem in
                if newItem == nil, let existing = cameraViewModel.previewItem {
                    cameraViewModel.retake(url: existing.url)
                }
            }
        )) { item in
            ClipPreviewView(
                url: item.url,
                onUseClip: {
                    cameraViewModel.useClip()
                    onClipSelected(item.url)
                },
                onRetake: {
                    cameraViewModel.retake(url: item.url)
                }
            )
        }
        .toolbar(.hidden, for: .tabBar)
        #endif
    }

    private var permissionDeniedBanner: some View {
        HStack(spacing: 12) {
            Image(systemName: "camera.fill")
            Text("Camera access denied.")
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
        .padding(.horizontal)
    }

    @ViewBuilder
    private var recordingControls: some View {
        switch cameraViewModel.recordingState {
        case .idle, .recording:
            VStack(spacing: 8) {
                Button(action: { cameraViewModel.toggleRecording() }) {
                    Label(
                        cameraViewModel.isRecording ? "Stop" : "Record Serve",
                        systemImage: cameraViewModel.isRecording ? "stop.circle.fill" : "video.circle.fill"
                    )
                    .font(.displayTitle3)
                    .foregroundStyle(Theme.onPrimary)
                    .padding()
                    .frame(maxWidth: .infinity)
                    .background(cameraViewModel.isRecording ? Theme.major : Theme.primary)
                    .clipShape(RoundedRectangle(cornerRadius: 12))
                }
                .padding(.horizontal)

                if let error = cameraViewModel.recordingError {
                    Text(error)
                        .foregroundStyle(Theme.major)
                        .font(.caption)
                }
            }
            .padding(.bottom)

        case .previewing:
            EmptyView()
        }
    }
}
