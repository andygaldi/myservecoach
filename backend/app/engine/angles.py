import math
from app.models import Frame

MIN_CONFIDENCE = 0.4

# Width / height of the locked 720x1280 portrait capture. Used for a frame that doesn't state its
# own aspect_ratio, so frames saved or posted before the field existed still measure in true
# degrees for the capture format every client records in.
DEFAULT_ASPECT_RATIO = 720 / 1280


def frame_aspect(frame: Frame) -> float:
    """Width / height of the image `frame`'s normalized keypoints came from."""
    return frame.aspect_ratio if frame.aspect_ratio is not None else DEFAULT_ASPECT_RATIO


def true_xy(xy: tuple[float, float], aspect: float) -> tuple[float, float]:
    """Rescales a normalized (x, y) point so both axes share one unit (the image height).

    Keypoints are normalized x by width and y by height, which squashes the image into a unit
    square and distorts any angle between them. Multiplying x by width/height restores the
    pixel-space shape, so `compute_angle` on the result is the angle a person sees in the image.
    """
    return (xy[0] * aspect, xy[1])


def compute_angle(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float | None:
    """Angle in degrees at joint b given three (x, y) points.

    Returns None for degenerate cases where one or both vectors have zero length.
    """
    ba = (a[0] - b[0], a[1] - b[1])
    bc = (c[0] - b[0], c[1] - b[1])
    dot = ba[0] * bc[0] + ba[1] * bc[1]
    mag_ba = math.hypot(*ba)
    mag_bc = math.hypot(*bc)
    if mag_ba == 0 or mag_bc == 0:
        return None
    cos_angle = max(-1.0, min(1.0, dot / (mag_ba * mag_bc)))
    return math.degrees(math.acos(cos_angle))


def joint_xy(frame: Frame, joint_name: str, min_confidence: float = MIN_CONFIDENCE) -> tuple[float, float] | None:
    """Normalized (x, y) coordinates of a joint, or None if below confidence threshold."""
    kp = frame.keypoints.get(joint_name)
    if kp is None or kp.confidence < min_confidence:
        return None
    return (kp.x, kp.y)


def keypoint_y(frame: Frame, joint_name: str, min_confidence: float = MIN_CONFIDENCE) -> float | None:
    """Normalized y-coordinate of a joint, or None if below confidence threshold."""
    kp = frame.keypoints.get(joint_name)
    if kp is None or kp.confidence < min_confidence:
        return None
    return kp.y


def keypoint_x(frame: Frame, joint_name: str, min_confidence: float = MIN_CONFIDENCE) -> float | None:
    """Normalized x-coordinate of a joint, or None if below confidence threshold."""
    kp = frame.keypoints.get(joint_name)
    if kp is None or kp.confidence < min_confidence:
        return None
    return kp.x


def knee_flexion_angle(frame: Frame, side: str) -> float | None:
    """Angle in degrees at the `side` knee (hip->knee->ankle). A straight leg is close to 180°;
    smaller angles indicate a more deeply bent (flexed) knee."""
    hip_xy = joint_xy(frame, f"{side}_hip")
    knee_xy = joint_xy(frame, f"{side}_knee")
    ankle_xy = joint_xy(frame, f"{side}_ankle")
    if hip_xy is None or knee_xy is None or ankle_xy is None:
        return None
    return compute_angle(hip_xy, knee_xy, ankle_xy)


def max_knee_flexion_angle(frame: Frame) -> float | None:
    """The more-flexed (smaller-angle) of the two knees this frame, or whichever side resolves
    if only one has confident keypoints; None if neither does."""
    angles = [a for a in (knee_flexion_angle(frame, "left"), knee_flexion_angle(frame, "right")) if a is not None]
    return min(angles) if angles else None


def hip_height(frame: Frame, side: str) -> float | None:
    """Normalized y-coordinate of the hip/pelvis: prefers the derived `pelvis` midpoint (more
    stable than a single hip keypoint) with a `side`-hip fallback when pelvis is unavailable."""
    pelvis_y = keypoint_y(frame, "pelvis")
    if pelvis_y is not None:
        return pelvis_y
    return keypoint_y(frame, f"{side}_hip")


def arm_straightness_angle(frame: Frame, side: str) -> float | None:
    """Angle in degrees at the `side` elbow (shoulder->elbow->wrist). A fully extended (straight)
    arm is close to 180°; a bent arm is smaller."""
    shoulder_xy = joint_xy(frame, f"{side}_shoulder")
    elbow_xy = joint_xy(frame, f"{side}_elbow")
    wrist_xy = joint_xy(frame, f"{side}_wrist")
    if shoulder_xy is None or elbow_xy is None or wrist_xy is None:
        return None
    return compute_angle(shoulder_xy, elbow_xy, wrist_xy)


def segment_angle_from_vertical(
    frame: Frame, joint_a: str, joint_b: str, aspect: float = 1.0
) -> float | None:
    """Angle in degrees between straight-up vertical (from `joint_a`) and the `joint_a`->`joint_b`
    segment. 0° when `joint_b` is directly above `joint_a`; grows as the segment tilts away from
    vertical. General form of the single-joint vertical-deviation angle used by
    `forearm_angle_from_vertical`.

    `aspect` is the image's width / height. The default 1.0 measures in the squashed normalized
    square, which phase detection was tuned in; rule metrics pass `frame_aspect(frame)` for true
    degrees.
    """
    a_xy = joint_xy(frame, joint_a)
    b_xy = joint_xy(frame, joint_b)
    if a_xy is None or b_xy is None:
        return None
    a_xy, b_xy = true_xy(a_xy, aspect), true_xy(b_xy, aspect)
    straight_up = (a_xy[0], a_xy[1] + 1.0)
    return compute_angle(straight_up, a_xy, b_xy)


def forearm_angle_from_vertical(frame: Frame, side: str) -> float | None:
    """Angle in degrees between the `side` forearm (elbow->wrist) and straight-up vertical.

    A 2D proxy for shoulder external rotation: 2D keypoints can't measure the humerus's axial
    rotation directly, but as the arm cocks into the "back-scratch" position the forearm visibly
    swings from pointing up (near release/trophy) to pointing down and behind the body (fully
    cocked) — so this angle grows toward 180° at maximum external rotation and shrinks again as
    the arm extends upward into contact.
    """
    return segment_angle_from_vertical(frame, f"{side}_elbow", f"{side}_wrist")
