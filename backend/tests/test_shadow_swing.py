"""P7j: shadow-swing mode.

Source: the captain's ask for a shadow-swing mode for Assessment and Set Goal, for practising at
home without a ball: "eliminate rules related to the ball (like toss height) etc. and phases
determined by the ball (like release)", while still giving feedback on trophy pose, racket drop and
contact. The post-P7h roadmap review settled that from the open side racket drop has no check yet.
The unmeasured-goal fix is MYS-80, folded into this phase by the shadow-swing plan.

Fixtures are the two corpus shadow-swing clips, filmed on court with the ball held in the tossing
hand during the practice swing, run through the project's pose and detection models with
tools/left_right_check.py (stride 2). The behind-server keypoints are P7b's committed fixture.
Four more clips (two angles, each filmed on court mostly with a racket and indoors with no racket,
four swings and no ball) were run the same way; only their keypoints are kept, as the count needs
nothing else.
"""

import functools
import gzip
import json
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

import app.engine.rules as rules_module
from app.engine.context import ServeContext
from app.engine.phases import segment_serves, slice_detections_by_segments
from app.engine.rules import RULES_BY_ID, skipped_in_shadow
from app.engine.scoring import UnknownGoalRuleId, score_segment, without_ball
from app.main import app
from app.models import Detection, Frame
from tools.left_right_check import load_fixture

FIXTURES = Path(__file__).parent / "fixtures"
COUNT_GROUND_TRUTH = Path(__file__).parent.parent / "tools" / "segmentation_count_ground_truth.json"

OPEN_STEM = "open_right_shadowswing_2serve_30fps_720x1280_galdi"
BEHIND_STEM = "behind_right_shadowswing_2serve_30fps_720x1280_galdi"
_KEYPOINTS = {
    OPEN_STEM: FIXTURES / "shadow_swing" / f"{OPEN_STEM}.json.gz",
    BEHIND_STEM: FIXTURES / "behind_server" / f"{BEHIND_STEM}.json.gz",
}
_VIEW = {OPEN_STEM: "open_side", BEHIND_STEM: "behind_server"}
_GROUND_TRUTH_KEY = {
    OPEN_STEM: f"serve_segmentation_corpus/{OPEN_STEM}.MOV",
    BEHIND_STEM: f"behind_server/{BEHIND_STEM}.MOV",
}

# The practice swing in each clip (1-based), found by watching the footage: the open-side clip
# serves, swings, serves; the behind-server clip swings first.
OPEN_PRACTICE_SWING = 2
BEHIND_PRACTICE_SWING = 1


@functools.cache
def _frames(stem: str) -> list[Frame]:
    return load_fixture(_KEYPOINTS[stem])


@functools.cache
def _detections(stem: str) -> list[list[Detection]]:
    with gzip.open(FIXTURES / "shadow_swing_detections" / f"{stem}.json.gz", "rt") as f:
        return [[Detection.model_validate(d) for d in frame] for frame in json.load(f)]


def _swing(stem: str, index: int, swing: str) -> tuple[list[Frame], list[list[Detection]], ServeContext]:
    context = ServeContext(view=_VIEW[stem], swing=swing)
    segments = segment_serves(_frames(stem), context=context)
    detections = slice_detections_by_segments(_detections(stem), segments)
    return segments[index - 1], detections[index - 1], context


# Which switched-on checks a shadow swing keeps (`skipped_in_shadow`), typed from rules.json by
# reading each rule's phase and metric. The switched-off hip drive rules are in neither set.
OPEN_SIDE_SHADOW_CHECKS = {
    "trophy_hitting_elbow_shoulder_line",
    "trophy_toss_arm_straight",
    "trophy_toss_arm_vertical",
    "contact_shoulders_stacked",
}
BEHIND_SERVER_SHADOW_CHECKS = {
    "behind_server_trophy_toss_arm_straight",
    "behind_server_trophy_toss_arm_vertical",
    "behind_server_trophy_hitting_elbow_torso",
    "behind_server_racket_drop_racket_depth",
    "behind_server_contact_shoulder_angle",
    # P7m's two serve fundamentals read the body only, so a shadow swing keeps them.
    "behind_server_trophy_hitting_hand_low",
    "behind_server_contact_full_reach",
}


@pytest.mark.parametrize(
    "view,expected",
    [("open_side", OPEN_SIDE_SHADOW_CHECKS), ("behind_server", BEHIND_SERVER_SHADOW_CHECKS)],
)
def test_shadow_swing_keeps_only_the_checks_that_read_no_ball_and_no_release(view, expected):
    kept = {rule.id for rule in RULES_BY_ID.values() if rule.enabled and rule.view == view and not skipped_in_shadow(rule)}
    assert kept == expected


@pytest.mark.parametrize("stem", [OPEN_STEM, BEHIND_STEM])
def test_shadow_swing_counts_every_swing_in_the_corpus_clips(stem):
    expected = json.loads(COUNT_GROUND_TRUTH.read_text())["videos"][_GROUND_TRUTH_KEY[stem]]["shadow_expected_count"]
    context = ServeContext(view=_VIEW[stem], swing="shadow")
    assert len(segment_serves(_frames(stem), context=context)) == expected


@pytest.mark.parametrize(
    "stem,index,trophy,racket_drop,contact",
    [
        # Times read off the footage for each practice swing (the shadow-swing plan's phase strips).
        (OPEN_STEM, OPEN_PRACTICE_SWING, 19.20, 19.47, 19.67),
        (BEHIND_STEM, BEHIND_PRACTICE_SWING, 10.20, 10.87, 11.00),
    ],
)
def test_shadow_practice_swing_reports_body_phases_and_no_release(stem, index, trophy, racket_drop, contact):
    frames, detections, context = _swing(stem, index, "shadow")
    result = score_segment(frames, detections, context=context)
    at = {p.phase.value: p.timestamp for p in result.phases}
    assert "release" not in at
    assert at["trophy_pose"] == pytest.approx(trophy, abs=0.04)
    assert at["racket_drop"] == pytest.approx(racket_drop, abs=0.04)
    assert at["contact"] == pytest.approx(contact, abs=0.04)


def test_shadow_swing_drops_the_ball_cue_a_court_serve_gets():
    # Behind-server serve 2 tosses past the hitting shoulder: on court the toss left/right check
    # fires; as a shadow swing that check is not read.
    court = score_segment(*_swing(BEHIND_STEM, 2, "court")[:2], context=ServeContext(view="behind_server"))
    frames, detections, context = _swing(BEHIND_STEM, 2, "shadow")
    shadow = score_segment(frames, detections, context=context)
    assert "behind_server_racket_drop_ball_left_right" in {c.rule_id for c in court.cues}
    # Whatever fires in the shadow swing is a check it keeps: never the ball cue.
    assert {c.rule_id for c in shadow.cues} <= BEHIND_SERVER_SHADOW_CHECKS


def test_shadow_swing_with_no_cue_gets_the_clean_swing_line(monkeypatch):
    # Decoupled from rules.json's tunable content, as test_analyze's clean-serve test is: with
    # no rules loaded a detected trophy pose and no cue is the clean line, worded for a swing.
    monkeypatch.setattr(rules_module, "_RULES", [])
    frames, detections, context = _swing(BEHIND_STEM, 2, "shadow")
    shadow = score_segment(frames, detections, context=context)
    assert shadow.cues == []
    assert shadow.summary == "No major issues detected — good swing!"


def test_ball_boxes_do_not_move_a_shadow_swings_phases():
    # Behind-server swing 3: a ball box seen near the racket pulls contact 0.07 s (one sampled
    # frame) early when the boxes are kept.
    # A shadow swing has no tossed ball, so whatever ball box the detector finds is ignored.
    frames, detections, context = _swing(BEHIND_STEM, 3, "shadow")
    with_boxes = score_segment(frames, detections, context=context).phases
    without_boxes = score_segment(frames, without_ball(detections), context=context).phases
    assert with_boxes == without_boxes


@pytest.mark.parametrize(
    "goal,view",
    [
        ("racket_drop_ball_height", "open_side"),
        ("release_toss_arm_straight", "open_side"),
        ("behind_server_racket_drop_ball_left_right", "behind_server"),
    ],
)
def test_shadow_swing_refuses_a_goal_that_needs_the_ball(goal, view):
    with pytest.raises(UnknownGoalRuleId):
        score_segment(_frames(OPEN_STEM)[:5], goal_rule_id=goal, context=ServeContext(view=view, swing="shadow"))


def test_shadow_swing_goal_pass_is_spoken_as_a_swing():
    frames, detections, context = _swing(BEHIND_STEM, BEHIND_PRACTICE_SWING, "shadow")
    result = score_segment(frames, detections, goal_rule_id="behind_server_racket_drop_racket_depth", context=context)
    assert result.goal_result.passed is True
    assert result.goal_result.spoken_cue == "Nice swing — goal met!"


def test_shadow_racket_depth_goal_without_a_racket_box_is_not_met():
    # A swing without a racket: no racket box, so racket depth cannot be read (MYS-80).
    frames, _, context = _swing(BEHIND_STEM, BEHIND_PRACTICE_SWING, "shadow")
    result = score_segment(frames, None, goal_rule_id="behind_server_racket_drop_racket_depth", context=context)
    assert result.goal_result.passed is False
    assert result.goal_result.measured is False
    assert result.goal_result.spoken_cue == "Couldn't see your racket at racket drop — keep it in view."


def test_court_toss_goal_with_the_ball_still_in_hand_is_not_met():
    # MYS-80: on court, the open-side practice swing kept the ball in the tossing hand, so no
    # tossed ball is found at racket drop. That used to be spoken as "Nice serve — goal met!".
    frames, detections, context = _swing(OPEN_STEM, OPEN_PRACTICE_SWING, "court")
    result = score_segment(frames, detections, goal_rule_id="racket_drop_ball_height", context=context)
    assert result.goal_result.passed is False
    assert result.goal_result.measured is False
    assert result.goal_result.spoken_cue == "Couldn't see the ball — keep it in view."


@pytest.mark.asyncio
async def test_analyze_endpoint_scores_a_shadow_swing():
    frames, detections, _ = _swing(BEHIND_STEM, 2, "shadow")
    body = {
        "frames": [f.model_dump(mode="json") for f in frames],
        "detections": [[d.model_dump(mode="json") for d in dets] for dets in detections],
        "view": "behind_server",
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        court = (await client.post("/v1/analyze", json=body)).json()
        shadow = (await client.post("/v1/analyze", json={**body, "swing": "shadow"})).json()
        refused = await client.post(
            "/v1/analyze",
            json={**body, "swing": "shadow", "goal_rule_id": "behind_server_racket_drop_ball_height"},
        )
    assert "release" in {p["phase"] for p in court["phases"]}
    assert "release" not in {p["phase"] for p in shadow["phases"]}
    assert "behind_server_racket_drop_ball_left_right" in {c["rule_id"] for c in court["cues"]}
    assert "behind_server_racket_drop_ball_left_right" not in {c["rule_id"] for c in shadow["cues"]}
    assert refused.status_code == 400


# Four swings each, filmed for P7j: on court mostly with a racket, and indoors with no racket.
HOME_CLIPS = [
    "open_right_shadowcourt_4serve",
    "open_right_shadowhome_4serve",
    "behind_right_shadowcourt_4serve",
    "behind_right_shadowhome_4serve",
]


@pytest.mark.parametrize("stem", HOME_CLIPS)
def test_shadow_swing_counts_all_four_swings_in_the_home_clips(stem):
    expected = json.loads(COUNT_GROUND_TRUTH.read_text())["videos"][f"home_shadow/{stem}.MOV"]["shadow_expected_count"]
    assert expected == 4
    view = "open_side" if stem.startswith("open") else "behind_server"
    frames = load_fixture(FIXTURES / "shadow_swing" / f"{stem}.json.gz")
    assert len(segment_serves(frames, context=ServeContext(view=view, swing="shadow"))) == expected
