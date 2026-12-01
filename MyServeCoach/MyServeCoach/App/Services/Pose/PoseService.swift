import Foundation
import Vision

// MARK: - Domain Types

/// Normalized 2D keypoint. Coordinates are in Vision's normalized image space (0–1).
struct JointPoint: Codable, Sendable {
    let x: Float
    let y: Float
    let confidence: Float
}

/// Pose keypoints detected in a single sampled video frame.
/// `joints` keys are `VNHumanBodyPoseObservation.JointName.rawValue` strings.
struct PoseFrame: Codable, Sendable {
    let timestamp: Double
    let joints: [String: JointPoint]
    /// Width / height of the image Vision ran on; see `BackendFrame.aspectRatio`.
    var aspectRatio: Double? = nil
}

// MARK: - Constants

enum PoseConstants {
    /// Sample every Nth frame from the 30 fps source, yielding ~10 fps of pose data.
    static let kPoseSampleStride: Int = 3

    /// Minimum Vision confidence score for a joint to be included in a PoseFrame.
    static let kConfidenceThreshold: Float = 0.3
    /// Minimum number of joints above kConfidenceThreshold for a frame to be kept.
    static let kMinJointCount: Int = 4

    /// Mean joint displacement (normalized 0–1) per frame below which motion is considered idle.
    static let kVelocityThreshold: Float = 0.015
    /// Consecutive low-velocity transitions required to declare a gap between serves.
    static let kMinGapFrames: Int = 15
    /// Minimum frames a segment must contain to be counted as a serve.
    static let kMinServeFrames: Int = 12
}

// MARK: - Protocol

/// Extracts human pose keypoints from a serve video.
protocol PoseServiceProtocol {
    func extractPoses(from videoURL: URL, confidenceThreshold: Float) async throws -> [PoseFrame]
}

// MARK: - Live Implementation

/// Vision-framework-backed implementation. Filled in during the On-Device Pose epic.
final class LivePoseService: PoseServiceProtocol {
    func extractPoses(from videoURL: URL, confidenceThreshold: Float) async throws -> [PoseFrame] {
        // TODO: Use FrameSamplerService + PoseEstimationService
        throw PoseServiceError.notImplemented
    }
}

// MARK: - Errors

enum PoseServiceError: Error {
    case notImplemented
    case videoReadFailed(String)
    case noFramesDetected
}
