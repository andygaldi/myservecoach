"""P7i part 6c: Set Goal targets that move like a pro.

Intent: the approved plan for part 6c. One target per stretch with a pro picked ("Move like
Alcaraz, start to trophy pose"); a pass is every graded feature of the stretch inside the pro's
match band; the spoken cue after a miss names the largest gap in plain words ("Knees bend later
than Alcaraz"); start to trophy pose runs in a shadow swing, trophy pose to contact only with a
racket in hand (Linear MYS-88).

Fixtures are the committed pro serves (real keypoints) sent through the engine.
"""

import functools
import gzip
import json
from pathlib import Path

import pytest

from app.engine import movement_goals
from app.engine.context import ServeContext
from app.engine.scoring import UnknownGoalRuleId, score_segment, validate_goal_rule_id
from app.models import Detection, LargestGap, MovementFeature, MovementStretch
from tools.left_right_check import load_fixture

FIXTURES = Path(__file__).parent / "fixtures"
ALCARAZ_SERVE = "alcaraz_behind_iw26_02595"
SHELTON_SERVE = "shelton_behind_dec25_04642"
START = "move_like_start_to_trophy_pose"
CONTACT = "move_like_trophy_pose_to_contact"


@functools.cache
def _serve(serve_id: str):
    frames = load_fixture(FIXTURES / "pro_serves" / f"{serve_id}.json.gz")
    with gzip.open(FIXTURES / "pro_serves_detections" / f"{serve_id}.json.gz", "rt") as f:
        detections = [[Detection.model_validate(d) for d in frame] for frame in json.load(f)]
    return frames, detections


def _goal(serve_id: str, goal: str, pro: str | None, swing: str = "court", racket: bool = False):
    frames, detections = _serve(serve_id)
    context = ServeContext(view="behind_server", swing=swing, pro=pro, racket=racket)
    return score_segment(frames, detections, goal_rule_id=goal, context=context).goal_result


def _feature(name: str, ratio: float, gap: float, grade: str | None = None) -> MovementFeature:
    grade = grade or ("match" if ratio <= 1 else "close" if ratio <= 2 else "off")
    # A curve's gap is an RMS (unsigned); its sign is where it is worst. A timing's gap is signed.
    largest = None if name.endswith("time") else LargestGap(point=5, fraction=0.25, gap=gap)
    return MovementFeature(
        feature=name, unit="degrees", graded=True, gap=gap if largest is None else abs(gap), spread=1.0, ratio=ratio,
        grade=grade, largest_gap=largest,
    )


def _stretch(stretch: str, *features: MovementFeature) -> MovementStretch:
    return MovementStretch(stretch=stretch, start_event="a", end_event="b", start_time=0.0, end_time=1.0, features=list(features))


def test_a_stretch_inside_the_pros_match_band_on_every_graded_feature_passes():
    # Alcaraz's held-out serve reads match on all 8 graded features from trophy pose to contact.
    result = _goal(ALCARAZ_SERVE, CONTACT, "carlos_alcaraz")

    assert result.passed and result.measured
    assert result.spoken_cue == "Nice serve — goal met!"
    assert result.phase.value == "contact"


def test_one_graded_feature_outside_the_band_fails_the_stretch_and_the_cue_names_it_with_the_pro():
    # The same serve's start stretch has shoulder coil at 1.3x the pro's spread and body lean at
    # trophy pose at 1.7x; the larger is named, to the pro's surname.
    result = _goal(ALCARAZ_SERVE, START, "carlos_alcaraz")

    assert not result.passed and result.measured
    assert result.spoken_cue == "Body leans more to your right over the front foot than Alcaraz"
    assert result.phase.value == "trophy_pose"


def test_the_other_pros_serve_is_told_apart_on_the_stretch():
    # Shelton's serve passes his own trophy pose to contact and fails Alcaraz's.
    assert _goal(SHELTON_SERVE, CONTACT, "ben_shelton").passed
    assert not _goal(SHELTON_SERVE, CONTACT, "carlos_alcaraz").passed


def test_a_shadow_swing_scores_the_start_stretch_without_a_racket():
    result = _goal(ALCARAZ_SERVE, START, "carlos_alcaraz", swing="shadow")

    assert result.measured
    assert result.phase.value == "trophy_pose"


def test_a_shadow_swing_reaches_contact_only_with_a_racket():
    context = ServeContext(view="behind_server", swing="shadow", pro="carlos_alcaraz")

    with pytest.raises(UnknownGoalRuleId, match="racket"):
        validate_goal_rule_id(CONTACT, context)
    validate_goal_rule_id(CONTACT, ServeContext(view="behind_server", swing="shadow", pro="carlos_alcaraz", racket=True))
    validate_goal_rule_id(CONTACT, ServeContext(view="behind_server", swing="court", pro="carlos_alcaraz"))


def test_a_movement_goal_needs_a_pro():
    with pytest.raises(UnknownGoalRuleId, match="pro_id"):
        validate_goal_rule_id(START, ServeContext(view="behind_server"))


def test_a_stretch_the_pros_profile_does_not_hold_is_refused():
    # A US Open pro's profile is cut at the toss release and holds no start stretch.
    context = ServeContext(view="behind_server", pro="novak_djokovic")

    with pytest.raises(UnknownGoalRuleId, match="start_to_trophy_pose"):
        validate_goal_rule_id(START, context)
    validate_goal_rule_id("move_like_release_to_trophy_pose", context)


def test_an_unknown_stretch_is_refused():
    with pytest.raises(UnknownGoalRuleId):
        validate_goal_rule_id("move_like_nonsense", ServeContext(view="behind_server", pro="carlos_alcaraz"))


def test_a_clip_that_does_not_cover_the_stretch_is_unmeasured_not_a_miss():
    frames, detections = _serve(ALCARAZ_SERVE)
    # Cut off the lead-in: with less than 0.4 s before the release there is no start stretch.
    release_ts = score_segment(frames, detections, context=ServeContext(view="behind_server", pro="carlos_alcaraz")).pro_comparison.movement.events["release"]
    cut = [f for f in frames if f.timestamp >= release_ts - 0.1]

    result = score_segment(
        cut, None, goal_rule_id=START, context=ServeContext(view="behind_server", pro="carlos_alcaraz")
    ).goal_result

    assert not result.passed and not result.measured
    assert "before the toss" in result.spoken_cue


def test_the_cue_is_the_feature_with_the_largest_gap_over_the_pros_spread():
    stretch = _stretch("start_to_trophy_pose", _feature("feet apart", 1.4, -0.2), _feature("front knee angle", 2.6, 9.0))

    assert movement_goals.largest_gap_cue(stretch, "Carlos Alcaraz") == "Knees bend later than Alcaraz"


@pytest.mark.parametrize(
    ("feature", "gap", "stretch", "cue"),
    [
        ("front knee angle", 9.0, "start_to_trophy_pose", "Knees bend later than Alcaraz"),
        ("front knee angle", -9.0, "start_to_trophy_pose", "Knees bend earlier than Alcaraz"),
        ("feet apart", -0.2, "start_to_trophy_pose", "Back foot comes in earlier than Alcaraz"),
        ("feet apart", 0.2, "start_to_trophy_pose", "Back foot comes in later than Alcaraz"),
        ("front knee angle", 9.0, "trophy_pose_to_contact", "Legs drive up earlier than Alcaraz"),
        ("release to trophy pose time", 0.1, "start_to_trophy_pose", "Slower from toss release to trophy pose than Alcaraz"),
    ],
)
def test_a_gap_is_worded_by_which_way_it_points(feature, gap, stretch, cue):
    assert movement_goals.feature_phrase(_feature(feature, 3.0, gap), stretch, "Carlos Alcaraz") == cue


def test_a_stretch_with_a_close_feature_does_not_pass():
    stretch = _stretch("start_to_trophy_pose", _feature("feet apart", 0.5, 0.0), _feature("trunk side lean", 1.5, 3.0))

    assert not movement_goals.passed(stretch)


def test_an_ungraded_feature_does_not_count():
    drawn = MovementFeature(feature="ankle rise", unit="torso lengths", graded=False, gap=5.0, spread=1.0, ratio=5.0, grade=None)
    stretch = _stretch("start_to_trophy_pose", _feature("feet apart", 0.5, 0.0), drawn)

    assert movement_goals.passed(stretch)


def test_every_goal_phrase_has_a_stretch_it_can_be_said_in():
    # A graded feature the profiles hold must have a phrase, or a miss on it would speak a fallback.
    from app.engine.movement import FEATURES

    graded = {f.name for f in FEATURES if f.graded} | {"release to trophy pose time"}
    phrased = {feature for feature, _ in movement_goals._PHRASES}

    assert graded <= phrased


def test_a_stretch_with_nothing_graded_does_not_pass():
    drawn = MovementFeature(feature="ankle rise", unit="torso lengths", graded=False, gap=0.0, spread=1.0, ratio=0.0, grade=None)

    assert not movement_goals.passed(_stretch("start_to_trophy_pose", drawn))
