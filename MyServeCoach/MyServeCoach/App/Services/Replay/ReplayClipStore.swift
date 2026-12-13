import AVFoundation
import Foundation

/// A clip cut from a session video and kept in app storage.
nonisolated struct ReplayClipFile: Equatable, Sendable {
    let name: String
    /// The seconds of the session video the clip actually covers.
    let start: Double
    let end: Double
}

nonisolated protocol ReplayClipExporting: Sendable {
    func exportClip(from videoURL: URL, range: ClosedRange<Double>) async throws -> ReplayClipFile
}

/// Keeps each serve's replay clip in Application Support rather than the temporary folder the
/// session video lives in, which the system may empty. Sessions record only a file name, because
/// the app container's path changes between installs and updates.
nonisolated struct ReplayClipStore: ReplayClipExporting {
    enum StoreError: LocalizedError {
        case emptyRange
        case exportSessionUnavailable

        var errorDescription: String? {
            switch self {
            case .emptyRange: "The replay range lies outside the video."
            case .exportSessionUnavailable: "Could not create a video export session."
            }
        }
    }

    let directory: URL

    static let shared = ReplayClipStore(
        directory: URL.applicationSupportDirectory.appendingPathComponent("ReplayClips", isDirectory: true)
    )

    func url(for name: String) -> URL {
        directory.appendingPathComponent(name)
    }

    func exists(_ name: String) -> Bool {
        FileManager.default.fileExists(atPath: url(for: name).path)
    }

    /// Re-encodes the range to 720p so the cut is exact on the frame (a passthrough cut starts at
    /// the previous key frame, which would shift the clip against its poses).
    func exportClip(from videoURL: URL, range: ClosedRange<Double>) async throws -> ReplayClipFile {
        let asset = AVURLAsset(url: videoURL)
        let duration = try await asset.load(.duration).seconds
        let start = max(0, range.lowerBound)
        let end = min(duration, range.upperBound)
        guard end > start else { throw StoreError.emptyRange }
        guard let session = AVAssetExportSession(asset: asset, presetName: AVAssetExportPreset1280x720) else {
            throw StoreError.exportSessionUnavailable
        }
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let name = UUID().uuidString + ".mp4"
        session.timeRange = CMTimeRange(
            start: CMTime(seconds: start, preferredTimescale: 600),
            end: CMTime(seconds: end, preferredTimescale: 600)
        )
        do {
            try await session.export(to: url(for: name), as: .mp4)
        } catch {
            try? FileManager.default.removeItem(at: url(for: name))
            throw error
        }
        return ReplayClipFile(name: name, start: start, end: end)
    }

    func remove(_ names: [String]) {
        for name in names {
            try? FileManager.default.removeItem(at: url(for: name))
        }
    }
}
