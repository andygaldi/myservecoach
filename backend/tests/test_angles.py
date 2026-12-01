import math
import pytest
from app.models import Frame, Keypoint
from app.engine.angles import (
    compute_angle,
    forearm_angle_from_vertical,
    joint_xy,
    keypoint_x,
    keypoint_y,
    segment_angle_from_vertical,
    DEFAULT_ASPECT_RATIO,
    frame_aspect,
    angle_xy,
    arm_straightness_angle,
    knee_flexion_angle,
    MIN_CONFIDENCE,
)
from conftest import make_frame


# --- compute_angle ---

def test_90_degree_angle():
    # right angle at origin: a=(1,0), b=(0,0), c=(0,1)
    assert compute_angle((1, 0), (0, 0), (0, 1)) == pytest.approx(90.0, abs=1e-6)


def test_180_degree_angle():
    # straight line: a=(-1,0), b=(0,0), c=(1,0)
    assert compute_angle((-1, 0), (0, 0), (1, 0)) == pytest.approx(180.0, abs=1e-6)


def test_0_degree_angle():
    # a and c on the same ray from b
    assert compute_angle((1, 0), (0, 0), (2, 0)) == pytest.approx(0.0, abs=1e-6)


def test_45_degree_angle():
    assert compute_angle((1, 0), (0, 0), (1, 1)) == pytest.approx(45.0, abs=1e-6)


def test_degenerate_zero_vector_returns_none():
    # b == a collapses one vector to zero length → None
    assert compute_angle((0, 0), (0, 0), (1, 0)) is None


# --- keypoint_y ---

def test_keypoint_y_returns_value_when_confidence_sufficient():
    frame = make_frame({"right_wrist": {"x": 0.5, "y": 0.7, "confidence": 0.9}})
    assert keypoint_y(frame, "right_wrist") == pytest.approx(0.7)


def test_keypoint_y_returns_none_below_min_confidence():
    frame = make_frame({"right_wrist": {"x": 0.5, "y": 0.7, "confidence": 0.3}})
    assert keypoint_y(frame, "right_wrist") is None


def test_keypoint_y_returns_none_for_missing_joint():
    frame = make_frame({})
    assert keypoint_y(frame, "right_wrist") is None


def test_keypoint_y_respects_custom_min_confidence():
    frame = make_frame({"right_wrist": {"x": 0.5, "y": 0.7, "confidence": 0.35}})
    assert keypoint_y(frame, "right_wrist", min_confidence=0.3) == pytest.approx(0.7)
    assert keypoint_y(frame, "right_wrist", min_confidence=0.4) is None


def test_keypoint_y_at_confidence_boundary_included():
    # confidence exactly at threshold IS included — the check is strict less-than (<), not <=
    frame = make_frame({"right_wrist": {"x": 0.5, "y": 0.7, "confidence": MIN_CONFIDENCE}})
    # MIN_CONFIDENCE < MIN_CONFIDENCE is False, so the value IS returned
    assert keypoint_y(frame, "right_wrist", min_confidence=MIN_CONFIDENCE) == pytest.approx(0.7)


# --- joint_xy ---

def test_joint_xy_returns_tuple_when_confidence_sufficient():
    frame = make_frame({"right_wrist": {"x": 0.3, "y": 0.6, "confidence": 0.9}})
    assert joint_xy(frame, "right_wrist") == (pytest.approx(0.3), pytest.approx(0.6))


def test_joint_xy_returns_none_for_missing_joint():
    frame = make_frame({})
    assert joint_xy(frame, "right_wrist") is None


def test_joint_xy_returns_none_below_min_confidence():
    frame = make_frame({"right_wrist": {"x": 0.3, "y": 0.6, "confidence": 0.3}})
    assert joint_xy(frame, "right_wrist") is None


def test_joint_xy_at_confidence_boundary_included():
    # confidence exactly at threshold IS included — same semantics as keypoint_y
    frame = make_frame({"right_wrist": {"x": 0.3, "y": 0.6, "confidence": MIN_CONFIDENCE}})
    assert joint_xy(frame, "right_wrist", min_confidence=MIN_CONFIDENCE) == (pytest.approx(0.3), pytest.approx(0.6))


def test_joint_xy_respects_custom_min_confidence():
    frame = make_frame({"right_wrist": {"x": 0.3, "y": 0.6, "confidence": 0.35}})
    assert joint_xy(frame, "right_wrist", min_confidence=0.3) == (pytest.approx(0.3), pytest.approx(0.6))
    assert joint_xy(frame, "right_wrist", min_confidence=0.4) is None


# --- keypoint_x ---

def test_keypoint_x_returns_x_when_confident():
    frame = make_frame({"right_wrist": {"x": 0.4, "y": 0.7, "confidence": 0.9}})
    assert keypoint_x(frame, "right_wrist") == pytest.approx(0.4)


def test_keypoint_x_returns_none_when_low_confidence():
    frame = make_frame({"right_wrist": {"x": 0.4, "y": 0.7, "confidence": 0.3}})
    assert keypoint_x(frame, "right_wrist") is None


# --- segment_angle_from_vertical ---

def test_segment_angle_from_vertical_zero_when_directly_above():
    frame = make_frame({
        "a": {"x": 0.5, "y": 0.5, "confidence": 0.9},
        "b": {"x": 0.5, "y": 0.7, "confidence": 0.9},
    })
    assert segment_angle_from_vertical(frame, "a", "b") == pytest.approx(0.0, abs=1e-6)


def test_segment_angle_from_vertical_ninety_when_horizontal():
    frame = make_frame({
        "a": {"x": 0.5, "y": 0.5, "confidence": 0.9},
        "b": {"x": 0.7, "y": 0.5, "confidence": 0.9},
    })
    assert segment_angle_from_vertical(frame, "a", "b") == pytest.approx(90.0, abs=1e-6)


def test_segment_angle_from_vertical_none_when_joint_missing():
    frame = make_frame({"a": {"x": 0.5, "y": 0.5, "confidence": 0.9}})
    assert segment_angle_from_vertical(frame, "a", "b") is None


def test_forearm_angle_from_vertical_matches_segment_angle_from_vertical():
    frame = make_frame({
        "right_elbow": {"x": 0.5, "y": 0.5, "confidence": 0.9},
        "right_wrist": {"x": 0.6, "y": 0.3, "confidence": 0.9},
    })
    assert forearm_angle_from_vertical(frame, "right") == segment_angle_from_vertical(
        frame, "right_elbow", "right_wrist"
    )


# --- True-degree angles (aspect-corrected) ---
# Keypoints are normalized x/width, y/height, so a 720x1280 frame stretches vertical distances
# by 1280/720 relative to horizontal ones. The P6c notes record the consequence: a limb truly
# 30° off vertical reads ≈45.8° in the squashed square.

W, H = 720, 1280


def _px(x: float, y: float) -> dict:
    """Pixel (origin top-left) -> normalized keypoint in the backend's y-up convention."""
    return {"x": x / W, "y": 1.0 - y / H, "confidence": 0.9}


def test_segment_angle_from_vertical_is_true_degrees():
    # wrist 100 px right of and 173.2 px above the shoulder: truly 30° off vertical.
    frame = make_frame({"a": _px(300, 900), "b": _px(400, 900 - 173.2)})
    assert segment_angle_from_vertical(frame, "a", "b") == pytest.approx(30.0, abs=0.05)


def test_segment_angle_from_vertical_reads_squashed_value_only_when_frame_says_square():
    # The same pixels in a frame declared square (aspect_ratio=1) give the old squashed number the
    # P6c notes record: ≈45.8° for a limb truly 30° off vertical at 720x1280.
    frame = make_frame({"a": _px(300, 900), "b": _px(400, 900 - 173.2)}).model_copy(update={"aspect_ratio": 1.0})
    assert segment_angle_from_vertical(frame, "a", "b") == pytest.approx(45.8, abs=0.1)


def test_arm_straightness_and_knee_angles_are_true_degrees():
    # Pixel-space 45° at the joint: segment 200 px straight up, other segment 200 px up and 200 px right.
    pts = {"s": _px(300, 500), "e": _px(300, 700), "w": _px(500, 500)}
    arm = make_frame({"left_shoulder": pts["s"], "left_elbow": pts["e"], "left_wrist": pts["w"]})
    leg = make_frame({"left_hip": pts["s"], "left_knee": pts["e"], "left_ankle": pts["w"]})
    assert arm_straightness_angle(arm, "left") == pytest.approx(45.0, abs=1e-6)
    assert knee_flexion_angle(leg, "left") == pytest.approx(45.0, abs=1e-6)


def test_angle_xy_scales_x_by_aspect_and_keeps_confidence_gating():
    frame = make_frame({"a": {"x": 0.5, "y": 0.5, "confidence": 0.9}, "low": {"x": 0.5, "y": 0.5, "confidence": 0.1}})
    assert angle_xy(frame, "a") == pytest.approx((0.5 * 0.5625, 0.5))
    assert angle_xy(frame, "low") is None
    assert angle_xy(frame, "missing") is None


def test_frame_aspect_uses_frame_value_else_locked_capture_default():
    assert frame_aspect(Frame(timestamp=0, keypoints={}, aspect_ratio=16 / 9)) == pytest.approx(16 / 9)
    assert frame_aspect(Frame(timestamp=0, keypoints={})) == DEFAULT_ASPECT_RATIO == pytest.approx(0.5625)


def test_frame_rejects_non_positive_aspect_ratio():
    with pytest.raises(ValueError):
        Frame(timestamp=0, keypoints={}, aspect_ratio=0)
