import AVFoundation
import Foundation
import SwiftData
import Testing
@testable import MyServeCoach

/// P7i part 6b: the side-by-side replay. Intent: MYSE-81's approved plan and the captain's answer
/// on MYSE-96. Each serve's clip is kept from 1 s before the toss release to 0.3 s after contact in
/// app storage and goes with its session; the pro's skeleton plays in real time from the release,
/// or lined up to the player's events; racket drop is never ticked for a pro whose profile cannot
/// vouch for it (Shelton).
@MainActor
@Suite("Replay Tests")
struct ReplayTests {

    // MARK: - Fixtures

    /// Alcaraz's committed profile events, in seconds from his release (backend/pros).
    private let alcarazEvents: [String: Double] = [
        "start": -0.4, "release": 0, "trophy_pose": 0.5333, "racket_drop": 0.7667, "contact": 0.8333,
    ]
    /// Shelton's: no racket drop, and a much earlier trophy pose.
    private let sheltonEvents: [String: Double] = ["start": -0.4, "release": 0, "trophy_pose": 0.2669, "contact": 0.6673]

    private func tenth(_ value: Double) -> Double { (value * 10).rounded() / 10 }

    private func frame(_ time: Double, noseX: Float = 0.5) -> BackendFrame {
        BackendFrame(timestamp: time, keypoints: ["nose": BackendKeypoint(x: noseX, y: 0.8, confidence: 0.9)])
    }

    private func stretch(
        _ name: String, from start: String, to end: String, nose: [[Double?]]
    ) -> ProMovementStretch {
        ProMovementStretch(stretch: name, startEvent: start, endEvent: end, skeleton: ["nose": nose])
    }

    private func pro(_ proEvents: [String: Double], name: String = "Carlos Alcaraz") -> ReplayPro {
        let movement = ProMovement(
            events: [:],
            stretches: [
                stretch("start_to_trophy_pose", from: "start", to: "trophy_pose", nose: [[0, 0], [1, 2], [2, 4]]),
                stretch("trophy_pose_to_contact", from: "trophy_pose", to: "contact", nose: [[2, 4], [3, 4]]),
            ],
            proEvents: proEvents
        )
        return ReplayPro(comparison: ProComparison(proId: "p", name: name, checkpoints: [], movement: movement))!
    }

    /// A player who releases at 10 s, reaches trophy pose 0.8 s later, drops the racket at 1.3 s and
    /// makes contact at 1.5 s, in a clip kept from 9 s to 11.8 s.
    private func replay(events: [String: Double]? = nil) -> ServeReplay {
        ServeReplay(
            clipStart: 9, clipEnd: 11.8,
            events: events ?? ["release": 10, "trophy_pose": 10.8, "racket_drop": 11.3, "contact": 11.5],
            frames: stride(from: 9.0, through: 11.8, by: 0.1).map { frame($0) }
        )
    }

    // MARK: - Window

    @Test("the clip runs from 1 s before the release to 0.3 s after contact")
    func windowIsOneSecondBeforeReleaseToPointThreeAfterContact() {
        let frames = stride(from: 8.0, through: 14.0, by: 0.1).map { frame($0) }

        let range = ReplayWindow.range(events: ["release": 10, "contact": 11.5], frames: frames)

        #expect(range == 9.0...11.8)
    }

    @Test("a window never reaches outside the serve's own frames")
    func windowStaysInsideTheFrames() {
        let frames = stride(from: 9.5, through: 11.6, by: 0.1).map { frame($0) }

        let range = ReplayWindow.range(events: ["release": 10, "contact": 11.5], frames: frames)

        #expect(range == 9.5...11.6)
    }

    @Test("a serve with no placed release or contact keeps that end of the whole segment")
    func windowFallsBackToTheSegment() {
        let frames = stride(from: 3.0, through: 6.0, by: 0.5).map { frame($0) }

        #expect(ReplayWindow.range(events: [:], frames: frames) == 3.0...6.0)
        #expect(ReplayWindow.range(events: [:], frames: []) == nil)
    }

    @Test("with a pro the player's events are the body-placed ones, without a pro the detected phases")
    func eventsComeFromMovementOrPhases() {
        let movement = ProMovement(events: ["start": 9.6, "release": 10, "contact": 11.5], stretches: [], proEvents: [:])
        let withPro = CoachingResult(
            cues: [], summary: nil, phases: [PhaseDetection(phase: "release", frameIndex: 0, timestamp: 99)],
            proComparison: ProComparison(proId: "p", name: "P", checkpoints: [], movement: movement)
        )
        let standard = CoachingResult(
            cues: [], summary: nil,
            phases: [
                PhaseDetection(phase: "start", frameIndex: 0, timestamp: 8),
                PhaseDetection(phase: "release", frameIndex: 1, timestamp: 10.1),
                PhaseDetection(phase: "contact", frameIndex: 2, timestamp: 11.4),
            ]
        )

        #expect(ReplayEvents.events(from: withPro) == ["start": 9.6, "release": 10, "contact": 11.5])
        #expect(ReplayEvents.events(from: standard) == ["release": 10.1, "contact": 11.4])
    }

    // MARK: - Timeline clock

    @Test("timeline seconds count from the release and clip seconds from the clip's start")
    func clockConversions() {
        let timeline = ReplayTimeline(replay: replay(), pro: nil)

        #expect(timeline.origin == 10)
        #expect(abs(timeline.span.lowerBound - -1.0) < 1e-9 && abs(timeline.span.upperBound - 1.8) < 1e-9)
        #expect(timeline.startTime == 0)
        #expect(timeline.clipTime(forTimeline: 0) == 1)
        #expect(timeline.timeline(forClipTime: 1.5) == 0.5)
    }

    @Test("the user's events are ticked from the release, in order")
    func userTicks() {
        let ticks = ReplayTimeline(replay: replay(), pro: nil).userTicks

        #expect(ticks.map(\.event) == ["release", "trophy_pose", "racket_drop", "contact"])
        #expect(ticks.map(\.time).map(tenth) == [0, 0.8, 1.3, 1.5])
    }

    @Test("with no pro the replay shows the clip alone")
    func noProMeansNoProSide() {
        let timeline = ReplayTimeline(replay: replay(), pro: nil)

        #expect(timeline.proTicks(lineUp: false).isEmpty)
        #expect(timeline.proJoints(atTimeline: 0.5, lineUp: false) == nil)
        #expect(!timeline.canLineUp)
    }

    @Test("a player whose release was not placed has no pro side, since the pro's clock starts at a release")
    func noReleaseMeansNoProSide() {
        let timeline = ReplayTimeline(replay: replay(events: ["contact": 11.5]), pro: pro(alcarazEvents))

        #expect(timeline.pro == nil)
        // With no release the clip's own start stands in for the origin, and playback starts there.
        #expect(timeline.origin == 9 && timeline.startTime == 0)
    }

    // MARK: - Pro clock

    @Test("without line up the pro plays in real time from their own release")
    func proPlaysInRealTime() {
        let timeline = ReplayTimeline(replay: replay(), pro: pro(alcarazEvents))

        #expect(timeline.proTime(atTimeline: 0.8, lineUp: false) == 0.8)
        let ticks = timeline.proTicks(lineUp: false)
        #expect(ticks.map(\.event) == ["release", "trophy_pose", "racket_drop", "contact"])
        #expect(ticks.map(\.time) == [0, 0.5333, 0.7667, 0.8333])
    }

    @Test("line up stretches the pro's clock so each of their events lands on the player's")
    func lineUpPutsTheProsEventsOnThePlayers() {
        let timeline = ReplayTimeline(replay: replay(), pro: pro(alcarazEvents))

        #expect(timeline.canLineUp)
        // The player's trophy pose, racket drop and contact are the pro's, to the millisecond.
        #expect(abs(timeline.proTime(atTimeline: 0.8, lineUp: true) - 0.5333) < 1e-9)
        #expect(abs(timeline.proTime(atTimeline: 1.3, lineUp: true) - 0.7667) < 1e-9)
        #expect(abs(timeline.proTime(atTimeline: 1.5, lineUp: true) - 0.8333) < 1e-9)
        // Halfway between the player's release and trophy pose is halfway to the pro's.
        #expect(abs(timeline.proTime(atTimeline: 0.4, lineUp: true) - 0.5333 / 2) < 1e-9)
        #expect(timeline.proTicks(lineUp: true).map(\.time).map(tenth) == [0, 0.8, 1.3, 1.5])
    }

    @Test("beyond the first and last event the pro's clock keeps real time")
    func lineUpKeepsRealTimeOutsideTheEvents() {
        let timeline = ReplayTimeline(replay: replay(), pro: pro(alcarazEvents))

        #expect(abs(timeline.proTime(atTimeline: -0.4, lineUp: true) - -0.4) < 1e-9)
        #expect(abs(timeline.proTime(atTimeline: 1.7, lineUp: true) - 1.0333) < 1e-9)
    }

    @Test("racket drop is not ticked for a pro whose profile has none, and does not anchor the line up")
    func noRacketDropForShelton() {
        let timeline = ReplayTimeline(replay: replay(), pro: pro(sheltonEvents, name: "Ben Shelton"))

        #expect(!timeline.proTicks(lineUp: false).map(\.event).contains("racket_drop"))
        #expect(!timeline.proTicks(lineUp: true).map(\.event).contains("racket_drop"))
        #expect(timeline.anchors.count == 3)
        // The player's own racket drop is still ticked on their lane.
        #expect(timeline.userTicks.map(\.event).contains("racket_drop"))
    }

    @Test("an event out of order in either clock is skipped as an anchor")
    func outOfOrderEventsDoNotAnchor() {
        // The player's racket drop reads after their contact: it cannot anchor.
        let timeline = ReplayTimeline(
            replay: replay(events: ["release": 10, "trophy_pose": 10.8, "racket_drop": 11.6, "contact": 11.5]),
            pro: pro(alcarazEvents)
        )

        #expect(timeline.anchors.map(\.user).map(tenth) == [0, 0.8, 1.5])
    }

    @Test("a player with no trophy pose cannot line up but still plays beside the pro")
    func lineUpNeedsTwoSharedEvents() {
        let timeline = ReplayTimeline(replay: replay(events: ["release": 10]), pro: pro(alcarazEvents))

        #expect(!timeline.canLineUp)
        #expect(timeline.proTime(atTimeline: 0.8, lineUp: true) == 0.8)
    }

    // MARK: - Poses

    @Test("the pro's skeleton is read along its stretch and absent outside start to contact")
    func proJointsFollowTheStretches() throws {
        let timeline = ReplayTimeline(replay: replay(), pro: pro(alcarazEvents))

        // Start is -0.4 and trophy pose 0.5333: 0.25 of the way is the midpoint of points 0 and 1.
        let quarterTime = -0.4 + 0.25 * 0.9333
        let quarter = try #require(timeline.proJoints(atTimeline: quarterTime, lineUp: false)?["nose"])
        #expect(abs(quarter.x - 0.5) < 1e-6 && abs(quarter.y - 1.0) < 1e-6)
        let atContact = try #require(timeline.proJoints(atTimeline: 0.8333, lineUp: false)?["nose"])
        #expect(abs(atContact.x - 3) < 1e-6 && abs(atContact.y - 4) < 1e-6)
        #expect(timeline.proJoints(atTimeline: -0.5, lineUp: false) == nil)
        #expect(timeline.proJoints(atTimeline: 0.9, lineUp: false) == nil)
    }

    @Test("line up moves the pro's pose to the player's moment")
    func lineUpMovesThePose() throws {
        let timeline = ReplayTimeline(replay: replay(), pro: pro(alcarazEvents))

        // The player reaches trophy pose at 0.8; the pro's skeleton is then at its trophy point.
        let lined = try #require(timeline.proJoints(atTimeline: 0.8, lineUp: true)?["nose"])
        #expect(abs(lined.x - 2) < 1e-3 && abs(lined.y - 4) < 1e-3)
        // In real time the pro is already past it at the same moment.
        let real = try #require(timeline.proJoints(atTimeline: 0.8, lineUp: false)?["nose"])
        #expect(real.x > 2)
    }

    @Test("a pro point the pose model did not see leaves that joint out")
    func unseenProPointIsSkipped() {
        let joints = ReplayTimeline.joints(
            of: stretch("s", from: "start", to: "trophy_pose", nose: [[0, 0], [nil, nil], [2, 4]]), atFraction: 0.25
        )

        #expect(joints["nose"] == nil)
    }

    @Test("the player's pose is blended between the two frames either side of the moment")
    func userPoseIsInterpolated() throws {
        let frames = [frame(10.0, noseX: 0.2), frame(10.1, noseX: 0.4)]

        let nose = try #require(ReplayTimeline.joints(in: frames, at: 10.05)?["nose"])

        #expect(abs(nose.x - 0.3) < 1e-6)
        #expect(ReplayTimeline.joints(in: frames, at: 10.5) == nil)
        #expect(ReplayTimeline.joints(in: frames, at: 9.5) == nil)
    }

    // MARK: - Decoding

    @Test("the backend's movement comparison decodes with its null events dropped, and survives a save")
    func decodesMovementFromTheBackendShape() throws {
        let json = """
        {"pro_id": "carlos_alcaraz", "name": "Carlos Alcaraz", "checkpoints": [],
         "movement": {"events": {"start": 9.6, "release": 10.0, "trophy_pose": 10.5, "racket_drop": null, "contact": 11.0},
                      "stretches": [{"stretch": "start_to_trophy_pose", "start_event": "start", "end_event": "trophy_pose",
                                     "start_time": 9.6, "end_time": 10.5, "features": [],
                                     "skeleton": {"nose": [[0.0, 1.0], [null, null]]}}],
                      "pro_events": {"start": -0.4, "release": 0.0, "trophy_pose": 0.5333}}}
        """

        let comparison = try JSONDecoder().decode(ProComparison.self, from: Data(json.utf8))
        let movement = try #require(comparison.movement)

        #expect(movement.events == ["start": 9.6, "release": 10.0, "trophy_pose": 10.5, "contact": 11.0])
        #expect(movement.proEvents["trophy_pose"] == 0.5333)
        #expect(movement.stretches[0].skeleton["nose"]?[1][0] == nil)
        let saved = try JSONDecoder().decode(ProComparison.self, from: JSONEncoder().encode(comparison))
        #expect(saved == comparison)
    }

    @Test("a comparison saved before the replay has no movement")
    func decodesAnOldComparison() throws {
        let json = #"{"pro_id": "p", "name": "P", "checkpoints": []}"#

        #expect(try JSONDecoder().decode(ProComparison.self, from: Data(json.utf8)).movement == nil)
    }

    @Test("a Set Goal chunk result decodes the serve's events and poses")
    func decodesGoalReplay() throws {
        let json = """
        {"segment_index": 2, "goal_result": {"passed": true, "spoken_cue": "ok", "phase": "contact"},
         "replay": {"events": {"release": 4.0, "contact": 5.2, "trophy_pose": null},
                    "frames": [{"timestamp": 4.0, "keypoints": {}}, {"timestamp": 4.1, "keypoints": {}}]}}
        """

        let result = try JSONDecoder().decode(GoalChunkResult.self, from: Data(json.utf8))

        #expect(result.replay?.events == ["release": 4.0, "contact": 5.2])
        #expect(result.replay?.frames.count == 2)
    }

    // MARK: - Pipeline and Set Goal keep the clip

    @Test("Set Goal cuts each attempt's clip from the session video and keeps its poses")
    func setGoalKeepsClips() async throws {
        let exporter = MockReplayClipExporter()
        let goalService = MockGoalSessionService()
        let mockCamera = MockCameraService()
        let payload = GoalReplayPayload(
            events: ["release": 10, "contact": 11.5],
            frames: stride(from: 8.5, through: 13.0, by: 0.1).map { frame($0) }
        )
        let chunk = GoalChunkResult(
            segmentIndex: 0, goalResult: GoalResult(passed: true, spokenCue: "ok", phase: "contact"), replay: payload
        )
        goalService.handler = { _, _, _, _ in [chunk] }
        let vm = SetGoalSessionViewModel(
            goal: GoalCatalog.all[0],
            cameraViewModel: CameraViewModel(cameraService: mockCamera),
            goalSessionService: goalService, spokenFeedback: MockSpokenFeedbackService(),
            concatenator: MockChunkVideoConcatenator(), imageProvider: MockPhaseFrameImageProvider(), clipExporter: exporter
        )

        vm.startSession()
        vm.stopSession()
        mockCamera.triggerChunk(url: URL(fileURLWithPath: "/tmp/chunk1.mov"), isFinal: true)
        for _ in 0..<200 where vm.isFinalizing { try await Task.sleep(for: .milliseconds(10)) }

        #expect(exporter.requestedRanges == [9.0...11.8])
        let clip = try #require(vm.attempts[0].clip)
        #expect(clip.clipName == "clip-1.mp4")
        #expect(clip.replay.clipStart == 9.0 && clip.replay.clipEnd == 11.8)
        #expect(clip.replay.frames.allSatisfy { $0.timestamp >= 9.0 && $0.timestamp <= 11.8 })
        #expect(vm.replay(for: vm.attempts[0])?.pro == nil)
    }

    @Test("an attempt whose clip cannot be cut keeps its pass or miss")
    func setGoalSurvivesAFailedExport() async throws {
        let exporter = MockReplayClipExporter()
        exporter.error = CocoaError(.fileWriteUnknown)
        let goalService = MockGoalSessionService()
        let mockCamera = MockCameraService()
        let payload = GoalReplayPayload(events: ["release": 1, "contact": 2], frames: [frame(1), frame(2)])
        let chunk = GoalChunkResult(
            segmentIndex: 0, goalResult: GoalResult(passed: true, spokenCue: "ok", phase: "contact"), replay: payload
        )
        goalService.handler = { _, _, _, _ in [chunk] }
        let vm = SetGoalSessionViewModel(
            goal: GoalCatalog.all[0],
            cameraViewModel: CameraViewModel(cameraService: mockCamera),
            goalSessionService: goalService, spokenFeedback: MockSpokenFeedbackService(),
            concatenator: MockChunkVideoConcatenator(), imageProvider: MockPhaseFrameImageProvider(), clipExporter: exporter
        )

        vm.startSession()
        vm.stopSession()
        mockCamera.triggerChunk(url: URL(fileURLWithPath: "/tmp/chunk1.mov"), isFinal: true)
        for _ in 0..<200 where vm.isFinalizing { try await Task.sleep(for: .milliseconds(10)) }

        #expect(vm.attempts[0].passed)
        #expect(vm.attempts[0].clip == nil)
    }

    // MARK: - Storage

    private func makeStore() throws -> ReplayClipStore {
        ReplayClipStore(directory: FileManager.default.temporaryDirectory.appendingPathComponent("replay-\(UUID().uuidString)"))
    }

    @Test("the clip store cuts the asked range to a file in its own folder")
    func storeCutsTheRange() async throws {
        let video = try await TestVideoFixture.make(width: 720, height: 1280, frameCount: 120, frameRate: 30)
        let store = try makeStore()
        defer { try? FileManager.default.removeItem(at: store.directory); try? FileManager.default.removeItem(at: video) }

        let file = try await store.exportClip(from: video, range: 1.0...3.0)

        #expect(store.exists(file.name))
        #expect(store.url(for: file.name).deletingLastPathComponent().path == store.directory.path)
        let duration = try await AVURLAsset(url: store.url(for: file.name)).load(.duration).seconds
        #expect(abs(duration - 2.0) < 0.15)
        #expect(file.start == 1.0 && file.end == 3.0)
    }

    @Test("a range past the end of the video is cut short, and one wholly outside is refused")
    func storeClampsToTheVideo() async throws {
        let video = try await TestVideoFixture.make(width: 720, height: 1280, frameCount: 60, frameRate: 30)
        let store = try makeStore()
        defer { try? FileManager.default.removeItem(at: store.directory); try? FileManager.default.removeItem(at: video) }

        let file = try await store.exportClip(from: video, range: 1.0...5.0)
        #expect(abs(file.end - 2.0) < 0.05)

        await #expect(throws: ReplayClipStore.StoreError.self) {
            _ = try await store.exportClip(from: video, range: 4.0...5.0)
        }
    }

    private func makeContext() throws -> ModelContext {
        let schema = Schema([
            ServeSession.self, PhaseRecord.self, ServeResult.self, CueRecord.self, PhaseFrameRecord.self,
            GoalSession.self, GoalAttemptRecord.self, GoalPhaseFrameRecord.self,
        ])
        return ModelContext(try ModelContainer(for: schema, configurations: [ModelConfiguration(schema: schema, isStoredInMemoryOnly: true)]))
    }

    @Test("deleting an Assessment session deletes its kept clips and no one else's")
    func deletingASessionDeletesItsClips() throws {
        let store = try makeStore()
        try FileManager.default.createDirectory(at: store.directory, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: store.directory) }
        for name in ["a.mp4", "b.mp4", "other.mp4"] { FileManager.default.createFile(atPath: store.url(for: name).path, contents: Data([1])) }
        let context = try makeContext()
        let session = ServeSession(inputType: "recorded", videoURL: nil, mode: "pro2d")
        for (index, name) in ["a.mp4", "b.mp4"].enumerated() {
            let result = ServeResult(serveIndex: index, summary: nil)
            result.replayClipName = name
            session.results.append(result)
        }
        session.results.append(ServeResult(serveIndex: 2, summary: nil))
        context.insert(session)

        SessionPersistenceService().delete(session, from: context, clips: store)

        #expect(!store.exists("a.mp4") && !store.exists("b.mp4"))
        #expect(store.exists("other.mp4"))
        #expect(try context.fetch(FetchDescriptor<ServeSession>()).isEmpty)
    }

    @Test("deleting a Set Goal session deletes its kept clips")
    func deletingAGoalSessionDeletesItsClips() throws {
        let store = try makeStore()
        try FileManager.default.createDirectory(at: store.directory, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: store.directory) }
        FileManager.default.createFile(atPath: store.url(for: "g.mp4").path, contents: Data([1]))
        let context = try makeContext()
        let session = GoalSession(goalRuleId: "r", goalDisplayName: "Goal", videoURL: nil)
        let attempt = GoalAttemptRecord(segmentIndex: 0, passed: true, spokenCue: "ok")
        attempt.replayClipName = "g.mp4"
        session.attempts = [attempt]
        context.insert(session)

        SessionPersistenceService().delete(session, from: context, clips: store)

        #expect(!store.exists("g.mp4"))
        #expect(try context.fetch(FetchDescriptor<GoalSession>()).isEmpty)
    }

    @Test("a replay's poses and events survive being saved with the serve")
    func replaySurvivesPersistence() throws {
        let saved = replay()
        let data = try JSONEncoder().encode(saved)

        let loaded = try JSONDecoder().decode(ServeReplay.self, from: data)

        #expect(loaded.events == saved.events)
        #expect(loaded.clipStart == 9 && loaded.clipEnd == 11.8)
        #expect(loaded.frames.count == saved.frames.count)
    }
}
