import CoreGraphics

/// Places a pro's median skeleton over the player's frame: scaled to the player's torso length and
/// pinned at the player's mid-hip, so a pro filmed at another distance still lines up.
enum ProSkeletonGeometry {
    /// Width / height assumed for a frame that does not state one: the locked 720x1280 portrait
    /// capture, the same fallback `backend/app/engine/angles.py` uses.
    static let defaultAspectRatio = 720.0 / 1280.0

    /// The pro's joints in the frame's normalized, y-up space, or `nil` when the player's own
    /// shoulders or hips were not seen (nothing to scale or pin to).
    ///
    /// The profile's x is in image-height units (the backend scales x by the aspect before it
    /// measures), so x is divided by the aspect to return to a normalized width.
    static func joints(_ pro: [String: [Double]], pinnedTo frame: BackendFrame) -> [String: CGPoint]? {
        guard let ls = PoseSkeletonGeometry.joint("left_shoulder", in: frame),
              let rs = PoseSkeletonGeometry.joint("right_shoulder", in: frame),
              let lh = PoseSkeletonGeometry.joint("left_hip", in: frame),
              let rh = PoseSkeletonGeometry.joint("right_hip", in: frame) else { return nil }
        let aspect = frame.aspectRatio ?? defaultAspectRatio
        guard aspect > 0 else { return nil }

        let hip = CGPoint(x: (lh.x + rh.x) / 2, y: (lh.y + rh.y) / 2)
        let shoulder = CGPoint(x: (ls.x + rs.x) / 2, y: (ls.y + rs.y) / 2)
        let torso = hypot((shoulder.x - hip.x) * aspect, shoulder.y - hip.y)
        guard torso > 0 else { return nil }

        var placed: [String: CGPoint] = [:]
        for (name, xy) in pro where xy.count == 2 {
            placed[name] = CGPoint(x: hip.x + xy[0] * torso / aspect, y: hip.y + xy[1] * torso)
        }
        return placed
    }

    /// Bone endpoint pairs for the pro's placed joints, using the same bones as the player's.
    static func boneSegments(of joints: [String: CGPoint]) -> [(CGPoint, CGPoint)] {
        PoseSkeletonGeometry.bones.compactMap { bone in
            guard let a = joints[bone.0], let b = joints[bone.1] else { return nil }
            return (a, b)
        }
    }
}
