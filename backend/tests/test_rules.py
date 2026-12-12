import pytest
from pydantic import ValidationError
from app.models import BoundingBox, Cue, Detection, Frame, Keypoint, ServePhase, Severity
from app.engine.angles import segment_angle_from_vertical
from app.engine.rules import RULES_BY_ID, compute_metric_value, evaluate_rules, _Rule
import app.engine.rules as rules_module
from conftest import make_frame


# Canonical "perfect" keypoints for the P5-calibrated 9-rule open-side set — every rule
# passes, zero cues produced. Values numerically verified against the real
# compute_metric_value() during Phase P5 implementation (see phases/2026-07-09-p5-rule-
# calibration-2d/plan.md Group 5 run notes).

# release_toss_arm_straight: shoulder/elbow/wrist collinear vertical → 180° ✓
# release_toss_hand_eye_height: wrist y=0.95, nose y=0.9 → diff=+0.05 = 0.17 torso lengths, in [-0.38,0.95] ✓
PERFECT_RELEASE = {
    "left_shoulder": {"x": 0.4, "y": 0.6, "confidence": 0.9},
    "left_elbow":    {"x": 0.4, "y": 0.8, "confidence": 0.9},
    "left_wrist":    {"x": 0.4, "y": 0.95, "confidence": 0.9},
    "nose":          {"x": 0.4, "y": 0.9, "confidence": 0.9},
    # Distance rules read in torso lengths, so every frame they judge carries a torso: here
    # shoulders at y=0.6 over hips at y=0.3, 0.3 of the image height long.
    "right_shoulder": {"x": 0.4, "y": 0.6, "confidence": 0.9},
    "left_hip":       {"x": 0.4, "y": 0.3, "confidence": 0.9},
    "right_hip":      {"x": 0.4, "y": 0.3, "confidence": 0.9},
}

# trophy_toss_arm_straight: shoulder/elbow/wrist collinear vertical → 180° ✓
# trophy_toss_arm_vertical: shoulder->wrist perfectly vertical → 0° ✓
# trophy_hitting_elbow_shoulder_line: left_shoulder/right_shoulder/right_elbow collinear
#   horizontal (elbow extended out in line with the shoulders) → 180° ✓
PERFECT_TROPHY = {
    "left_shoulder":  {"x": 0.4, "y": 0.6, "confidence": 0.9},
    "left_elbow":     {"x": 0.4, "y": 0.75, "confidence": 0.9},
    "left_wrist":     {"x": 0.4, "y": 0.9, "confidence": 0.9},
    "right_shoulder": {"x": 0.6, "y": 0.6, "confidence": 0.9},
    "right_elbow":    {"x": 0.8, "y": 0.6, "confidence": 0.9},
}

# racket_drop_ball_height/racket_drop_ball_front: ball bbox center (0.45, 0.95) relative to
# left_shoulder (0.4, 0.6), torso 0.14 → offset_y=+0.35 = 2.5 torso lengths (in [2.12,3.71]),
# offset_x=+0.05 = 0.2 torso lengths (in [-0.23,0.56]) ✓
PERFECT_RACKET_DROP = {
    "left_shoulder": {"x": 0.4, "y": 0.6, "confidence": 0.9},
    "right_shoulder": {"x": 0.4, "y": 0.6, "confidence": 0.9},
    "left_hip": {"x": 0.4, "y": 0.46, "confidence": 0.9},  # torso 0.14 of the image height
    "right_hip": {"x": 0.4, "y": 0.46, "confidence": 0.9},
}
PERFECT_RACKET_DROP_DETECTIONS = [
    Detection(label="ball", confidence=0.9, bbox=BoundingBox(x_min=0.43, x_max=0.47, y_min=0.93, y_max=0.97)),
]

# contact_left_hip_angle: shoulder(0.4,0.6)/hip(0.4,0.3)/knee(0.55,0.1) → ≈157° in true degrees ✓
# contact_shoulders_stacked: right_shoulder x=0.41 vs left_shoulder x=0.4 → diff=+0.01, about 0.02 torso lengths, in [-0.45,0.2] ✓
PERFECT_CONTACT = {
    "left_shoulder":  {"x": 0.4, "y": 0.6, "confidence": 0.9},
    "left_hip":       {"x": 0.4, "y": 0.3, "confidence": 0.9},
    "left_knee":      {"x": 0.55, "y": 0.1, "confidence": 0.9},
    "right_shoulder": {"x": 0.41, "y": 0.62, "confidence": 0.9},
    "right_hip":      {"x": 0.4, "y": 0.3, "confidence": 0.9},
}


def perfect_phases():
    return {
        ServePhase.release:     make_frame(PERFECT_RELEASE),
        ServePhase.trophy_pose: make_frame(PERFECT_TROPHY),
        ServePhase.racket_drop: make_frame(PERFECT_RACKET_DROP),
        ServePhase.contact:     make_frame(PERFECT_CONTACT),
    }


def perfect_detections():
    return {ServePhase.racket_drop: PERFECT_RACKET_DROP_DETECTIONS}


# --- Zero-cue baseline ---

def test_perfect_frames_fire_no_cues():
    assert evaluate_rules(perfect_phases(), perfect_detections()) == []


# --- Individual rule violations (isolated: only the named rule fails) ---

def test_release_toss_arm_straight_fires():
    phases = perfect_phases()
    phases[ServePhase.release] = make_frame({
        **PERFECT_RELEASE,
        "left_elbow": {"x": 0.55, "y": 0.8, "confidence": 0.9},  # bent to the side → ~98°
    })
    cues = evaluate_rules(phases, perfect_detections())
    assert len(cues) == 1
    assert cues[0].rule_id == "release_toss_arm_straight"
    assert cues[0].phase == ServePhase.release
    assert cues[0].severity.value == "major"
    assert "toss" in cues[0].message.lower()


def test_release_toss_hand_eye_height_fires():
    phases = perfect_phases()
    phases[ServePhase.release] = make_frame({
        **PERFECT_RELEASE,
        "nose": {"x": 0.4, "y": 0.5, "confidence": 0.9},  # far below wrist → diff=+0.45
    })
    cues = evaluate_rules(phases, perfect_detections())
    assert len(cues) == 1
    assert cues[0].rule_id == "release_toss_hand_eye_height"
    assert cues[0].phase == ServePhase.release


def test_trophy_hitting_elbow_shoulder_line_fires():
    phases = perfect_phases()
    phases[ServePhase.trophy_pose] = make_frame({
        **PERFECT_TROPHY,
        "right_elbow": {"x": 0.8, "y": 0.4, "confidence": 0.9},  # dropped below the line
    })
    cues = evaluate_rules(phases, perfect_detections())
    assert len(cues) == 1
    assert cues[0].rule_id == "trophy_hitting_elbow_shoulder_line"
    assert cues[0].phase == ServePhase.trophy_pose


def test_trophy_toss_arm_straight_fires():
    phases = perfect_phases()
    phases[ServePhase.trophy_pose] = make_frame({
        **PERFECT_TROPHY,
        "left_elbow": {"x": 0.55, "y": 0.75, "confidence": 0.9},  # bent to the side
    })
    cues = evaluate_rules(phases, perfect_detections())
    assert len(cues) == 1
    assert cues[0].rule_id == "trophy_toss_arm_straight"
    assert cues[0].phase == ServePhase.trophy_pose


def test_trophy_toss_arm_vertical_fires():
    phases = perfect_phases()
    phases[ServePhase.trophy_pose] = make_frame({
        **PERFECT_TROPHY,
        # Straight but diagonal (still 180° at elbow, so arm_straight still passes) → ~37° from vertical in true degrees
        "left_elbow": {"x": 0.6, "y": 0.75, "confidence": 0.9},
        "left_wrist": {"x": 0.8, "y": 0.9, "confidence": 0.9},
    })
    cues = evaluate_rules(phases, perfect_detections())
    assert len(cues) == 1
    assert cues[0].rule_id == "trophy_toss_arm_vertical"
    assert cues[0].phase == ServePhase.trophy_pose


def test_racket_drop_ball_height_fires():
    phases = perfect_phases()
    detections = {ServePhase.racket_drop: [
        Detection(label="ball", confidence=0.9, bbox=BoundingBox(x_min=0.43, x_max=0.47, y_min=1.28, y_max=1.32)),
    ]}
    cues = evaluate_rules(phases, detections)
    assert len(cues) == 1
    assert cues[0].rule_id == "racket_drop_ball_height"
    assert cues[0].phase == ServePhase.racket_drop


def test_racket_drop_ball_front_fires():
    phases = perfect_phases()
    detections = {ServePhase.racket_drop: [
        Detection(label="ball", confidence=0.9, bbox=BoundingBox(x_min=0.88, x_max=0.92, y_min=0.93, y_max=0.97)),
    ]}
    cues = evaluate_rules(phases, detections)
    assert len(cues) == 1
    assert cues[0].rule_id == "racket_drop_ball_front"
    assert cues[0].phase == ServePhase.racket_drop


# --- Hip drive at contact is switched off (P7n part 1) ---
# Intent: the captain wrote "I don't have a lot of confidence in the hip drive at contact cue or
# rule. So it's ok if we don't show that one unless / until it comes up in a source like Kovacs or
# a YouTube video". Both rules stay in rules.json, off, and no scoring path reads them.

HIP_RULE_IDS = {"contact_left_hip_angle", "behind_server_contact_left_hip_angle"}


def test_a_straight_leg_at_contact_raises_no_hip_cue():
    phases = perfect_phases()
    phases[ServePhase.contact] = make_frame({
        **PERFECT_CONTACT,
        "left_knee": {"x": 0.4, "y": 0.05, "confidence": 0.9},  # fully straight leg → 180°
    })
    # The reading is still outside the rule's 120-175 range, so only the switch keeps it silent.
    rule = RULES_BY_ID["contact_left_hip_angle"]
    value = compute_metric_value(phases[ServePhase.contact], rule.metric, rule.joints)
    assert not rule.threshold_min <= value <= rule.threshold_max
    assert evaluate_rules(phases, perfect_detections()) == []


def test_both_hip_rules_stay_in_rules_json_switched_off_with_a_note():
    assert {r for r in HIP_RULE_IDS if not RULES_BY_ID[r].enabled} == HIP_RULE_IDS
    assert all("source" in RULES_BY_ID[r].disabled_note for r in HIP_RULE_IDS)


@pytest.mark.parametrize("view", ["open_side", "behind_server"])
@pytest.mark.parametrize("swing", ["court", "shadow"])
def test_active_rules_leave_the_hip_rules_out(view, swing):
    assert HIP_RULE_IDS.isdisjoint(r.id for r in rules_module.active_rules(view, swing))


def test_the_roadmap_check_counts_hold_after_hiding_hip_drive():
    # Goal-only rules are Set Goal targets, not checks, so the roadmap's counts leave them out.
    on = [r for r in rules_module._RULES if r.enabled and not r.goal_only]
    assert (sum(r.view == "open_side" for r in on), sum(r.view == "behind_server" for r in on)) == (8, 11)


def test_no_cue_wording_mentions_the_wrist():
    # Intent: the task's words, "No cue mentions the wrist" (the video's wrist-snap myth).
    from app.engine.goal_cues import _DIRECTION_PHRASES

    words = [r.message for r in rules_module._RULES if r.enabled]
    for phrases in _DIRECTION_PHRASES.values():
        words += [phrases] if isinstance(phrases, str) else list(phrases)
    assert [w for w in words if "wrist" in w.lower()] == []


def test_contact_shoulders_stacked_fires():
    phases = perfect_phases()
    phases[ServePhase.contact] = make_frame({
        **PERFECT_CONTACT,
        "right_shoulder": {"x": 0.6, "y": 0.62, "confidence": 0.9},  # far right of left_shoulder
    })
    cues = evaluate_rules(phases, perfect_detections())
    assert len(cues) == 1
    assert cues[0].rule_id == "contact_shoulders_stacked"
    assert cues[0].phase == ServePhase.contact


# --- Skip conditions ---

def test_none_phase_frame_skips_its_rules():
    phases = {
        ServePhase.release:     None,
        ServePhase.trophy_pose: make_frame(PERFECT_TROPHY),
        ServePhase.racket_drop: make_frame(PERFECT_RACKET_DROP),
        ServePhase.contact:     make_frame(PERFECT_CONTACT),
    }
    assert evaluate_rules(phases, perfect_detections()) == []


def test_low_confidence_keypoints_skip_rule():
    low_conf = {k: {**v, "confidence": 0.1} for k, v in PERFECT_TROPHY.items()}
    phases = perfect_phases()
    phases[ServePhase.trophy_pose] = make_frame(low_conf)
    assert evaluate_rules(phases, perfect_detections()) == []


def test_missing_keypoint_skips_rule():
    phases = perfect_phases()
    # Remove the toss shoulder — angle metrics needing it can't be computed → rule skipped
    trophy_kps = {k: v for k, v in PERFECT_TROPHY.items() if k != "left_shoulder"}
    phases[ServePhase.trophy_pose] = make_frame(trophy_kps)
    cues = evaluate_rules(phases, perfect_detections())
    # trophy_toss_arm_straight/trophy_toss_arm_vertical/trophy_hitting_elbow_shoulder_line all
    # need left_shoulder — all skipped; no other trophy rules fire either
    assert cues == []


# --- Ordering and counts ---

def test_rules_evaluated_in_order():
    # Both trophy rules fire; they should appear in rules.json order
    phases = perfect_phases()
    phases[ServePhase.trophy_pose] = make_frame({
        **PERFECT_TROPHY,
        "right_elbow": {"x": 0.8, "y": 0.4, "confidence": 0.9},   # elbow_shoulder_line fires
        "left_elbow":  {"x": 0.55, "y": 0.75, "confidence": 0.9},  # toss_arm_straight fires
    })
    cues = evaluate_rules(phases, perfect_detections())
    assert len(cues) == 2
    assert cues[0].rule_id == "trophy_hitting_elbow_shoulder_line"  # comes first in rules.json
    assert cues[1].rule_id == "trophy_toss_arm_straight"            # comes second


# --- New multi-rule tests ---

def test_all_rules_fire_simultaneously():
    phases = {
        ServePhase.release: make_frame({
            **PERFECT_RELEASE,
            "left_elbow": {"x": 0.55, "y": 0.8, "confidence": 0.9},  # arm_straight fires
            "nose": {"x": 0.4, "y": 0.5, "confidence": 0.9},          # eye_height fires
        }),
        ServePhase.trophy_pose: make_frame({
            **PERFECT_TROPHY,
            "right_elbow": {"x": 0.8, "y": 0.4, "confidence": 0.9},   # elbow_shoulder_line fires
            "left_elbow":  {"x": 0.6, "y": 0.75, "confidence": 0.9},  # diagonal: still straight...
            "left_wrist":  {"x": 0.8, "y": 0.9, "confidence": 0.9},   # ...but not vertical → fires
        }),
        ServePhase.racket_drop: make_frame(PERFECT_RACKET_DROP),
        ServePhase.contact: make_frame({
            **PERFECT_CONTACT,
            "left_knee": {"x": 0.4, "y": 0.05, "confidence": 0.9},          # hip_angle would fire if it were on
            "right_shoulder": {"x": 0.6, "y": 0.62, "confidence": 0.9},     # shoulders_stacked fires
        }),
    }
    detections = {ServePhase.racket_drop: [
        Detection(label="ball", confidence=0.9, bbox=BoundingBox(x_min=0.88, x_max=0.92, y_min=0.93, y_max=0.97)),
    ]}  # ball far right → racket_drop_ball_front fires; racket_drop_ball_height still passes (y unchanged)
    cues = evaluate_rules(phases, detections)
    rule_ids = [c.rule_id for c in cues]
    assert rule_ids == [
        "release_toss_arm_straight",
        "release_toss_hand_eye_height",
        "trophy_hitting_elbow_shoulder_line",
        "trophy_toss_arm_vertical",
        "racket_drop_ball_front",
        "contact_shoulders_stacked",
    ]


def test_evaluate_rules_with_missing_phase_key():
    # Empty dict — no phases present at all — should return no cues
    assert evaluate_rules({}) == []


def test_empty_keypoints_frame():
    # All frames have empty keypoints — metric computation always returns None → no cues
    phases = {
        ServePhase.release:     make_frame({}),
        ServePhase.trophy_pose: make_frame({}),
        ServePhase.racket_drop: make_frame({}),
        ServePhase.contact:     make_frame({}),
    }
    assert evaluate_rules(phases) == []


# --- _Rule model validation ---

def test_rule_model_rejects_unknown_comparison():
    with pytest.raises(ValidationError):
        _Rule(
            id="test",
            phase="trophy_pose",
            metric="y_diff",
            joints=["left_wrist", "left_shoulder"],
            comparison="eq",  # not a valid Literal
            threshold=0.0,
            severity="major",
            message="test",
        )


def test_rule_model_rejects_unknown_metric():
    with pytest.raises(ValidationError):
        _Rule(
            id="test",
            phase="trophy_pose",
            metric="z_diff",  # not a valid Literal
            joints=["left_wrist", "left_shoulder"],
            comparison="gte",
            threshold=0.0,
            severity="major",
            message="test",
        )


def test_rule_model_defaults_view_to_open_side():
    rule = _Rule(
        id="test",
        phase="trophy_pose",
        metric="y_diff",
        joints=["left_wrist", "left_shoulder"],
        comparison="gte",
        threshold=0.0,
        severity="major",
        message="test",
    )
    assert rule.view == "open_side"


# --- New metric types ---

def _ball_detection(x_min, y_min, x_max, y_max) -> Detection:
    return Detection(label="ball", confidence=0.9, bbox=BoundingBox(x_min=x_min, y_min=y_min, x_max=x_max, y_max=y_max))


def _racket_detection() -> Detection:
    return Detection(label="racket", confidence=0.9, bbox=BoundingBox(x_min=0.1, y_min=0.1, x_max=0.2, y_max=0.2))


def test_x_diff_metric():
    frame = make_frame({
        "right_shoulder": {"x": 0.6, "y": 0.5, "confidence": 0.9},
        "left_shoulder":  {"x": 0.4, "y": 0.5, "confidence": 0.9},
    })
    value = compute_metric_value(frame, "x_diff", ["right_shoulder", "left_shoulder"])
    assert value == pytest.approx(0.2)


def test_angle_from_vertical_metric():
    frame = make_frame({
        "left_shoulder": {"x": 0.5, "y": 0.5, "confidence": 0.9},
        "left_wrist":    {"x": 0.6, "y": 0.3, "confidence": 0.9},
    })
    value = compute_metric_value(frame, "angle_from_vertical", ["left_shoulder", "left_wrist"])
    assert value == segment_angle_from_vertical(frame, "left_shoulder", "left_wrist")


def test_ball_offset_y_metric_with_detection():
    frame = make_frame({"left_shoulder": {"x": 0.4, "y": 0.6, "confidence": 0.9}})
    detections = [_ball_detection(0.35, 0.75, 0.45, 0.85)]  # ball center y = 0.8
    value = compute_metric_value(frame, "ball_offset_y", ["left_shoulder"], detections)
    assert value == pytest.approx(0.2)  # 0.8 - 0.6


def test_ball_offset_x_metric_with_detection():
    frame = make_frame({"left_shoulder": {"x": 0.4, "y": 0.6, "confidence": 0.9}})
    detections = [_ball_detection(0.45, 0.75, 0.55, 0.85)]  # ball center x = 0.5
    value = compute_metric_value(frame, "ball_offset_x", ["left_shoulder"], detections)
    assert value == pytest.approx(0.1)  # 0.5 - 0.4


def test_ball_outside_span_x_is_zero_between_the_joints_and_signed_distance_past_them():
    # Source: the captain's P7e answer, a toss from the nose to the hitting shoulder.
    frame = make_frame({
        "nose": {"x": 0.50, "y": 0.9, "confidence": 0.9},
        "right_shoulder": {"x": 0.56, "y": 0.6, "confidence": 0.9},
    })
    joints = ["nose", "right_shoulder"]

    def at(ball_x: float) -> float | None:
        detections = [_ball_detection(ball_x - 0.01, 0.75, ball_x + 0.01, 0.85)]
        return compute_metric_value(frame, "ball_outside_span_x", joints, detections)

    assert at(0.53) == pytest.approx(0.0)
    assert at(0.62) == pytest.approx(0.06)   # past the hitting shoulder
    assert at(0.45) == pytest.approx(-0.05)  # past the nose, away from the hitting side
    assert compute_metric_value(frame, "ball_outside_span_x", joints, []) is None


def test_ball_offset_metric_returns_none_when_no_ball_detected():
    frame = make_frame({"left_shoulder": {"x": 0.4, "y": 0.6, "confidence": 0.9}})
    assert compute_metric_value(frame, "ball_offset_y", ["left_shoulder"], []) is None
    assert compute_metric_value(frame, "ball_offset_y", ["left_shoulder"], [_racket_detection()]) is None


def test_ball_offset_metric_returns_none_when_detections_is_none():
    frame = make_frame({"left_shoulder": {"x": 0.4, "y": 0.6, "confidence": 0.9}})
    assert compute_metric_value(frame, "ball_offset_y", ["left_shoulder"], None) is None


# --- View filtering ---

def _fixture_rule(rule_id: str, view: str) -> _Rule:
    return _Rule(
        id=rule_id,
        phase=ServePhase.trophy_pose,
        metric="y_diff",
        joints=["left_wrist", "left_shoulder"],
        comparison="gte",
        threshold=999.0,  # always fails — left_wrist y (0.2) is never >= 999
        severity="major",
        message=f"{rule_id} fired",
        view=view,
    )


def _view_fixture_phases():
    return {
        ServePhase.trophy_pose: make_frame({
            "left_wrist":    {"x": 0.3, "y": 0.2, "confidence": 0.9},
            "left_shoulder": {"x": 0.4, "y": 0.65, "confidence": 0.9},
        }),
    }


def test_evaluate_rules_defaults_to_open_side_view(monkeypatch):
    fixture_rules = [_fixture_rule("open_side_rule", "open_side"), _fixture_rule("behind_server_rule", "behind_server")]
    monkeypatch.setattr(rules_module, "_RULES", fixture_rules)
    cues = evaluate_rules(_view_fixture_phases())
    assert [c.rule_id for c in cues] == ["open_side_rule"]


def test_evaluate_rules_respects_explicit_view_argument(monkeypatch):
    fixture_rules = [_fixture_rule("open_side_rule", "open_side"), _fixture_rule("behind_server_rule", "behind_server")]
    monkeypatch.setattr(rules_module, "_RULES", fixture_rules)
    cues = evaluate_rules(_view_fixture_phases(), view="behind_server")
    assert [c.rule_id for c in cues] == ["behind_server_rule"]


# --- Detections threading ---

def test_evaluate_rules_passes_detections_to_ball_offset_rule(monkeypatch):
    fixture_rule = _Rule(
        id="ball_offset_rule",
        phase=ServePhase.racket_drop,
        metric="ball_offset_y",
        joints=["left_shoulder"],
        comparison="gte",
        threshold=999.0,  # always fails when a value is computed
        severity="major",
        message="ball offset fired",
        view="open_side",
    )
    monkeypatch.setattr(rules_module, "_RULES", [fixture_rule])
    phases = {
        ServePhase.racket_drop: make_frame({"left_shoulder": {"x": 0.4, "y": 0.6, "confidence": 0.9}}),
    }
    detections = {ServePhase.racket_drop: [_ball_detection(0.35, 0.75, 0.45, 0.85)]}

    cues = evaluate_rules(phases, detections)
    assert [c.rule_id for c in cues] == ["ball_offset_rule"]

    cues_without_detections = evaluate_rules(phases)
    assert cues_without_detections == []


# --- Deviation detail on emitted cues (P6c) ---

def test_cue_carries_deviation_detail_for_single_threshold_rule():
    """A gte/lte rule's cue reports the measured value and only `threshold`."""
    phases = perfect_phases()
    bad_trophy = {
        **PERFECT_TROPHY,
        # Straight but diagonal → trophy_toss_arm_vertical fires; arm_straight still passes.
        "left_elbow": {"x": 0.6, "y": 0.75, "confidence": 0.9},
        "left_wrist": {"x": 0.8, "y": 0.9, "confidence": 0.9},
    }
    phases[ServePhase.trophy_pose] = make_frame(bad_trophy)

    cues = evaluate_rules(phases, perfect_detections())
    assert len(cues) == 1
    cue = cues[0]
    assert cue.rule_id == "trophy_toss_arm_vertical"
    assert cue.metric == "angle_from_vertical"
    assert cue.joints == ["left_shoulder", "left_wrist"]
    assert cue.comparison == "lte"
    assert cue.threshold == RULES_BY_ID["trophy_toss_arm_vertical"].threshold
    assert cue.threshold_min is None
    assert cue.threshold_max is None
    # The reported value is exactly what the rule was evaluated against.
    assert cue.measured_value == compute_metric_value(
        make_frame(bad_trophy), "angle_from_vertical", ["left_shoulder", "left_wrist"]
    )
    assert cue.measured_value > cue.threshold  # i.e. it genuinely failed the comparison


def test_cue_carries_deviation_detail_for_range_rule():
    """A range rule's cue reports both bounds and leaves `threshold` unset."""
    phases = perfect_phases()
    bad_trophy = {
        **PERFECT_TROPHY,
        "right_elbow": {"x": 0.8, "y": 0.4, "confidence": 0.9},  # dropped below the line → 135°
    }
    phases[ServePhase.trophy_pose] = make_frame(bad_trophy)

    cues = evaluate_rules(phases, perfect_detections())
    assert len(cues) == 1
    cue = cues[0]
    assert cue.rule_id == "trophy_hitting_elbow_shoulder_line"
    assert cue.metric == "angle"
    assert cue.joints == ["left_shoulder", "right_shoulder", "right_elbow"]
    assert cue.comparison == "range"
    assert cue.threshold is None
    rule = RULES_BY_ID["trophy_hitting_elbow_shoulder_line"]
    assert cue.threshold_min == rule.threshold_min
    assert cue.threshold_max == rule.threshold_max
    assert cue.measured_value == compute_metric_value(
        make_frame(bad_trophy), "angle", ["left_shoulder", "right_shoulder", "right_elbow"]
    )
    assert not (cue.threshold_min <= cue.measured_value <= cue.threshold_max)


def test_ball_offset_cue_carries_measured_offset():
    """Detection-derived metrics report their measured value too, not just joint-derived ones."""
    phases = perfect_phases()
    detections = {
        ServePhase.racket_drop: [
            Detection(
                label="ball",
                confidence=0.9,
                # Ball far too high above the shoulder → offset_y ≈ 0.6 (4.3 torso lengths), outside the rule's range.
                bbox=BoundingBox(x_min=0.43, x_max=0.47, y_min=1.18, y_max=1.22),
            )
        ]
    }
    cues = evaluate_rules(phases, detections)
    height_cues = [c for c in cues if c.rule_id == "racket_drop_ball_height"]
    assert len(height_cues) == 1
    cue = height_cues[0]
    assert cue.metric == "ball_offset_y_torso"
    assert cue.joints == ["left_shoulder"]
    assert cue.measured_value == pytest.approx(0.6 / 0.14)  # 0.6 of the image height, torso 0.14
    rule = RULES_BY_ID["racket_drop_ball_height"]
    assert cue.threshold_min == rule.threshold_min
    assert cue.threshold_max == rule.threshold_max


def test_evaluate_rules_populates_deviation_detail_for_every_rule(monkeypatch):
    """Guards against a future rule being added without its deviation detail flowing through.

    Drives the real `evaluate_rules` path one rule at a time with a threshold rigged to fail, so
    deleting any of the deviation kwargs in `rules.py` breaks this test. (Asserting on a
    hand-built `Cue` would not — it would only be restating `rules.json`.)
    """
    frame = make_frame({
        "left_shoulder":  {"x": 0.4, "y": 0.6, "confidence": 0.9},
        "left_elbow":     {"x": 0.5, "y": 0.7, "confidence": 0.9},
        "left_wrist":     {"x": 0.7, "y": 0.9, "confidence": 0.9},
        "right_shoulder": {"x": 0.6, "y": 0.6, "confidence": 0.9},
        "right_elbow":    {"x": 0.8, "y": 0.5, "confidence": 0.9},
        "right_wrist":    {"x": 0.9, "y": 0.3, "confidence": 0.9},
        "left_hip":       {"x": 0.4, "y": 0.3, "confidence": 0.9},
        "right_hip":      {"x": 0.6, "y": 0.3, "confidence": 0.9},
        "left_knee":      {"x": 0.55, "y": 0.1, "confidence": 0.9},
        "nose":           {"x": 0.4, "y": 0.95, "confidence": 0.9},
        "neck":           {"x": 0.45, "y": 0.65, "confidence": 0.9},
        "pelvis":         {"x": 0.5, "y": 0.3, "confidence": 0.9},
    })
    detections = [
        _ball_detection(0.35, 0.75, 0.45, 0.85),
        Detection(label="racket", confidence=0.8, bbox=BoundingBox(x_min=0.6, x_max=0.7, y_min=0.4, y_max=0.9)),
    ]

    for rule in [r for r in rules_module._RULES if r.enabled]:
        # Force this rule to fail regardless of its comparison, so a cue is definitely emitted.
        failing = rule.model_copy(update={
            "threshold": 1e6 if rule.comparison == "gte" else -1e6,
            "threshold_min": 1e6,
            "threshold_max": 1e6 + 1,
        })
        monkeypatch.setattr(rules_module, "_RULES", [failing])

        phases = {failing.phase: frame}
        if failing.window:
            phases |= {failing.window.start: frame, failing.window.end: frame}
        cues = evaluate_rules(
            phases, {failing.phase: detections}, view=rule.view, frames=[frame], goal_rule_id=rule.id
        )
        assert len(cues) == 1, f"rule {rule.id} produced no cue to inspect"

        cue = cues[0]
        assert cue.rule_id == rule.id
        assert cue.metric == rule.metric
        assert cue.joints == rule.joints
        assert cue.comparison == rule.comparison
        assert cue.measured_value is not None, f"rule {rule.id} lost its measured value"
        assert cue.measured_value == rules_module.compute_rule_value(failing, phases, {failing.phase: detections}, [frame])


# --- True-degree angle metrics ---
# The "angle" and "angle_from_vertical" metrics measure in true degrees: x is scaled by the
# frame's width/height before the angle is taken. Pixel-space fixtures with known angles.


def _pixel_frame(points: dict[str, tuple[float, float]], width: int, height: int) -> Frame:
    return Frame(
        timestamp=0.0,
        aspect_ratio=width / height,
        keypoints={
            name: Keypoint(x=px / width, y=1.0 - py / height, confidence=0.9)
            for name, (px, py) in points.items()
        },
    )


@pytest.mark.parametrize("width,height", [(720, 1280), (1920, 1080), (1206, 2622)])
def test_angle_metric_reads_pixel_45_degree_angle_as_45_at_any_aspect(width, height):
    # A right angle between axis-aligned limbs would read 90° squashed too; a diagonal limb does not.
    frame = _pixel_frame({"s": (300, 500), "e": (300, 700), "w": (500, 500)}, width, height)
    assert compute_metric_value(frame, "angle", ["s", "e", "w"]) == pytest.approx(45.0, abs=1e-6)


@pytest.mark.parametrize("width,height", [(720, 1280), (1920, 1080)])
def test_angle_from_vertical_metric_reads_30_degree_limb_as_30_at_any_aspect(width, height):
    frame = _pixel_frame({"a": (300, 900), "b": (300 + 100, 900 - 173.205)}, width, height)
    assert compute_metric_value(frame, "angle_from_vertical", ["a", "b"]) == pytest.approx(30.0, abs=0.01)


def test_angle_metric_without_aspect_ratio_assumes_locked_720x1280_capture():
    keypoints = {
        name: Keypoint(x=px / 720, y=1.0 - py / 1280, confidence=0.9)
        for name, (px, py) in {"s": (300, 500), "e": (300, 700), "w": (500, 500)}.items()
    }
    frame = Frame(timestamp=0.0, keypoints=keypoints)  # a pre-aspect_ratio saved/posted frame
    assert frame.aspect_ratio is None
    assert compute_metric_value(frame, "angle", ["s", "e", "w"]) == pytest.approx(45.0, abs=1e-6)


# --- Recalibration to true degrees: the five angle rules against the reference serves ---
# tests/fixtures/reference_serve_phase_frames.json holds real RTMPose keypoints (with each clip's
# real aspect ratio) at the hand-labeled release / trophy_pose / contact frames of the five P5
# reference serves, which define the acceptable technique envelope the thresholds are drawn from.

import json
from pathlib import Path

ANGLE_RULE_IDS = {
    "release_toss_arm_straight",
    "trophy_hitting_elbow_shoulder_line",
    "trophy_toss_arm_straight",
    "trophy_toss_arm_vertical",
}
_REFERENCE_FRAMES = json.loads(
    (Path(__file__).parent / "fixtures" / "reference_serve_phase_frames.json").read_text()
)


@pytest.mark.parametrize("clip", sorted(_REFERENCE_FRAMES))
def test_reference_serves_pass_every_angle_rule(clip):
    phases = {ServePhase(name): Frame(**frame) for name, frame in _REFERENCE_FRAMES[clip].items()}
    fired = {cue.rule_id for cue in evaluate_rules(phases)} & ANGLE_RULE_IDS
    assert fired == set()


def test_reference_serve_toss_arm_vertical_is_true_degrees_not_the_squashed_value():
    # serve_2's trophy-pose toss arm measures 17.9° in true degrees but 35.0° squashed (the value
    # the old threshold of 45 was calibrated against).
    frame = Frame(**_REFERENCE_FRAMES["serve_2.mov"]["trophy_pose"])
    true_value = compute_metric_value(frame, "angle_from_vertical", ["left_shoulder", "left_wrist"])
    squashed = compute_metric_value(
        frame.model_copy(update={"aspect_ratio": 1.0}), "angle_from_vertical", ["left_shoulder", "left_wrist"]
    )
    assert true_value == pytest.approx(17.9, abs=0.1)
    assert squashed == pytest.approx(35.0, abs=0.1)


def test_ball_offset_reads_the_ball_nearest_the_toss_hand_not_the_first_listed():
    # P7d: a stray ball listed first must not become the measured toss.
    frame = make_frame({
        "left_shoulder": {"x": 0.45, "y": 0.65, "confidence": 0.9},
        "left_wrist": {"x": 0.5, "y": 1.0, "confidence": 0.9},
    }, 0.0)
    stray = Detection(label="ball", confidence=0.9, bbox=BoundingBox(x_min=0.88, x_max=0.92, y_min=0.78, y_max=0.82))
    tossed = Detection(label="ball", confidence=0.9, bbox=BoundingBox(x_min=0.48, x_max=0.52, y_min=0.93, y_max=0.97))

    value = compute_metric_value(frame, "ball_offset_y", ["left_shoulder"], [stray, tossed])

    assert value == pytest.approx(0.95 - 0.65)


def test_ball_offset_ignores_a_ball_below_the_toss_shoulder():
    # The ball nearest the toss wrist is below the shoulder (on the court); the tossed ball is
    # above it and is the one measured.
    frame = make_frame({
        "left_shoulder": {"x": 0.45, "y": 0.65, "confidence": 0.9},
        "left_wrist": {"x": 0.5, "y": 0.6, "confidence": 0.9},
    }, 0.0)
    low = Detection(label="ball", confidence=0.9, bbox=BoundingBox(x_min=0.48, x_max=0.52, y_min=0.53, y_max=0.57))
    tossed = Detection(label="ball", confidence=0.9, bbox=BoundingBox(x_min=0.48, x_max=0.52, y_min=0.93, y_max=0.97))

    value = compute_metric_value(frame, "ball_offset_y", ["left_shoulder"], [low, tossed])

    assert value == pytest.approx(0.95 - 0.65)


# P7d: toss offsets at the hand-labeled racket drop of the nine open-side calibration serves
# (serve_1-4, ag_three_serves 1-3, vesa_slow_mo, alcaraz_serve_1), measured at detector size 1280
# (tools/phase_score.py's cached detections; phases/2026-12-02-p7d-.../validation.md), in fractions
# of the frame.
_NINE_SERVES_TOSS_HEIGHT = [0.3805, 0.316, 0.385, 0.376, 0.2755, 0.29, 0.2715, 0.307, 0.283]
_NINE_SERVES_TOSS_FRONT = [-0.03, 0.1005, -0.032, 0.015, 0.035, -0.004, 0.0545, 0.0525, 0.062]


# Open-side distance rules before P7h (frame fractions): the bounds each was converted from.
_OPEN_SIDE_BEFORE = {
    "release_toss_hand_eye_height": ("release", False, -0.04, 0.10),
    "racket_drop_ball_height": ("racket_drop", False, 0.24, 0.42),
    "racket_drop_ball_front": ("racket_drop", True, -0.05, 0.12),
    "contact_shoulders_stacked": ("contact", True, -0.09, 0.04),
}
_APP_CAPTURE_ASPECT = 720 / 1280  # x readings convert at the format the app records in


def _open_side_reference_torso(phase: str) -> float:
    """Median torso length at `phase` in the five open-side reference serves
    (tests/fixtures/reference_serve_phase_frames.json). Their racket drop frames were not kept, so
    the ball rules use the trophy and contact frames together."""
    import json
    import statistics
    from pathlib import Path
    from app.engine.angles import torso_length

    data = json.loads((Path(__file__).parent / "fixtures" / "reference_serve_phase_frames.json").read_text())
    phases = [phase] if phase != "racket_drop" else ["trophy_pose", "contact"]
    return statistics.median(
        torso_length(Frame.model_validate(clip[p])) for clip in data.values() for p in phases
    )


@pytest.mark.parametrize("rule_id", sorted(_OPEN_SIDE_BEFORE))
def test_open_side_distance_ranges_are_the_old_bounds_converted_to_torso_lengths(rule_id):
    # Source: P7h plan, rules without pro data are converted, not re-fitted: each bound is the old
    # bound, times the capture aspect for an x reading, over the reference serves' torso.
    phase, is_x, old_min, old_max = _OPEN_SIDE_BEFORE[rule_id]
    ruler = _open_side_reference_torso(phase)
    scale = (_APP_CAPTURE_ASPECT if is_x else 1.0) / ruler
    rule = RULES_BY_ID[rule_id]

    assert rule.threshold_min == pytest.approx(old_min * scale, abs=0.006)
    assert rule.threshold_max == pytest.approx(old_max * scale, abs=0.006)


@pytest.mark.parametrize("rule_id,values,is_x", [
    ("racket_drop_ball_height", _NINE_SERVES_TOSS_HEIGHT, False),
    ("racket_drop_ball_front", _NINE_SERVES_TOSS_FRONT, True),
])
def test_open_side_toss_ranges_in_torso_lengths_still_accept_the_nine_good_serves(rule_id, values, is_x):
    # Source: P7d, the nine serves the ranges were fitted on must still pass after the conversion.
    rule = RULES_BY_ID[rule_id]
    ruler = _open_side_reference_torso("racket_drop")

    in_torsos = [v * (_APP_CAPTURE_ASPECT if is_x else 1.0) / ruler for v in values]

    assert all(rule.threshold_min <= v <= rule.threshold_max for v in in_torsos)


def test_racket_low_offset_reads_the_most_confident_racket_boxes_lowest_edge_against_the_joint():
    # Source: the captain's "depth of racket drop (how far down back does racket get)".
    frame = make_frame({"right_shoulder": {"x": 0.5, "y": 0.6, "confidence": 0.9}})
    faint = Detection(label="racket", confidence=0.3, bbox=BoundingBox(x_min=0.4, x_max=0.5, y_min=0.2, y_max=0.4))
    sure = Detection(label="racket", confidence=0.8, bbox=BoundingBox(x_min=0.4, x_max=0.5, y_min=0.55, y_max=0.9))

    assert compute_metric_value(frame, "racket_low_offset_y", ["right_shoulder"], [faint, sure]) == pytest.approx(-0.05)
    assert compute_metric_value(frame, "racket_low_offset_y", ["right_shoulder"], []) is None
    assert compute_metric_value(frame, "racket_low_offset_y", ["right_shoulder"], [_ball_detection(0.5, 0.5, 0.6, 0.6)]) is None


# --- P7h: distance metrics in torso lengths ---
# Source: the P7h plan ("the 8 distance rules move to new torso-length readings"). The old
# frame-fraction names stay as the raw readings the torso forms divide and the calibration tools call.

_TORSO_FRAME = {
    "left_shoulder": {"x": 0.4, "y": 0.7, "confidence": 0.9},
    "right_shoulder": {"x": 0.6, "y": 0.7, "confidence": 0.9},
    "left_hip": {"x": 0.4, "y": 0.4, "confidence": 0.9},
    "right_hip": {"x": 0.6, "y": 0.4, "confidence": 0.9},
    "nose": {"x": 0.5, "y": 0.8, "confidence": 0.9},
}


def test_y_diff_torso_is_the_old_reading_over_the_torso_length():
    # Torso: mid-shoulder (0.5, 0.7) to mid-hip (0.5, 0.4) = 0.3 of the image height.
    frame = make_frame(_TORSO_FRAME)
    assert compute_metric_value(frame, "y_diff", ["nose", "left_hip"]) == pytest.approx(0.4)
    assert compute_metric_value(frame, "y_diff_torso", ["nose", "left_hip"]) == pytest.approx(0.4 / 0.3)


def test_x_metrics_in_torso_lengths_scale_x_by_the_frame_aspect_first():
    # 0.2 of the frame width on a 9:16 frame is 0.2 * 0.5625 of the image height.
    frame = make_frame(_TORSO_FRAME)
    assert compute_metric_value(frame, "x_diff", ["right_shoulder", "left_shoulder"]) == pytest.approx(0.2)
    assert compute_metric_value(frame, "x_diff_torso", ["right_shoulder", "left_shoulder"]) == pytest.approx(
        0.2 * (720 / 1280) / 0.3
    )
    wide = Frame(timestamp=0.0, aspect_ratio=1.0, keypoints=make_frame(_TORSO_FRAME).keypoints)
    assert compute_metric_value(wide, "x_diff_torso", ["right_shoulder", "left_shoulder"]) == pytest.approx(0.2 / 0.3)


def test_a_torso_metric_is_unavailable_when_a_torso_joint_is_missing():
    frame = make_frame({k: v for k, v in _TORSO_FRAME.items() if k != "right_hip"})
    assert compute_metric_value(frame, "y_diff", ["nose", "left_hip"]) is not None
    assert compute_metric_value(frame, "y_diff_torso", ["nose", "left_hip"]) is None


def test_no_rule_scores_a_distance_in_frame_fractions():
    distance = {"y_diff", "x_diff", "ball_offset_x", "ball_offset_y", "racket_low_offset_y", "ball_outside_span_x"}
    assert [r.id for r in RULES_BY_ID.values() if r.metric in distance] == []
