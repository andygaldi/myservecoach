from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_serializer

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


class ProComparison(BaseModel):
    pro_id: str
    name: str
    checkpoints: list[ProCheckpoint] = Field(default_factory=list)


def _without_empty_pro_comparison(model: BaseModel, handler):
    """Serializes without `pro_comparison` when no pro was picked, so a Standard response keeps
    exactly the fields it had before the pro layer."""
    data = handler(model)
    if data.get("pro_comparison") is None:
        data.pop("pro_comparison", None)
    return data


class AnalyzeResponse(BaseModel):
    cues: list[Cue] = Field(default_factory=list)
    summary: str | None = None
    phases: list[PhaseDetection] = Field(default_factory=list)
    goal_result: GoalResult | None = None
    pro_comparison: ProComparison | None = None

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        return _without_empty_pro_comparison(self, handler)


class GoalPhaseFrame(BaseModel):
    frame: Frame
    detections: list[Detection] = Field(default_factory=list)


class GoalChunkResult(BaseModel):
    segment_index: int
    goal_result: GoalResult
    # None when the goal's own phase was never detected in this segment — the existing
    # "frame still shows without a skeleton" tolerance, not an error case.
    phase_frame: GoalPhaseFrame | None = None
    pro_comparison: ProComparison | None = None

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        return _without_empty_pro_comparison(self, handler)


class GoalChunkResponse(BaseModel):
    results: list[GoalChunkResult] = Field(default_factory=list)


class PoseResponse(BaseModel):
    frames: list[Frame]


class DetectionFrame(BaseModel):
    timestamp: float
    detections: list[Detection]


class DetectResponse(BaseModel):
    frames: list[DetectionFrame]
