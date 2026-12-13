"""P7i part 5: Set Goal toward a pro.

Intent: the approved P7i plan, part 5 (MYS-75). With a pro picked and the pro's profile holding the
goal's rule, a pass is a reading inside the pro's match band, and the spoken cue names the gap to
the pro's target, for example "Elbow 14 degrees lower than Alcaraz". A goal the profile does not
cover scores as it does for Standard. Without a pro nothing changes.

Fixtures are the committed pro serves (real keypoints), sent through the engine, so readings and
phases are the engine's own.
"""

import functools
import gzip
import json
from pathlib import Path

import pytest

from app.engine import pros
from app.engine.context import ServeContext
from app.engine.goal_cues import pro_gap_spoken_cue
from app.engine.scoring import score_segment
from app.models import Detection
from tools.left_right_check import load_fixture

FIXTURES = Path(__file__).parent / "fixtures"
SHELTON_SERVE = "shelton_behind_dec25_04642"
ALCARAZ_SERVE = "alcaraz_behind_iw26_02595"
ELBOW = "behind_server_trophy_hitting_elbow_torso"
SHOULDER = "behind_server_contact_shoulder_angle"
# In rules.json but not in either profile's included checkpoints.
UNCOVERED = "behind_server_racket_drop_racket_depth"


@functools.cache
def _serve(serve_id: str):
    frames = load_fixture(FIXTURES / "pro_serves" / f"{serve_id}.json.gz")
    with gzip.open(FIXTURES / "pro_serves_detections" / f"{serve_id}.json.gz", "rt") as f:
        detections = [[Detection.model_validate(d) for d in frame] for frame in json.load(f)]
    return frames, detections


def _goal(serve_id: str, goal: str, pro: str | None):
    frames, detections = _serve(serve_id)
    return score_segment(
        frames, detections, goal_rule_id=goal, context=ServeContext(view="behind_server", pro=pro)
    ).goal_result


def test_a_reading_inside_the_pros_match_band_passes():
    # Shelton's own serve reads inside his elbow band (37.6 to 92.8 degrees).
    result = _goal(SHELTON_SERVE, ELBOW, "ben_shelton")

    assert result.passed
    assert result.spoken_cue == "Nice serve — goal met!"
    assert result.cue is None


def test_a_reading_outside_the_band_misses_and_the_cue_names_the_gap_to_the_target():
    # The same serve reads about 35 degrees above Alcaraz's elbow target of 32.6, outside his band
    # (1.9 to 63.3) even though today's rule for the elbow does not fire.
    alcaraz = _goal(SHELTON_SERVE, ELBOW, "carlos_alcaraz")
    standard = _goal(SHELTON_SERVE, ELBOW, None)

    assert standard.passed
    assert not alcaraz.passed
    assert alcaraz.measured
    assert alcaraz.spoken_cue == "Elbow 35 degrees higher than Alcaraz"


def test_a_reading_below_the_target_says_lower():
    result = _goal(ALCARAZ_SERVE, ELBOW, "ben_shelton")

    assert not result.passed
    assert result.spoken_cue == "Elbow 64 degrees lower than Shelton"


def test_the_pass_line_is_the_band_not_the_rules_own_threshold():
    # Shoulder angle at contact: Standard accepts this serve, Alcaraz's band (82 to 129) does not.
    frames, detections = _serve("shelton_behind_dec25_00296")
    context = ServeContext(view="behind_server", pro="carlos_alcaraz")
    result = score_segment(frames, detections, goal_rule_id=SHOULDER, context=context).goal_result

    assert not result.passed
    assert result.spoken_cue == "Shoulder angle at contact 29 degrees higher than Alcaraz"


def test_a_goal_the_profile_does_not_cover_scores_as_standard():
    assert UNCOVERED not in pros.PROFILES["carlos_alcaraz"]["views"]["behind_server"]["rules"]
    with_pro = _goal(SHELTON_SERVE, UNCOVERED, "carlos_alcaraz")
    plain = _goal(SHELTON_SERVE, UNCOVERED, None)

    assert with_pro == plain


@pytest.mark.parametrize(
    ("rule_id", "metric", "value", "target", "expected"),
    [
        ("behind_server_trophy_hitting_elbow_torso", "angle", 18.4, 32.6, "Elbow 14 degrees lower than Alcaraz"),
        ("behind_server_trophy_hitting_elbow_torso", "angle", 33.6, 32.6, "Elbow 1 degree higher than Alcaraz"),
        ("behind_server_release_toss_hand_eye_height", "y_diff_torso", 0.47, -0.13, "Toss hand at release 0.6 torso lengths higher than Alcaraz"),
    ],
)
def test_the_cue_words_angles_in_whole_degrees_and_distances_in_torso_lengths(rule_id, metric, value, target, expected):
    assert pro_gap_spoken_cue(rule_id, metric, value, target, "Carlos Alcaraz") == expected


def test_a_shadow_swing_goal_still_accepts_only_the_shadow_subset():
    from app.engine.scoring import UnknownGoalRuleId, validate_goal_rule_id

    context = ServeContext(view="behind_server", swing="shadow", pro="carlos_alcaraz")
    validate_goal_rule_id(ELBOW, context)
    with pytest.raises(UnknownGoalRuleId):
        validate_goal_rule_id("behind_server_racket_drop_ball_height", context)
