import json
import math
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, model_validator

from app.models import Cue, Detection, Frame, ServePhase, Severity
from app.engine.angles import (
    angle_xy,
    compute_angle,
    frame_aspect,
    joint_xy,
    keypoint_x,
    keypoint_y,
    segment_angle_from_vertical,
    torso_length,
    MIN_CONFIDENCE,
)
from app.engine.context import DEFAULT_CONTEXT
from app.engine.drills import drill_for_rule
from app.engine.phases import bbox_center, pick_toss_ball

_RULES_PATH = Path(__file__).parent.parent.parent / "rules.json"


class _Window(BaseModel):
    """A reading taken over a stretch of the serve instead of at one phase frame: from `start`'s
    frame plus `start_offset_seconds` (negative is earlier) to `end`'s frame, both ends included."""

    start: ServePhase
    start_offset_seconds: float = 0.0
    end: ServePhase


class _Rule(BaseModel):
    id: str
    phase: ServePhase
    metric: Literal[
        "y_diff", "x_diff", "angle", "angle_from_vertical", "ball_offset_x", "ball_offset_y",
        "racket_low_offset_y", "ball_outside_span_x",
        # Degrees the neck sits behind the pelvis, from vertical; negative is forward.
        "trunk_lean_back",
        # Each distance metric again in torso lengths. The frame-fraction names above are the raw
        # readings the torso forms divide, so `compute_metric_value` and the calibration tools
        # still call them; rules.json scores every distance rule in torso lengths.
        "y_diff_torso", "x_diff_torso", "ball_offset_x_torso", "ball_offset_y_torso",
        "racket_low_offset_y_torso", "ball_outside_span_x_torso",
    ]
    joints: list[str]
    comparison: Literal["gte", "lte", "range"]
    threshold: float | None = None
    threshold_min: float | None = None
    threshold_max: float | None = None
    severity: Severity
    message: str
    # Not a Literal like `metric`/`comparison`: P7b adds a "behind_server" view (P15, a
    # "closed_side" one) without needing to touch this model again. A typo'd view in
    # rules.json loads as a distinct, permanently-unmatched value rather than failing
    # validation at import.
    view: str = "open_side"
    # A switched-off rule stays in rules.json so a source can bring it back, but no scoring path
    # reads it: `active_rules` leaves it out, so analyze, Set Goal chunks, shadow swing and the pro
    # comparison never score it.
    enabled: bool = True
    disabled_note: str | None = None
    # A goal-only rule is an optional Set Goal target, never a fault: Assessment, the pro comparison
    # and a Set Goal session on another goal never score it, so it never appears as a fault.
    goal_only: bool = False
    # When set, the rule reads the metric over this stretch of the serve and keeps the largest
    # value, not the value at its phase frame. `phase` still names the frame a goal result reports.
    window: _Window | None = None

    @model_validator(mode="after")
    def _validate_thresholds(self) -> "_Rule":
        if self.comparison in ("gte", "lte") and self.threshold is None:
            raise ValueError(
                f"Rule '{self.id}': 'threshold' is required for comparison '{self.comparison}'"
            )
        if self.comparison == "range" and (
            self.threshold_min is None or self.threshold_max is None
        ):
            raise ValueError(
                f"Rule '{self.id}': 'threshold_min' and 'threshold_max' are required for comparison 'range'"
            )
        return self


_RULES: list[_Rule] = [_Rule(**r) for r in json.loads(_RULES_PATH.read_text())["rules"]]

# The drift-check surface for Set Goal's goal_rule_id validation (Group 1/2) — computed once at
# import time alongside _RULES, so a goal that no longer names a real rule is rejected at request
# time rather than silently no-op'ing.
RULE_IDS: frozenset[str] = frozenset(rule.id for rule in _RULES if rule.enabled)

# Looks up a rule's own spec (notably `.phase`) by id, regardless of whether it fired — used by
# score_segment to report which ServePhase a goal's frame should come from.
RULES_BY_ID: dict[str, _Rule] = {rule.id: rule for rule in _RULES}

# P7m's two serve fundamentals: bands set from what nearly every pro does, not from a pro's own
# serves, so no pro profile carries them and a pro comparison never grades them. They are Standard
# cues only.
STANDARD_ONLY: frozenset[str] = frozenset({
    "behind_server_trophy_hitting_hand_low",
    "behind_server_contact_full_reach",
})


# Frames are on the app's sample grid (about 1/15 s), so a window edge that lands on a frame's own
# time must still include it despite float rounding in the phase frame's timestamp.
_WINDOW_EDGE_TOLERANCE_SECONDS = 1e-6

# Distance metrics whose raw reading is a normalized x offset (width) rather than a y offset
# (height); torso lengths are measured in image heights, so these are scaled by the aspect first.
_X_METRICS = {"x_diff", "ball_offset_x", "ball_outside_span_x"}
_TORSO_SUFFIX = "_torso"

# Raw metrics that read the ball box. A rule needs the ball when its metric is one of these (raw or
# in torso lengths), so a new ball rule is skipped in shadow mode without a flag in rules.json.
BALL_METRICS = frozenset({"ball_offset_x", "ball_offset_y", "ball_outside_span_x"})


def skipped_in_shadow(rule: "_Rule") -> bool:
    """A shadow swing has no ball, so release (found from the ball) and every ball reading are not
    checked. From the open side this leaves racket drop with no check: both of its rules read the
    ball, and no ball-free open-side racket drop rule exists yet."""
    return rule.phase == ServePhase.release or rule.metric.removesuffix(_TORSO_SUFFIX) in BALL_METRICS


def compute_metric_value(
    frame: Frame, metric: str, joints: list[str], detections: list[Detection] | None = None
) -> float | None:
    """Compute a rule metric's raw value for `frame`, or None if inputs are unavailable.

    Shared by `evaluate_rules` (reads `rule.metric`/`rule.joints`) and
    `tools/analyze_angles.py` (reads its own candidate metric specs) so calibration math and
    runtime rule-evaluation math stay identical by construction.

    A metric ending in `_torso` is the same reading divided by the frame's torso length.
    """
    if metric.endswith(_TORSO_SUFFIX):
        base = metric.removesuffix(_TORSO_SUFFIX)
        raw = compute_metric_value(frame, base, joints, detections)
        torso = torso_length(frame)
        if raw is None or torso is None:
            return None
        return (raw * frame_aspect(frame) if base in _X_METRICS else raw) / torso
    if metric == "trunk_lean_back":
        # Neck over pelvis, the same joints and sign as the pro lean readings: x is scaled by the
        # aspect (angle_xy), image y grows upward, and a neck behind the pelvis reads positive from
        # the open side the pros and the player are filmed from.
        neck, pelvis = angle_xy(frame, "neck"), angle_xy(frame, "pelvis")
        if neck is None or pelvis is None:
            return None
        return -math.degrees(math.atan2(neck[0] - pelvis[0], neck[1] - pelvis[1]))
    if metric == "y_diff":
        y0 = keypoint_y(frame, joints[0])
        y1 = keypoint_y(frame, joints[1])
        if y0 is None or y1 is None:
            return None
        return y0 - y1
    if metric == "x_diff":
        x0 = keypoint_x(frame, joints[0])
        x1 = keypoint_x(frame, joints[1])
        if x0 is None or x1 is None:
            return None
        return x0 - x1
    if metric == "angle":
        a = angle_xy(frame, joints[0])
        b = angle_xy(frame, joints[1])
        c = angle_xy(frame, joints[2])
        if a is None or b is None or c is None:
            return None
        return compute_angle(a, b, c)
    if metric == "angle_from_vertical":
        return segment_angle_from_vertical(frame, joints[0], joints[1])
    if metric == "ball_outside_span_x":
        # How far the toss ball sits outside the stretch of image x between two joints (nose to
        # hitting shoulder): 0 inside it, positive past the larger x, negative past the smaller.
        # The span is read per frame because the hitting shoulder moves relative to the nose.
        if not detections:
            return None
        toss = DEFAULT_CONTEXT.toss
        ball = pick_toss_ball(detections, joint_xy(frame, f"{toss}_wrist"), keypoint_y(frame, f"{toss}_shoulder"))
        a, b = joint_xy(frame, joints[0]), joint_xy(frame, joints[1])
        if ball is None or a is None or b is None:
            return None
        ball_x, _ = bbox_center(ball.bbox)
        low, high = min(a[0], b[0]), max(a[0], b[0])
        return ball_x - high if ball_x > high else ball_x - low if ball_x < low else 0.0
    if metric in ("ball_offset_x", "ball_offset_y"):
        if not detections:
            return None
        toss = DEFAULT_CONTEXT.toss
        ball = pick_toss_ball(detections, joint_xy(frame, f"{toss}_wrist"), keypoint_y(frame, f"{toss}_shoulder"))
        if ball is None:
            return None
        ball_x, ball_y = bbox_center(ball.bbox)
        joint = joint_xy(frame, joints[0])
        if joint is None:
            return None
        return (ball_x - joint[0]) if metric == "ball_offset_x" else (ball_y - joint[1])
    if metric == "racket_low_offset_y":
        # The lowest edge of the most confident racket box, relative to the joint: how far the
        # racket has dropped. Image y grows upward here, so a lower racket is a smaller value.
        rackets = [d for d in detections or [] if d.label == "racket"]
        joint = joint_xy(frame, joints[0])
        if not rackets or joint is None:
            return None
        return max(rackets, key=lambda d: d.confidence).bbox.y_min - joint[1]
    raise AssertionError(f"unreachable metric: {metric!r}")


def compute_rule_value(
    rule: _Rule,
    phase_frames: dict[ServePhase, Frame | None],
    phase_detections: dict[ServePhase, list[Detection] | None] | None = None,
    frames: list[Frame] | None = None,
) -> float | None:
    """The reading a rule scores: its metric at its phase frame, or for a windowed rule the largest
    reading of any frame in its window. None when the phase, the frames or the joints are missing."""
    if rule.window is None:
        frame = phase_frames.get(rule.phase)
        if frame is None:
            return None
        return compute_metric_value(frame, rule.metric, rule.joints, (phase_detections or {}).get(rule.phase))
    start, end = phase_frames.get(rule.window.start), phase_frames.get(rule.window.end)
    if start is None or end is None or not frames:
        return None
    low = start.timestamp + rule.window.start_offset_seconds - _WINDOW_EDGE_TOLERANCE_SECONDS
    high = end.timestamp + _WINDOW_EDGE_TOLERANCE_SECONDS
    readings = [
        v for f in frames if low <= f.timestamp <= high
        if (v := compute_metric_value(f, rule.metric, rule.joints)) is not None
    ]
    return max(readings) if readings else None


def _passes(value: float, rule: _Rule) -> bool:
    if rule.comparison == "gte":
        return value >= rule.threshold  # type: ignore[operator]
    if rule.comparison == "lte":
        return value <= rule.threshold  # type: ignore[operator]
    if rule.comparison == "range":
        return rule.threshold_min <= value <= rule.threshold_max  # type: ignore[operator]
    raise AssertionError(f"unreachable comparison: {rule.comparison!r}")


def active_rules(view: str, swing: str, goal_rule_id: str | None = None) -> list[_Rule]:
    """The rules that apply to a camera view and swing, in rules.json order: the single place that
    decides which checkpoints run, so the pass/fail check and the pro comparison never disagree.
    A goal-only rule runs only when it is the session's own goal."""
    return [
        r for r in _RULES
        if r.enabled and r.view == view and not (swing == "shadow" and skipped_in_shadow(r))
        and (not r.goal_only or r.id == goal_rule_id)
    ]


def evaluate_rules(
    phase_frames: dict[ServePhase, Frame | None],
    phase_detections: dict[ServePhase, list[Detection] | None] | None = None,
    view: str = "open_side",
    swing: str = "court",
    frames: list[Frame] | None = None,
    goal_rule_id: str | None = None,
) -> list[Cue]:
    cues = []
    for rule in active_rules(view, swing, goal_rule_id):
        value = compute_rule_value(rule, phase_frames, phase_detections, frames)
        if value is None:
            continue
        if not _passes(value, rule):
            drill = drill_for_rule(rule.id)
            cues.append(Cue(
                rule_id=rule.id,
                phase=rule.phase,
                message=rule.message,
                severity=rule.severity,
                metric=rule.metric,
                joints=rule.joints,
                measured_value=value,
                comparison=rule.comparison,
                threshold=rule.threshold,
                threshold_min=rule.threshold_min,
                threshold_max=rule.threshold_max,
                drill_id=drill[0] if drill else None,
                drill=drill[1] if drill else None,
            ))
    return cues
