from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

# Where the camera stands relative to the server. Separate from handedness: joint names are
# anatomical, so a camera move changes which motion cues are readable, not which joint is which.
ServeView = Literal["open_side", "behind_server"]

# What the player is hitting. "shadow" is a swing with no ball (practice at home): the engine ignores
# ball boxes, does not report release and skips every check that reads the ball or release.
Swing = Literal["court", "shadow"]


class Keypoint(BaseModel):
    x: float
    y: float
    confidence: float


class Frame(BaseModel):
    timestamp: float
    keypoints: dict[str, Keypoint]
    # Source image width / height. Keypoints are normalized per axis (x by width, y by height), so
    # angle metrics need this to measure in true degrees (see app.engine.angles.frame_aspect).
    # None for frames from before this field existed or from a client that doesn't send it.
    aspect_ratio: float | None = Field(default=None, gt=0)


class BoundingBox(BaseModel):
    x_min: float
    y_min: float
    x_max: float
    y_max: float


class Detection(BaseModel):
    label: str
    confidence: float
    bbox: BoundingBox


class AnalyzeRequest(BaseModel):
    frames: list[Frame] = Field(min_length=1)
    detections: list[list[Detection]] | None = None
    session_id: str | None = None
    goal_rule_id: str | None = None
    view: ServeView = "open_side"
    swing: Swing = "court"
    # A pro to compare the serve with (P7i); None is Standard. Unknown ids are refused with 400.
    pro_id: str | None = None


class SegmentRequest(BaseModel):
    frames: list[Frame] = Field(min_length=1)
    detections: list[list[Detection]] | None = None
    session_id: str | None = None
    view: ServeView = "open_side"


class ServeSegment(BaseModel):
    frames: list[Frame]
    detections: list[list[Detection]] | None = None


class SegmentResponse(BaseModel):
    segments: list[ServeSegment]


class ServePhase(str, Enum):
    start = "start"
    release = "release"
    trophy_pose = "trophy_pose"
    racket_drop = "racket_drop"
    contact = "contact"
    finish = "finish"


class Severity(str, Enum):
    major = "major"
    minor = "minor"


class Cue(BaseModel):
    rule_id: str
    phase: ServePhase
    message: str
    severity: Severity
    # Deviation detail (P6c): the measured value that failed the rule, plus the rule's own
    # metric/joints/threshold spec, so a client can render "measured 62° · target ≤45°" and draw
    # the measured segment without a hardcoded rule_id → visual mapping of its own. All optional
    # so a Cue can still be constructed from rule identity alone.
    metric: str | None = None
    joints: list[str] = Field(default_factory=list)
    measured_value: float | None = None
    comparison: str | None = None
    threshold: float | None = None
    threshold_min: float | None = None
    threshold_max: float | None = None
    # One-line drill for this rule (P7n part 2); both None for a rule with no drill.
    drill_id: str | None = None
    drill: str | None = None


class PhaseDetection(BaseModel):
    """Where a detected phase landed in the request's frame list.

    Keypoints are deliberately not repeated here — a client that posted the frames already has
    them, and `frame_index`/`timestamp` are enough to join back to the original frame.
    """

    phase: ServePhase
    frame_index: int
    timestamp: float


class GoalResult(BaseModel):
    passed: bool
    spoken_cue: str
    # False when the goal's phase was not found or its reading needed something not seen (the
    # ball, the racket, a joint). Such a swing is neither a pass nor a miss: `passed` is False and
    # the spoken cue says what could not be seen.
    measured: bool = True
    # Always populated — the ServePhase the goal's own rule targets (not always contact). `cue`
    # is the full firing Cue on a miss (for the failing-joint highlight), None on a pass.
    phase: ServePhase
    cue: Cue | None = None


class ProCheckpoint(BaseModel):
    """One checkpoint read against a pro's profile. Distances are in torso lengths and angles in
    degrees, as the rule scores them. `gap` is measured minus target; `direction` says where the
    reading sits against the match band: below it, above it or within it."""

    rule_id: str
    phase: ServePhase
    metric: str
    measured_value: float
    target: float
    match_band: list[float]
    close_band: list[float]
    grade: Literal["match", "close", "off"]
    gap: float
    direction: Literal["below", "within", "above"]


class LargestGap(BaseModel):
    """Where a curve is furthest from the pro's median: `point` of the stretch's STRETCH_POINTS
    (0 is its first event), `fraction` of the way through it, and the signed gap there (player
    minus pro, in the feature's unit)."""

    point: int
    fraction: float
    gap: float


class MovementFeature(BaseModel):
    """One feature over one stretch against the pro. `gap` is the RMS difference between the
    player's curve and the pro's median curve (a signed time difference for a timing feature, the
    signed difference at the last point for a `point` of "trophy_pose", which has no largest gap),
    `spread` the pro's own spread over the same points (never below one pose in time), `ratio`
    their quotient. `grade` is match at a ratio of 1 or less, close up to 2, off beyond, and None
    for a feature that is drawn but not graded."""

    feature: str
    unit: str
    graded: bool
    # "trophy_pose" for a reading of the last point alone of the stretch that ends at trophy pose, None for a whole curve
    # (or the timing). A feature graded both ways appears twice, once for each.
    point: Literal["trophy_pose"] | None = None
    gap: float
    spread: float
    ratio: float
    grade: Literal["match", "close", "off"] | None
    largest_gap: LargestGap | None = None


class MovementStretch(BaseModel):
    stretch: Literal["start_to_trophy_pose", "release_to_trophy_pose", "trophy_pose_to_contact"]
    start_event: str
    end_event: str
    start_time: float
    end_time: float
    features: list[MovementFeature] = Field(default_factory=list)
    # The pro's median moving skeleton over the stretch: per joint, one [x, y] per curve point,
    # relative to the mid-hip in torso lengths, as a right-handed server (Shelton is stored
    # mirrored). Skeleton points only; no pro footage.
    skeleton: dict[str, list[list[float | None]]] = Field(default_factory=dict)


class MovementComparison(BaseModel):
    # Where each event fell, in clip seconds; None where the body gave none.
    events: dict[str, float | None]
    stretches: list[MovementStretch] = Field(default_factory=list)
    # The pro's own events in seconds from their toss release (start is negative), so a replay can
    # play the pro's skeleton in real time beside the player's clip. An event the pro's profile
    # cannot vouch for (racket drop for Shelton) is left out, never ticked wrongly.
    pro_events: dict[str, float] = Field(default_factory=dict)


class ProComparison(BaseModel):
    pro_id: str
    name: str
    checkpoints: list[ProCheckpoint] = Field(default_factory=list)
    # Left out of the JSON when the pro has no movement profile for the view.
    movement: MovementComparison | None = Field(default=None, exclude_if=lambda v: v is None)


class AnalyzeResponse(BaseModel):
    cues: list[Cue] = Field(default_factory=list)
    summary: str | None = None
    phases: list[PhaseDetection] = Field(default_factory=list)
    goal_result: GoalResult | None = None
    # Left out of the JSON when no pro was picked, so a Standard response keeps its earlier fields.
    pro_comparison: ProComparison | None = Field(default=None, exclude_if=lambda v: v is None)


class GoalPhaseFrame(BaseModel):
    frame: Frame
    detections: list[Detection] = Field(default_factory=list)


class ServeReplay(BaseModel):
    """What the app needs to replay one serve of a Set Goal session beside a pro: the serve's own
    poses (the segment's frames) and where the body placed its events, in the session video's
    seconds. The app trims both to the clip it keeps."""

    events: dict[str, float | None]
    frames: list[Frame]


class GoalChunkResult(BaseModel):
    segment_index: int
    goal_result: GoalResult
    replay: ServeReplay | None = None
    # None when the goal's own phase was never detected in this segment — the existing
    # "frame still shows without a skeleton" tolerance, not an error case.
    phase_frame: GoalPhaseFrame | None = None
    # Left out of the JSON when no pro was picked, so a Standard response keeps its earlier fields.
    pro_comparison: ProComparison | None = Field(default=None, exclude_if=lambda v: v is None)


class GoalChunkResponse(BaseModel):
    results: list[GoalChunkResult] = Field(default_factory=list)


class PoseResponse(BaseModel):
    frames: list[Frame]


class DetectionFrame(BaseModel):
    timestamp: float
    detections: list[Detection]


class DetectResponse(BaseModel):
    frames: list[DetectionFrame]
