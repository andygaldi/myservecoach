import pytest

from app.engine.context import ServeContext
from app.engine.goal_cues import directional_spoken_cue
from app.engine.rules import RULES_BY_ID
from app.engine.scoring import UnknownGoalRuleId, validate_goal_rule_id
from app.models import Frame, Keypoint

# right_elbow well above the left_shoulder/right_shoulder line -> "too high".
ELBOW_TOO_HIGH_FRAME = Frame(
    timestamp=0.0,
    keypoints={
        "left_shoulder": Keypoint(x=0.3, y=0.5, confidence=0.9),
        "right_shoulder": Keypoint(x=0.5, y=0.5, confidence=0.9),
        "right_elbow": Keypoint(x=0.5, y=0.2, confidence=0.9),
    },
)

# right_elbow well below the left_shoulder/right_shoulder line -> "too low".
ELBOW_TOO_LOW_FRAME = Frame(
    timestamp=0.0,
    keypoints={
        "left_shoulder": Keypoint(x=0.3, y=0.5, confidence=0.9),
        "right_shoulder": Keypoint(x=0.5, y=0.5, confidence=0.9),
        "right_elbow": Keypoint(x=0.5, y=0.8, confidence=0.9),
    },
)


def test_gte_rule_below_threshold_returns_low_phrase():
    rule = RULES_BY_ID["release_toss_arm_straight"]  # gte 155
    assert directional_spoken_cue(rule, 120.0) == (
        "Straighten your tossing arm more at release."
    )


def test_lte_rule_above_threshold_returns_high_phrase():
    rule = RULES_BY_ID["trophy_toss_arm_vertical"]  # lte 45
    assert directional_spoken_cue(rule, 70.0) == "Bring your tossing arm more vertical."


def test_range_rule_below_min_returns_low_phrase():
    rule = RULES_BY_ID["release_toss_hand_eye_height"]  # range -0.38..0.95 torso lengths
    assert directional_spoken_cue(rule, -0.6) == (
        "Release the ball a bit higher, closer to eye level."
    )


def test_range_rule_above_max_returns_high_phrase():
    rule = RULES_BY_ID["release_toss_hand_eye_height"]  # range -0.38..0.95 torso lengths
    assert directional_spoken_cue(rule, 1.5) == (
        "Release the ball a bit lower, closer to eye level."
    )


def test_trophy_elbow_shoulder_line_too_high_returns_lower_phrase():
    # value alone (the unsigned vertex angle) can't tell direction — direction comes from the
    # frame's joint positions instead (see _trophy_elbow_direction).
    rule = RULES_BY_ID["trophy_hitting_elbow_shoulder_line"]  # range 155..180
    assert directional_spoken_cue(rule, 130.0, ELBOW_TOO_HIGH_FRAME) == (
        "Lower your hitting elbow to line up with your shoulders."
    )


def test_trophy_elbow_shoulder_line_too_low_returns_raise_phrase():
    rule = RULES_BY_ID["trophy_hitting_elbow_shoulder_line"]  # range 155..180
    assert directional_spoken_cue(rule, 130.0, ELBOW_TOO_LOW_FRAME) == (
        "Raise your hitting elbow to line up with your shoulders."
    )


def test_trophy_elbow_shoulder_line_no_frame_falls_back_to_message():
    rule = RULES_BY_ID["trophy_hitting_elbow_shoulder_line"]  # range 155..180
    assert directional_spoken_cue(rule, 130.0) == rule.message


def test_contact_shoulders_stacked_below_min_returns_raise_phrase():
    rule = RULES_BY_ID["contact_shoulders_stacked"]  # range -0.45..0.2 torso lengths
    assert directional_spoken_cue(rule, -0.8) == (
        "Tilt your trunk so the hitting shoulder sits above the other, without shrugging."
    )


def test_contact_shoulders_stacked_above_max_returns_lower_phrase():
    rule = RULES_BY_ID["contact_shoulders_stacked"]  # range -0.45..0.2 torso lengths
    assert directional_spoken_cue(rule, 0.5) == (
        "Lower your hitting shoulder to stack over your non-hitting shoulder."
    )


def test_rule_with_no_direction_entry_falls_back_to_message(monkeypatch):
    from app.engine import goal_cues

    rule = RULES_BY_ID["release_toss_arm_straight"]
    # Exercise the fallback path without depending on which real rules happen to lack an entry.
    monkeypatch.setitem(goal_cues._DIRECTION_PHRASES, rule.id, None)
    monkeypatch.delitem(goal_cues._DIRECTION_PHRASES, rule.id)

    assert directional_spoken_cue(rule, 120.0) == rule.message


def test_behind_server_toss_left_right_cue_names_left_and_right_never_in_front():
    # Source: the captain's P7e list ("toss location (left/right)") and the spec's "messages and
    # cues say left/right, never in front". Image right is the server's right from behind.
    rule = RULES_BY_ID["behind_server_racket_drop_ball_left_right"]  # range -0.14..0.14 torso lengths outside the nose-to-hitting-shoulder span
    too_far_right = directional_spoken_cue(rule, rule.threshold_max + 0.05)
    too_far_left = directional_spoken_cue(rule, rule.threshold_min - 0.05)
    assert too_far_right == "Toss the ball a bit more to your left."
    assert too_far_left == "Toss the ball a bit more to your right."
    for rule_id, rule in RULES_BY_ID.items():
        if rule.view == "behind_server":
            assert "in front" not in rule.message
            assert "in front" not in directional_spoken_cue(rule, 1e6)


def test_every_behind_server_goal_rule_has_a_direction_for_each_side_of_its_range():
    for rule_id in (
        "behind_server_trophy_hitting_elbow_torso",
        "behind_server_racket_drop_ball_height",
        "behind_server_racket_drop_ball_left_right",
        "behind_server_contact_shoulder_angle",
    ):
        rule = RULES_BY_ID[rule_id]
        low = directional_spoken_cue(rule, rule.threshold_min - 1)
        high = directional_spoken_cue(rule, rule.threshold_max + 1)
        # The shoulder angle's raise phrase is its rule message by the P7n brief, so only the two
        # sides must differ from each other.
        assert low != high
        assert high != rule.message
        assert low != rule.message or rule_id == "behind_server_contact_shoulder_angle"


def test_racket_depth_cue_asks_for_a_lower_racket_only_when_the_racket_stays_high():
    rule = RULES_BY_ID["behind_server_racket_drop_racket_depth"]  # lte 0.34 torso lengths
    assert directional_spoken_cue(rule, rule.threshold + 0.05) == "Let your racket drop lower down your back."


# --- P7n part 1 wording. Intent: the task's words, quoted. ---

def test_ball_in_front_too_short_says_a_toss_behind_you_jams_the_shoulder():
    rule = RULES_BY_ID["racket_drop_ball_front"]
    assert directional_spoken_cue(rule, rule.threshold_min - 0.1) == (
        "Toss further in front: a toss behind you jams the shoulder."
    )


def test_ball_in_front_too_far_says_a_toss_you_reach_for_loses_the_whip():
    rule = RULES_BY_ID["racket_drop_ball_front"]
    assert directional_spoken_cue(rule, rule.threshold_max + 0.1) == (
        "Toss less far in front: a toss you reach for loses the whip."
    )


def test_shoulder_and_reach_cues_say_trunk_and_no_shrug():
    assert RULES_BY_ID["behind_server_contact_full_reach"].message == (
        "Reach up with your trunk to full extension; let the shoulder roll, don't shrug it up."
    )
    shoulder_up = "Tilt your trunk so the hitting shoulder sits above the other, without shrugging."
    assert RULES_BY_ID["behind_server_contact_shoulder_angle"].message == shoulder_up
    assert RULES_BY_ID["contact_shoulders_stacked"].message == shoulder_up


def test_the_behind_toss_left_right_words_are_unchanged():
    assert RULES_BY_ID["behind_server_racket_drop_ball_left_right"].message == (
        "Toss the ball between your head and your hitting shoulder at the racket drop."
    )


def test_a_goal_on_a_switched_off_hip_rule_is_rejected():
    with pytest.raises(UnknownGoalRuleId):
        validate_goal_rule_id("contact_left_hip_angle", ServeContext(view="open_side"))


def test_behind_shoulder_goal_miss_speaks_the_trunk_wording():
    # P7n part 1: the brief's raise phrase also reaches the behind-the-server goal, whose range
    # (70..180) can only miss low.
    rule = RULES_BY_ID["behind_server_contact_shoulder_angle"]
    assert directional_spoken_cue(rule, rule.threshold_min - 10) == (
        "Tilt your trunk so the hitting shoulder sits above the other, without shrugging."
    )
