import AVFoundation
import Foundation
import Observation
import SwiftData
import UIKit

@MainActor
@Observable
final class SetGoalSessionViewModel {
    let goal: GoalDefinition
    let swing: SwingKind
    /// The pro this goal is scored against, or `nil` for Standard.
    let proId: String?
    /// A shadow swing made with a racket in hand; the backend reads trophy pose to contact only then.
    let racket: Bool
    let cameraViewModel: CameraViewModel
    private(set) var attempts: [GoalAttemptDisplay] = []
    private(set) var isRecording = false
    private(set) var isFinalizing = false  // true between "stop tapped" and the summary being ready
    private(set) var videoURL: URL?
    var errorMessage: String?

    private let sessionId = UUID().uuidString
    private let goalSessionService: any GoalSessionServicing
    private let spokenFeedback: any SpokenFeedbackServicing
    private let concatenator: any ChunkVideoConcatenating
    private let imageProvider: any PhaseFrameImageProviding
    private let clipExporter: any ReplayClipExporting
    private var chunkURLs: [URL] = []

    init(
        goal: GoalDefinition,
        swing: SwingKind = .court,
        proId: String? = nil,
        racket: Bool = false,
        cameraViewModel: CameraViewModel = CameraViewModel(sessionMode: .pro2D),
        goalSessionService: any GoalSessionServicing = LiveGoalSessionService(),
        spokenFeedback: any SpokenFeedbackServicing = SpokenFeedbackService(),
        concatenator: any ChunkVideoConcatenating = ChunkVideoConcatenator(),
        imageProvider: any PhaseFrameImageProviding = PhaseFrameImageExtractor(),
        clipExporter: any ReplayClipExporting = ReplayClipStore.shared
    ) {
        self.clipExporter = clipExporter
        self.goal = goal
        self.swing = swing
        self.proId = proId
        self.racket = racket
        self.cameraViewModel = cameraViewModel
        self.goalSessionService = goalSessionService
        self.spokenFeedback = spokenFeedback
        self.concatenator = concatenator
        self.imageProvider = imageProvider
    }

    var passCount: Int { attempts.filter(\.passed).count }
    var attemptCount: Int { attempts.count }

    func startSession() {
        isRecording = true
        // chunkDuration: 2, not 4 — halves the 0-4s chunk-quantization term in the cue-latency
        // budget (latency-findings.md's "Resulting latency budget" table).
        cameraViewModel.startChunkedRecording(chunkDuration: 2) { [weak self] url, isFinal in
            Task { @MainActor [weak self] in await self?.handleChunk(url: url, isFinal: isFinal) }
        }
    }

    func stopSession() {
        isRecording = false
        isFinalizing = true
        cameraViewModel.stopChunkedRecording()
    }

    // Backlog guard (latency-findings.md): with 2s chunks, a slow/stalled upload must not let
    // outstanding chunk uploads queue unboundedly — that drifts every later cue later and later
    // instead of degrading predictably. Cap outstanding (in-flight, not-yet-responded) uploads
    // at a small bound; a new chunk finalizing while already at the bound drops the oldest
    // still-in-flight upload (abandons awaiting its result; a stray late response is ignored)
    // rather than letting the queue grow — losing an occasional serve's cue under sustained
    // backlog is the accepted degradation mode, not silence or unbounded lateness.
    private let maxOutstandingUploads = 2
    private var outstandingUploadIDs: [UUID] = []

    private func handleChunk(url: URL?, isFinal: Bool) async {
        // A nil url means this chunk's file write itself failed (see CameraService's delegate
        // branch) — only possible when isFinal, since a non-final write failure is never reported
        // here at all (rotation just continues with the next chunk). Skip straight to finalizing
        // rather than uploading a chunk that doesn't exist.
        if let url {
            chunkURLs.append(url)
            let uploadID = UUID()
            if !isFinal, outstandingUploadIDs.count >= maxOutstandingUploads {
                outstandingUploadIDs.removeFirst()  // drop oldest in-flight upload
            }
            outstandingUploadIDs.append(uploadID)
            defer { outstandingUploadIDs.removeAll { $0 == uploadID } }
            do {
                let results = try await goalSessionService.uploadChunk(
                    fileURL: url, sessionId: sessionId, goalRuleId: goal.ruleId, angle: goal.angle,
                    swing: swing, proId: proId, racket: racket, isFinal: isFinal
                )
                // This upload's own ID may have been evicted (dropped) by a later chunk's
                // handleChunk call while this one was in flight — a stray late response is ignored.
                guard outstandingUploadIDs.contains(uploadID) else { return }
                for result in results {
                    let display = GoalAttemptDisplay(
                        segmentIndex: result.segmentIndex,
                        passed: result.goalResult.passed,
                        spokenCue: result.goalResult.spokenCue,
                        phaseFrame: result.phaseFrame,
                        cue: result.goalResult.cue,
                        measured: result.goalResult.measured,
                        replayPayload: result.replay,
                        proComparison: result.proComparison
                    )
                    attempts.append(display)
                    spokenFeedback.speak(display.spokenCue)
                }
            } catch {
                guard outstandingUploadIDs.contains(uploadID) else { return }
                errorMessage = BackendReachability.isUnreachable(error)
                    ? BackendReachability.unreachableMessage
                    : "Could not analyze that \(swing.noun). Continuing session."
                print("[SetGoalSession] chunk upload failed: \(error)")
            }
        } else {
            errorMessage = "Could not save the final part of your recording."
        }
        if isFinal { await finalizeVideo() }
    }

    private func finalizeVideo() async {
        defer {
            isFinalizing = false
            cameraViewModel.recordingState = .idle
        }
        do {
            videoURL = try await concatenator.concatenate(chunkURLs: chunkURLs)
        } catch {
            print("[SetGoalSession] concatenation failed: \(error)")
        }
        guard let videoURL else { return }

        await keepClips(from: videoURL)

        let timestamps = attempts.compactMap(\.phaseFrame?.frame.timestamp)
        guard !timestamps.isEmpty else { return }
        // Set Goal tolerance absorbs the backend's own timestamp drift (see
        // PhaseFrameImageProviding's doc comment) — Assessment stays exact-seek (`.zero`).
        let tolerance = CMTime(seconds: 0.15, preferredTimescale: 600)
        guard let stills = try? await imageProvider.imageData(at: timestamps, from: videoURL, tolerance: tolerance)
        else { return }

        for index in attempts.indices {
            guard let timestamp = attempts[index].phaseFrame?.frame.timestamp,
                  let data = stills[timestamp] else { continue }
            attempts[index].stillImage = UIImage(data: data)
        }
    }

    /// Cuts each attempt's replay clip from the assembled session video, while it still exists.
    /// Best-effort: an attempt whose clip fails keeps its pass or miss.
    private func keepClips(from videoURL: URL) async {
        for index in attempts.indices {
            guard let payload = attempts[index].replayPayload,
                  let range = ReplayWindow.range(events: payload.events, frames: payload.frames) else { continue }
            do {
                let file = try await clipExporter.exportClip(from: videoURL, range: range)
                attempts[index].clip = ServeClip(
                    clipName: file.name,
                    replay: ServeReplay(
                        clipStart: file.start, clipEnd: file.end, events: payload.events,
                        frames: payload.frames.filter { $0.timestamp >= file.start && $0.timestamp <= file.end }
                    )
                )
            } catch {
                print("[SetGoalSession] replay clip failed: \(error)")
            }
        }
    }

    /// The clip to replay for an attempt, `nil` when none was kept.
    func replay(for attempt: GoalAttemptDisplay) -> ReplayContent? {
        attempt.clip.map {
            ReplayContent(
                title: "\(swing.capitalizedNoun) \(attempt.segmentIndex + 1)", clipName: $0.clipName, replay: $0.replay,
                pro: ReplayPro(comparison: attempt.proComparison)
            )
        }
    }

    /// What a "Move like" session ends on: the replay of its last swing beside the pro, once the
    /// clips are kept. `nil` for any other goal, and when no clip was kept.
    func closingReplay() -> ReplayContent? {
        guard goal.isMovement else { return nil }
        return attempts.reversed().lazy.compactMap { self.replay(for: $0) }.first
    }

    func discard() {
        ReplayClipStore.shared.remove(attempts.compactMap { $0.clip?.clipName })
        if let videoURL {
            try? FileManager.default.removeItem(at: videoURL)
        }
        for url in chunkURLs {
            try? FileManager.default.removeItem(at: url)
        }
    }

    func persist(to context: ModelContext) {
        let encoder = JSONEncoder()
        let session = GoalSession(
            goalRuleId: goal.ruleId, goalDisplayName: goal.displayName, videoURL: videoURL, recordingAngle: goal.angle,
            swingKind: swing, proId: proId
        )
        session.attempts = attempts.map { attempt in
            let record = GoalAttemptRecord(
                segmentIndex: attempt.segmentIndex, passed: attempt.passed, spokenCue: attempt.spokenCue,
                measured: attempt.measured
            )
            // A missing phaseFrame/stillImage (never extracted, or extraction failed) just costs
            // the overlay, not the attempt itself — the pass/fail row still persists above.
            if let phaseFrame = attempt.phaseFrame, let stillImage = attempt.stillImage,
               let keypointsJSON = try? encoder.encode(phaseFrame.frame),
               let detectionsJSON = try? encoder.encode(phaseFrame.detections),
               let frameImageData = PhaseFrameImageEncoder.encode(stillImage) {
                let cueJSON = attempt.cue.flatMap { try? encoder.encode($0) }
                record.phaseFrame = GoalPhaseFrameRecord(
                    frameTimestamp: phaseFrame.frame.timestamp,
                    frameImageData: frameImageData,
                    keypointsJSON: keypointsJSON,
                    detectionsJSON: detectionsJSON,
                    cueJSON: cueJSON
                )
            }
            record.replayClipName = attempt.clip?.clipName
            record.replayJSON = attempt.clip.flatMap { try? encoder.encode($0.replay) }
            record.proComparisonJSON = attempt.clip == nil ? nil : attempt.proComparison.flatMap { try? encoder.encode($0) }
            return record
        }
        context.insert(session)
    }
}
