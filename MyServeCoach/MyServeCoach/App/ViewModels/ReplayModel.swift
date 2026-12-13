import AVFoundation
import Foundation
import Observation

/// Drives one replay: the player, the playhead on the timeline, speed and the line-up switch. The
/// clock maths lives in `ReplayTimeline`; this only keeps the player and the timeline agreeing.
@MainActor
@Observable
final class ReplayModel {
    /// Slow motion plays at a quarter of real time.
    static let slowRate: Float = 0.25

    let timeline: ReplayTimeline
    let title: String
    let proName: String?
    let player: AVPlayer
    /// Seconds on the timeline; 0 is the player's toss release.
    private(set) var time: Double
    private(set) var isPlaying = false
    var slowMotion = false {
        didSet { if isPlaying { player.rate = rate } }
    }
    var lineUp = false

    private var observer: Any?
    private var wasPlayingBeforeScrub = false

    private var rate: Float { slowMotion ? Self.slowRate : 1 }

    init(content: ReplayContent, store: ReplayClipStore = .shared) {
        timeline = ReplayTimeline(replay: content.replay, pro: content.pro)
        title = content.title
        proName = timeline.pro?.name
        player = AVPlayer(url: store.url(for: content.clipName))
        player.actionAtItemEnd = .pause
        time = timeline.startTime
        seek(to: time)
        observer = player.addPeriodicTimeObserver(
            forInterval: CMTime(value: 1, timescale: 30), queue: .main
        ) { [weak self] cm in
            MainActor.assumeIsolated { self?.playerMoved(to: cm.seconds) }
        }
    }

    /// Stops the player and its observer; called when the screen goes away.
    func stop() {
        player.pause()
        if let observer { player.removeTimeObserver(observer) }
        observer = nil
        isPlaying = false
    }

    func togglePlay() {
        if isPlaying {
            player.pause()
            isPlaying = false
            return
        }
        if time >= timeline.span.upperBound - 0.05 { seek(to: timeline.startTime) }
        isPlaying = true
        player.playImmediately(atRate: rate)
    }

    /// Moves the playhead to a timeline second, from a drag on the timeline.
    func scrub(to newTime: Double) {
        if isPlaying {
            player.pause()
            isPlaying = false
            wasPlayingBeforeScrub = true
        }
        seek(to: min(max(newTime, timeline.span.lowerBound), timeline.span.upperBound))
    }

    func endScrub() {
        guard wasPlayingBeforeScrub else { return }
        wasPlayingBeforeScrub = false
        togglePlay()
    }

    func restart() {
        seek(to: timeline.startTime)
    }

    private func seek(to timelineTime: Double) {
        time = timelineTime
        let target = CMTime(seconds: timeline.clipTime(forTimeline: timelineTime), preferredTimescale: 600)
        player.seek(to: target, toleranceBefore: .zero, toleranceAfter: .zero)
    }

    private func playerMoved(to clipSeconds: Double) {
        guard isPlaying else { return }
        time = timeline.timeline(forClipTime: clipSeconds)
        if time >= timeline.span.upperBound - 0.02 {
            player.pause()
            isPlaying = false
        }
    }
}
