import Foundation
import Testing
@testable import MyServeCoach

@Suite("SessionHistoryRowView Mode Tests")
struct SessionHistoryRowViewModeTests {

    @Test("a lite-mode session is not flagged as Pro")
    func liteSessionIsNotPro() {
        let session = ServeSession(inputType: "recorded", videoURL: nil, mode: "lite")
        let row = SessionHistoryRowView(session: session)
        #expect(row.isProSession == false)
    }

    @Test("a pro2d-mode session is flagged as Pro")
    func pro2dSessionIsPro() {
        let session = ServeSession(inputType: "recorded", videoURL: nil, mode: "pro2d")
        let row = SessionHistoryRowView(session: session)
        #expect(row.isProSession == true)
    }

    @Test("proSubtitle reports the correct serve and cue counts")
    func proSubtitleReportsCounts() {
        let session = ServeSession(inputType: "recorded", videoURL: nil, mode: "pro2d")
        let result1 = ServeResult(serveIndex: 0, summary: nil)
        result1.cues = [CueRecord(ruleId: "a", phase: "contact", message: "m", severity: "major")]
        let result2 = ServeResult(serveIndex: 1, summary: "clean")
        session.results = [result1, result2]
        let row = SessionHistoryRowView(session: session)

        #expect(row.proSubtitle == "Open side · 2 serves · 1 cue")
    }

    @Test("proSubtitle does not count a stored hip drive cue")
    func proSubtitleSkipsHipDriveCues() {
        let session = ServeSession(inputType: "recorded", videoURL: nil, mode: "pro2d")
        let result = ServeResult(serveIndex: 0, summary: nil)
        result.cues = [
            CueRecord(ruleId: "contact_left_hip_angle", phase: "contact", message: "m", severity: "major"),
            CueRecord(ruleId: "trophy_toss_arm_vertical", phase: "trophy_pose", message: "m", severity: "major"),
        ]
        session.results = [result]

        #expect(SessionHistoryRowView(session: session).proSubtitle == "Open side · 1 serve · 1 cue")
    }

    @Test("proSubtitle names the behind-server angle a session was recorded from")
    func proSubtitleNamesBehindServerAngle() {
        let session = ServeSession(inputType: "recorded", videoURL: nil, mode: "pro2d", recordingAngle: .behindServer)
        session.results = [ServeResult(serveIndex: 0, summary: "clean")]

        #expect(SessionHistoryRowView(session: session).proSubtitle == "Behind server · 1 serve · 0 cues")
    }

    @Test("a session saved before the angle existed reads as open side")
    func unrecognizedPersistedAngleReadsAsOpenSide() {
        #expect(RecordingAngle(persisted: "") == .openSide)
        #expect(RecordingAngle(persisted: "overhead") == .openSide)
        #expect(RecordingAngle(persisted: "behind_server") == .behindServer)
    }

    @Test("proSubtitle uses singular wording for a single serve and zero cues")
    func proSubtitleSingularWording() {
        let session = ServeSession(inputType: "recorded", videoURL: nil, mode: "pro2d")
        session.results = [ServeResult(serveIndex: 0, summary: "clean")]
        let row = SessionHistoryRowView(session: session)

        #expect(row.proSubtitle == "Open side · 1 serve · 0 cues")
    }
}
