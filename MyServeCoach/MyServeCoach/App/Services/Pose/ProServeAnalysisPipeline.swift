import Foundation

/// A serve's kept replay clip: the file's name in `ReplayClipStore` and the poses and events that
/// go with it.
struct ServeClip: Sendable {
    let clipName: String
    let replay: ServeReplay
}

struct AssessmentServeResult: Sendable {
    let serveIndex: Int
    let coaching: CoachingResult
    /// The four coaching-relevant phase frames for this serve (P6c), in
    /// `AssessmentPhaseConstants.displayedPhases` order. Empty when frame extraction failed —
    /// cues are still valid without imagery.
    let phaseFrames: [AssessmentPhaseFrame]
    /// The trimmed clip kept for the replay; `nil` when it could not be cut (the cues stand alone).
    let clip: ServeClip?

    init(serveIndex: Int, coaching: CoachingResult, phaseFrames: [AssessmentPhaseFrame] = [], clip: ServeClip? = nil) {
        self.serveIndex = serveIndex
        self.coaching = coaching
        self.phaseFrames = phaseFrames
        self.clip = clip
    }
}

protocol ProServeAnalyzing: Sendable {
    func analyze(
        videoURL: URL, angle: RecordingAngle, swing: SwingKind, proId: String?
    ) async throws -> [AssessmentServeResult]
}

extension ProServeAnalyzing {
    /// Standard: no pro to compare against.
    func analyze(videoURL: URL, angle: RecordingAngle, swing: SwingKind) async throws -> [AssessmentServeResult] {
        try await analyze(videoURL: videoURL, angle: angle, swing: swing, proId: nil)
    }
}

enum ProServeAnalysisError: Error, Equatable {
    case noSegmentsDetected
}

/// Off-device Pro 2D pipeline: uploads the clip's raw video file for server-side frame
/// extraction + pose + object-detection + segmentation, then analyzes each returned segment —
/// the Pro counterpart to Lite's on-device `PoseAnalysisPipeline`. First built in Phase P6;
/// revised from an on-device frame-sampling + per-frame-upload design to server-side video
/// extraction after real-device testing found the on-device AVFoundation/UIKit JPEG pipeline
/// wasn't pixel-equivalent enough to reliably match `segment_serves`'s tuning (see
/// requirements.md's "server-side extraction pivot" Key Decision).
actor ProServeAnalysisPipeline: ProServeAnalyzing {
    private let videoSegmentationService: any VideoSegmentationServiceProtocol
    private let coachingService: any CoachingServiceProtocol
    private let imageProvider: any PhaseFrameImageProviding
    private let clipExporter: any ReplayClipExporting

    init(
        videoSegmentationService: any VideoSegmentationServiceProtocol = LiveVideoSegmentationService(),
        coachingService: any CoachingServiceProtocol = LiveCoachingService(),
        imageProvider: any PhaseFrameImageProviding = PhaseFrameImageExtractor(),
        clipExporter: any ReplayClipExporting = ReplayClipStore.shared
    ) {
        self.videoSegmentationService = videoSegmentationService
        self.coachingService = coachingService
        self.imageProvider = imageProvider
        self.clipExporter = clipExporter
    }

    /// A phase frame resolved from the backend's response, before its image has been extracted.
    private struct PendingPhaseFrame {
        let serveIndex: Int
        let phase: String
        let timestamp: Double
        let frame: BackendFrame
        let detections: [BackendDetection]
    }

    func analyze(
        videoURL: URL, angle: RecordingAngle, swing: SwingKind, proId: String?
    ) async throws -> [AssessmentServeResult] {
        let segments = try await videoSegmentationService.segmentVideo(at: videoURL, sessionId: nil, angle: angle)
        guard !segments.isEmpty else {
            throw ProServeAnalysisError.noSegmentsDetected
        }

        var coachingResults: [CoachingResult] = []
        var pending: [PendingPhaseFrame] = []
        coachingResults.reserveCapacity(segments.count)

        for (index, segment) in segments.enumerated() {
            let coaching = try await coachingService.analyze(
                frames: segment.frames, detections: segment.detections, sessionId: nil, angle: angle, swing: swing,
                proId: proId
            )
            coachingResults.append(coaching)
            pending += resolvePhaseFrames(from: coaching, in: segment, serveIndex: index, swing: swing)
        }

        // One batched extraction for the whole clip rather than one per phase per serve.
        // Best-effort: a failure here costs imagery, never the cues.
        var imagesByTimestamp: [Double: Data] = [:]
        if !pending.isEmpty {
            do {
                // Deduplicated: two serves reporting the same timestamp should cost one extraction.
                imagesByTimestamp = try await imageProvider.imageData(
                    at: Array(Set(pending.map(\.timestamp))), from: videoURL
                )
            } catch {
                print("[ProServeAnalysis] frame extraction failed: \(error)")
            }
        }

        // Each serve's replay clip, cut while the session video still exists. Best-effort like the
        // images: a serve whose clip fails keeps its cues.
        var clips: [Int: ServeClip] = [:]
        for (index, coaching) in coachingResults.enumerated() {
            clips[index] = await keepClip(for: coaching, frames: segments[index].frames, from: videoURL)
        }

        return coachingResults.enumerated().map { index, coaching in
            let frames = pending
                .filter { $0.serveIndex == index }
                .compactMap { candidate -> AssessmentPhaseFrame? in
                    guard let imageData = imagesByTimestamp[candidate.timestamp] else { return nil }
                    return AssessmentPhaseFrame(
                        phase: candidate.phase,
                        timestamp: candidate.timestamp,
                        imageData: imageData,
                        frame: candidate.frame,
                        detections: candidate.detections
                    )
                }
            return AssessmentServeResult(serveIndex: index, coaching: coaching, phaseFrames: frames, clip: clips[index])
        }
    }

    private func keepClip(
        for coaching: CoachingResult, frames: [BackendFrame], from videoURL: URL
    ) async -> ServeClip? {
        let events = ReplayEvents.events(from: coaching)
        guard let range = ReplayWindow.range(events: events, frames: frames) else { return nil }
        do {
            let file = try await clipExporter.exportClip(from: videoURL, range: range)
            let replay = ServeReplay(
                clipStart: file.start, clipEnd: file.end, events: events,
                frames: frames.filter { $0.timestamp >= file.start && $0.timestamp <= file.end }
            )
            return ServeClip(clipName: file.name, replay: replay)
        } catch {
            print("[ProServeAnalysis] replay clip failed: \(error)")
            return nil
        }
    }

    /// Picks out the displayed phases the backend detected and joins each back to its keypoints
    /// and detections via the reported frame index.
    private func resolvePhaseFrames(
        from coaching: CoachingResult, in segment: ProServeSegment, serveIndex: Int, swing: SwingKind
    ) -> [PendingPhaseFrame] {
        AssessmentPhaseConstants.displayedPhases.compactMap { phase in
            guard let detection = coaching.phases.first(where: { $0.phase == phase }) else { return nil }
            // A frame index outside the segment means the backend and client disagree about the
            // frame list — drop that phase rather than trapping on the subscript.
            guard segment.frames.indices.contains(detection.frameIndex) else {
                print("[ProServeAnalysis] phase \(phase) reported out-of-range index \(detection.frameIndex)")
                return nil
            }
            var detections = segment.detections.flatMap {
                $0.indices.contains(detection.frameIndex) ? $0[detection.frameIndex] : nil
            }
            // A shadow swing has no tossed ball; a ball box found is one held in the hand or lying
            // in the room, which the backend ignores, so the overlay does not draw it.
            if swing == .shadow {
                detections = detections?.filter { $0.label != "ball" }
            }
            let frame = segment.frames[detection.frameIndex]
            return PendingPhaseFrame(
                serveIndex: serveIndex,
                phase: phase,
                // Taken from the frame we're about to attach, not the echoed wire value, so the
                // image and its keypoints are joined by construction rather than by trusting the
                // backend to round-trip a float identically.
                timestamp: frame.timestamp,
                frame: frame,
                detections: detections ?? []
            )
        }
    }
}
